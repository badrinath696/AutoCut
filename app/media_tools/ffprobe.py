"""FFprobe adapter that validates JSON and returns application metadata."""

from __future__ import annotations

import json
import math
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import os
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .discovery import discover_tool
from .models import (
    AudioStreamMetadata,
    MediaMetadata,
    MediaStreamMetadata,
    OtherStreamMetadata,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from .process import MediaToolError, MediaToolErrorCategory, run_process, validate_timeout

_INTEGER = re.compile(r"^[+-]?\d+$")
_RATIONAL = re.compile(r"^([+-]?\d+)/([+-]?\d+)$")


def inspect_media(
    media_path: str | os.PathLike[str],
    *,
    ffprobe_path: str | os.PathLike[str] | None = None,
    tool_info: ToolInfo | None = None,
    timeout_seconds: float | None = 30.0,
) -> MediaMetadata:
    """Inspect a media file using a discovered or previously validated FFprobe."""
    path = Path(media_path).expanduser()
    if not path.is_file():
        raise MediaToolError(
            MediaToolErrorCategory.MEDIA_NOT_FOUND,
            f"Media file does not exist or is not a file: {path}",
            path=str(path),
        )
    path = path.resolve()
    validate_timeout(timeout_seconds)
    if tool_info is not None and ffprobe_path is not None:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "Pass either tool_info or ffprobe_path, not both",
            path=str(path),
        )

    tool = tool_info or discover_tool(
        "ffprobe", ffprobe_path, timeout_seconds=timeout_seconds
    )
    if (
        tool.name != "ffprobe"
        or not tool.available
        or not tool.executable_path
        or not tool.version
    ):
        raise MediaToolError(
            MediaToolErrorCategory.TOOL_UNAVAILABLE,
            tool.error or "A validated FFprobe ToolInfo is required",
            path=str(path),
        )

    result = run_process(
        [
            tool.executable_path,
            "-v",
            "warning",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        timeout_seconds=timeout_seconds,
    )
    if result.exit_code != 0:
        raise MediaToolError(
            MediaToolErrorCategory.MEDIA_REJECTED,
            f"FFprobe could not inspect media (corrupt or unsupported): {path}",
            path=str(path),
            command=result.command,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    try:
        payload = json.loads(result.stdout, parse_float=Decimal)
    except (ValueError, TypeError) as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"FFprobe returned invalid JSON for {path}: {exc}",
            path=str(path),
            command=result.command,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
        ) from exc
    if not isinstance(payload, dict):
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"FFprobe JSON root must be an object for {path}",
            path=str(path),
            command=result.command,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    try:
        return _parse_ffprobe_payload(payload, path, stderr=result.stderr)
    except MediaToolError as exc:
        exc.command = result.command
        exc.exit_code = result.exit_code
        exc.stdout = result.stdout
        exc.stderr = result.stderr
        raise
    except ValidationError as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"FFprobe metadata failed validation for {path}: {exc}",
            path=str(path),
            command=result.command,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
        ) from exc


