from __future__ import annotations

import json
import math
import struct
from fractions import Fraction
from pathlib import Path

import decoded_media as decoded
import media_fixtures as fixtures
import pytest

from app.media_tools.models import ProcessResult, ToolInfo


@pytest.fixture(scope="module")
def tools() -> tuple[ToolInfo, ToolInfo]:
    return fixtures.verified_media_tools()


def assert_marker(video: decoded.DecodedVideo) -> None:
    red, green, blue = video.mean_rgb(0, 8, 8, 8, 8)
    assert red > 150 and green > 150 and blue < 120
    red, green, blue = video.mean_rgb(0, 70, 70, 8, 8)
    assert blue > 140 and red < 120 and green < 180


def assert_tone(audio: decoded.DecodedAudio, expected: int, *, channel: int = 0,
                start_sample: int = 0, end_sample: int | None = None) -> None:
    assert abs(audio.tone_hz(channel, start_sample=start_sample, end_sample=end_sample) - expected) < 2


def test_landscape_decoded_markers(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    fixture = fixtures.landscape_av(tmp_path, *tools)
    video = decoded.decode_video(fixture, *tools)
    audio = decoded.decode_audio(fixture, *tools, expected_samples=(48_000, 49_023))
    assert (video.width, video.height, len(video.frames)) == (160, 90, 12)
    assert video.pts == tuple(Fraction(i, 12) for i in range(12))
    assert video.intervals == (Fraction(1, 12),) * 11
    assert_marker(video)
    assert (audio.native_sample_rate, audio.native_channels) == (48_000, 1)
    assert (audio.sample_rate, audio.channels) == (48_000, 1)
    # AAC may retain up to one final 1024-sample frame of padding.
    assert 48_000 <= audio.samples_per_channel < 48_000 + 1024
    assert audio.duration == Fraction(audio.samples_per_channel, 48_000)
    assert audio.rms() > 100
    assert_tone(audio, 880)
    with pytest.raises(AssertionError):
        assert_tone(audio, 440)


def test_portrait_fractional_decoded_timestamps(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    video = decoded.decode_video(fixtures.portrait_fractional(tmp_path, *tools), *tools)
    assert (video.width, video.height, len(video.frames)) == (90, 160, 30)
    assert video.pts == tuple(Fraction(i * 1001, 30_000) for i in range(30))


def test_positive_decoded_timestamps(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    video = decoded.decode_video(fixtures.positive_timestamp_video(tmp_path, *tools), *tools)
    assert len(video.frames) == 5
    assert video.pts == tuple(Fraction(2) + Fraction(i, 10) for i in range(5))


def test_nonuniform_decoded_timestamps(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    video = decoded.decode_video(fixtures.nonuniform_video(tmp_path, *tools), *tools)
    assert len(video.frames) == 4
    assert video.pts == (Fraction(0), Fraction(1, 5), Fraction(1, 2), Fraction(9, 10))
    assert video.intervals == (Fraction(1, 5), Fraction(3, 10), Fraction(2, 5))


def test_video_only_and_wrong_marker(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    fixture = fixtures.video_only(tmp_path, *tools)
    video = decoded.decode_video(fixture, *tools)
    assert (video.width, video.height, len(video.frames)) == (96, 64, 5)
    assert video.pts == tuple(Fraction(i, 10) for i in range(5))
    with pytest.raises(AssertionError):
        assert_marker(video)
    with pytest.raises(AssertionError, match="audio stream missing"):
        decoded.decode_audio(fixture, *tools)


def test_audio_only_and_explicit_analysis_conversion(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    fixture = fixtures.audio_only(tmp_path, *tools)
    audio = decoded.decode_audio(fixture, *tools, expected_samples=(19_200, 20_223))
    assert (audio.native_sample_rate, audio.native_channels) == (48_000, 1)
    assert 19_200 <= audio.samples_per_channel < 19_200 + 1024
    # The source recipe is 400 ms. Exclude 50 ms at each end for AAC
    # priming/padding and transient artifacts, at either analysis rate.
    assert_tone(audio, 660, start_sample=48_000 // 20, end_sample=48_000 * 7 // 20)
    converted = decoded.decode_audio(fixture, *tools, analysis_rate=24_000, analysis_channels=2,
                                     expected_samples=(9_600, 10_111))
    assert (converted.native_sample_rate, converted.native_channels) == (48_000, 1)
    assert (converted.sample_rate, converted.channels) == (24_000, 2)
    for channel in (0, 1):
        assert_tone(converted, 660, channel=channel,
                    start_sample=24_000 // 20, end_sample=24_000 * 7 // 20)
    with pytest.raises(AssertionError, match="video stream missing"):
        decoded.decode_video(fixture, *tools)


def _synthetic_tone(frequency: int, *, noisy_edges: bool = False) -> decoded.DecodedAudio:
    rate = 48_000
    samples = []
    for i in range(rate * 2 // 5):
        if noisy_edges and (i < rate // 20 or i >= rate * 7 // 20):
            value = 1 if i % 2 else -1
        else:
            value = round(8_000 * math.sin(2 * math.pi * frequency * i / rate))
        samples.append(value)
    pcm = b"".join(struct.pack("<h", value) for value in samples)
    return decoded.DecodedAudio(pcm, rate, 1, rate, 1, complete=True)


@pytest.mark.parametrize("noisy_edges", [False, True])
def test_tone_measurement_uses_independent_interior(noisy_edges: bool) -> None:
    audio = _synthetic_tone(660, noisy_edges=noisy_edges)
    assert_tone(audio, 660, start_sample=2_400, end_sample=16_800)
    assert_tone(audio, 660)  # Hysteresis also ignores the low-amplitude edges.


def test_incorrect_interior_tone_is_rejected() -> None:
    audio = _synthetic_tone(440, noisy_edges=True)
    with pytest.raises(AssertionError):
        assert_tone(audio, 660, start_sample=2_400, end_sample=16_800)


def test_insufficient_tone_evidence_is_rejected() -> None:
    audio = decoded.DecodedAudio(bytes(960), 48_000, 1, 48_000, 1)
    with pytest.raises(ValueError, match="insufficient tone"):
        audio.tone_hz()
    with pytest.raises(ValueError, match="insufficient tone"):
        _synthetic_tone(660).tone_hz(start_sample=2400, end_sample=2450)


@pytest.mark.parametrize("text", [
    "{}", '{"frames": []}', '{"frames": [{"width": 2, "height": 2}]}',
    '{"frames": [{"pts": "N/A", "width": 2, "height": 2}]}',
    '{"frames": [{"pts": 1.5, "width": 2, "height": 2}]}',
    '{"frames": [{"pts": 1, "width": 3, "height": 2}]}',
    '{"frames": [{"pts": 1, "width": 2, "height": 2}, {"pts": 1, "width": 2, "height": 2}]}',
    "not json",
])
def test_invalid_timestamp_evidence_rejected(text: str) -> None:
    with pytest.raises(AssertionError, match="invalid decoded frame evidence"):
        decoded._frame_evidence(text, Fraction(1, 1000), 2, 2, 4)


@pytest.mark.parametrize("data,limit,unit", [(b"", 8, 2), (b"abc", 8, 2), (b"abcd", 2, 2)])
def test_invalid_binary_buffers_rejected(tmp_path: Path, data: bytes, limit: int, unit: int) -> None:
    path = tmp_path / "buffer.bin"
    path.write_bytes(data)
    with pytest.raises(AssertionError, match="invalid decoded buffer size"):
        decoded._read_binary(path, limit, unit)


def test_limits_reject_incomplete_decode(tmp_path: Path, tools: tuple[ToolInfo, ToolInfo]) -> None:
    fixture = fixtures.landscape_av(tmp_path, *tools)
    with pytest.raises(AssertionError, match="frame limit"):
        decoded.decode_video(fixture, *tools, decoded.DecodeLimits(max_frames=2))
    with pytest.raises(AssertionError, match="limit reached"):
        decoded.decode_audio(fixture, *tools, decoded.DecodeLimits(max_samples_per_channel=100))
    with pytest.raises(AssertionError, match="dimensions"):
        decoded.decode_video(fixture, *tools, decoded.DecodeLimits(max_pixels=10))
    assert not list(tmp_path.glob("decoded-*"))


def test_nonzero_decoder_exit_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def failure(*args: object, **kwargs: object) -> ProcessResult:
        return ProcessResult(command=("ffmpeg",), exit_code=1, stdout="", stderr="bad decode", duration_seconds=0)
    monkeypatch.setattr(decoded, "run_process", failure)
    with pytest.raises(AssertionError, match="bad decode"):
        decoded._invoke(["ffmpeg"])


def test_decoder_error_diagnostic_rejected_even_with_zero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    def failure(*args: object, **kwargs: object) -> ProcessResult:
        return ProcessResult(command=("ffprobe",), exit_code=0, stdout="{}", stderr="decode error", duration_seconds=0)
    monkeypatch.setattr(decoded, "run_process", failure)
    with pytest.raises(AssertionError, match="decode error"):
        decoded._invoke(["ffprobe"])


def test_frame_count_mismatch_cleans_temporary_output(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = fixtures.landscape_av(tmp_path, *tools)

    def incomplete(args: list[str]) -> str:
        if args[0] == tools[1].executable_path:
            return ('{"packets_and_frames":[{"type":"packet","stream_index":0},'
                    '{"type":"frame","pts":0,"width":160,"height":90},'
                    '{"type":"packet","stream_index":0},'
                    '{"type":"frame","pts":1024,"width":160,"height":90}]}')
        Path(args[-1]).write_bytes(bytes(160 * 90 * 3))
        return ""

    monkeypatch.setattr(decoded, "_invoke", incomplete)
    with pytest.raises(AssertionError, match="frame count disagrees"):
        decoded.decode_video(fixture, *tools)
    assert not list(tmp_path.glob("decoded-video-*"))


@pytest.mark.parametrize("value", [0, -1, True])
def test_invalid_limits_rejected(value: int) -> None:
    with pytest.raises(ValueError, match="positive integers"):
        decoded.DecodeLimits(max_frames=value)


def test_video_probe_and_decode_respect_frame_and_byte_limits(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = fixtures.landscape_av(tmp_path, *tools)
    invoke = decoded._invoke
    probes: list[tuple[str, int, int]] = []
    outputs: list[int] = []

    def observe(args: list[str]) -> str:
        result = invoke(args)
        if "-read_intervals" in args:
            entries = json.loads(result)["packets_and_frames"]
            probes.append((args[args.index("-read_intervals") + 1],
                           sum(e["type"] == "packet" for e in entries),
                           sum(e["type"] == "frame" for e in entries)))
        if "-frames:v" in args:
            outputs.append(Path(args[-1]).stat().st_size)
        return result

    monkeypatch.setattr(decoded, "_invoke", observe)
    # One RGB frame is 43,200 bytes. A sentinel must fit inside the limit.
    for limits in (decoded.DecodeLimits(max_frames=1),
                   decoded.DecodeLimits(max_decoded_bytes=43_200)):
        with pytest.raises(AssertionError, match="sentinel"):
            decoded.decode_video(fixture, *tools, limits)
    assert probes == [] and outputs == []

    with pytest.raises(AssertionError, match="frame limit"):
        decoded.decode_video(fixture, *tools, decoded.DecodeLimits(max_frames=2))
    assert probes == [("%+#2", 2, 2)]
    assert outputs == []
    assert not list(tmp_path.glob("decoded-*"))


def test_video_timestamp_disagreement_stays_inside_byte_ceiling(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = fixtures.landscape_av(tmp_path, *tools)
    invoke = decoded._invoke
    outputs: list[int] = []

    def observe(args: list[str]) -> str:
        result = invoke(args)
        if "-frames:v" in args:
            outputs.append(Path(args[-1]).stat().st_size)
        return result

    monkeypatch.setattr(decoded, "_probe_video_pts", lambda *args: (Fraction(0),))
    monkeypatch.setattr(decoded, "_invoke", observe)
    with pytest.raises(AssertionError, match="frame count disagrees"):
        decoded.decode_video(fixture, *tools, decoded.DecodeLimits(max_decoded_bytes=86_400))
    assert outputs == [86_400]
    assert not list(tmp_path.glob("decoded-*"))


@pytest.mark.parametrize("channels", [1, 2])
def test_audio_byte_limit_includes_sentinel(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch,
    channels: int,
) -> None:
    fixture = fixtures.temporal_markers(tmp_path, *tools)
    invoke = decoded._invoke
    outputs: list[int] = []

    def observe(args: list[str]) -> str:
        result = invoke(args)
        if "-af" in args:
            outputs.append(Path(args[-1]).stat().st_size)
        return result

    monkeypatch.setattr(decoded, "_invoke", observe)
    with pytest.raises(AssertionError, match="limit reached"):
        decoded.decode_audio(fixture, *tools, decoded.DecodeLimits(max_decoded_bytes=200),
                             analysis_channels=channels)
    # The sentinel is inside the byte ceiling for mono and stereo s16.
    assert outputs == [200]
    assert not list(tmp_path.glob("decoded-*"))


def test_successful_truncated_audio_is_not_complete(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = fixtures.temporal_markers(tmp_path, *tools)
    invoke = decoded._invoke
    outputs: list[int] = []

    def truncate(args: list[str]) -> str:
        if "-af" in args:
            args = args.copy()
            args[args.index("-af") + 1] = "aresample=48000,atrim=end_sample=100"
        result = invoke(args)
        if "-af" in args:
            outputs.append(Path(args[-1]).stat().st_size)
        return result

    monkeypatch.setattr(decoded, "_invoke", truncate)
    with pytest.raises(AssertionError, match="audio sample count 100 outside expected range"):
        decoded.decode_audio(fixture, *tools, expected_samples=57_600)
    assert outputs == [400]
    assert not list(tmp_path.glob("decoded-*"))


def test_audio_completeness_and_limited_analysis_are_distinct(
    tmp_path: Path, tools: tuple[ToolInfo, ToolInfo], monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = fixtures.temporal_markers(tmp_path, *tools)
    assert decoded.decode_audio(fixture, *tools, expected_samples=57_600).complete
    assert not decoded.decode_audio(fixture, *tools).complete
    limited = decoded.decode_audio(fixture, *tools, analysis_samples=100)
    assert limited.samples_per_channel == 100 and not limited.complete
    invoke = decoded._invoke
    outputs: list[int] = []

    def observe(args: list[str]) -> str:
        result = invoke(args)
        if "-af" in args:
            outputs.append(Path(args[-1]).stat().st_size)
        return result

    monkeypatch.setattr(decoded, "_invoke", observe)
    with pytest.raises(AssertionError, match="audio sample count 201 outside expected range"):
        decoded.decode_audio(fixture, *tools, expected_samples=(100, 200))
    assert outputs == [804]  # 200 stereo sample frames and one sentinel.
    with pytest.raises(ValueError, match="limited analysis"):
        decoded.decode_audio(fixture, *tools, expected_samples=57_600, analysis_samples=100)
