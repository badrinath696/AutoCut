"""Bounded synthetic media fixtures for real-binary tests.

The negative-offset Matroska experiment on the tested FFmpeg build produced
an output that FFprobe rejected as malformed; this is an environment result,
not a claim that FFmpeg generally cannot represent negative timestamps.

Every output is written beneath pytest's temporary directory and verified with
FFprobe before it is returned. Encoded bytes may vary by FFmpeg build; tests
assert stream and timing characteristics instead.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path, PureWindowsPath
from typing import Any

from media_tool_capabilities import encoders_or_skip, media_tool_or_skip

from app.media_tools.discovery import ToolInfo
from app.media_tools.ffprobe import inspect_media
from app.media_tools.models import MediaMetadata
from app.media_tools.process import run_process


@dataclass(frozen=True)
class SyntheticMedia:
    path: Path
    metadata: MediaMetadata
    frame_pts: tuple[Fraction, ...] = ()
    recipe: str = ""


def verified_media_tools() -> tuple[ToolInfo, ToolInfo]:
    return media_tool_or_skip("ffmpeg"), media_tool_or_skip("ffprobe")


def _run(ffmpeg: ToolInfo, args: list[str], *, timeout: float = 20.0) -> None:
    if not ffmpeg.executable_path:
        raise AssertionError("fixture generation requires a verified FFmpeg path")
    result = run_process([ffmpeg.executable_path, "-hide_banner", "-loglevel", "error", *args], timeout_seconds=timeout)
    if result.exit_code != 0:
        raise AssertionError(f"fixture generation failed ({result.exit_code}): {result.stderr}\nargv={result.command!r}")


def _trusted_root(directory: Path) -> Path:
    """Capture pytest's temp directory as the canonical fixture boundary."""
    candidate = Path(directory)
    if not candidate.is_dir() or candidate.is_symlink():
        raise AssertionError(f"fixture directory must be an existing non-symlink directory: {candidate}")
    is_junction = getattr(candidate, "is_junction", lambda: False)()
    if is_junction:
        raise AssertionError(f"fixture directory must not be a junction: {candidate}")
    return candidate.resolve(strict=True)


def _output(directory: Path, name: str) -> Path:
    root = _trusted_root(directory)
    relative = Path(name)
    windows_relative = PureWindowsPath(name)
    if (not name or relative.is_absolute() or windows_relative.is_absolute()
            or windows_relative.drive or len(relative.parts) != 1
            or len(windows_relative.parts) != 1 or name in {".", ".."}
            or "/" in name or "\\" in name
            or any(character in name for character in '<>:"|?*')
            or name.endswith((" ", "."))
            or windows_relative.stem.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}):
        raise AssertionError(f"fixture output name must be one relative filename: {name!r}")
    path = root / name
    # lexists is intentional: unlike Path.exists(), it sees dangling symlinks.
    if os.path.lexists(path):
        raise AssertionError(f"fixture output already exists: {path}")
    return path


def _write_new(path: Path, data: bytes) -> None:
    """Create synthetic invalid content exclusively; never follow/overwrite aliases."""
    with path.open("xb") as output:
        output.write(data)


def _temporary_probe_dir(fixture: SyntheticMedia, prefix: str) -> tempfile.TemporaryDirectory[str]:
    root = _trusted_root(fixture.path.parent)
    return tempfile.TemporaryDirectory(prefix=prefix, dir=root)


def _probe_frames(path: Path, ffprobe: ToolInfo) -> tuple[Fraction, ...]:
    if not ffprobe.executable_path:
        raise AssertionError("fixture verification requires a verified FFprobe path")
    result = run_process([ffprobe.executable_path, "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=best_effort_timestamp,time_base", "-of", "json", str(path)], timeout_seconds=10.0)
    if result.exit_code != 0:
        raise AssertionError(f"FFprobe frame verification failed: {result.stderr}")
    data: dict[str, Any] = json.loads(result.stdout)
    streams = data.get("frames", [])
    # FFprobe frame entries omit time_base; query the stream time base separately.
    metadata = inspect_media(path, tool_info=ffprobe)
    stream = metadata.video_streams[0]
    if stream.time_base is None:
        raise AssertionError(f"FFprobe omitted video time base for {path}")
    base = Fraction(stream.time_base.numerator, stream.time_base.denominator)
    return tuple(int(frame["best_effort_timestamp"]) * base for frame in streams if frame.get("best_effort_timestamp") not in (None, "N/A"))


