"""FFprobe-based quality control for completed standalone trim outputs."""

from __future__ import annotations

import os
import stat
from fractions import Fraction
from pathlib import Path

from pydantic import ValidationError

from ..ffprobe import inspect_media
from ..models import AudioStreamMetadata, MediaMetadata, ToolInfo, VideoStreamMetadata
from ..process import MediaToolError, MediaToolErrorCategory, validate_timeout
from .command import TrimEncodingConfig
from .models import TrimQualityReport, normalize_path
from .preflight import TrimExecutionPlan
from .timeline import fraction_from_rational

# FFprobe identifies the output format or format family. A distinguishable
# name can support a compatibility check, but does not prove muxer provenance.
# Shared format-family names cannot distinguish the requested container format.
_FORMAT_ALIASES: dict[str, frozenset[str]] = {
    "matroska": frozenset({"matroska"}),
    "webm": frozenset({"webm"}),
    "mp4": frozenset({"mp4"}),
    "mov": frozenset({"mov"}),
    "avi": frozenset({"avi"}),
    "mpegts": frozenset({"mpegts"}),
    "wav": frozenset({"wav"}),
    "flac": frozenset({"flac"}),
    "ogg": frozenset({"ogg"}),
}
_AMBIGUOUS_FORMAT_FAMILIES: dict[str, frozenset[str]] = {
    "matroska,webm": frozenset({"matroska", "webm"}),
    "mov,mp4,m4a,3gp,3g2,mj2": frozenset({"mov", "mp4"}),
}
_CODEC_ALIASES: dict[str, frozenset[str]] = {
    "libx264": frozenset({"h264"}),
    "libx265": frozenset({"hevc"}),
    "libvpx": frozenset({"vp8"}),
    "libvpx-vp9": frozenset({"vp9"}),
    "libaom-av1": frozenset({"av1"}),
    "libsvtav1": frozenset({"av1"}),
    "libopus": frozenset({"opus"}),
    "libvorbis": frozenset({"vorbis"}),
    "libmp3lame": frozenset({"mp3"}),
    "aac": frozenset({"aac"}),
    "flac": frozenset({"flac"}),
}


def inspect_trim_output(
    output_path: str | os.PathLike[str],
    plan: TrimExecutionPlan,
    encoding: TrimEncodingConfig,
    *,
    tool_info: ToolInfo | None = None,
    ffprobe_path: str | os.PathLike[str] | None = None,
    timeout_seconds: float | None = 30.0,
) -> TrimQualityReport:
    """Inspect an existing output using FFprobe and evaluate its trim properties.

    Supply either a discovered ``tool_info`` or ``ffprobe_path``. FFprobe errors
    retain the existing structured ``MediaToolError`` behavior.
    """
    validated_plan = _validate_plan(plan)
    validated_encoding = _validate_encoding(encoding)
    _validate_plan_encoding_relation(validated_plan, validated_encoding)
    _validate_probe_arguments(tool_info, ffprobe_path, timeout_seconds)
    output = _validate_output_path(output_path)
    if normalize_path(validated_plan.output_path) != output:
        raise _invalid("output_path must identify the plan's output_path")
    metadata = inspect_media(
        output,
        ffprobe_path=ffprobe_path,
        tool_info=tool_info,
        timeout_seconds=timeout_seconds,
    )
    return evaluate_trim_output(metadata, validated_plan, validated_encoding)


