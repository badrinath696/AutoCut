"""Real-binary integration coverage for the public standalone trim workflow."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.media_tools.discovery import discover_tools
from app.media_tools.ffprobe import inspect_media
from app.media_tools.models import ToolInfo
from app.media_tools.process import run_process
from app.media_tools.trim import TrimEncodingConfig, TrimRequest, TrimStrategy, trim_media


@pytest.fixture(scope="module")
def real_media_tools() -> tuple[ToolInfo, ToolInfo]:
    ffmpeg, ffprobe = discover_tools(timeout_seconds=10.0)
    if not ffmpeg.available or not ffmpeg.executable_path:
        pytest.skip(f"FFmpeg is unavailable for trim integration tests: {ffmpeg.error}")
    if not ffprobe.available or not ffprobe.executable_path:
        pytest.skip(f"FFprobe is unavailable for trim integration tests: {ffprobe.error}")

    encoder_result = run_process(
        [ffmpeg.executable_path, "-hide_banner", "-encoders"],
        timeout_seconds=10.0,
    )
    assert encoder_result.exit_code == 0, encoder_result.stderr
    encoder_lines = encoder_result.stdout.splitlines()
    required_encoders = {"libx264", "aac"}
    available_encoders = {
        match.group(1)
        for line in encoder_lines
        if (match := re.search(r"\b(?:V|A|S|\.)(?:[A-Z.]{5})\s+([A-Za-z0-9_]+)\b", line))
    }
    missing = sorted(required_encoders - available_encoders)
    if missing:
        pytest.skip(f"FFmpeg lacks required integration-test encoders: {', '.join(missing)}")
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
