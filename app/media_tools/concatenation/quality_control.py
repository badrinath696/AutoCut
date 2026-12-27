"""Independent bounded output inspection and per-occurrence content evidence."""

import json
import re
import stat
from fractions import Fraction
from pathlib import Path
from threading import Event
from typing import Any

from ..concat_validation import (
    CadenceObserver,
    MappedInterval,
    MappingEvidence,
    MetadataObservation,
    ValidationError,
    common_interval,
    mapped_audio,
    validate_metadata,
)
from ..decoded_evidence import EvidenceJob, FrameAccumulator, header_facts
from ..evidence import EvidencePhase, EvidenceTimeline
from ..process import _READ_CHUNK_BYTES, MAX_STDERR_BYTES, run_process_incremental
from ..resources import ResourceDimension as D
from .compatibility import integer, observe_picture, rational, reference_facts
from .execution import Renderer, RenderingArtifact
from .models import AudioPolicy, Output
from .preflight import Preflight, _packet_intervals

_TIMELINE = EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION


def _digest_record(payload: bytes) -> str:
    match = re.fullmatch(rb"SHA256=([0-9a-f]{64})\r?\n", payload)
    if not match:
        raise ValidationError("Unrecognized or incomplete canonical digest record")
    return match[1].decode("ascii")


def _integer_boundary(seconds: Fraction, clock: Fraction) -> int:
    ticks = seconds * clock
    if ticks.denominator != 1 or not 0 <= ticks <= 2**63 - 1:
        raise ValidationError("Schedule boundary is not an exact representable integer")
    return ticks.numerator


def _read_evidence(
    args: list[str | Path],
    job: EvidenceJob,
    cancel: Event,
    *,
    ffmpeg: bool = False,
) -> bytes:
    data = bytearray()
    reserve = 3 * _READ_CHUNK_BYTES + 2 * MAX_STDERR_BYTES
    job.tracker.observe_peak(D.MEMORY_BYTES, reserve)

    def feed(chunk: bytes) -> None:
        job.tracker.observe_peak(D.EVIDENCE_QUEUE_RECORD_COUNT, 1)
        size = len(data) + len(chunk)
        job.tracker.check_value(D.EVIDENCE_RECORD_BYTES, size)
        if ffmpeg and size > 73:
            raise ValidationError("Unexpected canonical digest payload length")
        job.tracker.observe_peak(D.MEMORY_BYTES, reserve + 32 * size)
        data.extend(chunk)

    result = run_process_incremental(
        args,
        feed,
        resource_tracker=job.tracker,
        cancel_event=cancel,
        deadline_monotonic=job.deadline,
        deadline_check=job.check,
        failure_cleanup_deadline=job.cleanup_deadline,
        ffmpeg_evidence=ffmpeg,
    )
    if (
        result.exit_code
        or result.stderr
        or not result.stdout_eof
        or not result.consumer_finalized
        or result.stdout_bytes != len(data)
    ):
        raise ValidationError("Incomplete independent output evidence")
    job.check()
    return bytes(data)


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError("Duplicate output metadata field")
        result[key] = value
    return result


def _inspect_metadata(
    path: Path, probe: str, job: EvidenceJob, cancel: Event
) -> dict[str, Any]:
    raw = _read_evidence(
        [
            probe,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-show_programs",
            "-show_entries",
            (
                "format=format_name,nb_streams:format_tags:stream=index,codec_type,codec_name,width,height,"
                "sample_aspect_ratio,display_aspect_ratio,pix_fmt,field_order,color_space,color_transfer,"
                "color_primaries,color_range,time_base,start_pts,sample_rate,channels,channel_layout:"
                "stream_disposition=attached_pic:stream_tags:stream_side_data=side_data_type,rotation:chapter"
            ),
            "-of",
            "json",
            "-i",
            path,
        ],
        job,
        cancel,
    )
    try:
        report = json.loads(raw, object_pairs_hook=_unique_fields)
    except ValueError, RecursionError:
        raise ValidationError("Malformed output metadata evidence") from None
    if not isinstance(report, dict) or set(report) != {
        "streams",
        "format",
        "chapters",
        "programs",
    }:
        raise ValidationError("Incomplete output metadata collections")
    streams, fmt, chapters = (report[k] for k in ("streams", "format", "chapters"))
    programs = report["programs"]
    if (
        not isinstance(streams, list)
        or not all(isinstance(v, dict) for v in streams)
        or not isinstance(chapters, list)
        or not isinstance(programs, list)
        or programs
        or not isinstance(fmt, dict)
        or fmt.get("format_name") != "nut"
        or type(fmt.get("nb_streams")) is not int
        or fmt["nb_streams"] != len(streams)
    ):
        raise ValidationError("Unverified NUT output identity or collection")
    job.tracker.consume(D.EVIDENCE_RECORD_COUNT, len(streams) + len(chapters) + 1)
    return report


