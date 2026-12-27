"""Bounded NUT reference evidence interpretation."""

import re
from dataclasses import dataclass
from fractions import Fraction

from ..concat_validation import ValidationError
from .models import AudioPolicy, Output, Source


def integer(value: object) -> int:
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,20}", value):
        return int(value)
    raise ValidationError("Invalid integer probe field")


def rational(value: object, separator: str) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(
        rf"[0-9]{{1,20}}{re.escape(separator)}[0-9]{{1,20}}", value
    ):
        raise ValidationError("Invalid rational probe field")
    numerator, denominator = map(int, value.split(separator))
    if not numerator or not denominator:
        raise ValidationError("Non-positive probe ratio")
    return Fraction(numerator, denominator)


def select(
    streams: list[dict], source: Source, policy: AudioPolicy
) -> tuple[dict, dict | None]:
    video, audio = [], []
    seen = set()
    for stream in streams:
        index = stream.get("index")
        if type(index) is not int or index < 0 or index in seen:
            raise ValidationError("Invalid or duplicate stream identity")
        seen.add(index)
        disposition = stream.get("disposition", {})
        if not isinstance(disposition, dict) or any(
            not isinstance(key, str) or type(value) is not int or value not in (0, 1)
            for key, value in disposition.items()
        ):
            raise ValidationError("Malformed stream disposition")
        if stream.get("codec_type") == "video":
            attached = disposition.get("attached_pic")
            if type(attached) is not int or attached not in (0, 1):
                raise ValidationError("Missing or invalid attached-picture disposition")
            if not attached:
                video.append(stream)
        elif stream.get("codec_type") == "audio":
            audio.append(stream)
        else:
            raise ValidationError("Unhandled stream type")
    if len(video) != 1 or source.video not in ("auto", video[0]["index"]):
        raise ValidationError("No unique eligible selected video")
    if policy is AudioPolicy.VIDEO_ONLY:
        return video[0], None
    if len(audio) != 1 or source.audio not in ("auto", audio[0]["index"]):
        raise ValidationError("No unique eligible selected audio")
    return video[0], audio[0]


def available(record: dict, key: str) -> str | None:
    if key not in record:
        return None
    value = record[key]
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValidationError("Malformed presentation field")
    if value in {"unknown", "unspecified", "N/A"}:
        return None
    return value


def rotation(video: dict) -> int | None:
    tags = video.get("tags", {})
    if not isinstance(tags, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in tags.items()
    ):
        raise ValidationError("Malformed stream tags")
    side_data = video.get("side_data_list", [])
    if not isinstance(side_data, list):
        raise ValidationError("Malformed stream side data")
    values = [
        integer(value) for key, value in tags.items() if key.casefold() == "rotate"
    ]
    for side in side_data:
        if not isinstance(side, dict) or available(side, "side_data_type") is None:
            raise ValidationError("Malformed stream side-data record")
        if side["side_data_type"] == "Display Matrix":
            values.append(integer(side.get("rotation")))
    if values and any(value != values[0] for value in values):
        raise ValidationError("Contradictory rotation observations")
    return values[0] if values else None


def reference_facts(video: dict, audio: dict | None, rate: Fraction) -> Output:
    pixel_format = available(video, "pix_fmt")
    if pixel_format is None:
        raise ValidationError("Pixel format is unavailable")
    try:
        return Output(
            container="nut",
            video_codec=video["codec_name"],
            width=video["width"],
            height=video["height"],
            sar=rational(video.get("sample_aspect_ratio"), ":"),
            dar=rational(video.get("display_aspect_ratio"), ":"),
            pixel_format=pixel_format,
            rate=rate,
            field_order=available(video, "field_order"),
            rotation=rotation(video),
            color_space=available(video, "color_space"),
            color_transfer=available(video, "color_transfer"),
            color_primaries=available(video, "color_primaries"),
            color_range=available(video, "color_range"),
            audio_codec=None if audio is None else audio["codec_name"],
            sample_rate=None if audio is None else integer(audio.get("sample_rate")),
            channels=None if audio is None else audio["channels"],
            layout=None if audio is None else available(audio, "channel_layout"),
        )
    except ValidationError:
        raise
    except KeyError, TypeError, ValueError:
        raise ValidationError(
            "Incomplete or malformed mandatory compatibility facts"
        ) from None


def observe_picture(fields: dict[str, str]) -> None:
    if (fields.get("interlaced_frame"), fields.get("top_field_first")) != ("0", "0"):
        raise ValidationError("Unsupported or missing decoded picture flags")


@dataclass(slots=True)
class PacketSpan:
    base: Fraction
    declared_start: int | None
    first: int | None = None
    end: int | None = None

    def accept(self, fields: dict[str, str]) -> None:
        if set(fields) - {"stream_index", "pts", "dts", "duration"}:
            raise ValidationError("Unexpected packet fields or side data")
        pts, dts, duration = (
            integer(fields.get(key)) for key in ("pts", "dts", "duration")
        )
        if pts != dts or duration <= 0 or (self.end is not None and pts != self.end):
            raise ValidationError("Contradictory packet timestamps")
        if self.first is None:
            if pts < 0 or (
                self.declared_start is not None and pts != self.declared_start
            ):
                raise ValidationError("Contradictory stream start")
            self.first = pts
        self.end = pts + duration

    def interval(self) -> tuple[Fraction, Fraction]:
        if self.first is None or self.end is None:
            raise ValidationError("Missing independent packet interval")
        return self.first * self.base, self.end * self.base
