"""Real-binary integration coverage for the public standalone trim workflow."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import decoded_media as decoded
import media_fixtures as fixtures
import pytest
from media_tool_capabilities import encoders_or_skip, media_tool_or_skip

from app.media_tools.ffprobe import inspect_media
from app.media_tools.models import ToolInfo
from app.media_tools.process import run_process
from app.media_tools.trim import (
    TrimEncodingConfig,
    TrimRequest,
    TrimStrategy,
    trim_media,
)


@pytest.fixture(scope="module")
def real_media_tools() -> tuple[ToolInfo, ToolInfo]:
    ffmpeg = media_tool_or_skip("ffmpeg")
    ffprobe = media_tool_or_skip("ffprobe")
    assert ffmpeg.executable_path is not None
    encoders_or_skip(ffmpeg.executable_path, {"libx264", "aac", "pcm_s16le"})
    return ffmpeg, ffprobe


def _generate_audio_video_source(ffmpeg: ToolInfo, path: Path) -> None:
    result = run_process(
        [
            ffmpeg.executable_path or "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x90:rate=12:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "1",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            str(path),
        ],
        timeout_seconds=30.0,
    )
    assert result.exit_code == 0, result.stderr


def _generate_video_only_source(ffmpeg: ToolInfo, path: Path) -> None:
    result = run_process(
        [
            ffmpeg.executable_path or "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x90:rate=12:duration=2",
            "-map",
            "0:v:0",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "1",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        timeout_seconds=30.0,
    )
    assert result.exit_code == 0, result.stderr


def _encoding(*, include_audio: bool) -> TrimEncodingConfig:
    return TrimEncodingConfig(
        container_format="mp4",
        video_codec="libx264",
        audio_codec="aac" if include_audio else None,
        video_encoder_options=("-preset", "ultrafast", "-threads", "1"),
        audio_encoder_options=("-threads", "1") if include_audio else (),
        video_codec_supported_by_container=True,
        audio_codec_supported_by_container=include_audio,
        preserves_dimensions=True,
        preserves_vfr=True,
        preserves_audio_sample_rate=include_audio,
        preserves_audio_channel_layout=include_audio,
    )


def _trim_request(source: Path, destination: Path, *, include_audio: bool) -> TrimRequest:
    return TrimRequest(
        source_path=source,
        output_path=destination,
        start_time_us=250_000,
        end_time_us=1_250_000,
        strategy=TrimStrategy.REENCODE,
        include_audio=include_audio,
    )


def _assert_successful_output(result, source: Path, destination: Path, ffmpeg: ToolInfo) -> None:
    assert result.output_path == destination.resolve()
    assert result.output_path.is_file()
    assert result.output_metadata.size_bytes > 0
    assert result.execution.exit_code == 0
    assert Path(result.execution.command[0]) == Path(ffmpeg.executable_path or "")
    assert result.quality_report.passed
    assert result.quality_report.checks
    assert source.exists()
    assert not list(destination.parent.glob("autocut-trim-*"))


def test_real_trim_audio_video_source_and_qc(tmp_path: Path, real_media_tools: tuple[ToolInfo, ToolInfo]) -> None:
    ffmpeg, ffprobe = real_media_tools
    source = tmp_path / "source audio video.mp4"
    destination = tmp_path / "trimmed audio video.mp4"
    _generate_audio_video_source(ffmpeg, source)
    source_before = source.read_bytes()
    source_metadata = inspect_media(source, tool_info=ffprobe)
    assert len(source_metadata.video_streams) == 1
    assert len(source_metadata.audio_streams) == 1

    result = trim_media(
        _trim_request(source, destination, include_audio=True),
        _encoding(include_audio=True),
        ffmpeg_path=ffmpeg.executable_path,
        ffprobe_path=ffprobe.executable_path,
        timeout_seconds=60.0,
    )

    _assert_successful_output(result, source, destination, ffmpeg)
    output = inspect_media(destination, tool_info=ffprobe)
    assert len(output.video_streams) == 1
    assert len(output.audio_streams) == 1
    assert output.other_streams == []
    assert output.video_streams[0].codec_name == "h264"
    assert (output.video_streams[0].width, output.video_streams[0].height) == (160, 90)
    assert output.audio_streams[0].codec_name == "aac"
    assert output.audio_streams[0].sample_rate_hz == 48_000
    assert output.audio_streams[0].channels == 2
    assert source.read_bytes() == source_before


def test_real_trim_video_only_source_does_not_add_audio(
    tmp_path: Path,
    real_media_tools: tuple[ToolInfo, ToolInfo],
) -> None:
    ffmpeg, ffprobe = real_media_tools
    source = tmp_path / "source video only.mp4"
    destination = tmp_path / "trimmed video only.mp4"
    _generate_video_only_source(ffmpeg, source)
    source_metadata = inspect_media(source, tool_info=ffprobe)
    assert len(source_metadata.video_streams) == 1
    assert source_metadata.audio_streams == []

    result = trim_media(
        _trim_request(source, destination, include_audio=False),
        _encoding(include_audio=False),
        ffmpeg_path=ffmpeg.executable_path,
        ffprobe_path=ffprobe.executable_path,
        timeout_seconds=60.0,
    )

    _assert_successful_output(result, source, destination, ffmpeg)
    output = inspect_media(destination, tool_info=ffprobe)
    assert len(output.video_streams) == 1
    assert output.audio_streams == []
    assert output.other_streams == []
    assert output.video_streams[0].codec_name == "h264"
    assert (output.video_streams[0].width, output.video_streams[0].height) == (160, 90)


# Independent specification of the source markers, in presentation order.
COLORS = (
    (230, 30, 30), (30, 220, 30), (30, 30, 230), (230, 220, 30),
    (220, 30, 220), (30, 220, 220), (230, 110, 30), (110, 30, 230),
    (30, 110, 230), (180, 180, 180), (90, 200, 30), (200, 30, 100),
)


@pytest.fixture(scope="module")
def tools() -> tuple[ToolInfo, ToolInfo]:
    ffmpeg, ffprobe = fixtures.verified_media_tools()
    encoders_or_skip(ffmpeg.executable_path or "", {"png", "pcm_s16le"})
    return ffmpeg, ffprobe


def _profile(audio_codec: str | None) -> TrimEncodingConfig:
    return TrimEncodingConfig(
        container_format="mov", video_codec="png", audio_codec=audio_codec,
        video_encoder_options=("-threads", "1"), audio_encoder_options=(),
        video_codec_supported_by_container=True,
        audio_codec_supported_by_container=audio_codec is not None,
        preserves_dimensions=True, preserves_vfr=True,
        preserves_audio_sample_rate=audio_codec is not None,
        preserves_audio_channel_layout=audio_codec is not None,
    )


def _as_fixture(path: Path, tools: tuple[ToolInfo, ToolInfo]) -> fixtures.SyntheticMedia:
    return fixtures.SyntheticMedia(path, inspect_media(path, tool_info=tools[1], timeout_seconds=10))


def _trim(source: Path, output: Path, tools: tuple[ToolInfo, ToolInfo],
          start: int, end: int, audio_codec: str | None) -> fixtures.SyntheticMedia:
    result = trim_media(
        TrimRequest(source_path=source, output_path=output, start_time_us=start,
                    end_time_us=end, include_audio=audio_codec is not None),
        _profile(audio_codec), ffmpeg_path=tools[0].executable_path,
        ffprobe_path=tools[1].executable_path, timeout_seconds=30,
    )
    assert result.quality_report.passed
    return _as_fixture(result.output_path, tools)


def _colors(video: decoded.DecodedVideo, expected: tuple[tuple[int, int, int], ...]) -> None:
    assert len(video.frames) == len(expected)
    for i, color in enumerate(expected):
        actual = video.mean_rgb(i, 10, 10, 8, 8)
        assert max(abs(a - b) for a, b in zip(actual, color, strict=True)) <= 3, (i, actual, color)


def _pts(video: decoded.DecodedVideo, expected: tuple[Fraction, ...]) -> None:
    assert video.pts == expected


def _tone_window(audio: decoded.DecodedAudio, start: Fraction, end: Fraction, frequency: int) -> None:
    first, last = start * audio.sample_rate, end * audio.sample_rate
    assert first.denominator == last.denominator == 1
    assert 0 <= first < last <= audio.samples_per_channel
    unit = 2 * audio.channels
    window = replace(audio, pcm_s16le=audio.pcm_s16le[int(first) * unit:int(last) * unit])
    assert abs(window.tone_hz() - frequency) < 3


def _verify_source(source: fixtures.SyntheticMedia, tools: tuple[ToolInfo, ToolInfo]) -> None:
    video = decoded.decode_video(source, *tools)
    assert (video.width, video.height) == (80, 48)
    _pts(video, tuple(Fraction(i, 10) for i in range(12)))
    _colors(video, COLORS)
    audio = decoded.decode_audio(source, *tools, expected_samples=57_600)
    assert (audio.sample_rate, audio.channels, audio.samples_per_channel) == (48_000, 2, 57_600)
    for i, frequency in enumerate((300, 500, 700, 900, 1100, 1300)):
        _tone_window(audio, Fraction(i, 5) + Fraction(1, 20),
                     Fraction(i, 5) + Fraction(3, 20), frequency)


@pytest.mark.parametrize("start,end,indices,pts", [
    (200_000, 800_000, (2, 3, 4, 5, 6, 7), tuple(Fraction(i, 10) for i in range(6))),
    (250_000, 750_000, (3, 4, 5, 6, 7), tuple(Fraction(i, 10) + Fraction(1, 20) for i in range(5))),
])
def test_lossless_decoded_trim_boundaries(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], start: int, end: int,
    indices: tuple[int, ...], pts: tuple[Fraction, ...],
) -> None:
    source = fixtures.temporal_markers(tmp_path, *tools)
    _verify_source(source, tools)
    digest = hashlib.sha256(source.path.read_bytes()).digest()
    output = _trim(source.path, tmp_path / "trim.mov", tools, start, end, "pcm_s16le")
    video = decoded.decode_video(output, *tools)
    audio = decoded.decode_audio(output, *tools, expected_samples=(end - start) * 48_000 // 1_000_000)
    assert (video.width, video.height) == (80, 48)
    _pts(video, pts)
    _colors(video, tuple(COLORS[i] for i in indices))
    assert (audio.sample_rate, audio.channels) == (48_000, 2)
    assert audio.samples_per_channel == (end - start) * 48_000 // 1_000_000
    # Compare exact PCM against an independently sliced source sample interval.
    original = decoded.decode_audio(source, *tools, expected_samples=57_600)
    assert audio.pcm_s16le == original.pcm_s16le[start * 48_000 // 1_000_000 * 4:end * 48_000 // 1_000_000 * 4]
    origin = Fraction(start, 1_000_000)
    for left, right, frequency in ((Fraction(27, 100), Fraction(37, 100), 500),
                                   (Fraction(45, 100), Fraction(55, 100), 700),
                                   (Fraction(65, 100), Fraction(72, 100), 900)):
        _tone_window(audio, left - origin, right - origin, frequency)
    assert hashlib.sha256(source.path.read_bytes()).digest() == digest


def test_aac_trim_preserves_tone_order_and_video_only_option(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]
) -> None:
    encoders_or_skip(tools[0].executable_path or "", {"aac"})
    source = fixtures.temporal_markers(tmp_path, *tools)
    _verify_source(source, tools)
    output = _trim(source.path, tmp_path / "aac.mov", tools, 200_000, 800_000, "aac")
    video = decoded.decode_video(output, *tools)
    # AAC-LC may retain up to 1023 trailing samples after priming removal.
    audio = decoded.decode_audio(output, *tools, expected_samples=(28_800, 29_823))
    _pts(video, tuple(Fraction(i, 10) for i in range(6)))
    _colors(video, COLORS[2:8])
    assert (audio.sample_rate, audio.channels) == (48_000, 2)
    audio_stream = output.metadata.audio_streams[0]
    assert audio_stream.start_pts == 0
    # AAC-LC uses 1024-sample frames. MOV may remove priming and final padding.
    assert 28_800 <= audio.samples_per_channel < 28_800 + 1024
    for i, frequency in enumerate((500, 700, 900)):
        _tone_window(audio, Fraction(i, 5) + Fraction(1, 20),
                     Fraction(i, 5) + Fraction(3, 20), frequency)
    silent = _trim(source.path, tmp_path / "video-only.mov", tools, 200_000, 800_000, None)
    assert silent.metadata.audio_streams == []
    _colors(decoded.decode_video(silent, *tools), COLORS[2:8])


def test_offset_vfr_trim_preserves_relative_pts(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    source = fixtures.offset_vfr_av(tmp_path, *tools)
    before = decoded.decode_video(source, *tools)
    assert before.pts == (Fraction(2), Fraction(11, 5), Fraction(5, 2), Fraction(29, 10))
    output = _trim(source.path, tmp_path / "vfr.mov", tools, 100_000, 1_000_000, "pcm_s16le")
    after = decoded.decode_video(output, *tools)
    assert (after.width, after.height) == (96, 64)
    _pts(after, (Fraction(1, 10), Fraction(2, 5), Fraction(4, 5)))
    assert after.intervals == (Fraction(3, 10), Fraction(2, 5))
    assert after.frames == before.frames[1:]
    audio = decoded.decode_audio(output, *tools, expected_samples=43_200)
    assert (audio.sample_rate, audio.channels, audio.samples_per_channel) == (48_000, 1, 43_200)
    assert output.metadata.audio_streams[0].start_pts == 0
    source_audio = source.metadata.audio_streams[0]
    assert source_audio.start_pts is not None
    assert source_audio.start_pts * Fraction(
        source_audio.time_base.numerator, source_audio.time_base.denominator
    ) < Fraction(2)


def test_decoded_assertions_reject_wrong_content_and_timing(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]
) -> None:
    source = fixtures.temporal_markers(tmp_path, *tools)
    video = decoded.decode_video(source, *tools)
    audio = decoded.decode_audio(source, *tools, expected_samples=57_600)
    # Same frame count and timestamps, incorrect ordering or content.
    with pytest.raises(AssertionError):
        _colors(replace(video, frames=video.frames[::-1]), COLORS)
    with pytest.raises(AssertionError):
        _colors(replace(video, frames=(video.frames[1], *video.frames[1:])), COLORS)
    with pytest.raises(AssertionError):
        _colors(replace(video, frames=video.frames[:-1]), COLORS)
    with pytest.raises(AssertionError):
        _tone_window(audio, Fraction(1, 20), Fraction(3, 20), 500)
    with pytest.raises(AssertionError):
        _pts(replace(video, pts=tuple(reversed(video.pts))), tuple(Fraction(i, 10) for i in range(12)))