def _parse_ffprobe_payload(
    payload: dict[str, Any], path: Path, *, stderr: str = ""
) -> MediaMetadata:
    raw_format = payload.get("format")
    if not isinstance(raw_format, dict):
        raise _invalid_output(path, "FFprobe JSON must contain a format object")
    format_name = _required_string(raw_format.get("format_name"), path, "format.format_name")

    raw_streams = payload.get("streams")
    if not isinstance(raw_streams, list) or not raw_streams:
        raise _invalid_output(path, "FFprobe JSON must contain a non-empty streams array")

    diagnostics = [stderr] if stderr else []
    streams: list[MediaStreamMetadata] = []
    stream_indexes: set[int] = set()
    for position, raw in enumerate(raw_streams):
        if not isinstance(raw, dict):
            raise _invalid_output(path, f"stream at position {position} must be an object")
        index = _required_int(raw.get("index"), path, f"streams[{position}].index", minimum=0)
        if index in stream_indexes:
            raise _invalid_output(path, f"duplicate stream index {index}")
        stream_indexes.add(index)
        stream_type = _required_string(
            raw.get("codec_type"), path, f"streams[{position}].codec_type"
        )
        time_base = _parse_rational(
            raw.get("time_base"), path, f"streams[{position}].time_base", positive=True
        )
        common: dict[str, Any] = {
            "index": index,
            "codec_name": _optional_string(raw.get("codec_name")),
            "start_pts": _optional_int(raw.get("start_pts"), path, f"streams[{position}].start_pts"),
            "duration_ts": _optional_int(
                raw.get("duration_ts"), path, f"streams[{position}].duration_ts", minimum=0
            ),
            "start_time_seconds": _optional_float(
                raw.get("start_time"), path, f"streams[{position}].start_time"
            ),
            "duration_seconds": _optional_float(
                raw.get("duration"), path, f"streams[{position}].duration", minimum=0
            ),
            "start_time_seconds_exact": _optional_decimal_rational(raw.get("start_time"), path, f"streams[{position}].start_time"),
            "duration_seconds_exact": _optional_decimal_rational(raw.get("duration"), path, f"streams[{position}].duration", non_negative=True),
            "time_base": time_base,
        }
        disposition = raw.get("disposition", {})
        if disposition is None:
            disposition = {}
        if not isinstance(disposition, dict):
            raise _invalid_output(path, f"streams[{position}].disposition must be an object")
        default_value = _optional_int(
            disposition.get("default"),
            path,
            f"streams[{position}].disposition.default",
            minimum=0,
        )
        is_default = bool(default_value)
        if stream_type == "video":
            attached = _optional_int(
                disposition.get("attached_pic"),
                path,
                f"streams[{position}].disposition.attached_pic",
                minimum=0,
            )
            raw_rate = raw.get("r_frame_rate")
            raw_average_rate = raw.get("avg_frame_rate")
            frame_rate = _optional_rate(raw_rate, path, position, "r_frame_rate", diagnostics)
            average_rate = _optional_rate(
                raw_average_rate, path, position, "avg_frame_rate", diagnostics
            )
            rotation_raw, rotation_clockwise = _rotation(raw, path, position)
            streams.append(
                VideoStreamMetadata(
                    **common,
                    width=_optional_int(raw.get("width"), path, f"streams[{position}].width", minimum=1),
                    height=_optional_int(raw.get("height"), path, f"streams[{position}].height", minimum=1),
                    frame_rate=frame_rate,
                    average_frame_rate=average_rate,
                    frame_count=_optional_int(
                        raw.get("nb_frames"), path, f"streams[{position}].nb_frames", minimum=0
                    ),
                    pixel_format=_optional_string(raw.get("pix_fmt")),
                    is_attached_picture=bool(attached),
                    is_default=is_default,
                    rotation_raw_degrees=rotation_raw,
                    rotation_clockwise_degrees=rotation_clockwise,
                )
            )
        elif stream_type == "audio":
            streams.append(
                AudioStreamMetadata(
                    **common,
                    sample_rate_hz=_optional_int(
                        raw.get("sample_rate"), path, f"streams[{position}].sample_rate", minimum=1
                    ),
                    channels=_optional_int(
                        raw.get("channels"), path, f"streams[{position}].channels", minimum=1
                    ),
                    channel_layout=_optional_string(raw.get("channel_layout")),
                    sample_format=_optional_string(raw.get("sample_fmt")),
                    is_default=is_default,
                )
            )
        else:
            streams.append(
                OtherStreamMetadata(**common, source_stream_type=stream_type)
            )

    return MediaMetadata(
        path=str(path),
        format_name=format_name,
        format_long_name=_optional_string(raw_format.get("format_long_name")),
        start_time_seconds=_optional_float(raw_format.get("start_time"), path, "format.start_time"),
        duration_seconds=_optional_float(
            raw_format.get("duration"), path, "format.duration", minimum=0
        ),
        start_time_seconds_exact=_optional_decimal_rational(raw_format.get("start_time"), path, "format.start_time"),
        duration_seconds_exact=_optional_decimal_rational(raw_format.get("duration"), path, "format.duration", non_negative=True),
        size_bytes=_optional_int(raw_format.get("size"), path, "format.size", minimum=0),
        bit_rate_bps=_optional_int(
            raw_format.get("bit_rate"), path, "format.bit_rate", minimum=0
        ),
        streams=streams,
        diagnostics=diagnostics,
    )


def _optional_decimal_rational(
    value: Any, path: Path, field: str, *, non_negative: bool = False
) -> RationalValue | None:
    """Preserve FFprobe decimal timing without converting through binary float."""
    if value is None or value == "N/A" or isinstance(value, bool):
        return None
    try:
        decimal = value if isinstance(value, Decimal) else Decimal(str(value))
        if (
            not decimal.is_finite()
            or abs(decimal.as_tuple().exponent) > 100
            or len(decimal.as_tuple().digits) > 256
        ):
            raise _invalid_output(path, f"{field} is non-finite or outside supported decimal precision")
        if non_negative and decimal < 0:
            raise _invalid_output(path, f"{field} must not be negative")
        numerator, denominator = Fraction(decimal).as_integer_ratio()
        return RationalValue(numerator=numerator, denominator=denominator)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise _invalid_output(path, f"{field} is not a valid decimal number") from exc


