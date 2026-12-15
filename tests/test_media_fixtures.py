from __future__ import annotations

import os
from fractions import Fraction
from pathlib import Path

import media_fixtures as fixtures
import pytest
from media_tool_capabilities import media_tool_or_skip

from app.media_tools.ffprobe import inspect_media
from app.media_tools.models import ToolInfo
from app.media_tools.process import MediaToolError, MediaToolErrorCategory


@pytest.fixture(scope="module")
def media_tools() -> tuple[ToolInfo, ToolInfo]:
    ffmpeg = media_tool_or_skip("ffmpeg")
    ffprobe = media_tool_or_skip("ffprobe")
    assert ffmpeg.executable_path and ffprobe.executable_path
    return ffmpeg, ffprobe


@pytest.mark.parametrize(
    "recipe,expected_video,expected_audio",
    [
        (fixtures.landscape_av, True, True),
        (fixtures.portrait_fractional, True, False),
        (fixtures.video_only, True, False),
        (fixtures.audio_only, False, True),
        (fixtures.short_video, True, False),
        (fixtures.attached_artwork, True, True),
    ],
)
def test_synthetic_fixture_recipe_contracts(
    tmp_path: Path,
    media_tools: tuple[ToolInfo, ToolInfo],
    recipe,
    expected_video: bool,
    expected_audio: bool,
) -> None:
    fixture = recipe(tmp_path, *media_tools)
    assert fixture.path.is_file() and fixture.path.stat().st_size > 0
    assert bool(fixture.metadata.video_streams) is expected_video
    assert bool(fixture.metadata.audio_streams) is expected_audio
    assert os.path.samefile(fixture.metadata.path, fixture.path)
    if expected_video and not any(stream.is_attached_picture for stream in fixture.metadata.video_streams):
        assert fixture.frame_pts
        assert all(right > left for left, right in zip(fixture.frame_pts, fixture.frame_pts[1:]))
    if recipe is fixtures.landscape_av:
        stream = fixture.metadata.video_streams[0]
        assert (stream.width, stream.height) == (160, 90)
        assert stream.frame_rate is not None and (stream.frame_rate.numerator, stream.frame_rate.denominator) == (12, 1)
        assert fixture.metadata.audio_streams[0].sample_rate_hz == 48_000
        assert fixtures.visual_marker_present(fixture, media_tools[0])
        assert 850 <= fixtures.audio_marker_frequency_hz(fixture, media_tools[0]) <= 910
    if recipe is fixtures.portrait_fractional:
        stream = fixture.metadata.video_streams[0]
        assert stream.width == 90 and stream.height == 160
        assert stream.frame_rate is not None and (stream.frame_rate.numerator, stream.frame_rate.denominator) == (30_000, 1_001)
    if recipe is fixtures.short_video:
        assert fixture.metadata.duration_seconds is not None
        assert fixture.metadata.duration_seconds < 0.5
    if recipe is fixtures.attached_artwork:
        assert any(stream.is_attached_picture for stream in fixture.metadata.video_streams)


def test_empty_invalid_and_truncated_files_are_created_only_in_tmp_path(tmp_path: Path) -> None:
    empty, invalid, truncated = fixtures.invalid_media(tmp_path)
    for path in (empty, invalid, truncated):
        assert os.path.samefile(path.parent, tmp_path)
        assert path.is_file()
    assert empty.stat().st_size == 0
    assert invalid.read_bytes() == b"not a media container"
    assert truncated.stat().st_size > 0


def test_truncated_fixture_metadata_behavior_is_observed_not_assumed(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]
) -> None:
    _, _, truncated = fixtures.invalid_media(tmp_path)
    ffprobe = media_tools[1]
    try:
        metadata = inspect_media(truncated, tool_info=ffprobe, timeout_seconds=10)
    except MediaToolError as error:
        assert error.category == MediaToolErrorCategory.MEDIA_REJECTED
        assert error.exit_code not in (None, 0)
        assert error.command and Path(error.command[0]) == Path(ffprobe.executable_path or "")
        assert error.stderr.strip() or error.stdout.strip()
    else:
        assert os.path.samefile(metadata.path, truncated)
        assert metadata.format_name
        assert metadata.video_streams or metadata.audio_streams or metadata.other_streams