def evaluate_trim_output(
    metadata: MediaMetadata,
    plan: TrimExecutionPlan,
    encoding: TrimEncodingConfig,
) -> TrimQualityReport:
    """Evaluate parsed FFprobe metadata without filesystem or process access."""
    if not isinstance(metadata, MediaMetadata):
        raise _invalid("metadata must be a MediaMetadata instance")
    metadata = _validate_metadata(metadata)
    plan = _validate_plan(plan)
    encoding = _validate_encoding(encoding)
    _validate_plan_encoding_relation(plan, encoding)

    checks: dict[str, bool] = {}
    unavailable: dict[str, str] = {}
    warnings: list[str] = []
    _check(checks, "container.format_present", bool(metadata.format_name.strip()))
    _check(checks, "container.streams_present", bool(metadata.streams))
    _check_container(metadata.format_name, encoding.container_format, checks, unavailable, warnings)

    all_video = metadata.video_streams
    video = [stream for stream in all_video if not stream.is_attached_picture]
    _check(checks, "streams.video_count", len(video) == 1)
    _check(checks, "streams.no_extra_video", len(all_video) == 1)
    audios = metadata.audio_streams
    expected_audio = plan.selected_audio is not None
    _check(checks, "streams.audio_count", len(audios) == (1 if expected_audio else 0))
    _check(checks, "streams.no_unexpected_types", not metadata.other_streams)

    output_video = video[0] if len(video) == 1 else None
    if output_video is None:
        _check(checks, "video.codec", False)
        _check(checks, "video.width", False)
        _check(checks, "video.height", False)
    else:
        codec_match = _codec_outcome(output_video.codec_name, encoding.video_codec)
        if codec_match is None:
            unavailable["video.codec"] = f"No FFmpeg encoder to FFprobe codec mapping is registered for {encoding.video_codec!r}."
            warnings.append(unavailable["video.codec"])
        else:
            _check(checks, "video.codec", codec_match)
        _check(
            checks,
            "video.width",
            plan.selected_video.width is not None and output_video.width == plan.selected_video.width,
        )
        _check(
            checks,
            "video.height",
            plan.selected_video.height is not None and output_video.height == plan.selected_video.height,
        )

    if expected_audio:
        output_audio = audios[0] if len(audios) == 1 else None
        source_audio = plan.selected_audio
        assert source_audio is not None
        if output_audio is None:
            _check(checks, "audio.codec", False)
            _check(checks, "audio.sample_rate", False)
            _check(checks, "audio.channels", False)
            unavailable["audio.channel_layout"] = "There is no unique output audio stream to compare."
        else:
            codec_match = _codec_outcome(output_audio.codec_name, encoding.audio_codec)
            if codec_match is None:
                unavailable["audio.codec"] = f"No FFmpeg encoder to FFprobe codec mapping is registered for {encoding.audio_codec!r}."
                warnings.append(unavailable["audio.codec"])
            else:
                _check(checks, "audio.codec", codec_match)
            _check(
                checks,
                "audio.sample_rate",
                source_audio.sample_rate_hz is not None
                and output_audio.sample_rate_hz == source_audio.sample_rate_hz,
            )
            _check(
                checks,
                "audio.channels",
                source_audio.channels is not None and output_audio.channels == source_audio.channels,
            )
            if source_audio.channel_layout and output_audio.channel_layout:
                _check(
                    checks,
                    "audio.channel_layout",
                    source_audio.channel_layout.casefold() == output_audio.channel_layout.casefold(),
                )
            else:
                unavailable["audio.channel_layout"] = "Source or output channel layout is not reported by FFprobe."

    _add_timing_summary_checks(
        metadata,
        output_video,
        audios[0] if len(audios) == 1 else None,
        checks,
        unavailable,
    )
    expected_duration = Fraction(plan.end_time_us - plan.start_time_us, 1_000_000)
    unavailable["timing.expected_elapsed_duration"] = (
        "Summary durations do not establish an encoded frame/sample endpoint. Codec delay, "
        "padding, muxer timestamp quantization, and VFR frame boundaries prevent a "
        f"defensible universal tolerance for the exact requested elapsed duration "
        f"{expected_duration.numerator}/{expected_duration.denominator} seconds."
    )
    unavailable["video.vfr_preservation"] = (
        "MediaMetadata has no frame timestamp sequence; nominal or average frame rates "
        "cannot establish VFR preservation."
    )
    unavailable["timestamps.monotonicity"] = "Packet/frame timestamps are not represented in MediaMetadata."
    unavailable["frames.decodability"] = "Metadata inspection does not decode every output frame."
    unavailable["av.synchronization"] = "Summary metadata cannot establish packet-level A/V synchronization."
    unavailable["timestamps.discontinuities"] = "The packet/frame timestamp sequence is not inspected."
    warnings.extend(
        [
            "VFR preservation was not verified; configured support is not output evidence.",
            "Duration endpoint, packet/frame monotonicity, full decodability, A/V synchronization, and internal timestamp discontinuities were not verified.",
        ]
    )
    return TrimQualityReport(
        passed=all(checks.values()),
        checks=checks,
        warnings=warnings,
        unavailable_checks=unavailable,
    )


