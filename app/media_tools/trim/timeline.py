"""Exact common-presentation timeline resolution for selected media streams."""

from __future__ import annotations

from fractions import Fraction

from pydantic import BaseModel, ConfigDict, model_validator

from ..models import AudioStreamMetadata, MediaMetadata, RationalValue, VideoStreamMetadata
from ..process import MediaToolError, MediaToolErrorCategory

FFPROBE_DECIMAL_TOLERANCE = Fraction(1, 2_000_000)


class ResolvedPresentationTimeline(BaseModel):
    """Video-origin-relative presentation interval plus absolute source bounds.

    The selected video's first presentation timestamp is the user-facing
    timeline origin. Container and stream bounds remain absolute timestamps;
    audio is never independently rebased, preserving its offset from video.
    """

    start_seconds: RationalValue
    end_seconds: RationalValue
    container_start_seconds: RationalValue
    container_end_seconds: RationalValue
    video_start_seconds: RationalValue
    video_end_seconds: RationalValue
    audio_start_seconds: RationalValue | None = None
    audio_end_seconds: RationalValue | None = None
    audio_included: bool = False

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def validate_bounds(self) -> ResolvedPresentationTimeline:
        start, end = _fraction(self.start_seconds), _fraction(self.end_seconds)
        video_start = _fraction(self.video_start_seconds)
        video_end = _fraction(self.video_end_seconds)
        container_start = _fraction(self.container_start_seconds)
        container_end = _fraction(self.container_end_seconds)
        if end <= start or video_end <= video_start or container_end <= container_start:
            raise ValueError("presentation and video intervals must have positive duration")
        tolerance = FFPROBE_DECIMAL_TOLERANCE
        if start != video_start or end != video_end:
            raise ValueError("common presentation bounds must match selected video bounds")
        if video_start < container_start - tolerance or video_end > container_end + tolerance:
            raise ValueError("video interval is inconsistent with container bounds")
        has_audio_bounds = self.audio_start_seconds is not None and self.audio_end_seconds is not None
        if (self.audio_start_seconds is None) != (self.audio_end_seconds is None):
            raise ValueError("audio start and end bounds must both be present or absent")
        if has_audio_bounds != self.audio_included:
            raise ValueError("audio bounds must match the audio_included state")
        if has_audio_bounds:
            audio_start = _fraction(self.audio_start_seconds)  # type: ignore[arg-type]
            audio_end = _fraction(self.audio_end_seconds)  # type: ignore[arg-type]
            if audio_end <= audio_start:
                raise ValueError("audio interval must have positive duration")
            if audio_start >= video_end or audio_end <= video_start:
                raise ValueError("selected audio and video intervals do not overlap")
            if audio_end < container_start - tolerance or audio_start > container_end + tolerance:
                raise ValueError("audio interval is disjoint from container bounds")
            if audio_start < container_start - tolerance and audio_end <= container_start:
                raise ValueError("audio pre-roll does not overlap container presentation")
            if audio_end > container_end + tolerance:
                raise ValueError("audio interval conflicts with container presentation end")
        return self

    @property
    def duration_seconds(self) -> RationalValue:
        return _rational(_fraction(self.end_seconds) - _fraction(self.start_seconds))


def resolve_presentation_timeline(
    metadata: MediaMetadata,
    video_stream: VideoStreamMetadata,
    audio_stream: AudioStreamMetadata | None = None,
) -> ResolvedPresentationTimeline:
    """Resolve container presentation bounds and selected stream coverage.

    Aggregate FFprobe metadata cannot identify every internal PTS discontinuity;
    this resolver validates endpoints only and does not claim frame-by-frame QC.
    Container decimal fields have six fractional digits, so reconciliation uses
    only their half-microsecond quantization allowance. Stream ticks remain exact.
    """
    container = _container_interval(metadata)
    video = _stream_interval(video_stream, metadata.path)
    audio = _stream_interval(audio_stream, metadata.path) if audio_stream else None
    _reconcile_interval(video, container, metadata.path, "selected video", allow_preroll=False)
    if audio is not None:
        _reconcile_interval(audio, container, metadata.path, "selected audio", allow_preroll=True)
        if audio[0] >= video[1] or audio[1] <= video[0]:
            raise _timing_error(metadata, "Selected audio and video intervals do not overlap")
    return ResolvedPresentationTimeline(
        start_seconds=_rational(video[0]),
        end_seconds=_rational(video[1]),
        container_start_seconds=_rational(container[0]),
        container_end_seconds=_rational(container[1]),
        video_start_seconds=_rational(video[0]),
        video_end_seconds=_rational(video[1]),
        audio_start_seconds=_rational(audio[0]) if audio else None,
        audio_end_seconds=_rational(audio[1]) if audio else None,
        audio_included=audio is not None,
    )


