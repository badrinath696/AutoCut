"""Immutable request and validated plan data."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

from ..concat_validation import CANDIDATES

# Channel counts from the standard named FFmpeg layout decompositions.
# This lookup validates evidence consistency only.
_LAYOUT_CHANNEL_COUNTS = {
    "mono": 1,
    "stereo": 2,
    "2.1": 3,
    "3.0": 3,
    "3.0(back)": 3,
    "4.0": 4,
    "quad": 4,
    "quad(side)": 4,
    "3.1": 4,
    "5.0": 5,
    "5.0(side)": 5,
    "4.1": 5,
    "5.1": 6,
    "5.1(side)": 6,
    "6.0": 6,
    "6.0(front)": 6,
    "3.1.2": 6,
    "hexagonal": 6,
    "6.1": 7,
    "6.1(back)": 7,
    "6.1(front)": 7,
    "7.0": 7,
    "7.0(front)": 7,
    "7.1": 8,
    "7.1(wide)": 8,
    "7.1(wide-side)": 8,
    "5.1.2": 8,
    "5.1.2(back)": 8,
    "octagonal": 8,
    "cube": 8,
    "5.1.4": 10,
    "5.1.6": 12,
    "7.1.2": 10,
    "7.1.4": 12,
    "7.1.6": 14,
    "7.2.3": 12,
    "9.1.4": 14,
    "9.1.6": 16,
    "hexadecagonal": 16,
    "binaural": 2,
    "downmix": 2,
    "22.2": 24,
}


Index = Annotated[StrictInt, Field(ge=0)]
Positive = Annotated[StrictInt, Field(gt=0)]
Text = Annotated[str, StringConstraints(min_length=1)]


def _nonblank_path(value: str) -> str:
    if not value.strip():
        raise ValueError("Expected a nonblank path")
    return value


PathText = Annotated[Text, AfterValidator(_nonblank_path)]


class AudioPolicy(StrEnum):
    VIDEO_ONLY = "video_only"
    REQUIRE_AUDIO = "require_audio"


class _Strict(BaseModel):
    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", revalidate_instances="always"
    )


class Source(_Strict):
    path: PathText
    video: Index | Literal["auto"]
    audio: Index | Literal["auto"] | None


class Output(_Strict):
    container: Literal["nut"]
    video_codec: Literal["ffv1"]
    width: Positive
    height: Positive
    sar: Fraction
    dar: Fraction
    pixel_format: Text
    rate: Fraction
    color_space: Text | None
    color_transfer: Text | None
    color_primaries: Text | None
    color_range: Text | None
    field_order: Text | None
    rotation: StrictInt | None
    audio_codec: Literal["pcm_s16le"] | None
    sample_rate: StrictInt | None
    channels: Positive | None
    layout: Text | None

    @model_validator(mode="after")
    def verify_output(self):
        if self.sample_rate is not None and self.sample_rate != 48000:
            raise ValueError("Unsupported reference sample rate")
        if self.channels is not None and self.channels > 1 and self.layout is None:
            raise ValueError("Multichannel audio requires an explicit layout")
        if self.layout is not None:
            expected_channels = _LAYOUT_CHANNEL_COUNTS.get(self.layout)
            if expected_channels is None:
                raise ValueError("Channel layout semantics are unverified")
            if self.channels != expected_channels:
                raise ValueError("Channel layout contradicts the channel count")
        if (
            self.rate not in CANDIDATES
            or self.sar <= 0
            or self.dar != self.sar * Fraction(self.width, self.height)
        ):
            raise ValueError("Invalid reference rate or aspect")
        for value in (
            self.pixel_format,
            self.color_space,
            self.color_transfer,
            self.color_primaries,
            self.color_range,
            self.field_order,
            self.layout,
        ):
            if value is not None and (
                value != value.strip()
                or value.casefold()
                in {
                    "",
                    "n/a",
                    "unknown",
                    "unspecified",
                }
            ):
                raise ValueError(
                    "Explicit properties must be available or declared unavailable"
                )
        return self


class Request(_Strict):
    sources: Annotated[tuple[Source, ...], Field(min_length=2)]
    destination: PathText
    audio_policy: AudioPolicy
    output: Output
    strategy: Literal["reencode"]

    @model_validator(mode="after")
    def verify_policy(self):
        output = self.output
        if self.audio_policy is AudioPolicy.VIDEO_ONLY:
            if any(source.audio is not None for source in self.sources) or any(
                value is not None
                for value in (
                    output.audio_codec,
                    output.sample_rate,
                    output.channels,
                    output.layout,
                )
            ):
                raise ValueError(
                    "Video-only requests omit audio selection and configuration"
                )
        elif (
            any(source.audio is None for source in self.sources)
            or output.audio_codec != "pcm_s16le"
            or output.sample_rate != 48000
            or output.channels is None
            or (output.channels != 1 and output.layout is None)
        ):
            raise ValueError("Explicit supported audio settings required")
        return self


@dataclass(frozen=True, slots=True)
class Placement:
    source_start: Fraction
    source_end: Fraction
    output_start: Fraction
    output_end: Fraction


@dataclass(frozen=True, slots=True)
class Clip:
    occurrence: int
    video_index: int
    audio_index: int | None
    placement: Placement
    video_time_base: Fraction | None = None
    audio_time_base: Fraction | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    clips: tuple[Clip, ...]
    output: Output
    audio_policy: AudioPolicy
    destination: str
    unverified_properties: tuple[str, ...]