def test_nonuniform_frame_timing_recipe_is_verified_independently(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]
) -> None:
    fixture = fixtures.nonuniform_video(tmp_path, *media_tools)
    expected_pts = (Fraction(0), Fraction(1, 5), Fraction(1, 2), Fraction(9, 10))
    expected_deltas = (Fraction(1, 5), Fraction(3, 10), Fraction(2, 5))
    assert len(fixture.frame_pts) == 4
    assert fixture.frame_pts == expected_pts
    assert tuple(right - left for left, right in zip(fixture.frame_pts, fixture.frame_pts[1:])) == expected_deltas


def test_generator_rejects_existing_destination(tmp_path: Path) -> None:
    destination = tmp_path / "landscape-av.mp4"
    destination.write_bytes(b"preserve me")
    with pytest.raises(AssertionError, match="already exists"):
        fixtures._output(tmp_path, destination.name)
    assert destination.read_bytes() == b"preserve me"


def test_generator_reports_nonzero_ffmpeg_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    ffmpeg = ToolInfo(name="ffmpeg", executable_path="ffmpeg", available=True, version="ffmpeg version test")
    class Failure:
        exit_code = 2
        stderr = "synthetic failure"
        command = ("ffmpeg", "-hide_banner")
    monkeypatch.setattr(fixtures, "run_process", lambda *args, **kwargs: Failure())
    with pytest.raises(AssertionError, match="synthetic failure"):
        fixtures._run(ffmpeg, ["-version"], timeout=1.0)


def test_fixture_process_uses_finite_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    ffmpeg = ToolInfo(name="ffmpeg", executable_path="ffmpeg", available=True, version="ffmpeg version test")
    seen: dict[str, float] = {}
    class Success:
        exit_code = 0
        stderr = ""
        command = ("ffmpeg",)
    def fake_run(command, *, timeout_seconds):
        seen["timeout"] = timeout_seconds
        return Success()
    monkeypatch.setattr(fixtures, "run_process", fake_run)
    fixtures._run(ffmpeg, ["-version"])
    assert seen["timeout"] == 20.0


def test_video_shorter_than_audio_is_observed(tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]) -> None:
    fixture = fixtures.video_shorter_than_audio(tmp_path, *media_tools)
    video_duration = fixture.metadata.video_streams[0].duration_seconds
    audio_duration = fixture.metadata.audio_streams[0].duration_seconds
    assert video_duration is not None and audio_duration is not None
    assert video_duration < audio_duration


@pytest.mark.parametrize("extension", ["mp4", "mkv"])
def test_supported_container_recipe_has_equivalent_media_properties(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo], extension: str
) -> None:
    fixture = fixtures.equivalent_container(tmp_path, *media_tools, extension)
    stream = fixture.metadata.video_streams[0]
    assert (stream.width, stream.height) == (96, 64)
    assert stream.frame_rate is not None and (stream.frame_rate.numerator, stream.frame_rate.denominator) == (10, 1)
    duration = fixture.metadata.duration_seconds
    assert duration is not None and 0.4 <= duration <= 0.7


def test_positive_timestamp_recipe_preserves_exact_offset(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]
) -> None:
    fixture = fixtures.positive_timestamp_video(tmp_path, *media_tools)
    expected_pts = (Fraction(2), Fraction(21, 10), Fraction(11, 5), Fraction(23, 10), Fraction(12, 5))
    assert len(fixture.frame_pts) == 5
    assert fixture.frame_pts == expected_pts