def _container_interval(metadata: MediaMetadata) -> tuple[Fraction, Fraction]:
    start = _fraction_or_none(metadata.start_time_seconds_exact)
    duration = _fraction_or_none(metadata.duration_seconds_exact)
    if start is None or duration is None or duration <= 0:
        raise _timing_error(metadata, "Container start and positive duration are required for timeline resolution")
    return start, start + duration


def _stream_interval(
    stream: VideoStreamMetadata | AudioStreamMetadata, path: str
) -> tuple[Fraction, Fraction]:
    time_base = Fraction(stream.time_base.numerator, stream.time_base.denominator)
    tick_start = Fraction(stream.start_pts) * time_base if stream.start_pts is not None else None
    decimal_start = _fraction_or_none(stream.start_time_seconds_exact)
    if tick_start is not None and decimal_start is not None:
        _require_close(tick_start, decimal_start, path, f"Stream {stream.index} start timestamps conflict")
    if tick_start is not None:
        start = tick_start
    elif decimal_start is not None:
        start = decimal_start
    else:
        raise _timing_error_for_path(path, f"Stream {stream.index} has no exact start timestamp")

    tick_duration = Fraction(stream.duration_ts) * time_base if stream.duration_ts is not None else None
    decimal_duration = _fraction_or_none(stream.duration_seconds_exact)
    if tick_duration is not None and decimal_duration is not None:
        _require_close(tick_duration, decimal_duration, path, f"Stream {stream.index} durations conflict")
    if tick_duration is not None:
        duration = tick_duration
    elif decimal_duration is not None:
        duration = decimal_duration
    else:
        raise _timing_error_for_path(path, f"Stream {stream.index} has no exact duration")
    if duration <= 0:
        raise _timing_error_for_path(path, f"Stream {stream.index} has no positive duration")
    return start, start + duration


def _reconcile_interval(
    stream: tuple[Fraction, Fraction],
    container: tuple[Fraction, Fraction],
    path: str,
    label: str,
    *,
    allow_preroll: bool,
) -> None:
    start, end = stream
    container_start, container_end = container
    if end < container_start - FFPROBE_DECIMAL_TOLERANCE or start > container_end + FFPROBE_DECIMAL_TOLERANCE:
        raise _timing_error_for_path(path, f"{label} is disjoint from the container interval")
    if start < container_start - FFPROBE_DECIMAL_TOLERANCE and not (allow_preroll and end > container_start):
        raise _timing_error_for_path(path, f"{label} start conflicts with the container interval")
    if end > container_end + FFPROBE_DECIMAL_TOLERANCE:
        raise _timing_error_for_path(path, f"{label} timing conflicts with the container interval")


def _require_close(left: Fraction, right: Fraction, path: str, message: str) -> None:
    if abs(left - right) > FFPROBE_DECIMAL_TOLERANCE:
        raise _timing_error_for_path(path, message)


def _fraction(value: RationalValue) -> Fraction:
    return Fraction(value.numerator, value.denominator)


def _fraction_or_none(value: RationalValue | None) -> Fraction | None:
    return _fraction(value) if value is not None else None


def _rational(value: Fraction) -> RationalValue:
    return RationalValue(numerator=value.numerator, denominator=value.denominator)


fraction_from_rational = _fraction
rational_from_fraction = _rational


def audio_sample_bounds(
    start_seconds: Fraction,
    end_seconds: Fraction,
    audio_origin_seconds: Fraction,
    sample_rate_hz: int,
) -> tuple[int, int]:
    """Return half-open sample indexes for an absolute presentation interval."""
    if not isinstance(start_seconds, Fraction):
        raise TypeError("start_seconds must be a Fraction")
    if not isinstance(end_seconds, Fraction):
        raise TypeError("end_seconds must be a Fraction")
    if not isinstance(audio_origin_seconds, Fraction):
        raise TypeError("audio_origin_seconds must be a Fraction")
    if isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, int):
        raise TypeError("sample_rate_hz must be a positive integer")
    if sample_rate_hz <= 0 or end_seconds <= start_seconds:
        raise ValueError("sample rate and interval must be positive")
    return (
        _ceil_fraction((start_seconds - audio_origin_seconds) * sample_rate_hz),
        _ceil_fraction((end_seconds - audio_origin_seconds) * sample_rate_hz),
    )


def _ceil_fraction(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def _timing_error(metadata: MediaMetadata, message: str) -> MediaToolError:
    return _timing_error_for_path(metadata.path, message)


def _timing_error_for_path(path: str, message: str) -> MediaToolError:
    return MediaToolError(
        MediaToolErrorCategory.INVALID_OUTPUT,
        f"Cannot establish a reliable presentation timeline: {message}",
        path=path,
    )