def _rotation(raw: dict[str, Any], path: Path, position: int) -> tuple[float | None, float | None]:
    side_data = raw.get("side_data_list", [])
    if side_data is None:
        side_data = []
    if not isinstance(side_data, list):
        raise _invalid_output(path, f"streams[{position}].side_data_list must be an array")
    for item in side_data:
        if isinstance(item, dict) and item.get("side_data_type") == "Display Matrix":
            value = _optional_float(item.get("rotation"), path, f"streams[{position}].rotation")
            if value is not None:
                return value, _normalize_degrees(-value)
    tags = raw.get("tags", {})
    if tags is None:
        tags = {}
    if not isinstance(tags, dict):
        raise _invalid_output(path, f"streams[{position}].tags must be an object")
    legacy = _optional_float(tags.get("rotate"), path, f"streams[{position}].tags.rotate")
    if legacy is not None:
        return legacy, _normalize_degrees(legacy)
    return None, None


def _normalize_degrees(value: float) -> float:
    normalized = value % 360.0
    return 0.0 if math.isclose(normalized, 360.0) or math.isclose(normalized, 0.0) else normalized


def _optional_rate(
    value: Any,
    path: Path,
    position: int,
    field: str,
    diagnostics: list[str],
) -> RationalValue | None:
    if value is None or value == "N/A":
        return None
    parsed = _rational_parts(value, path, f"streams[{position}].{field}")
    if parsed is None or parsed[0] <= 0 or parsed[1] <= 0:
        diagnostics.append(f"streams[{position}].{field} has invalid or unknown rational value {value!r}")
        return None
    return RationalValue(numerator=parsed[0], denominator=parsed[1])


def _parse_rational(value: Any, path: Path, field: str, *, positive: bool) -> RationalValue:
    parsed = _rational_parts(value, path, field)
    if parsed is None or parsed[1] <= 0 or (positive and parsed[0] <= 0):
        raise _invalid_output(path, f"{field} is not a valid positive rational: {value!r}")
    return RationalValue(numerator=parsed[0], denominator=parsed[1])


def _rational_parts(value: Any, path: Path, field: str) -> tuple[int, int] | None:
    if not isinstance(value, str):
        return None
    match = _RATIONAL.fullmatch(value.strip())
    if not match:
        return None
    try:
        return int(match.group(1)), int(match.group(2))
    except (ValueError, OverflowError) as exc:
        raise _invalid_output(path, f"{field} contains an integer that cannot be parsed") from exc


def _required_string(value: Any, path: Path, field: str) -> str:
    result = _optional_string(value)
    if result is None:
        raise _invalid_output(path, f"{field} must be a non-empty string")
    return result


def _optional_string(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _required_int(value: Any, path: Path, field: str, *, minimum: int) -> int:
    result = _optional_int(value, path, field, minimum=minimum)
    if result is None:
        raise _invalid_output(path, f"{field} is required")
    return result


def _optional_int(
    value: Any, path: Path, field: str, *, minimum: int | None = None
) -> int | None:
    if value is None or value == "N/A":
        return None
    if isinstance(value, bool):
        raise _invalid_output(path, f"{field} must be an integer")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and _INTEGER.fullmatch(value.strip()):
        try:
            result = int(value)
        except (ValueError, OverflowError) as exc:
            raise _invalid_output(path, f"{field} contains an integer that cannot be parsed") from exc
    else:
        raise _invalid_output(path, f"{field} must be an integer")
    if minimum is not None and result < minimum:
        raise _invalid_output(path, f"{field} must be at least {minimum}")
    return result


def _optional_float(
    value: Any, path: Path, field: str, *, minimum: float | None = None
) -> float | None:
    if value is None or value == "N/A":
        return None
    if isinstance(value, bool):
        raise _invalid_output(path, f"{field} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise _invalid_output(path, f"{field} must be numeric") from exc
    if not math.isfinite(result) or (minimum is not None and result < minimum):
        raise _invalid_output(path, f"{field} is outside its valid range")
    return result


def _invalid_output(path: Path, message: str) -> MediaToolError:
    return MediaToolError(
        MediaToolErrorCategory.INVALID_OUTPUT,
        f"Invalid FFprobe output for {path}: {message}",
        path=str(path),
    )
