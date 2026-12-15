"""Preflight validation for a standalone trim request."""

from __future__ import annotations

import os
import stat
from fractions import Fraction
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..ffprobe import inspect_media
from ..models import (
    AudioStreamMetadata,
    MediaMetadata,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from ..process import MediaToolError, MediaToolErrorCategory
from .models import TrimRequest, TrimStrategy, normalize_path, paths_identify_same_file
from .selection import select_audio_stream, select_video_stream
from .timeline import (
    FFPROBE_DECIMAL_TOLERANCE,
    ResolvedPresentationTimeline,
    fraction_from_rational,
    rational_from_fraction,
    resolve_presentation_timeline,
)


class TrimExecutionPlan(BaseModel):
    """Validated trim inputs and exact timing for a future execution adapter."""

    source_path: str
    output_path: str
    start_time_us: int = Field(strict=True, ge=0)
    end_time_us: int = Field(strict=True)
    actual_strategy: Literal[TrimStrategy.REENCODE, TrimStrategy.STREAM_COPY]
    video_stream_index: int = Field(ge=0)
    audio_stream_index: int | None = Field(default=None, ge=0)
    timeline: ResolvedPresentationTimeline
    absolute_start_seconds: RationalValue
    absolute_end_seconds: RationalValue
    selected_video: VideoStreamMetadata
    selected_audio: AudioStreamMetadata | None = None

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def validate_plan(self) -> TrimExecutionPlan:
        if self.end_time_us <= self.start_time_us:
            raise ValueError("end_time_us must be greater than start_time_us")
        if self.selected_video.index != self.video_stream_index:
            raise ValueError("video stream index does not match selected video metadata")
        if self.selected_video.is_attached_picture:
            raise ValueError("selected video cannot be an attached picture")
        _validate_selected_timing(
            self.selected_video,
            self.timeline.video_start_seconds,
            self.timeline.video_end_seconds,
        )
        if _paths_identify_same_file(Path(self.source_path), Path(self.output_path)):
            raise ValueError("source and output paths must identify different files")
        if self.actual_strategy == TrimStrategy.AUTO:
            raise ValueError("actual_strategy cannot be AUTO")
        if (self.selected_audio is None) != (self.audio_stream_index is None):
            raise ValueError("audio stream index and selected audio metadata must agree")
        if self.selected_audio is not None and self.selected_audio.index != self.audio_stream_index:
            raise ValueError("audio stream index does not match selected audio metadata")
        if self.selected_audio is not None:
            if self.selected_audio.sample_rate_hz is None or self.selected_audio.sample_rate_hz <= 0:
                raise ValueError("selected audio requires a known sample_rate_hz")
            if self.timeline.audio_start_seconds is not None:
                _validate_selected_timing(
                    self.selected_audio,
                    self.timeline.audio_start_seconds,
                    self.timeline.audio_end_seconds,
                )
        if self.timeline.audio_included != (self.selected_audio is not None):
            raise ValueError("audio metadata does not agree with the resolved timeline")
        origin = fraction_from_rational(self.timeline.start_seconds)
        expected_start = origin + Fraction(self.start_time_us, 1_000_000)
        expected_end = origin + Fraction(self.end_time_us, 1_000_000)
        if fraction_from_rational(self.absolute_start_seconds) != expected_start:
            raise ValueError("absolute start does not match elapsed request offset and timeline origin")
        if fraction_from_rational(self.absolute_end_seconds) != expected_end:
            raise ValueError("absolute end does not match elapsed request offset and timeline origin")
        if fraction_from_rational(self.absolute_end_seconds) <= fraction_from_rational(self.absolute_start_seconds):
            raise ValueError("absolute end must be greater than absolute start")
        if fraction_from_rational(self.absolute_start_seconds) < fraction_from_rational(self.timeline.video_start_seconds):
            raise ValueError("requested start precedes selected video coverage")
        if fraction_from_rational(self.absolute_end_seconds) > fraction_from_rational(self.timeline.video_end_seconds):
            raise ValueError("requested end exceeds selected video coverage")
        if fraction_from_rational(self.absolute_end_seconds) > fraction_from_rational(self.timeline.end_seconds):
            raise ValueError("absolute end exceeds presentation interval")
        if self.selected_audio is not None and (
            fraction_from_rational(self.absolute_start_seconds) < fraction_from_rational(self.timeline.audio_start_seconds)
            or fraction_from_rational(self.absolute_end_seconds) > fraction_from_rational(self.timeline.audio_end_seconds)
        ):
            raise ValueError("requested interval exceeds selected audio coverage")
        return self


def preflight_trim(
    request: TrimRequest,
    *,
    ffprobe_path: str | os.PathLike[str] | None = None,
    tool_info: ToolInfo | None = None,
    timeout_seconds: float | None = 30.0,
) -> TrimExecutionPlan:
    """Inspect and validate a trim without executing it.

    The selected video's first timestamp is offset zero. When audio is selected,
    it must cover the full requested interval; partial audio is rejected rather
    than silently truncated or filled with generated silence.
    """
    normalized_source, normalized_output = _validate_trim_paths(
        request.source_path, request.output_path
    )
    if request.strategy == TrimStrategy.STREAM_COPY:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "STREAM_COPY is not supported by trim preflight yet",
            path=os.fspath(normalized_source),
        )
    metadata = inspect_media(
        normalized_source,
        ffprobe_path=ffprobe_path,
        tool_info=tool_info,
        timeout_seconds=timeout_seconds,
    )
    video = select_video_stream(metadata, request.video_stream_index)
    audio = select_audio_stream(
        metadata,
        include_audio=request.include_audio,
        stream_index=request.audio_stream_index,
    )
    if audio is not None and (audio.sample_rate_hz is None or audio.sample_rate_hz <= 0):
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"Selected audio stream {audio.index} metadata does not provide a valid sample rate",
            path=os.fspath(normalized_source),
        )
    timeline = resolve_presentation_timeline(metadata, video, audio)
    origin = fraction_from_rational(timeline.start_seconds)
    end = fraction_from_rational(timeline.end_seconds)
    relative_start = Fraction(request.start_time_us, 1_000_000)
    relative_end = Fraction(request.end_time_us, 1_000_000)
    absolute_start = origin + relative_start
    absolute_end = origin + relative_end
    if absolute_start < fraction_from_rational(timeline.video_start_seconds):
        raise _interval_error(metadata, "start_time_us precedes selected video coverage")
    if absolute_end > fraction_from_rational(timeline.video_end_seconds):
        raise _interval_error(metadata, "end_time_us exceeds selected video coverage")
    if absolute_end > end:
        raise _interval_error(metadata, "end_time_us exceeds the source presentation end")
    if audio is not None and (
        absolute_start < fraction_from_rational(timeline.audio_start_seconds)
        or absolute_end > fraction_from_rational(timeline.audio_end_seconds)
    ):
        raise _interval_error(metadata, "requested interval exceeds selected audio coverage")
    return TrimExecutionPlan(
        source_path=os.fspath(normalized_source),
        output_path=os.fspath(normalized_output),
        start_time_us=request.start_time_us,
        end_time_us=request.end_time_us,
        actual_strategy=TrimStrategy.REENCODE,
        video_stream_index=video.index,
        audio_stream_index=audio.index if audio else None,
        timeline=timeline,
        absolute_start_seconds=rational_from_fraction(absolute_start),
        absolute_end_seconds=rational_from_fraction(absolute_end),
        selected_video=video,
        selected_audio=audio,
    )