def _check_container(
    actual: str,
    expected: str,
    checks: dict[str, bool],
    unavailable: dict[str, str],
    warnings: list[str],
) -> None:
    expected_name = expected.casefold()
    actual_name = actual.casefold().strip()
    ambiguous_for = _AMBIGUOUS_FORMAT_FAMILIES.get(actual_name, frozenset())
    if expected_name in ambiguous_for:
        reason = (
            f"FFprobe reports {actual_name!r}, a format family shared by multiple container formats; "
            f"compatibility with the requested format {expected!r} cannot be established from this metadata."
        )
        unavailable["container.compatibility"] = reason
        warnings.append(reason)
        return
    accepted = _FORMAT_ALIASES.get(expected_name)
    if accepted is None:
        reason = f"No explicit mapping from requested container format {expected!r} to FFprobe format metadata is registered."
        unavailable["container.compatibility"] = reason
        warnings.append(reason)
    else:
        _check(checks, "container.compatibility", actual_name in accepted)


def _add_timing_summary_checks(
    metadata: MediaMetadata,
    video: VideoStreamMetadata | None,
    audio: AudioStreamMetadata | None,
    checks: dict[str, bool],
    unavailable: dict[str, str],
) -> None:
    _timing_summary("timing.container", metadata.start_time_seconds_exact, metadata.duration_seconds_exact, checks, unavailable)
    if video is None:
        unavailable["timing.video_summary"] = "There is no unique non-attached output video stream."
    else:
        _timing_summary("timing.video", video.start_time_seconds_exact, _stream_duration(video), checks, unavailable)
    if audio is None:
        unavailable["timing.audio_summary"] = "There is no unique output audio stream."
    else:
        _timing_summary("timing.audio", audio.start_time_seconds_exact, _stream_duration(audio), checks, unavailable)


def _timing_summary(
    prefix: str,
    start: object,
    duration: object,
    checks: dict[str, bool],
    unavailable: dict[str, str],
) -> None:
    if start is None:
        unavailable[f"{prefix}.start"] = "FFprobe did not report an exact start time."
    else:
        try:
            fraction_from_rational(start)  # type: ignore[arg-type]
            _check(checks, f"{prefix}.start_valid", True)
        except (AttributeError, TypeError, ValueError, ZeroDivisionError):
            _check(checks, f"{prefix}.start_valid", False)
    if duration is None:
        unavailable[f"{prefix}.duration"] = "FFprobe did not report an exact duration."
    else:
        try:
            _check(checks, f"{prefix}.duration_positive", fraction_from_rational(duration) > 0)  # type: ignore[arg-type]
        except (AttributeError, TypeError, ValueError, ZeroDivisionError):
            _check(checks, f"{prefix}.duration_positive", False)


def _stream_duration(stream: VideoStreamMetadata | AudioStreamMetadata) -> object | None:
    if stream.duration_seconds_exact is not None:
        return stream.duration_seconds_exact
    if stream.duration_ts is not None:
        return Fraction(stream.duration_ts * stream.time_base.numerator, stream.time_base.denominator)
    return None


def _codec_outcome(actual: str | None, expected_encoder: str | None) -> bool | None:
    if actual is None or not actual.strip() or expected_encoder is None:
        return False
    encoder = expected_encoder.casefold()
    if encoder in _CODEC_ALIASES:
        return actual.casefold() in _CODEC_ALIASES[encoder]
    if actual.casefold() == encoder:
        return True
    return None


def _check(checks: dict[str, bool], name: str, result: bool) -> None:
    checks[name] = bool(result)