def _verified(path: Path, recipe: str, ffmpeg: ToolInfo, ffprobe: ToolInfo, *, video: bool | None = None, audio: bool | None = None) -> SyntheticMedia:
    if not path.is_file() or path.stat().st_size == 0:
        raise AssertionError(f"{recipe} produced a missing or empty file: {path}")
    metadata = inspect_media(path, tool_info=ffprobe, timeout_seconds=10.0)
    if video is not None and bool(metadata.video_streams) != video:
        raise AssertionError(f"{recipe}: expected video={video}; got {metadata.video_streams}")
    if audio is not None and bool(metadata.audio_streams) != audio:
        raise AssertionError(f"{recipe}: expected audio={audio}; got {metadata.audio_streams}")
    pts = _probe_frames(path, ffprobe) if metadata.video_streams else ()
    return SyntheticMedia(path, metadata, pts, recipe)


def landscape_av(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4", "aac"})
    path = _output(directory, "landscape-av.mp4")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=12:d=1,drawbox=x=0:y=0:w=40:h=40:color=yellow:t=fill", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1", "-map", "0:v:0", "-map", "1:a:0", "-c:v", "mpeg4", "-threads", "1", "-c:a", "aac", "-shortest", str(path)])
    fixture = _verified(path, "landscape CFR video with audio", ffmpeg, ffprobe, video=True, audio=True)
    v = fixture.metadata.video_streams[0]
    assert (v.width, v.height) == (160, 90) and v.frame_rate is not None and v.frame_rate.numerator == 12
    return fixture


def portrait_fractional(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, "portrait-fractional.mp4")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "testsrc2=size=90x160:rate=30000/1001:duration=1", "-an", "-c:v", "mpeg4", "-threads", "1", "-video_track_timescale", "30000", str(path)])
    fixture = _verified(path, "portrait fractional-rate video", ffmpeg, ffprobe, video=True, audio=False)
    v = fixture.metadata.video_streams[0]
    assert (v.width, v.height) == (90, 160) and v.frame_rate is not None
    return fixture


def video_only(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, "video-only.mp4")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=blue:s=96x64:r=10:d=0.5", "-an", "-c:v", "mpeg4", "-threads", "1", str(path)])
    return _verified(path, "video-only", ffmpeg, ffprobe, video=True, audio=False)


def audio_only(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"aac"})
    path = _output(directory, "audio-only.m4a")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:duration=0.4", "-vn", "-c:a", "aac", str(path)])
    return _verified(path, "audio-only", ffmpeg, ffprobe, video=False, audio=True)


def short_video(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, "short-video.mp4")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=green:s=64x64:r=10:d=0.2", "-an", "-c:v", "mpeg4", "-threads", "1", str(path)])
    return _verified(path, "short-duration video", ffmpeg, ffprobe, video=True, audio=False)


def attached_artwork(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"libmp3lame", "mjpeg"})
    path = _output(directory, "artwork.mp3")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.4", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.4", "-map", "1:a:0", "-map", "0:v:0", "-c:a", "libmp3lame", "-c:v", "mjpeg", "-disposition:v:0", "attached_pic", "-shortest", str(path)])
    fixture = _verified(path, "audio with attached artwork", ffmpeg, ffprobe, video=True, audio=True)
    assert any(stream.is_attached_picture for stream in fixture.metadata.video_streams)
    return fixture



def video_shorter_than_audio(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4", "aac"})
    path = _output(directory, "video-shorter-than-audio.mp4")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=blue:s=96x64:r=10:d=0.3", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.8", "-map", "0:v:0", "-map", "1:a:0", "-c:v", "mpeg4", "-threads", "1", "-c:a", "aac", str(path)])
    return _verified(path, "video shorter than audio", ffmpeg, ffprobe, video=True, audio=True)


