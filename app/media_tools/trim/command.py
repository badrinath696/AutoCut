"""Pure construction of accurate FFmpeg trim commands."""

from __future__ import annotations

import math
import os
import re
from fractions import Fraction

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..process import MediaToolError, MediaToolErrorCategory
from .preflight import TrimExecutionPlan
from .timeline import audio_sample_bounds, fraction_from_rational

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
_SAFE_OPTION = re.compile(r"^-[A-Za-z0-9_:-]+$")
_MAX_TIME_BASE_COMPONENT = 2_147_483_647
_RESERVED_ENCODER_OPTIONS = {
    "-i", "-map", "-map_channel", "-filter", "-filter_complex", "-vf", "-af",
    "-filter:v", "-filter:a", "-fps_mode", "-vsync", "-enc_time_base", "-r",
    "-fpsmax", "-frames", "-vframes", "-aframes", "-an", "-vn", "-s", "-aspect",
    "-ar", "-ac", "-channel_layout", "-ch_layout", "-c", "-c:v", "-c:a",
    "-codec", "-vcodec", "-acodec", "-f", "-y", "-n",
    "-copyts", "-start_at_zero", "-avoid_negative_ts", "-output_ts_offset", "-muxdelay",
    "-muxpreload", "-ss", "-sseof", "-to", "-t", "-shortest",
}


class TrimEncodingConfig(BaseModel):
    """Explicit output choices and caller-verified property support.

    FFmpeg codec/container defaults are deliberately not selected here. The
    support declarations are part of the selected encoder profile contract;
    this builder has no encoder capability database with which to infer them.
    """

    container_format: str = Field(min_length=1)
    video_codec: str = Field(min_length=1)
    audio_codec: str | None = Field(default=None, min_length=1)
    video_encoder_options: tuple[str, ...]
    audio_encoder_options: tuple[str, ...]
    video_codec_supported_by_container: bool = False
    audio_codec_supported_by_container: bool = False
    preserves_dimensions: bool = False
    preserves_vfr: bool = False
    preserves_audio_sample_rate: bool = False
    preserves_audio_channel_layout: bool = False

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    @field_validator("container_format", "video_codec", "audio_codec")
    @classmethod
    def names_are_ffmpeg_tokens(cls, value: str | None) -> str | None:
        if value is not None and not _SAFE_NAME.fullmatch(value):
            raise ValueError("FFmpeg format and codec names must be simple tokens")
        return value

    @field_validator("video_encoder_options", "audio_encoder_options")
    @classmethod
    def encoder_options_are_scoped(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) % 2:
            raise ValueError("encoder options must be option/value pairs")
        for option, argument in zip(value[::2], value[1::2], strict=True):
            base_option = option.split(":", 1)[0]
            if (
                not _SAFE_OPTION.fullmatch(option)
                or base_option in _RESERVED_ENCODER_OPTIONS
                or base_option.startswith(("-filter", "-map", "-shortest"))
            ):
                raise ValueError(f"encoder option {option!r} is invalid or reserved")
            if not argument or "\x00" in argument:
                raise ValueError("encoder option values must be non-empty arguments")
        return value


class TrimCommand(BaseModel):
    """Inspectable immutable command representation; it is never executed."""

    argv: tuple[str, ...]
    filter_complex: str
    model_config = ConfigDict(frozen=True, extra="forbid")


