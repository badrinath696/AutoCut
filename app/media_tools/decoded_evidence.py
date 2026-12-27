"""Internal streaming FFprobe evidence. Timing policy belongs to later validators."""

from __future__ import annotations

import re
import math
import threading
import time
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .evidence import (
    EvidenceDiagnostic,
    EvidenceDiagnosticSeverity,
    EvidenceOutcome,
    EvidencePhase,
    EvidenceStatus,
    EvidenceTime,
    EvidenceTimeline,
)
from .evidence import EvidenceDiagnosticCode as Code
from .models import RationalValue
from .process import (
    _READ_CHUNK_BYTES,
    MAX_STDERR_BYTES,
    MediaToolError,
    MediaToolErrorCategory,
    run_process_incremental,
)
from .resources import (
    ResourceBudgetTracker,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)
from .resources import ResourceDimension as D


class EvidenceParseError(ValueError):
    def __init__(self, code: Code, message: str):
        super().__init__(message)
        self.code = code


class EvidenceResourceError(EvidenceParseError):
    """A structured failure whose cause retains the original resource exception."""

    def __init__(self, phase: EvidencePhase | None = None):
        super().__init__(
            Code.RESOURCE_LIMIT_EXCEEDED, "Evidence resource requirement failed"
        )
        self.outcome = (
            None
            if phase is None
            else EvidenceOutcome[DecodedSummary](
                status=EvidenceStatus.FAILED,
                diagnostics=(
                    EvidenceDiagnostic(
                        phase=phase,
                        code=self.code,
                        severity=EvidenceDiagnosticSeverity.ERROR,
                        message=str(self),
                    ),
                ),
            )
        )


_ESCAPES = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "b": "\b",
    "f": "\f",
    "\\": "\\",
    "|": "|",
    "=": "=",
}


class CompactRecords:
    """Frame compact writer records without retaining the stream. Bytes are charged by the runner."""

    def __init__(
        self,
        tracker: ResourceBudgetTracker,
        observer: Callable[[tuple[str, dict[str, str]]], None],
        *,
        buffer_reserve: int = 0,
    ):
        self.tracker = tracker
        self.observer = observer
        self.buffer_reserve = buffer_reserve
        self.buffer = bytearray()
        maximum = tracker.budget.maximum_for(D.EVIDENCE_RECORD_BYTES)
        if maximum is None:
            raise ResourceNotBudgetedError(D.EVIDENCE_RECORD_BYTES)
        self.maximum = maximum

    def feed(self, chunk: bytes) -> None:
        for byte in chunk:
            if byte == 10:
                self._record()
                self.buffer.clear()
            else:
                self.tracker.check_value(D.EVIDENCE_RECORD_BYTES, len(self.buffer) + 1)
                # Logical payload allowance for the byte buffer, decoded text,
                # field slices and temporary strings. This is not an RSS cap.
                self.tracker.observe_peak(
                    D.MEMORY_BYTES, self.buffer_reserve + 8 * (len(self.buffer) + 1)
                )
                self.buffer.append(byte)

    def _record(self) -> None:
        try:
            line = self.buffer.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise EvidenceParseError(Code.MALFORMED_RECORD, "Invalid UTF-8") from exc
        # FFprobe on Windows can emit CRLF record terminators.
        line = line.removesuffix("\r")
        parts: list[str] = []
        current: list[str] = []
        escaped = False
        for char in line:
            if escaped:
                if char not in _ESCAPES:
                    raise EvidenceParseError(
                        Code.ESCAPING_ERROR, "Invalid compact escape"
                    )
                current.append(_ESCAPES[char])
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == "|":
                parts.append("".join(current))
                current.clear()
            else:
                current.append(char)
        if escaped:
            raise EvidenceParseError(Code.ESCAPING_ERROR, "Incomplete compact escape")
        parts.append("".join(current))
        if not parts[0] or len(parts) < 2:
            raise EvidenceParseError(Code.MALFORMED_RECORD, "Missing record fields")
        fields: dict[str, str] = {}
        for part in parts[1:]:
            key, separator, value = part.partition("=")
            if key.startswith("side_datum/skip_samples:"):
                key = key.removeprefix("side_datum/skip_samples:")
            if not separator or not re.fullmatch(r"[a-z_]+", key) or key in fields:
                raise EvidenceParseError(
                    Code.MALFORMED_RECORD, "Invalid or duplicate field"
                )
            fields[key] = value
        self.tracker.consume(D.EVIDENCE_RECORD_COUNT, 1)
        self.observer((parts[0], fields))

    def finish(self) -> None:
        if self.buffer:
            raise EvidenceParseError(
                Code.TRUNCATED_RECORD, "Unterminated compact record"
            )


class DecodedSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    stream_index: int
    media_type: str
    frame_count: int
    first_pts: int
    last_pts: int
    time_base: RationalValue
    samples: int | None = None
    sample_rate: int | None = None
    endpoint: EvidenceTime | None = None
    effective_audio_start: EvidenceTime | None = None


def reconcile_audio_interval(
    decoded: tuple[Fraction, Fraction],
    raw: tuple[Fraction, Fraction],
    effective: tuple[Fraction, Fraction],
    rate: int,
) -> tuple[Fraction, Fraction]:
    """Accept only exact raw or already corrected decoding of proven packet intervals."""
    if (
        rate <= 0
        or not raw[0] <= effective[0] < effective[1] <= raw[1]
        or any(
            (point * rate).denominator != 1 for point in (*decoded, *raw, *effective)
        )
        or decoded not in (raw, effective)
    ):
        raise EvidenceParseError(
            Code.CONTRADICTORY_EVIDENCE, "Ambiguous audio correction"
        )
    return effective


class HeaderFacts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    signature: str | None
    bytes_read: int


def header_facts(path: Path, tracker: ResourceBudgetTracker) -> HeaderFacts:
    """Read a bounded signature. A signature does not establish codec compatibility."""
    try:
        for dimension in (D.MEMORY_BYTES, D.EVIDENCE_BYTES):
            if tracker.budget.maximum_for(dimension) is None:
                raise ResourceNotBudgetedError(dimension)
        tracker.observe_peak(D.MEMORY_BYTES, 16)
        with path.open("rb") as source:
            header = source.read(16)
        tracker.consume(D.EVIDENCE_BYTES, len(header))
    except (ResourceNotBudgetedError, ResourceLimitExceededError) as exc:
        raise EvidenceResourceError() from exc
    signature = None
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        signature = "ebml"
    elif len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        signature = "riff_wave"
    elif len(header) >= 12 and header[4:8] == b"ftyp":
        signature = "iso_bmff_ftyp"
    return HeaderFacts(signature=signature, bytes_read=len(header))


def _integer(value: str | None) -> int:
    if value is None or not re.fullmatch(r"-?[0-9]{1,20}", value):
        raise EvidenceParseError(
            Code.MISSING_TIMELINE_EVIDENCE, "Missing or invalid integer"
        )
    return int(value)


