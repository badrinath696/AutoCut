"""Deterministic command for the validated engineering reference profile."""

from fractions import Fraction
from math import lcm
from pathlib import Path

from ..concat_validation import CANDIDATES
from ..process import MediaToolError, MediaToolErrorCategory
from .models import AudioPolicy, Plan


def _unsupported(message: str) -> MediaToolError:
    return MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, message)


def _shift(
    index: int,
    stream: int,
    base: Fraction | None,
    start: Fraction,
    end: Fraction,
    *,
    audio: bool,
) -> str:
    if (
        type(base) is not Fraction
        or base <= 0
        or max(base.numerator, base.denominator) > 2**31 - 1
    ):
        raise _unsupported("Selected stream has no usable exact time base")
    if type(start) is not Fraction or type(end) is not Fraction or not 0 <= start < end:
        raise _unsupported("Invalid exact source interval")
    if (start / base).denominator != 1:
        raise _unsupported("Common origin is not on the source clock")
    if audio and ((start * 48000).denominator != 1 or (end * 48000).denominator != 1):
        raise _unsupported("Source interval is not on the sample clock")
    denominator = lcm(base.denominator, start.denominator, 48000 if audio else 1)
    if denominator > 2**31 - 1:
        raise _unsupported(
            "Intermediate filter time base exceeds FFmpeg rational limits"
        )
    origin = start * denominator
    if origin.denominator != 1 or end * denominator > 2**53:
        raise _unsupported("Source timestamps exceed exact filter expression precision")
    prefix = "a" if audio else ""
    label = "a" if audio else "v"
    return f"[{index}:{stream}]{prefix}settb=expr=1/{denominator},{prefix}setpts=PTS-({origin.numerator})[{label}{index}]"


def build_command(
    executable: str, plan: Plan, paths: tuple[Path, ...]
) -> tuple[str, ...]:
    """Build argv from the plan and owner-supplied protected paths."""
    if (
        not isinstance(executable, str)
        or not executable.strip()
        or "\x00" in executable
    ):
        raise _unsupported("Invalid FFmpeg executable")
    output = plan.output
    rate = output.rate
    if (
        output.container != "nut"
        or output.video_codec != "ffv1"
        or output.pixel_format not in {"yuv420p", "yuv422p"}
        or rate not in CANDIDATES
    ):
        raise _unsupported("Unsupported engineering rendering configuration")
    if any(
        value is not None
        for value in (
            output.rotation,
            output.field_order,
            output.color_space,
            output.color_transfer,
            output.color_primaries,
            output.color_range,
        )
    ):
        raise _unsupported("Required presentation metadata preservation is unverified")
    audio = plan.audio_policy is AudioPolicy.REQUIRE_AUDIO
    if audio and (
        output.audio_codec != "pcm_s16le"
        or output.sample_rate != 48000
        or output.channels != 1
        or output.layout is not None
    ):
        raise _unsupported("Audio channel semantics are unverified for NUT rendering")
    if not audio and (
        plan.audio_policy is not AudioPolicy.VIDEO_ONLY
        or any(
            value is not None
            for value in (
                output.audio_codec,
                output.sample_rate,
                output.channels,
                output.layout,
            )
        )
    ):
        raise _unsupported("Unexpected audio in video-only output")
    if len(paths) != len(plan.clips) or len(paths) < 2 or len(set(paths)) != len(paths):
        raise _unsupported("Invalid ordered staged source binding")

    graph: list[str] = []
    labels: list[str] = []
    argv = [
        executable,
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-copyts",
        "-noauto_conversion_filters",
    ]
    cursor = Fraction(0)
    for i, (clip, path) in enumerate(zip(plan.clips, paths, strict=True)):
        if not path.is_absolute() or "\x00" in str(path) or clip.occurrence != i:
            raise _unsupported("Invalid staged path or occurrence")
        if type(clip.video_index) is not int or clip.video_index < 0:
            raise _unsupported("Invalid selected video index")
        placement = clip.placement
        start, end = placement.source_start, placement.source_end
        if (
            placement.output_start != cursor
            or placement.output_end != cursor + end - start
        ):
            raise _unsupported("Contradictory output placement")
        cursor = placement.output_end
        if ((end - start) * rate).denominator != 1:
            raise _unsupported("Clip duration does not span complete video frames")
        argv.extend(("-noautorotate", "-protocol_whitelist", "file", "-i", str(path)))
        graph.append(
            _shift(i, clip.video_index, clip.video_time_base, start, end, audio=False)
        )
        labels.append(f"[v{i}]")
        if audio:
            if (
                type(clip.audio_index) is not int
                or clip.audio_index < 0
                or clip.audio_index == clip.video_index
            ):
                raise _unsupported("Missing or invalid selected audio index")
            graph.append(
                _shift(
                    i, clip.audio_index, clip.audio_time_base, start, end, audio=True
                )
            )
            labels.append(f"[a{i}]")
        elif clip.audio_index is not None or clip.audio_time_base is not None:
            raise _unsupported("Unexpected selected audio stream")

    # The concat filter uses microseconds. Bound its timestamp error budget
    # conservatively before snapping to the already validated frame/sample grid.
    # Each boundary can contribute rounding of the final start, duration estimate
    # and rescaling. Do not allow those errors to reach half an output tick.
    clock = 48000 if audio else rate
    if Fraction(3 * len(paths), 1_000_000) >= 1 / (2 * clock):
        raise _unsupported(
            "Schedule exceeds the verified concat timestamp representation"
        )
    if cursor * 1_000_000 > 2**53:
        raise _unsupported("Cumulative timestamps exceed exact concat precision")
    graph.append(
        "".join(labels)
        + f"concat=n={len(paths)}:v=1:a={int(audio)}[vcat]"
        + ("[acat]" if audio else "")
    )
    graph.append(f"[vcat]settb=expr={rate.denominator}/{rate.numerator}[vout]")
    if audio:
        graph.append("[acat]asettb=expr=1/48000[aout]")
    argv += [
        "-filter_complex",
        ";".join(graph),
        "-map",
        "[vout]",
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-c:v",
        "ffv1",
        "-level",
        "3",
        "-pix_fmt",
        "+" + output.pixel_format,
        "-enc_time_base:v:0",
        "filter",
        "-fps_mode:v:0",
        "passthrough",
    ]
    if audio:
        argv += ["-map", "[aout]", "-c:a", "pcm_s16le", "-enc_time_base:a:0", "1/48000"]
    else:
        argv += ["-an"]
    return (*argv, "-f", "nut", "pipe:1")
