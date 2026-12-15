"""Bounded decoded evidence for small, trusted synthetic test fixtures."""
from __future__ import annotations

import json
import math
import struct
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

from media_fixtures import SyntheticMedia, _output, _trusted_root

from app.media_tools.ffprobe import inspect_media
from app.media_tools.models import ToolInfo
from app.media_tools.process import run_process


@dataclass(frozen=True)
class DecodeLimits:
    max_frames: int = 64
    max_pixels: int = 57_600
    max_samples_per_channel: int = 192_000
    max_decoded_bytes: int = 8 * 1024 * 1024

    def __post_init__(self) -> None:
        if any(type(n) is not int or n <= 0 for n in (
            self.max_frames, self.max_pixels, self.max_samples_per_channel,
            self.max_decoded_bytes,
        )):
            raise ValueError("decode limits must be positive integers")


@dataclass(frozen=True)
class DecodedVideo:
    width: int
    height: int
    pts: tuple[Fraction, ...]
    frames: tuple[bytes, ...]

    @property
    def intervals(self) -> tuple[Fraction, ...]:
        return tuple(b - a for a, b in pairwise(self.pts))

    def mean_rgb(self, frame: int, x: int, y: int, width: int, height: int) -> tuple[float, float, float]:
        if not (0 <= x < x + width <= self.width and 0 <= y < y + height <= self.height):
            raise ValueError("region outside frame")
        data = self.frames[frame]
        sums = [0, 0, 0]
        for row in range(y, y + height):
            for col in range(x, x + width):
                offset = (row * self.width + col) * 3
                for channel in range(3):
                    sums[channel] += data[offset + channel]
        count = width * height
        return sums[0] / count, sums[1] / count, sums[2] / count


@dataclass(frozen=True)
class DecodedAudio:
    pcm_s16le: bytes
    sample_rate: int
    channels: int
    native_sample_rate: int
    native_channels: int
    complete: bool = False

    @property
    def samples_per_channel(self) -> int:
        return len(self.pcm_s16le) // (2 * self.channels)

    @property
    def duration(self) -> Fraction:
        return Fraction(self.samples_per_channel, self.sample_rate)

    def channel_samples(self, channel: int = 0) -> tuple[int, ...]:
        if not 0 <= channel < self.channels:
            raise ValueError("invalid channel")
        return tuple(sample[0] for sample in struct.iter_unpack("<h", self.pcm_s16le))[channel::self.channels]

    def rms(self, channel: int = 0) -> float:
        samples = self.channel_samples(channel)
        return math.sqrt(sum(s * s for s in samples) / len(samples))

    def tone_hz(self, channel: int = 0, *, start_sample: int = 0,
                end_sample: int | None = None) -> float:
        """Estimate a steady tone using interpolated, hysteretic rising crossings."""
        samples = self.channel_samples(channel)
        end = len(samples) if end_sample is None else end_sample
        if not 0 <= start_sample < end <= len(samples):
            raise ValueError("invalid tone window")
        samples = samples[start_sample:end]
        # Require a negative excursion before each positive threshold crossing.
        # This ignores small quantization and codec fluctuations near zero.
        threshold = max(1.0, max(abs(s) for s in samples) * 0.1)
        armed = False
        crossings: list[float] = []
        for i in range(1, len(samples)):
            before, after = samples[i - 1], samples[i]
            if before <= -threshold:
                armed = True
            if armed and before < threshold <= after:
                crossings.append(i - 1 + (threshold - before) / (after - before))
                armed = False
        if len(crossings) < 3:
            raise ValueError("insufficient tone crossings")
        return (len(crossings) - 1) * self.sample_rate / (crossings[-1] - crossings[0])


def _tool(tool: ToolInfo, name: str) -> str:
    if not tool.available or not tool.version or tool.name != name or not tool.executable_path:
        raise AssertionError(f"verified {name} required")
    return tool.executable_path


def _invoke(args: list[str]) -> str:
    result = run_process(args, timeout_seconds=10.0)
    if result.exit_code != 0 or result.stderr.strip():
        raise AssertionError(f"decoded evidence command failed ({result.exit_code}): {result.stderr}")
    return result.stdout