def _paths_identify_same_file(source: Path, output: Path) -> bool:
    try:
        return paths_identify_same_file(source, output)
    except (OSError, RuntimeError) as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Cannot establish source and output identity: {exc}",
            path=os.fspath(output),
        ) from exc


def _validate_trim_paths(source: Path, output: Path) -> tuple[Path, Path]:
    """Validate existing source and destination entry before following aliases."""
    try:
        source = normalize_path(source)
        source_info = source.stat()
        if not stat.S_ISREG(source_info.st_mode):
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                f"Source is not a regular file: {source}", path=os.fspath(source),
            )
    except MediaToolError:
        raise
    except FileNotFoundError as exc:
        raise MediaToolError(
            MediaToolErrorCategory.MEDIA_NOT_FOUND,
            f"Source is unavailable: {source}", path=os.fspath(source),
        ) from exc
    except (OSError, RuntimeError) as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Cannot inspect source {source}: {exc}", path=os.fspath(source),
        ) from exc
    try:
        # lstat also detects dangling links. Resolve only after checking the entry.
        requested = output.expanduser()
        try:
            requested.lstat()
        except FileNotFoundError:
            pass
        else:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                "Output destination already exists", path=os.fspath(requested),
            )
        output = normalize_path(requested)
        parent = output.parent.stat()
        if not stat.S_ISDIR(parent.st_mode):
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                "Output parent is not a directory", path=os.fspath(output.parent),
            )
        if _paths_identify_same_file(source, output):
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                "Source and output identify the same file", path=os.fspath(output),
            )
    except MediaToolError:
        raise
    except (OSError, RuntimeError) as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Cannot validate output {output}: {exc}", path=os.fspath(output),
        ) from exc
    return source, output


def _interval_error(metadata: MediaMetadata, message: str) -> MediaToolError:
    return MediaToolError(
        MediaToolErrorCategory.INVALID_ARGUMENT,
        f"Invalid trim interval for {metadata.path}: {message}",
        path=metadata.path,
    )


def _validate_selected_timing(
    stream: AudioStreamMetadata | VideoStreamMetadata,
    start_seconds: RationalValue,
    end_seconds: RationalValue | None,
) -> None:
    """Reject stream metadata that conflicts with the resolved exact bounds."""
    if end_seconds is None:
        raise ValueError("selected stream end timing is missing")
    has_tick_start = stream.start_pts is not None
    has_exact_start = stream.start_time_seconds_exact is not None
    if not has_tick_start and not has_exact_start:
        raise ValueError("selected stream has no valid start timing representation")
    has_tick_duration = stream.duration_ts is not None
    has_exact_duration = stream.duration_seconds_exact is not None
    if not has_tick_duration and not has_exact_duration:
        raise ValueError("selected stream has no valid duration timing representation")
    start = fraction_from_rational(start_seconds)
    end = fraction_from_rational(end_seconds)
    time_base = Fraction(stream.time_base.numerator, stream.time_base.denominator)
    if stream.start_pts is not None and abs(Fraction(stream.start_pts) * time_base - start) > FFPROBE_DECIMAL_TOLERANCE:
        raise ValueError("selected stream start_pts conflicts with resolved timeline")
    if stream.duration_ts is not None and abs(Fraction(stream.duration_ts) * time_base - (end - start)) > FFPROBE_DECIMAL_TOLERANCE:
        raise ValueError("selected stream duration_ts conflicts with resolved timeline")
    if stream.start_time_seconds_exact is not None and abs(fraction_from_rational(stream.start_time_seconds_exact) - start) > FFPROBE_DECIMAL_TOLERANCE:
        raise ValueError("selected stream exact start conflicts with resolved timeline")
    if stream.duration_seconds_exact is not None and abs(fraction_from_rational(stream.duration_seconds_exact) - (end - start)) > FFPROBE_DECIMAL_TOLERANCE:
        raise ValueError("selected stream exact duration conflicts with resolved timeline")