class FrameAccumulator:
    """Observe every selected decoded frame with bounded per-stream state."""

    def __init__(
        self,
        index: int,
        kind: str,
        time_base: Fraction,
        *,
        sample_rate: int | None = None,
        timeline: EvidenceTimeline,
        observer: Callable[[dict[str, str]], None] | None = None,
        reference_video: bool = False,
    ):
        if (
            kind not in ("video", "audio")
            or (reference_video and kind != "video")
            or time_base <= 0
            or (kind == "audio" and not sample_rate)
        ):
            raise ValueError("Invalid stream contract")
        self.index, self.kind, self.base = index, kind, time_base
        self.rate, self.timeline, self.observer = sample_rate, timeline, observer
        self.reference_video = reference_video
        self.count = self.samples = 0
        self.first: int | None = None
        self.last: int | None = None
        self.duration: int | None = None

    def accept(self, record: tuple[str, dict[str, str]]) -> None:
        name, fields = record
        reference_fields = (
            {"width", "height", "pix_fmt", "interlaced_frame", "top_field_first"}
            if self.reference_video else set()
        )
        if name != "frame" or set(fields) - reference_fields - {
            "media_type",
            "stream_index",
            "pts",
            "duration",
            "nb_samples",
            "sample_rate",
        }:
            raise EvidenceParseError(Code.UNEXPECTED_RECORD, "Unexpected frame schema")
        if (
            fields.get("media_type") != self.kind
            or _integer(fields.get("stream_index")) != self.index
        ):
            raise EvidenceParseError(
                Code.CONTRADICTORY_EVIDENCE, "Stream identity mismatch"
            )
        pts = _integer(fields.get("pts"))
        if self.last is not None and pts <= self.last:
            raise EvidenceParseError(
                Code.CONTRADICTORY_EVIDENCE, "Non-increasing timestamps"
            )
        if self.kind == "audio":
            if "sample_rate" in fields and _integer(fields["sample_rate"]) != self.rate:
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Sample rate mismatch"
                )
            if self.first is not None and (pts - self.first) * self.base != Fraction(
                self.samples, self.rate
            ):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Audio timeline discontinuity"
                )
            samples = _integer(fields.get("nb_samples"))
            if samples <= 0:
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Invalid sample count"
                )
            self.samples += samples
        elif "nb_samples" in fields or "sample_rate" in fields:
            raise EvidenceParseError(Code.UNEXPECTED_RECORD, "Unexpected video fields")
        duration = fields.get("duration")
        self.duration = None if duration in (None, "N/A") else _integer(duration)
        if self.duration is not None and self.duration <= 0:
            self.duration = None
        if self.first is None:
            self.first = pts
        self.last = pts
        self.count += 1
        if self.observer:
            self.observer(fields)

    def summary(self, *, audio_corrections_confirmed: bool = False) -> DecodedSummary:
        if self.first is None or self.last is None:
            raise EvidenceParseError(Code.INCOMPLETE_OUTPUT, "No decoded frames")
        end = None
        if self.kind == "video" and self.duration is not None:
            end = (self.last + self.duration) * self.base
        if self.kind == "audio" and audio_corrections_confirmed:
            end = self.first * self.base + Fraction(self.samples, self.rate)
        endpoint = (
            None
            if end is None
            else EvidenceTime(
                seconds=RationalValue(
                    numerator=end.numerator, denominator=end.denominator
                ),
                timeline=self.timeline,
            )
        )
        return DecodedSummary(
            stream_index=self.index,
            media_type=self.kind,
            frame_count=self.count,
            first_pts=self.first,
            last_pts=self.last,
            time_base=RationalValue(
                numerator=self.base.numerator, denominator=self.base.denominator
            ),
            samples=self.samples if self.kind == "audio" else None,
            sample_rate=self.rate,
            endpoint=endpoint,
        )