def _frame_evidence(text: str, time_base: Fraction, width: int, height: int, limit: int) -> tuple[Fraction, ...]:
    try:
        data: Any = json.loads(text)
        frames = data["frames"]
        if not isinstance(frames, list) or not 0 < len(frames) <= limit:
            raise ValueError("missing frames or frame limit exceeded")
        pts = []
        for frame in frames:
            tick = frame["pts"]
            if isinstance(tick, bool) or not isinstance(tick, (int, str)) or str(int(tick)) != str(tick):
                raise ValueError("invalid presentation timestamp")
            if frame["width"] != width or frame["height"] != height:
                raise ValueError("frame dimensions changed")
            pts.append(int(tick) * time_base)
        if any(b <= a for a, b in pairwise(pts)):
            raise ValueError("presentation timestamps are not strictly increasing")
        return tuple(pts)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise AssertionError(f"invalid decoded frame evidence: {exc}") from exc


def _read_binary(path: Path, max_bytes: int, unit_bytes: int) -> bytes:
    if not path.is_file():
        raise AssertionError("decoder did not produce a file")
    size = path.stat().st_size
    if not 0 < size <= max_bytes or size % unit_bytes:
        raise AssertionError(f"invalid decoded buffer size {size} (limit {max_bytes}, unit {unit_bytes})")
    with path.open("rb") as source:
        data = source.read(max_bytes + 1)
    if len(data) != size:
        raise AssertionError("decoded buffer changed while reading")
    return data


def _probe_video_pts(path: Path, ffprobe: str, time_base: Fraction,
                     width: int, height: int, capacity: int) -> tuple[Fraction, ...]:
    """Bound FFprobe input to capacity packets and reserve one output frame for detection.

    Packet count is a conservative inspection bound for these synthetic streams.
    The subprocess also has a time limit and a bounded text capture. This does
    not bound the decoder's internal work per packet.
    """
    if capacity < 2:
        raise AssertionError("video frame limit leaves no room for a sentinel")
    text = _invoke([ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-read_intervals", f"%+#{capacity}", "-show_packets", "-show_frames",
                    "-show_entries", "packet=stream_index:frame=pts,width,height",
                    "-of", "json", str(path)])
    try:
        entries = json.loads(text)["packets_and_frames"]
        if not isinstance(entries, list):
            raise TypeError("invalid packet/frame listing")
        packets = [entry for entry in entries if entry["type"] == "packet"]
        frames = [entry for entry in entries if entry["type"] == "frame"]
        if len(packets) + len(frames) != len(entries) or not packets:
            raise ValueError("invalid packet/frame listing")
        if len(packets) >= capacity:
            raise ValueError("frame limit reached during packet inspection")
    except (KeyError, TypeError, ValueError) as exc:
        raise AssertionError(f"invalid decoded frame evidence: {exc}") from exc
    return _frame_evidence(json.dumps({"frames": frames}), time_base, width, height, capacity - 1)