def _validate_output_path(value: str | os.PathLike[str]) -> Path:
    try:
        raw = os.fspath(value)
    except TypeError as exc:
        raise _invalid("output_path must be a path") from exc
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise _invalid("output_path must be a non-empty path without NUL characters")
    path = Path(raw).expanduser()
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise MediaToolError(MediaToolErrorCategory.MEDIA_NOT_FOUND, "Trim output does not exist", path=os.fspath(path)) from exc
    except OSError as exc:
        raise MediaToolError(MediaToolErrorCategory.INVALID_OUTPUT, f"Cannot inspect trim output: {exc}", path=os.fspath(path)) from exc
    if not stat.S_ISREG(info.st_mode):
        raise MediaToolError(MediaToolErrorCategory.INVALID_OUTPUT, "Trim output is not a regular file", path=os.fspath(path))
    if info.st_size <= 0:
        raise MediaToolError(MediaToolErrorCategory.INVALID_OUTPUT, "Trim output is empty", path=os.fspath(path))
    return normalize_path(path)


def _validate_probe_arguments(
    tool_info: ToolInfo | None,
    ffprobe_path: str | os.PathLike[str] | None,
    timeout_seconds: float | None,
) -> None:
    validate_timeout(timeout_seconds)
    if tool_info is not None and ffprobe_path is not None:
        raise _invalid("Pass either tool_info or ffprobe_path, not both")
    if ffprobe_path is not None:
        try:
            value = os.fspath(ffprobe_path)
        except TypeError as exc:
            raise _invalid("ffprobe_path must be a path") from exc
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise _invalid("ffprobe_path must be a non-empty path")
    if tool_info is not None:
        if not isinstance(tool_info, ToolInfo):
            raise _invalid("tool_info must be a ToolInfo")
        if (
            tool_info.name != "ffprobe"
            or not tool_info.available
            or not tool_info.executable_path
            or not tool_info.executable_path.strip()
            or "\x00" in tool_info.executable_path
            or not tool_info.version
            or not tool_info.version.strip()
            or not tool_info.version.casefold().startswith("ffprobe version ")
        ):
            raise MediaToolError(
                MediaToolErrorCategory.TOOL_UNAVAILABLE,
                tool_info.error or "A validated FFprobe ToolInfo is required",
            )


def _validate_plan(plan: TrimExecutionPlan) -> TrimExecutionPlan:
    if not isinstance(plan, TrimExecutionPlan):
        raise _invalid("plan must be a TrimExecutionPlan")
    try:
        return TrimExecutionPlan.model_validate(plan.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"trim execution plan is invalid: {exc}") from exc


def _validate_encoding(encoding: TrimEncodingConfig) -> TrimEncodingConfig:
    if not isinstance(encoding, TrimEncodingConfig):
        raise _invalid("encoding must be a TrimEncodingConfig")
    try:
        return TrimEncodingConfig.model_validate(encoding.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"trim encoding configuration is invalid: {exc}") from exc


def _validate_plan_encoding_relation(plan: TrimExecutionPlan, encoding: TrimEncodingConfig) -> None:
    if plan.actual_strategy != "REENCODE":
        raise _invalid("trim output QC currently supports REENCODE plans only")
    if (
        plan.selected_video.width is None
        or plan.selected_video.height is None
        or not encoding.preserves_dimensions
        or not encoding.preserves_vfr
        or not encoding.video_codec_supported_by_container
    ):
        raise _invalid("plan and encoding configuration do not satisfy the video trim contract")
    if plan.selected_audio is not None and (
        encoding.audio_codec is None
        or not encoding.audio_codec_supported_by_container
        or not encoding.preserves_audio_sample_rate
        or not encoding.preserves_audio_channel_layout
    ):
        raise _invalid("plan and encoding configuration do not satisfy the selected audio contract")


def _validate_metadata(metadata: MediaMetadata) -> MediaMetadata:
    try:
        return MediaMetadata.model_validate(metadata.model_dump(), strict=True)
    except ValidationError as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"Output metadata is invalid: {exc}",
            path=metadata.path,
        ) from exc


def _invalid(message: str) -> MediaToolError:
    return MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, message)