def _encoder_tags(fields: dict, pattern: str) -> tuple[str, ...]:
    tags = fields.get("tags", {})
    if not isinstance(tags, dict):
        raise ValidationError("Malformed output tag collection")
    if not tags:
        return ()
    if len(tags) != 1:
        raise ValidationError("Unexpected inherited output tags")
    key, value = next(iter(tags.items()))
    if (
        key.casefold() != "encoder"
        or not isinstance(value, str)
        or not re.fullmatch(pattern, value)
    ):
        raise ValidationError("Unexpected inherited output tags")
    return ("encoder",)


def _streams(report: dict, output: Output, audio: bool) -> tuple[dict, dict | None]:
    streams = report["streams"]
    if len(streams) != (2 if audio else 1):
        raise ValidationError("Unexpected output topology")
    videos = [item for item in streams if item.get("codec_type") == "video"]
    audios = [item for item in streams if item.get("codec_type") == "audio"]
    if len(videos) != 1 or len(audios) != int(audio):
        raise ValidationError("Unexpected output stream kind")
    for item in streams:
        if type(item.get("index")) is not int or item["index"] < 0:
            raise ValidationError("Invalid output stream identity")
    if len({item["index"] for item in streams}) != len(streams):
        raise ValidationError("Ambiguous output stream identities")
    video = videos[0]
    disposition = video.get("disposition")
    if (
        not isinstance(disposition, dict)
        or type(disposition.get("attached_pic")) is not int
        or disposition["attached_pic"] != 0
    ):
        raise ValidationError("Output video is not an eligible stream")
    selected_audio = audios[0] if audio else None
    if reference_facts(video, selected_audio, output.rate) != output:
        raise ValidationError("Output compatibility differs from the approved plan")
    tags = _encoder_tags(report["format"], r"Lavf[0-9]+\.[0-9]+\.[0-9]+")
    tags += _encoder_tags(video, r"Lavc[0-9]+\.[0-9]+\.[0-9]+ ffv1")
    if selected_audio is not None:
        tags += _encoder_tags(selected_audio, r"Lavc[0-9]+\.[0-9]+\.[0-9]+ pcm_s16le")
    required = ("validated_reference_properties",)
    validate_metadata(
        MetadataObservation(
            (),
            ("unexpected chapter",) if report["chapters"] else (),
            tags,
            required,
            required,
        )
    )
    return video, selected_audio


def _hash_slice(
    executable: str,
    path: Path,
    index: int,
    start: int,
    end: int,
    output: Output,
    job: EvidenceJob,
    cancel: Event,
    *,
    audio: bool,
) -> str:
    if end <= start:
        raise ValidationError("Empty canonical evidence slice")
    options = (
        ["-af", f"atrim=start_sample={start}:end_sample={end}", "-c:a", "pcm_s16le"]
        if audio
        else [
            "-vf",
            f"trim=start_frame={start}:end_frame={end}",
            "-c:v",
            "rawvideo",
            "-threads:v:0",
            "1",
            "-pix_fmt",
            "+" + output.pixel_format,
            "-fps_mode:v:0",
            "passthrough",
        ]
    )
    data = _read_evidence(
        [
            executable,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-noauto_conversion_filters",
            "-noautorotate",
            "-protocol_whitelist",
            "file",
            "-i",
            path,
            "-map",
            f"0:{index}",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            *options,
            "-f",
            "hash",
            "-hash",
            "sha256",
            "pipe:1",
        ],
        job,
        cancel,
        ffmpeg=True,
    )
    digest = _digest_record(data)
    job.tracker.consume(D.EVIDENCE_RECORD_COUNT, 1)
    return digest