def decode_video(fixture: SyntheticMedia, ffmpeg: ToolInfo, ffprobe: ToolInfo,
                 limits: DecodeLimits = DecodeLimits()) -> DecodedVideo:
    """Decode the first video stream to native-size RGB and verify every PTS."""
    ffmpeg_path, ffprobe_path = _tool(ffmpeg, "ffmpeg"), _tool(ffprobe, "ffprobe")
    metadata = inspect_media(fixture.path, tool_info=ffprobe, timeout_seconds=10.0)
    if not metadata.video_streams or metadata.video_streams[0].is_attached_picture:
        raise AssertionError("requested video stream missing")
    stream = metadata.video_streams[0]
    width, height = stream.width, stream.height
    if width is None or height is None or width * height > limits.max_pixels:
        raise AssertionError("invalid or excessive video dimensions")
    frame_bytes = width * height * 3
    if frame_bytes > limits.max_decoded_bytes:
        raise AssertionError("video exceeds decoded byte limit")
    capacity = min(limits.max_frames, limits.max_decoded_bytes // frame_bytes)
    pts = _probe_video_pts(fixture.path, ffprobe_path,
                           Fraction(stream.time_base.numerator, stream.time_base.denominator),
                           width, height, capacity)
    if not pts or len(pts) >= capacity:
        raise AssertionError("video frame limit leaves no room for a sentinel")
    root = _trusted_root(fixture.path.parent)
    with tempfile.TemporaryDirectory(prefix="decoded-video-", dir=root) as directory:
        output = _output(Path(directory), "frames.rgb")
        # Fixed dimensions bound the raw output even if a decoder changes size mid-stream.
        _invoke([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-xerror", "-noautorotate",
                 "-i", str(fixture.path), "-map", "0:v:0", "-an", "-vf", f"scale={width}:{height}",
                 "-fps_mode", "passthrough", "-frames:v", str(len(pts) + 1), "-pix_fmt", "rgb24",
                 "-f", "rawvideo", "-n", str(output)])
        raw = _read_binary(output, (len(pts) + 1) * frame_bytes, frame_bytes)
    if len(raw) != len(pts) * frame_bytes:
        raise AssertionError("decoded frame count disagrees with timestamp evidence")
    frames = tuple(raw[i:i + frame_bytes] for i in range(0, len(raw), frame_bytes))
    return DecodedVideo(width, height, pts, frames)


def decode_audio(fixture: SyntheticMedia, ffmpeg: ToolInfo, ffprobe: ToolInfo,
                 limits: DecodeLimits = DecodeLimits(), *, analysis_rate: int | None = None,
                 analysis_channels: int | None = None,
                 expected_samples: int | tuple[int, int] | None = None,
                 analysis_samples: int | None = None) -> DecodedAudio:
    """Decode PCM within a strict byte ceiling, reserving one sample frame as a sentinel.

    Expected counts are inclusive, per channel, at the output rate. Supply
    independent fixture expectations to establish completeness. Explicitly
    limited analysis and decoding without an expectation never claim completeness.
    """
    ffmpeg_path = _tool(ffmpeg, "ffmpeg")
    _tool(ffprobe, "ffprobe")
    metadata = inspect_media(fixture.path, tool_info=ffprobe, timeout_seconds=10.0)
    if not metadata.audio_streams:
        raise AssertionError("requested audio stream missing")
    stream = metadata.audio_streams[0]
    rate, channels = stream.sample_rate_hz, stream.channels
    if rate is None or channels is None:
        raise AssertionError("native audio rate and channels required")
    if analysis_rate is not None and (type(analysis_rate) is not int or analysis_rate <= 0):
        raise ValueError("analysis rate must be a positive integer")
    if analysis_channels is not None and (type(analysis_channels) is not int or analysis_channels not in (1, 2)):
        raise ValueError("analysis channels must be one or two")
    output_rate = rate if analysis_rate is None else analysis_rate
    output_channels = channels if analysis_channels is None else analysis_channels
    unit = 2 * output_channels
    limit = min(limits.max_samples_per_channel, limits.max_decoded_bytes // unit)
    if limit < 2:
        raise AssertionError("audio exceeds decoded byte limit")
    if expected_samples is not None:
        bounds = (expected_samples, expected_samples) if type(expected_samples) is int else expected_samples
        if (not isinstance(bounds, tuple) or len(bounds) != 2
                or any(type(n) is not int or n <= 0 for n in bounds) or bounds[0] > bounds[1]):
            raise ValueError("expected samples must be a positive count or inclusive range")
    else:
        bounds = None
    if analysis_samples is not None and (type(analysis_samples) is not int
            or not 0 < analysis_samples < limit or bounds is not None):
        raise ValueError("limited analysis requires a positive count below capacity and no expectation")
    # At most one sample frame beyond the expected upper bound is emitted.
    # It must also fit inside the strict byte and sample ceilings.
    output_limit = min(limit, bounds[1] + 1) if bounds is not None else limit
    if analysis_samples is not None:
        output_limit = analysis_samples
    filters = f"aresample={output_rate},atrim=end_sample={output_limit}"
    root = _trusted_root(fixture.path.parent)
    with tempfile.TemporaryDirectory(prefix="decoded-audio-", dir=root) as directory:
        output = _output(Path(directory), "samples.s16le")
        _invoke([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(fixture.path),
                 "-map", "0:a:0", "-vn", "-af", filters, "-ar", str(output_rate),
                 "-ac", str(output_channels), "-c:a", "pcm_s16le", "-f", "s16le", "-n", str(output)])
        raw = _read_binary(output, output_limit * unit, unit)
    count = len(raw) // unit
    if analysis_samples is not None:
        if count != analysis_samples:
            raise AssertionError("limited audio output is shorter than requested")
    else:
        if count >= limit:
            raise AssertionError("audio sample or byte limit reached")
        if bounds is not None and not bounds[0] <= count <= bounds[1]:
            raise AssertionError(f"audio sample count {count} outside expected range {bounds}")
    return DecodedAudio(raw, output_rate, output_channels, rate, channels,
                        complete=bounds is not None and analysis_samples is None)