def test_offset_vfr_av_recipe_preserves_timing_and_streams(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]
) -> None:
    fixture = fixtures.offset_vfr_av(tmp_path, *media_tools)
    video = fixture.metadata.video_streams[0]
    audio = fixture.metadata.audio_streams[0]
    assert fixture.frame_pts == (Fraction(2), Fraction(11, 5), Fraction(5, 2), Fraction(29, 10))
    assert tuple(b - a for a, b in zip(fixture.frame_pts, fixture.frame_pts[1:])) == (
        Fraction(1, 5), Fraction(3, 10), Fraction(2, 5)
    )
    assert video.start_time_seconds_exact is not None
    assert Fraction(video.start_time_seconds_exact.numerator, video.start_time_seconds_exact.denominator) == 2
    assert audio.sample_rate_hz == 48_000
    assert video.duration_seconds_exact is not None and audio.duration_seconds_exact is not None
    assert Fraction(video.duration_seconds_exact.numerator, video.duration_seconds_exact.denominator) < Fraction(
        audio.duration_seconds_exact.numerator, audio.duration_seconds_exact.denominator
    )
    assert audio.start_pts is not None and audio.duration_ts is not None
    assert fixture.metadata.start_time_seconds_exact is not None
    assert fixture.metadata.duration_seconds_exact is not None
    audio_base = Fraction(audio.time_base.numerator, audio.time_base.denominator)
    audio_start = audio.start_pts * audio_base
    audio_end = audio_start + audio.duration_ts * audio_base
    container_start = Fraction(fixture.metadata.start_time_seconds_exact.numerator,
                               fixture.metadata.start_time_seconds_exact.denominator)
    container_end = container_start + Fraction(fixture.metadata.duration_seconds_exact.numerator,
                                                fixture.metadata.duration_seconds_exact.denominator)
    assert audio_start < Fraction(2) < Fraction(3) < audio_end
    # FFprobe reports container decimal times to microsecond precision.
    assert abs(container_start - audio_start) <= Fraction(1, 2_000_000)
    assert abs(container_end - audio_end) <= Fraction(1, 2_000_000)


@pytest.mark.parametrize("name", ["../escape.mp4", "nested/file.mp4", "", ".", "..", "bad:name.mp4", "trailing. "])
def test_output_helper_rejects_non_filename_paths(tmp_path: Path, name: str) -> None:
    with pytest.raises(AssertionError, match="one relative filename"):
        fixtures._output(tmp_path, name)


def test_output_helper_rejects_absolute_paths(tmp_path: Path) -> None:
    with pytest.raises(AssertionError, match="one relative filename"):
        fixtures._output(tmp_path, str((tmp_path / "absolute.mp4").resolve()))


def test_output_helper_detects_dangling_symlink_entry_by_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = (tmp_path / "dangling.mp4")
    monkeypatch.setattr(fixtures.os.path, "lexists", lambda path: Path(path) == candidate)
    with pytest.raises(AssertionError, match="already exists"):
        fixtures._output(tmp_path, candidate.name)


def test_output_helper_rejects_unsafe_directory_alias_by_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == tmp_path)
    with pytest.raises(AssertionError, match="non-symlink"):
        fixtures._output(tmp_path, "fixture.mp4")


def test_marker_color_contract_rejects_red_faint_and_wrong_background() -> None:
    assert fixtures._is_yellow_marker((220, 205, 30))
    assert fixtures._is_blue_background((20, 60, 220))
    assert not fixtures._is_yellow_marker((240, 20, 20))
    assert not fixtures._is_yellow_marker((18, 12, 3))
    assert not fixtures._is_blue_background((220, 205, 30))
    assert not fixtures._is_blue_background((20, 210, 220))


def test_marker_inspection_can_repeat_without_collisions(
    tmp_path: Path, media_tools: tuple[ToolInfo, ToolInfo]
) -> None:
    fixture = fixtures.landscape_av(tmp_path, *media_tools)
    ffmpeg = media_tools[0]
    assert fixtures.visual_marker_present(fixture, ffmpeg)
    assert fixtures.visual_marker_present(fixture, ffmpeg)
    assert 850 <= fixtures.audio_marker_frequency_hz(fixture, ffmpeg) <= 910
    assert 850 <= fixtures.audio_marker_frequency_hz(fixture, ffmpeg) <= 910
    assert not list(tmp_path.glob("autocut-marker-video-*"))
    assert not list(tmp_path.glob("autocut-marker-audio-*"))