def equivalent_container(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo, extension: str) -> SyntheticMedia:
    if extension not in {"mp4", "mkv"}:
        raise ValueError("supported fixture containers are mp4 and mkv")
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, f"equivalent.{extension}")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "color=c=blue:s=96x64:r=10:d=0.5", "-an", "-c:v", "mpeg4", "-threads", "1", str(path)])
    return _verified(path, f"equivalent {extension} video", ffmpeg, ffprobe, video=True, audio=False)


def _is_yellow_marker(rgb: tuple[int, int, int]) -> bool:
    red, green, blue = rgb
    # MPEG-4 color conversion can shift channels; require bright, balanced R/G
    # and a clearly lower blue channel to reject red and low-level noise.
    return red >= 150 and green >= 150 and blue <= 120 and abs(red - green) <= 90 and min(red, green) - blue >= 40


def _is_blue_background(rgb: tuple[int, int, int]) -> bool:
    red, green, blue = rgb
    return blue >= 140 and red <= 120 and green <= 180 and blue - red >= 40


def visual_marker_present(fixture: SyntheticMedia, ffmpeg: ToolInfo) -> bool:
    if not ffmpeg.executable_path:
        raise AssertionError("verified FFmpeg path required")
    stream = next((item for item in fixture.metadata.video_streams if not item.is_attached_picture), None)
    if stream is None or stream.width is None or stream.height is None:
        raise AssertionError("visual marker inspection requires validated dimensions")
    width, height = stream.width, stream.height
    if (width, height) != (160, 90):
        raise AssertionError("visual marker inspection supports only the 160x90 landscape fixture")
    with _temporary_probe_dir(fixture, "autocut-marker-video-") as temp_name:
        raw_path = _output(Path(temp_name), "frame.rgb")
        _run(ffmpeg, ["-i", str(fixture.path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-n", str(raw_path)], timeout=10.0)
        raw = raw_path.read_bytes()
        if len(raw) != width * height * 3:
            raise AssertionError(f"marker decode returned {len(raw)} bytes; expected {width * height * 3}")
        def pixel(x: int, y: int) -> tuple[int, int, int]:
            offset = (y * width + x) * 3
            return tuple(raw[offset:offset + 3])  # type: ignore[return-value]
        return _is_yellow_marker(pixel(10, 10)) and _is_blue_background(pixel(70, 70))


def audio_marker_frequency_hz(fixture: SyntheticMedia, ffmpeg: ToolInfo) -> float:
    if not ffmpeg.executable_path:
        raise AssertionError("verified FFmpeg path required")
    if not fixture.metadata.audio_streams:
        raise AssertionError("audio marker inspection requires an audio stream")
    with _temporary_probe_dir(fixture, "autocut-marker-audio-") as temp_name:
        raw_path = _output(Path(temp_name), "audio.s16le")
        _run(ffmpeg, ["-i", str(fixture.path), "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", "48000", "-n", str(raw_path)], timeout=10.0)
        import array
        samples = array.array("h")
        samples.frombytes(raw_path.read_bytes())
        crossings = sum(a <= 0 < b for a, b in pairwise(samples))
        return crossings * 48_000 / len(samples) if samples else 0.0


def invalid_media(directory: Path) -> tuple[Path, Path, Path]:
    empty = _output(directory, "empty.mp4"); _write_new(empty, b"")
    invalid = _output(directory, "invalid.mp4"); _write_new(invalid, b"not a media container")
    truncated = _output(directory, "truncated.mp4"); _write_new(truncated, b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isom")
    return empty, invalid, truncated



def positive_timestamp_video(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    """Matroska preserves a 2-second positive PTS offset on the verified host."""
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, "positive-pts.mkv")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=10:duration=0.5", "-vf", "setpts=PTS+2/TB", "-copyts", "-avoid_negative_ts", "disabled", "-an", "-c:v", "mpeg4", "-threads", "1", str(path)])
    fixture = _verified(path, "positive presentation timestamp", ffmpeg, ffprobe, video=True, audio=False)
    if not fixture.frame_pts or fixture.frame_pts[0] != Fraction(2, 1):
        raise AssertionError(f"expected first frame PTS 2/1 seconds; observed {fixture.frame_pts!r}")
    return fixture


def nonuniform_video(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    """Experimental VFR recipe; caller asserts observed PTS are nonuniform."""
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4"})
    path = _output(directory, "nonuniform.mkv")
    _run(ffmpeg, ["-n", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=10:duration=1", "-vf", "select='not(mod(n,3))',setpts='if(eq(N,0),0,if(eq(N,1),2,if(eq(N,2),5,9)))/10/TB'", "-fps_mode", "vfr", "-an", "-c:v", "mpeg4", "-threads", "1", str(path)])
    return _verified(path, "nonuniform frame intervals experiment", ffmpeg, ffprobe, video=True, audio=False)


def offset_vfr_av(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    """Video starts at two seconds, with irregular PTS and a longer audio stream."""
    encoders_or_skip(ffmpeg.executable_path or "", {"mpeg4", "aac"})
    path = _output(directory, "offset-vfr-av.mp4")
    _run(ffmpeg, [
        "-n", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=10:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
        "-filter_complex",
        "[0:v]select='not(mod(n,3))',settb=1/10000,setpts='20000+1000*if(eq(N,0),0,if(eq(N,1),2,if(eq(N,2),5,9)))'[v];[1:a]asetpts=PTS+2/TB[a]",
        "-map", "[v]", "-map", "[a]", "-copyts", "-avoid_negative_ts", "disabled",
        "-fps_mode:v", "vfr", "-c:v", "mpeg4", "-threads", "1", "-enc_time_base:v", "1:10000", "-video_track_timescale", "10000",
        "-c:a", "aac", str(path),
    ])
    return _verified(path, "offset VFR video with longer audio", ffmpeg, ffprobe, video=True, audio=True)


def temporal_markers(directory: Path, ffmpeg: ToolInfo, ffprobe: ToolInfo) -> SyntheticMedia:
    """Twelve 10-fps colors and six 200-ms stereo tones in lossless MOV."""
    import math
    import struct
    import wave

    encoders_or_skip(ffmpeg.executable_path or "", {"png", "pcm_s16le"})
    path = _output(directory, "temporal-markers.mov")
    colors = (
        (230, 30, 30), (30, 220, 30), (30, 30, 230), (230, 220, 30),
        (220, 30, 220), (30, 220, 220), (230, 110, 30), (110, 30, 230),
        (30, 110, 230), (180, 180, 180), (90, 200, 30), (200, 30, 100),
    )
    frequencies = (300, 500, 700, 900, 1100, 1300)
    with tempfile.TemporaryDirectory(prefix="temporal-input-", dir=_trusted_root(directory)) as temp:
        rgb = _output(Path(temp), "source.rgb")
        wav = _output(Path(temp), "source.wav")
        with rgb.open("xb") as output:
            for color in colors:
                output.write(bytes(color) * (80 * 48))
        with wav.open("xb") as output, wave.open(output, "wb") as audio:
            audio.setparams((2, 2, 48_000, 0, "NONE", "not compressed"))
            for frequency in frequencies:
                segment = bytearray()
                for sample in range(9_600):
                    value = round(8_000 * math.sin(2 * math.pi * frequency * sample / 48_000))
                    segment.extend(struct.pack("<hh", value, value))
                audio.writeframesraw(segment)
        _run(ffmpeg, [
            "-n", "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "80x48",
            "-framerate", "10", "-i", str(rgb), "-i", str(wav),
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "png", "-threads", "1",
            "-pix_fmt", "rgb24", "-video_track_timescale", "10000",
            "-c:a", "pcm_s16le", "-f", "mov", str(path),
        ])
    return _verified(path, "temporal color and tone markers", ffmpeg, ffprobe, video=True, audio=True)