def verify_output(
    owner: Preflight,
    renderer: Renderer,
    artifact: RenderingArtifact,
    *,
    ffprobe: str,
    ffmpeg: str,
) -> None:
    if renderer._owner is not owner:
        raise ValidationError("Output belongs to a foreign preflight")
    source_paths = owner.protected_paths(artifact.plan)
    session = owner._session
    assert session is not None
    owned = renderer._output
    if (
        artifact is renderer._artifact
        and owned is not None
        and (
            owned.handle is None
            or owned.close_uncertain
            or owned.role != "render"
            or owned not in session._files
        )
    ):
        raise ValidationError("Render protection or ownership is no longer verified")
    path = renderer.protected_path(artifact)
    job = owner._evidence_job
    if job is None:
        raise ValidationError("Missing enclosing evidence clock")
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size != artifact.bytes_written
        or info.st_size <= 0
        or getattr(info, "st_file_attributes", 0) & 0x400
    ):
        raise ValidationError("Render output is not the protected regular file")
    tracker = job.tracker
    tracker.check_value(D.OUTPUT_BYTES, info.st_size)
    tracker.observe_peak(D.TEMPORARY_DISK_BYTES, session._live + info.st_size)
    owner._check_live()
    job.check()
    if header_facts(path, tracker).signature is not None:
        raise ValidationError("Contradictory output header")
    plan = artifact.plan
    output = plan.output
    audio = plan.audio_policy is AudioPolicy.REQUIRE_AUDIO
    video, selected_audio = _streams(
        _inspect_metadata(path, ffprobe, job, owner._cancel), output, audio
    )
    endpoint = plan.clips[-1].placement.output_end
    count = _integer_boundary(endpoint, output.rate)
    base = rational(video.get("time_base"), "/")
    context = object()
    observer = CadenceObserver(
        tracker,
        context,
        video["index"],
        base,
        (output.rate,),
        timeline=_TIMELINE,
        phase=EvidencePhase.OUTPUT_QC,
    )

    def observe(fields: dict[str, str]) -> None:
        observe_picture(fields)
        if (
            integer(fields.get("width")),
            integer(fields.get("height")),
            fields.get("pix_fmt"),
        ) != (
            output.width,
            output.height,
            output.pixel_format,
        ):
            raise ValidationError("Decoded output properties differ")
        if integer(fields.get("pts")) * base != Fraction(observer.count) / output.rate:
            raise ValidationError(
                "Decoded frame differs from the exact output schedule"
            )
        observer.accept(fields)

    video_acc = FrameAccumulator(
        video["index"],
        "video",
        base,
        timeline=_TIMELINE,
        observer=observe,
        reference_video=True,
    )
    outcome = job.collect(
        ffprobe, path, video_acc, EvidencePhase.OUTPUT_QC, owner._cancel
    )
    cadence = observer.finish(outcome, context)
    if (cadence.start, cadence.end, cadence.count) != (0, endpoint, count):
        raise ValidationError("Decoded video interval does not match the schedule")
    if selected_audio is not None:
        audio_acc = FrameAccumulator(
            selected_audio["index"],
            "audio",
            rational(selected_audio.get("time_base"), "/"),
            sample_rate=48000,
            timeline=_TIMELINE,
        )
        audio_outcome = job.collect(
            ffprobe, path, audio_acc, EvidencePhase.OUTPUT_QC, owner._cancel
        )
        a = mapped_audio(audio_outcome, context)
        assert audio_outcome.value is not None
        if audio_outcome.value.samples != _integer_boundary(endpoint, Fraction(48000)):
            raise ValidationError("Decoded sample count differs from the schedule")
        v = MappedInterval(
            context, video["index"], _TIMELINE, cadence.start, cadence.end
        )
        vp, ap = _packet_intervals(
            path, ffprobe, job, owner._cancel, (video, selected_audio)
        )
        proof = MappingEvidence(
            context,
            v.stream,
            a.stream,
            _TIMELINE,
            ((vp[0], vp[0]), (vp[1], vp[1])),
            ((ap[0], ap[0]), (ap[1], ap[1])),
        )
        common_interval(v, a, plan.audio_policy.value, proof)

    for clip, source in zip(plan.clips, source_paths, strict=True):
        for is_audio in (False, True) if audio else (False,):
            clock = Fraction(48000) if is_audio else output.rate
            placement = clip.placement
            first, last = (
                _integer_boundary(value, clock)
                for value in (
                    placement.output_start,
                    placement.output_end,
                )
            )
            source_index = clip.audio_index if is_audio else clip.video_index
            observed = selected_audio if is_audio else video
            assert source_index is not None and observed is not None
            expected_digest = _hash_slice(
                ffmpeg,
                source,
                source_index,
                0,
                last - first,
                output,
                job,
                owner._cancel,
                audio=is_audio,
            )
            actual_digest = _hash_slice(
                ffmpeg,
                path,
                observed["index"],
                first,
                last,
                output,
                job,
                owner._cancel,
                audio=is_audio,
            )
            if expected_digest != actual_digest:
                raise ValidationError(
                    "Decoded occurrence content differs from its protected source"
                )
    renderer.protected_path(artifact)
    job.check()