def build_trim_command(
    plan: TrimExecutionPlan,
    encoding: TrimEncodingConfig,
    *,
    ffmpeg_executable: str | os.PathLike[str],
) -> TrimCommand:
    """Build an FFmpeg argv for one accurate, re-encoded trim operation."""
    if not isinstance(plan, TrimExecutionPlan):
        raise _invalid("plan must be a validated TrimExecutionPlan")
    try:
        plan = TrimExecutionPlan.model_validate(plan.model_dump())
    except ValidationError as exc:
        raise _invalid(f"trim execution plan is inconsistent: {exc}") from exc
    if plan.actual_strategy != "REENCODE":
        raise _invalid(f"trim command construction does not support strategy {plan.actual_strategy}")
    if not isinstance(encoding, TrimEncodingConfig):
        raise _invalid("encoding must be an explicit TrimEncodingConfig")
    try:
        encoding = TrimEncodingConfig.model_validate(encoding.model_dump())
    except ValidationError as exc:
        raise _invalid(f"encoding configuration is invalid: {exc}") from exc
    executable = os.fspath(ffmpeg_executable)
    if not executable or not executable.strip() or "\x00" in executable:
        raise _invalid("ffmpeg_executable must not be empty")
    if (
        not plan.source_path.strip()
        or not plan.output_path.strip()
        or "\x00" in plan.source_path + plan.output_path
    ):
        raise _invalid("source and output paths must be valid non-empty arguments")

    video = plan.selected_video
    if video.width is None or video.height is None:
        raise _invalid("selected video width and height are required for preservation")
    if not encoding.preserves_dimensions:
        raise _invalid("selected encoder profile does not declare source dimension preservation")
    if not encoding.preserves_vfr:
        raise _invalid("selected encoder profile does not declare variable-frame-rate preservation")
    if not encoding.video_codec_supported_by_container:
        raise _invalid("selected container profile does not declare support for the video codec")

    start = fraction_from_rational(plan.absolute_start_seconds)
    end = fraction_from_rational(plan.absolute_end_seconds)
    video_tb = fraction_from_rational(video.time_base)
    video_start_pts = _ceil_fraction(start / video_tb)
    video_end_pts = _ceil_fraction(end / video_tb)
    video_filter_tb = _exact_filter_time_base(video_tb, start)
    video_start_filter_pts = start / video_filter_tb
    if video_start_filter_pts.denominator != 1:
        raise _invalid("requested video start cannot be represented in the chosen filter time base")
    if max(abs(video_start_filter_pts.numerator), abs(end / video_filter_tb)) > 2**53:
        raise _invalid("video timestamps exceed exact FFmpeg setpts expression precision")

    graph = (
        f"[0:{plan.video_stream_index}]trim=start_pts={video_start_pts}:end_pts={video_end_pts},"
        f"settb=expr={_format_fraction(video_filter_tb)},"
        f"setpts=PTS-({video_start_filter_pts.numerator})[vout]"
    )
    argv = [
        executable,
        "-copyts",
        "-i",
        plan.source_path,
        "-filter_complex",
    ]
    if plan.selected_audio is not None:
        audio = plan.selected_audio
        if encoding.audio_codec is None:
            raise _invalid("audio_codec is required when the plan selects audio")
        if audio.sample_rate_hz is None or audio.sample_rate_hz <= 0:
            raise _invalid("selected audio sample rate is required")
        if not audio.channel_layout or not audio.channel_layout.strip() or "\x00" in audio.channel_layout:
            raise _invalid("selected audio channel layout is required for preservation")
        if not encoding.preserves_audio_sample_rate:
            raise _invalid("selected encoder profile does not declare sample-rate preservation")
        if not encoding.preserves_audio_channel_layout:
            raise _invalid("selected encoder profile does not declare channel-layout preservation")
        if not encoding.audio_codec_supported_by_container:
            raise _invalid("selected container profile does not declare support for the audio codec")
        if plan.timeline.audio_start_seconds is None:
            raise _invalid("selected audio requires a resolved audio origin")
        audio_origin = fraction_from_rational(plan.timeline.audio_start_seconds)
        audio_start_sample, audio_end_sample = audio_sample_bounds(
            start, end, audio_origin, audio.sample_rate_hz
        )
        audio_tb = fraction_from_rational(audio.time_base)
        sample_tb = Fraction(1, audio.sample_rate_hz)
        audio_filter_tb = _exact_filter_time_base(audio_tb, sample_tb, start)
        audio_start_filter_pts = start / audio_filter_tb
        if audio_start_filter_pts.denominator != 1:
            raise _invalid("requested start cannot be represented in the audio filter time base")
        if max(abs(audio_start_filter_pts.numerator), abs(end / audio_filter_tb)) > 2**53:
            raise _invalid("audio timestamps exceed exact FFmpeg asetpts expression precision")
        if min(audio_start_sample, audio_end_sample) < 0 or max(audio_start_sample, audio_end_sample) > 2**63 - 1:
            raise _invalid("audio sample boundaries exceed FFmpeg atrim integer range")
        graph += (
            f";[0:{plan.audio_stream_index}]atrim=start_sample={audio_start_sample}:"
            f"end_sample={audio_end_sample},asettb=expr={_format_fraction(audio_filter_tb)},"
            f"asetpts=PTS-({audio_start_filter_pts.numerator})[aout]"
        )

    argv.extend([graph, "-map", "[vout]"])
    if plan.selected_audio is not None:
        audio = plan.selected_audio
        argv.extend(["-map", "[aout]"])
    argv.extend(
        [
            "-c:v",
            encoding.video_codec,
            *encoding.video_encoder_options,
            "-enc_time_base:v:0",
            "filter",
            "-fps_mode:v:0",
            "passthrough",
        ]
    )
    if plan.selected_audio is not None:
        audio = plan.selected_audio
        argv.extend(
            [
                "-c:a",
                encoding.audio_codec or "",
                *encoding.audio_encoder_options,
                "-ar:a:0",
                str(audio.sample_rate_hz),
                "-channel_layout:a:0",
                audio.channel_layout or "",
            ]
        )
    argv.extend(["-f", encoding.container_format, plan.output_path])
    return TrimCommand(argv=tuple(argv), filter_complex=graph)


def _exact_filter_time_base(*values: Fraction) -> Fraction:
    """Return a filter tick that exactly represents each supplied duration."""
    denominator = math.lcm(*(value.denominator for value in values))
    numerator = 0
    for value in values:
        numerator = math.gcd(numerator, abs(value.numerator * (denominator // value.denominator)))
    if numerator == 0:
        raise _invalid("cannot construct a zero filter time base")
    result = Fraction(numerator, denominator)
    if result.numerator > _MAX_TIME_BASE_COMPONENT or result.denominator > _MAX_TIME_BASE_COMPONENT:
        raise _invalid("exact filter time base exceeds FFmpeg rational limits")
    return result


def _format_fraction(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _ceil_fraction(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def _invalid(message: str) -> MediaToolError:
    return MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, message)
