"""Internal exact timing gates. No source binding, scheduling or rendering operation.

MappingEvidence is an input contract for a trusted source-context producer, not
proof created by this module. Task 6 must supply that producer for production.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .decoded_evidence import (
    DecodedSummary,
    EvidenceJob,
    EvidenceParseError,
    EvidenceResourceError,
    FrameAccumulator,
)
from .evidence import EvidenceDiagnosticCode as Code
from .evidence import (
    EvidenceDiagnosticSeverity,
    EvidenceOutcome,
    EvidencePhase,
    EvidenceTimeline,
)
from .process import _READ_CHUNK_BYTES, MAX_STDERR_BYTES
from .resources import (
    ResourceBudgetTracker,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)
from .resources import ResourceDimension as D

CANDIDATES = tuple(
    Fraction(n, d)
    for n, d in (
        (24000, 1001),
        (24, 1),
        (25, 1),
        (30000, 1001),
        (30, 1),
        (50, 1),
        (60000, 1001),
        (60, 1),
    )
)


class ValidationError(EvidenceParseError):
    def __init__(
        self, message: str, outcome: EvidenceOutcome[DecodedSummary] | None = None
    ):
        code = Code.CONTRADICTORY_EVIDENCE
        if outcome is not None and not outcome.is_complete:
            error_codes = {
                diagnostic.code
                for diagnostic in outcome.diagnostics
                if diagnostic.severity == EvidenceDiagnosticSeverity.ERROR
            }
            code = (
                next(iter(error_codes))
                if len(error_codes) == 1
                else Code.INCOMPLETE_OUTPUT
            )
        super().__init__(code, message)
        self.outcome = outcome


def exact(value: object) -> Fraction:
    if type(value) is not Fraction:
        raise ValidationError("Exact rational evidence required")
    return value


def integer(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,20}", value):
        raise ValidationError("Missing or malformed integer evidence")
    return int(value)


def _valid_stream_index(value: object) -> bool:
    return type(value) is int and value >= 0


def _available_string(value: object) -> bool:
    return isinstance(value, str) and value.strip().casefold() not in {
        "",
        "unknown",
        "unspecified",
        "n/a",
    }


@dataclass(frozen=True)
class Cadence:
    rate: Fraction
    count: int
    start: Fraction
    end: Fraction

    @property
    def duration(self) -> Fraction:
        return self.end - self.start


class CadenceObserver:
    """One traversal, eight candidate residual envelopes, no timestamp history."""

    def __init__(
        self,
        tracker: ResourceBudgetTracker,
        context: object,
        stream: int,
        time_base: Fraction,
        supported: tuple[Fraction, ...],
        *,
        timeline: EvidenceTimeline = EvidenceTimeline.PER_CLIP_PRESENTATION,
        phase: EvidencePhase | None = None,
    ):
        self.used = False
        self.context = context
        self.stream = stream
        if not isinstance(timeline, EvidenceTimeline):
            raise ValidationError("Explicit evidence timeline required")
        self.timeline = timeline
        self.base = exact(time_base)
        if self.base <= 0 or not _valid_stream_index(stream) or context is None:
            raise ValidationError("Invalid stream context")
        if not isinstance(supported, tuple) or not supported or len(supported) > 8:
            raise ValidationError("Invalid supported candidate configuration")
        if any(
            type(r) is not Fraction or r not in CANDIDATES for r in supported
        ) or len(set(supported)) != len(supported):
            raise ValidationError("Invalid supported candidate configuration")
        # Task 4 accepts at most 20 decimal digits for time-base components.
        if max(abs(self.base.numerator), self.base.denominator) >= 10**20:
            raise ValidationError("Time base exceeds decoded representation")
        self.supported = supported
        try:
            record_limit = tracker.budget.maximum_for(D.EVIDENCE_RECORD_BYTES)
            if record_limit is None:
                raise ResourceNotBudgetedError(D.EVIDENCE_RECORD_BYTES)
            # 8 candidates x 16 integer-sized slots x 128 bytes covers rational
            # temporaries and retained extrema for the bounded 20-digit domain.
            # Add scalar state and the parser's maximum logical payload reserve.
            self.state_allowance = 8 * 16 * 128 + 4096
            self.memory_allowance = (
                self.state_allowance
                + 3 * _READ_CHUNK_BYTES
                + MAX_STDERR_BYTES
                + 8 * record_limit
            )
            tracker.observe_peak(D.MEMORY_BYTES, self.memory_allowance)
        except (ResourceLimitExceededError, ResourceNotBudgetedError) as exc:
            raise EvidenceResourceError(phase) from exc
        self.periods = tuple(1 / (r * self.base) for r in CANDIDATES)
        self.low: list[Fraction | None] = [None] * 8
        self.high: list[Fraction | None] = [None] * 8
        self.duration_ok = [True] * 8
        self.count = 0
        self.first: int | None = None
        self.last: int | None = None
        self.final_duration: int | None = None

    def accept(self, fields: dict[str, str]) -> None:
        if self.used:
            raise ValidationError("Traversal is no longer usable")
        try:
            pts = integer(fields.get("pts"))
            if (
                integer(fields.get("stream_index")) != self.stream
                or fields.get("media_type") != "video"
            ):
                raise ValidationError("Observer stream mismatch")
            if self.last is not None and pts <= self.last:
                raise ValidationError("Non-increasing timestamps")
            raw = fields.get("duration")
            duration = None if raw in (None, "N/A") else integer(raw)
            if duration is not None and duration <= 0:
                raise ValidationError("Invalid explicit duration")
            for i, period in enumerate(self.periods):
                residual = pts - self.count * period
                low, high = self.low[i], self.high[i]
                self.low[i] = residual if low is None else min(low, residual)
                self.high[i] = residual if high is None else max(high, residual)
                if duration is not None and duration != period:
                    self.duration_ok[i] = False
            if self.first is None:
                self.first = pts
            self.last = pts
            self.final_duration = duration
            self.count += 1
        except BaseException:
            self.used = True
            raise

    def finish(
        self, outcome: EvidenceOutcome[DecodedSummary], context: object
    ) -> Cadence:
        if self.used:
            raise ValidationError("Traversal is no longer usable", outcome)
        self.used = True
        if (
            context is not self.context
            or not outcome.is_complete
            or outcome.value is None
        ):
            raise ValidationError("Complete same-context evidence required", outcome)
        s = outcome.value
        if (
            self.count < 3
            or self.first is None
            or self.last is None
            or self.final_duration is None
        ):
            raise ValidationError("Insufficient direct cadence evidence", outcome)
        end = (self.last + self.final_duration) * self.base
        if s.endpoint is not None and s.endpoint.timeline != self.timeline:
            raise ValidationError("Observer timeline mismatch", outcome)
        if (
            (s.frame_count, s.first_pts, s.last_pts, s.stream_index, s.media_type)
            != (self.count, self.first, self.last, self.stream, "video")
            or Fraction(s.time_base.numerator, s.time_base.denominator) != self.base
            or s.endpoint is None
            or Fraction(s.endpoint.seconds.numerator, s.endpoint.seconds.denominator)
            != end
        ):
            raise ValidationError("Observer and complete summary disagree", outcome)
        exact_candidates = []
        plausible = []
        for i, rate in enumerate(CANDIDATES):
            low, high = self.low[i], self.high[i]
            assert low is not None and high is not None
            width = high - low
            if width <= 1:
                plausible.append(rate)
            if (
                rate in self.supported
                and self.periods[i].denominator == 1
                and width == 0
                and self.duration_ok[i]
                and self.final_duration == self.periods[i]
            ):
                exact_candidates.append(rate)
        if len(exact_candidates) != 1 or plausible != exact_candidates:
            raise ValidationError("Cadence is unsupported or ambiguous", outcome)
        return Cadence(exact_candidates[0], self.count, self.first * self.base, end)


@dataclass(frozen=True)
class MappedInterval:
    context: object
    stream: int
    timeline: EvidenceTimeline
    start: Fraction
    end: Fraction


@dataclass(frozen=True)
class MappingEvidence:
    """Trusted context's independently verified raw-to-common clock anchors.

    These facts must originate outside decoded summaries. A filename, enum or
    caller assertion is not a producer. Synthetic fixtures supply independent
    clock anchors; production extraction and staged binding remain Task 6.
    """

    context: object
    video_stream: int
    audio_stream: int
    timeline: EvidenceTimeline
    video_anchors: tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]]
    audio_anchors: tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]]


def valid_interval(value: MappedInterval) -> None:
    if (
        not isinstance(value, MappedInterval)
        or value.context is None
        or not _valid_stream_index(value.stream)
        or not isinstance(value.timeline, EvidenceTimeline)
        or exact(value.start) < 0
        or exact(value.end) <= value.start
    ):
        raise ValidationError("Positive mapped interval required")


def common_interval(
    video: MappedInterval,
    audio: MappedInterval | None,
    policy: str,
    mapping: MappingEvidence | None,
) -> MappedInterval:
    valid_interval(video)
    if policy == "video_only":
        if audio is not None or mapping is not None:
            raise ValidationError(
                "Video-only interval received audio or mapping evidence"
            )
        return video
    if policy != "require_audio" or audio is None:
        raise ValidationError("Unsupported audio policy or absent required audio")
    valid_interval(audio)
    if (
        not isinstance(mapping, MappingEvidence)
        or mapping.context is not video.context
        or audio.context is not video.context
        or not _valid_stream_index(mapping.video_stream)
        or not _valid_stream_index(mapping.audio_stream)
        or (mapping.video_stream, mapping.audio_stream) != (video.stream, audio.stream)
        or video.stream == audio.stream
        or mapping.timeline != video.timeline
        or audio.timeline != video.timeline
    ):
        raise ValidationError("Trusted common source mapping required")
    for anchors, interval in (
        (mapping.video_anchors, video),
        (mapping.audio_anchors, audio),
    ):
        if (
            type(anchors) is not tuple
            or len(anchors) != 2
            or any(
                type(pair) is not tuple
                or len(pair) != 2
                or any(type(point) is not Fraction for point in pair)
                for pair in anchors
            )
        ):
            raise ValidationError("Exact independent clock anchors required")
        if anchors != (
            (interval.start, interval.start),
            (interval.end, interval.end),
        ):
            raise ValidationError("Contradictory reference-clock mapping")
    if (video.start, video.end) != (audio.start, audio.end):
        raise ValidationError("Effective audio and video intervals differ")
    return video


def compare_interval(expected: MappedInterval, observed: MappedInterval) -> None:
    valid_interval(expected)
    valid_interval(observed)
    if expected.timeline != observed.timeline or (expected.start, expected.end) != (
        observed.start,
        observed.end,
    ):
        raise ValidationError("Exact reference interval mismatch")


@dataclass(frozen=True)
class CompatibilityFacts:
    container: str
    header: str | None
    video_codec: str
    width: int
    height: int
    sar: Fraction
    dar: Fraction
    pixel_format: str
    field_order: str
    color_space: str
    color_transfer: str
    color_primaries: str
    color_range: str
    rotation: int
    rate: Fraction
    audio_codec: str | None
    sample_rate: int | None
    layout: str | None


def require_compatible(
    expected: CompatibilityFacts, observed: CompatibilityFacts, policy: str
) -> None:
    for facts in (expected, observed):
        if (
            not isinstance(facts, CompatibilityFacts)
            or not isinstance(facts.container, str)
            or facts.container != "nut"
            or facts.header is not None
            or not isinstance(facts.video_codec, str)
            or facts.video_codec != "ffv1"
            or exact(facts.rate) not in CANDIDATES
        ):
            raise ValidationError("Outside the engineering reference profile")
        if (
            type(facts.width) is not int
            or type(facts.height) is not int
            or facts.width <= 0
            or facts.height <= 0
            or exact(facts.sar) <= 0
            or exact(facts.dar) <= 0
            or facts.dar != Fraction(facts.width, facts.height) * facts.sar
        ):
            raise ValidationError("Invalid dimensions or aspect evidence")
        if (
            any(
                not _available_string(v)
                for v in (
                    facts.pixel_format,
                    facts.field_order,
                    facts.color_space,
                    facts.color_transfer,
                    facts.color_primaries,
                    facts.color_range,
                )
            )
            or type(facts.rotation) is not int
        ):
            raise ValidationError("Missing explicit presentation evidence")
        if policy == "require_audio":
            if (
                not isinstance(facts.audio_codec, str)
                or facts.audio_codec != "pcm_s16le"
                or type(facts.sample_rate) is not int
                or facts.sample_rate != 48000
                or not _available_string(facts.layout)
            ):
                raise ValidationError("Missing or unsupported required audio facts")
        elif policy == "video_only":
            if any(
                value is not None
                for value in (facts.audio_codec, facts.sample_rate, facts.layout)
            ):
                raise ValidationError("Video-only compatibility received audio facts")
        else:
            raise ValidationError("Unsupported audio policy")
    fields: tuple[str, ...] = (
        "container",
        "video_codec",
        "width",
        "height",
        "sar",
        "dar",
        "pixel_format",
        "field_order",
        "color_space",
        "color_transfer",
        "color_primaries",
        "color_range",
        "rotation",
        "rate",
    )
    if policy == "require_audio":
        fields += ("audio_codec", "sample_rate", "layout")
    if any(getattr(expected, name) != getattr(observed, name) for name in fields):
        raise ValidationError(
            "Reference properties differ; transformation is not authorized"
        )


@dataclass(frozen=True)
class MetadataObservation:
    inherited_tags: tuple[str, ...]
    inherited_chapters: tuple[str, ...]
    structural_tags: tuple[str, ...]
    required_semantics: tuple[str, ...]
    observed_semantics: tuple[str, ...]


def validate_metadata(observation: MetadataObservation) -> None:
    if not isinstance(observation, MetadataObservation):
        raise ValidationError("Mandatory metadata inspection unavailable")
    for value in (
        observation.inherited_tags,
        observation.inherited_chapters,
        observation.structural_tags,
        observation.required_semantics,
        observation.observed_semantics,
    ):
        if type(value) is not tuple or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise ValidationError("Mandatory metadata inspection unavailable")
    if (
        observation.inherited_tags
        or observation.inherited_chapters
        or set(observation.structural_tags) - {"encoder", "structural"}
        or not observation.required_semantics
        or set(observation.required_semantics) != set(observation.observed_semantics)
    ):
        raise ValidationError(
            "Mandatory metadata policy evidence unavailable or contradictory"
        )


def mapped_audio(
    outcome: EvidenceOutcome[DecodedSummary], context: object
) -> MappedInterval:
    """Consume proven Task 4 effective values without applying corrections again.

    This does not establish a shared clock. common_interval separately requires
    independently supplied mapping evidence from the trusted source context.
    """
    if not outcome.is_complete or outcome.value is None:
        raise ValidationError("Complete effective audio evidence required", outcome)
    value = outcome.value
    start, end = value.effective_audio_start, value.endpoint
    if (
        value.media_type != "audio"
        or start is None
        or end is None
        or start.timeline != end.timeline
        or value.samples is None
        or value.samples <= 0
        or value.sample_rate is None
        or value.sample_rate <= 0
    ):
        raise ValidationError("Effective audio interval unavailable", outcome)
    first = Fraction(start.seconds.numerator, start.seconds.denominator)
    last = Fraction(end.seconds.numerator, end.seconds.denominator)
    if last - first != Fraction(value.samples, value.sample_rate):
        raise ValidationError("Effective sample count contradicts interval", outcome)
    result = MappedInterval(context, value.stream_index, start.timeline, first, last)
    valid_interval(result)
    return result


def collect_video(
    job: EvidenceJob,
    executable: str,
    path: Path,
    context: object,
    stream: int,
    time_base: Fraction,
    supported: tuple[Fraction, ...],
    *,
    phase: EvidencePhase = EvidencePhase.INPUT_PREFLIGHT,
    timeline: EvidenceTimeline = EvidenceTimeline.PER_CLIP_PRESENTATION,
    cancel: threading.Event | None = None,
) -> tuple[Cadence, MappedInterval]:
    """Own observer and summary provenance for one complete traversal.

    The supplied context belongs to the trusted source producer. This wrapper
    neither stages sources nor establishes cross-stream clock mapping.
    """
    observer = CadenceObserver(
        job.tracker,
        context,
        stream,
        time_base,
        supported,
        timeline=timeline,
        phase=phase,
    )
    accumulator = FrameAccumulator(
        stream, "video", time_base, timeline=timeline, observer=observer.accept
    )
    try:
        outcome = job.collect(executable, path, accumulator, phase, cancel)
        cadence = observer.finish(outcome, context)
        interval = MappedInterval(context, stream, timeline, cadence.start, cadence.end)
        valid_interval(interval)
        return cadence, interval
    finally:
        observer.used = True


def require_same_rate(left: Cadence, right: Cadence) -> None:
    """Compare independently classified inputs; never convert either cadence."""
    if (
        not isinstance(left, Cadence)
        or not isinstance(right, Cadence)
        or exact(left.rate) != exact(right.rate)
    ):
        raise ValidationError("Verified input frame rates differ")