class EvidenceJob:
    """Share deadlines and accounting across all traversals for one job."""

    def __init__(
        self, tracker: ResourceBudgetTracker, *,
        wall_started: float | None = None,
        cleanup_deadline: Callable[[], float] | None = None,
    ):
        self.cleanup_deadline = cleanup_deadline
        self.tracker = tracker
        self.started = time.monotonic()
        self.wall_started = self.started if wall_started is None else wall_started
        for dimension in (
            D.EVIDENCE_BYTES,
            D.EVIDENCE_RECORD_COUNT,
            D.EVIDENCE_RECORD_BYTES,
            D.FFPROBE_PROCESS_MS,
            D.EVIDENCE_JOB_MS,
            D.JOB_WALL_MS,
            D.TERMINATION_GRACE_MS,
            D.CLEANUP_DEADLINE_MS,
            D.MEMORY_BYTES,
            D.EVIDENCE_QUEUE_RECORD_COUNT,
        ):
            if tracker.budget.maximum_for(dimension) is None:
                raise EvidenceResourceError() from ResourceNotBudgetedError(dimension)
        evidence_ms = tracker.budget.maximum_for(D.EVIDENCE_JOB_MS)
        wall_ms = tracker.budget.maximum_for(D.JOB_WALL_MS)
        assert evidence_ms is not None and wall_ms is not None
        self.evidence_ms: int = evidence_ms
        self.wall_ms: int = wall_ms

    @property
    def deadline(self) -> float:
        return min(self.started + self.evidence_ms / 1000, self.wall_started + self.wall_ms / 1000)

    def check(self) -> None:
        now = time.monotonic()
        for dimension, origin, limit in (
            (D.JOB_WALL_MS, self.wall_started, self.wall_ms),
            (D.EVIDENCE_JOB_MS, self.started, self.evidence_ms),
        ):
            self.tracker.check_value(dimension, max(0, math.ceil((now - origin) * 1000)))
            if now >= origin + limit / 1000:
                raise MediaToolError(MediaToolErrorCategory.TIMEOUT, "Evidence deadline expired")

    def _parser(
        self, observer: Callable[[tuple[str, dict[str, str]]], None]
    ) -> CompactRecords:
        # Allow for the reader, queued chunk, consumer chunk and stderr tail.
        reserve = 3 * _READ_CHUNK_BYTES + MAX_STDERR_BYTES
        self.tracker.observe_peak(D.MEMORY_BYTES, reserve)
        return CompactRecords(self.tracker, observer, buffer_reserve=reserve)

    def collect(
        self,
        executable: str,
        path: Path,
        accumulator: FrameAccumulator,
        phase: EvidencePhase,
        cancel: threading.Event | None = None,
    ) -> EvidenceOutcome[DecodedSummary]:
        """Collect selected frame facts. Audio correction requires independent packet evidence."""

        def accept(record: tuple[str, dict[str, str]]) -> None:
            self.check()
            self.tracker.observe_peak(D.EVIDENCE_QUEUE_RECORD_COUNT, 1)
            accumulator.accept(record)

        fields = "media_type,stream_index,pts,duration,nb_samples,sample_rate"
        if accumulator.reference_video:
            fields += ",width,height,pix_fmt,interlaced_frame,top_field_first"
        args = [
            executable,
            "-v",
            "error",
            "-err_detect",
            "explode",
            "-select_streams",
            str(accumulator.index),
            "-show_frames",
            "-show_entries",
            f"frame={fields}:frame_side_data=",
            "-of",
            "compact=p=1:nk=0:escape=c",
            "-i",
            str(path),
        ]
        try:
            parser = self._parser(accept)
            self.check()
            deadline = self.deadline
            self._verify_stream(executable, path, accumulator, cancel, deadline)
            result = run_process_incremental(
                args,
                parser.feed,
                resource_tracker=self.tracker,
                cancel_event=cancel,
                finalize_consumer=parser.finish,
                deadline_monotonic=deadline,
                deadline_check=self.check,
                failure_cleanup_deadline=self.cleanup_deadline,
            )
            self.check()
            if result.stderr.strip():
                raise EvidenceParseError(
                    Code.INCOMPLETE_OUTPUT, "Probe reported decoding errors"
                )
            # Audio needs a separate packet correction reconciliation before a complete outcome.
            value = accumulator.summary()
            if accumulator.kind == "audio":
                start, end = self._confirm_audio(
                    executable, path, accumulator, cancel, deadline
                )
                rate = accumulator.rate
                assert rate is not None and rate > 0

                def timestamp(point: Fraction) -> EvidenceTime:
                    return EvidenceTime(
                        seconds=RationalValue(
                            numerator=point.numerator, denominator=point.denominator
                        ),
                        timeline=accumulator.timeline,
                    )

                value = value.model_copy(
                    update={
                        "samples": int((end - start) * rate),
                        "effective_audio_start": timestamp(start),
                        "endpoint": timestamp(end),
                    }
                )
            return EvidenceOutcome[DecodedSummary](
                status=EvidenceStatus.COMPLETE, value=value
            )
        except (
            EvidenceParseError,
            ResourceLimitExceededError,
            ResourceNotBudgetedError,
            MediaToolError,
        ) as exc:
            if isinstance(exc, (ResourceLimitExceededError, ResourceNotBudgetedError)):
                raise EvidenceResourceError(phase) from exc
            if isinstance(exc, MediaToolError) and isinstance(
                exc.__cause__, ResourceLimitExceededError
            ):
                resource_failure = EvidenceResourceError(phase)
                cleanup_count = sum(
                    note.startswith("Subprocess cleanup also failed:")
                    for note in getattr(exc, "__notes__", ())
                )
                if cleanup_count:
                    # Raw cleanup exceptions may contain paths or child output.
                    resource_failure.add_note(
                        f"Subprocess cleanup also failed ({cleanup_count} secondary "
                        "diagnostics; details redacted)."
                    )
                raise resource_failure from exc.__cause__
            notes: object = getattr(exc, "__notes__", None)
            if self.cleanup_deadline is not None and notes:
                # Preserve secondary cleanup evidence for the enclosing owner.
                raise
            code = (
                exc.code
                if isinstance(exc, EvidenceParseError)
                else Code.PARSER_TERMINATED
            )
            if isinstance(exc, (ResourceLimitExceededError, ResourceNotBudgetedError)):
                code = Code.RESOURCE_LIMIT_EXCEEDED
            if isinstance(exc, MediaToolError):
                code = {
                    MediaToolErrorCategory.CANCELLED: Code.CANCELLED,
                    MediaToolErrorCategory.TIMEOUT: Code.TIMEOUT,
                    MediaToolErrorCategory.OUTPUT_LIMIT: Code.RESOURCE_LIMIT_EXCEEDED,
                }.get(exc.category, Code.INCOMPLETE_OUTPUT)
            message = (
                "Media probe failed"
                if isinstance(exc, MediaToolError)
                and exc.category
                in (
                    MediaToolErrorCategory.TOOL_UNAVAILABLE,
                    MediaToolErrorCategory.PROCESS_FAILED,
                )
                else "Decoded evidence collection failed"
            )
            failure = EvidenceParseError(code, message)
            diagnostic = EvidenceDiagnostic(
                phase=phase,
                code=code,
                severity=EvidenceDiagnosticSeverity.ERROR,
                message=str(failure),
            )
            return EvidenceOutcome[DecodedSummary](
                status=EvidenceStatus.FAILED, diagnostics=(diagnostic,)
            )

    def _verify_stream(
        self,
        executable: str,
        path: Path,
        stream: FrameAccumulator,
        cancel: threading.Event | None,
        deadline: float,
    ) -> None:
        seen = 0

        def accept(record: tuple[str, dict[str, str]]) -> None:
            nonlocal seen
            self.check()
            name, fields = record
            if (
                name != "stream"
                or set(fields) - {"index", "codec_type", "time_base", "sample_rate"}
                or _integer(fields.get("index")) != stream.index
                or fields.get("codec_type") != stream.kind
                or seen
            ):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Stream metadata mismatch"
                )
            match = re.fullmatch(
                r"([0-9]{1,20})/([0-9]{1,20})", fields.get("time_base", "")
            )
            if (
                not match
                or int(match[2]) == 0
                or Fraction(int(match[1]), int(match[2])) != stream.base
            ):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Stream time base mismatch"
                )
            if (
                stream.kind == "audio"
                and _integer(fields.get("sample_rate")) != stream.rate
            ):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Stream sample rate mismatch"
                )
            seen += 1

        parser = self._parser(accept)
        result = run_process_incremental(
            [
                executable,
                "-v",
                "error",
                "-select_streams",
                str(stream.index),
                "-show_streams",
                "-show_entries",
                "stream=index,codec_type,time_base,sample_rate:stream_disposition=:stream_tags=",
                "-of",
                "compact=p=1:nk=0:escape=c",
                "-i",
                str(path),
            ],
            parser.feed,
            resource_tracker=self.tracker,
            cancel_event=cancel,
            finalize_consumer=parser.finish,
            deadline_monotonic=deadline,
            deadline_check=self.check,
            failure_cleanup_deadline=self.cleanup_deadline,
        )
        if result.stderr.strip() or seen != 1:
            raise EvidenceParseError(
                Code.INCOMPLETE_OUTPUT, "Stream metadata unavailable"
            )

    def _confirm_audio(
        self,
        executable: str,
        path: Path,
        audio: FrameAccumulator,
        cancel: threading.Event | None,
        deadline: float,
    ) -> tuple[Fraction, Fraction]:
        """Require packet presentation after skip/discard to match decoded samples exactly."""
        if audio.first is None or audio.rate is None or audio.rate <= 0:
            raise EvidenceParseError(
                Code.MISSING_TIMELINE_EVIDENCE, "Audio origin unavailable"
            )
        origin, rate = audio.first, audio.rate
        first = end = previous_end = raw_start = None
        count = 0

        def packet(record: tuple[str, dict[str, str]]) -> None:
            nonlocal first, end, previous_end, raw_start, count
            self.check()
            name, fields = record
            if name != "packet" or set(fields) - {
                "stream_index",
                "pts",
                "duration",
                "side_data_type",
                "skip_samples",
                "discard_padding",
            }:
                raise EvidenceParseError(
                    Code.UNEXPECTED_RECORD, "Unexpected audio packet schema"
                )
            if _integer(fields.get("stream_index")) != audio.index:
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Packet stream mismatch"
                )
            pts = _integer(fields.get("pts"))
            duration = _integer(fields.get("duration"))
            if duration <= 0 or (previous_end is not None and pts != previous_end):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Packet timeline discontinuity"
                )
            previous_end = pts + duration
            skip = discard = 0
            if set(fields) & {"side_data_type", "skip_samples", "discard_padding"}:
                if fields.get("side_data_type") != "Skip Samples":
                    raise EvidenceParseError(
                        Code.UNEXPECTED_RECORD, "Unknown packet side data"
                    )
                skip = _integer(fields.get("skip_samples"))
                discard = _integer(fields.get("discard_padding"))
            # Corrections are samples, whereas packet timestamps use the stream time base.
            start_time = pts * audio.base + Fraction(skip, rate)
            end_time = previous_end * audio.base - Fraction(discard, rate)
            if (
                skip < 0
                or discard < 0
                or start_time > end_time
                or (count and start_time != end)
            ):
                raise EvidenceParseError(
                    Code.CONTRADICTORY_EVIDENCE, "Ambiguous packet corrections"
                )
            if first is None:
                first = start_time
                raw_start = pts * audio.base
            end = end_time
            count += 1

        parser = self._parser(packet)
        result = run_process_incremental(
            [
                executable,
                "-v",
                "error",
                "-err_detect",
                "explode",
                "-select_streams",
                str(audio.index),
                "-show_packets",
                "-show_entries",
                "packet=stream_index,pts,duration:packet_side_data=side_data_type,skip_samples,discard_padding",
                "-of",
                "compact=p=1:nk=0:escape=c",
                "-i",
                str(path),
            ],
            parser.feed,
            resource_tracker=self.tracker,
            cancel_event=cancel,
            finalize_consumer=parser.finish,
            deadline_monotonic=deadline,
            deadline_check=self.check,
            failure_cleanup_deadline=self.cleanup_deadline,
        )
        if result.stderr.strip() or not count:
            raise EvidenceParseError(
                Code.CONTRADICTORY_EVIDENCE,
                "Packet and decoded timelines do not reconcile",
            )
        assert (
            raw_start is not None
            and previous_end is not None
            and first is not None
            and end is not None
        )
        decoded_start = origin * audio.base
        return reconcile_audio_interval(
            (decoded_start, decoded_start + Fraction(audio.samples, rate)),
            (raw_start, previous_end * audio.base),
            (first, end),
            rate,
        )
