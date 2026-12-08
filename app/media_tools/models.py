"""Application-level models for media tools and inspected assets."""

from __future__ import annotations

import math
from typing import Annotated, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator


class ToolInfo(BaseModel):
    """A discovered tool whose identity and version were verified."""

    name: Literal["ffmpeg", "ffprobe"]
    executable_path: str | None = None
    available: bool
    version: str | None = None
    error: str | None = None


class ProcessResult(BaseModel):
    """Captured, bounded result from one completed subprocess invocation."""

    command: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float

    @field_validator("duration_seconds")
    @classmethod
    def duration_is_finite(cls, value: float) -> float:
        if not math.isfinite(value) or value < 0:
            raise ValueError("duration_seconds must be finite and non-negative")
        return value


class IncrementalProcessResult(BaseModel):
    """Completion status for a fully drained incremental subprocess."""

    command: tuple[str, ...]
    exit_code: int
    stdout_bytes: int = Field(ge=0)
    stderr: str
    duration_seconds: float
    stdout_eof: bool
    consumer_finalized: bool

    @field_validator("duration_seconds")
    @classmethod
    def duration_is_finite(cls, value: float) -> float:
        if not math.isfinite(value) or value < 0:
            raise ValueError("duration_seconds must be finite and non-negative")
        return value


class RationalValue(BaseModel):
    """Exact rational value represented without floating-point conversion."""

    numerator: int = Field(strict=True)
    denominator: PositiveInt = Field(strict=True)

    model_config = ConfigDict(frozen=True)

    def as_float(self) -> float:
        return self.numerator / self.denominator


class _StreamMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    index: int = Field(ge=0)
    codec_name: str | None = None
    start_pts: int | None = None
    duration_ts: int | None = Field(default=None, ge=0)
    start_time_seconds: float | None = Field(default=None, allow_inf_nan=False)
    duration_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    start_time_seconds_exact: RationalValue | None = None
    duration_seconds_exact: RationalValue | None = None
    time_base: RationalValue


class VideoStreamMetadata(_StreamMetadata):
    kind: Literal["video"] = "video"
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    frame_rate: RationalValue | None = None
    average_frame_rate: RationalValue | None = None
    frame_count: int | None = Field(default=None, ge=0)
    pixel_format: str | None = None
    is_attached_picture: bool = False
    is_default: bool = False
    rotation_raw_degrees: float | None = Field(default=None, allow_inf_nan=False)
    rotation_clockwise_degrees: float | None = Field(default=None, allow_inf_nan=False)


class AudioStreamMetadata(_StreamMetadata):
    kind: Literal["audio"] = "audio"
    sample_rate_hz: int | None = Field(default=None, gt=0)
    channels: int | None = Field(default=None, gt=0)
    channel_layout: str | None = None
    sample_format: str | None = None
    is_default: bool = False


class OtherStreamMetadata(_StreamMetadata):
    kind: Literal["other"] = "other"
    source_stream_type: str


MediaStreamMetadata: TypeAlias = Annotated[
    VideoStreamMetadata | AudioStreamMetadata | OtherStreamMetadata,
    Field(discriminator="kind"),
]


class MediaMetadata(BaseModel):
    """Stable application view of a media file and its streams."""

    path: str
    format_name: str
    format_long_name: str | None = None
    start_time_seconds: float | None = Field(default=None, allow_inf_nan=False)
    duration_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    start_time_seconds_exact: RationalValue | None = None
    duration_seconds_exact: RationalValue | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    bit_rate_bps: int | None = Field(default=None, ge=0)
    streams: list[MediaStreamMetadata] = Field(min_length=1)
    diagnostics: list[str] = Field(default_factory=list)

    @property
    def video_streams(self) -> list[VideoStreamMetadata]:
        return [s for s in self.streams if isinstance(s, VideoStreamMetadata)]

    @property
    def audio_streams(self) -> list[AudioStreamMetadata]:
        return [s for s in self.streams if isinstance(s, AudioStreamMetadata)]

    @property
    def other_streams(self) -> list[OtherStreamMetadata]:
        return [s for s in self.streams if isinstance(s, OtherStreamMetadata)]
