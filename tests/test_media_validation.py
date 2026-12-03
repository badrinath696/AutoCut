from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.media_tools import discovery
from app.media_tools.models import (
    AudioStreamMetadata,
    MediaMetadata,
    OtherStreamMetadata,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.validation import (
    MediaRole,
    MediaValidationCode,
    MediaValidationIssue,
    MediaValidationRequest,
    MediaValidationResult,
    validate_media,
)
from app.media_tools import validation
from app.media_tools.process import run_process


def _video(*, attached: bool = False, **updates: object) -> VideoStreamMetadata:
    fields: dict[str, object] = {
        "index": 0,
        "time_base": RationalValue(numerator=1, denominator=90000),
        "width": 1280,
        "height": 720,
        "frame_rate": RationalValue(numerator=30, denominator=1),
        "is_attached_picture": attached,
    }
    fields.update(updates)
    return VideoStreamMetadata(**fields)


def _audio(**updates: object) -> AudioStreamMetadata:
    fields: dict[str, object] = {
        "index": 1,
        "time_base": RationalValue(numerator=1, denominator=48000),
        "sample_rate_hz": 48000,
        "channels": 2,
    }
    fields.update(updates)
    return AudioStreamMetadata(**fields)


def _other(source_stream_type: str = "subtitle") -> OtherStreamMetadata:
    return OtherStreamMetadata(
        index=2,
        time_base=RationalValue(numerator=1, denominator=1000),
        source_stream_type=source_stream_type,
    )


def _metadata(*streams: object, duration_seconds: float | None = 2.0) -> MediaMetadata:
    return MediaMetadata(
        path="sample.media",
        format_name="test",
        duration_seconds=duration_seconds,
        streams=list(streams),  # type: ignore[arg-type]
    )


def _file(tmp_path: Path, name: str = "sample.media") -> Path:
    path = tmp_path / name
    path.write_bytes(b"media")
    return path


def _mock_inspection(monkeypatch: pytest.MonkeyPatch, metadata: MediaMetadata) -> None:
    monkeypatch.setattr(validation, "inspect_media", lambda *args, **kwargs: metadata)


@pytest.mark.parametrize(
    "streams",
    [
        (_video(),),
        (_audio(),),
        (_video(), _audio()),
    ],
    ids=["video-only", "audio-only", "video-and-audio"],
)
def test_general_validation_accepts_audio_or_actual_video(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, streams: tuple[object, ...]
) -> None:
    _mock_inspection(monkeypatch, _metadata(*streams))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert result.is_valid
    assert result.metadata is not None


@pytest.mark.parametrize("stream", [_video(attached=True), _other("subtitle"), _other("data")])
def test_general_validation_rejects_attached_picture_or_non_media_streams(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stream: object
) -> None:
    _mock_inspection(monkeypatch, _metadata(stream))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert not result.is_valid
    assert len(result.errors) == 1
    assert result.errors[0].code == MediaValidationCode.NO_USABLE_STREAMS
    assert result.metadata is not None


@pytest.mark.parametrize(
    "role",
    [MediaRole.MAIN_FOOTAGE, MediaRole.BROLL, MediaRole.REFERENCE_VIDEO],
)
def test_video_roles_accept_video_without_audio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, role: MediaRole
) -> None:
    _mock_inspection(monkeypatch, _metadata(_video()))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path), role=role))

    assert result.is_valid
    assert result.errors == []
    assert result.metadata is not None


@pytest.mark.parametrize("role", [MediaRole.VOICEOVER, MediaRole.BACKGROUND_MUSIC])
def test_audio_roles_accept_audio_without_video(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, role: MediaRole
) -> None:
    _mock_inspection(monkeypatch, _metadata(_audio()))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path), role=role))

    assert result.is_valid


@pytest.mark.parametrize(
    "role",
    [MediaRole.MAIN_FOOTAGE, MediaRole.BROLL, MediaRole.REFERENCE_VIDEO],
)
def test_video_roles_reject_audio_only_media(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, role: MediaRole
) -> None:
    _mock_inspection(monkeypatch, _metadata(_audio()))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path), role=role))

    assert not result.is_valid
    assert result.errors[0].code == "REQUIRED_VIDEO_STREAM_MISSING"
    assert len(result.errors) == 1
    assert result.metadata is not None


@pytest.mark.parametrize("role", [MediaRole.VOICEOVER, MediaRole.BACKGROUND_MUSIC])
def test_audio_roles_reject_video_only_media(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, role: MediaRole
) -> None:
    _mock_inspection(monkeypatch, _metadata(_video()))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path), role=role))

    assert not result.is_valid
    assert result.errors[0].code == "REQUIRED_AUDIO_STREAM_MISSING"
    assert len(result.errors) == 1
    assert result.metadata is not None


def test_attached_picture_does_not_satisfy_video_role(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    metadata = _metadata(_video(attached=True), _audio())
    _mock_inspection(monkeypatch, metadata)

    video_role = validate_media(
        MediaValidationRequest(path=_file(tmp_path), role=MediaRole.MAIN_FOOTAGE)
    )
    general = validate_media(MediaValidationRequest(path=_file(tmp_path)))
    audio_role = validate_media(
        MediaValidationRequest(path=_file(tmp_path), role=MediaRole.VOICEOVER)
    )

    assert video_role.errors[0].code == MediaValidationCode.REQUIRED_VIDEO_STREAM_MISSING
    assert general.is_valid
    assert audio_role.is_valid


def test_attached_picture_with_actual_video_satisfies_video_role(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mock_inspection(monkeypatch, _metadata(_video(attached=True), _video(index=1)))

    result = validate_media(
        MediaValidationRequest(path=_file(tmp_path), role=MediaRole.MAIN_FOOTAGE)
    )

    assert result.is_valid
    assert result.errors == []
    assert result.metadata is not None


@pytest.mark.parametrize("other", [_other("subtitle"), _other("data")])
def test_attached_picture_with_only_other_streams_is_not_usable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, other: OtherStreamMetadata
) -> None:
    _mock_inspection(monkeypatch, _metadata(_video(attached=True), other))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert not result.is_valid
    assert [issue.code for issue in result.errors] == [MediaValidationCode.NO_USABLE_STREAMS]


def test_multiple_and_additional_streams_are_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mock_inspection(monkeypatch, _metadata(_video(), _audio(), _audio(index=3), _other()))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert result.is_valid
    assert len(result.metadata.audio_streams) == 2  # type: ignore[union-attr]
    assert len(result.metadata.other_streams) == 1  # type: ignore[union-attr]


def test_unknown_optional_metadata_produces_relevant_warnings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mock_inspection(
        monkeypatch,
        _metadata(
            _video(width=None, height=None, frame_rate=None, average_frame_rate=None),
            _audio(sample_rate_hz=None, channels=None),
            duration_seconds=None,
        ),
    )

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert result.is_valid
    assert {issue.code for issue in result.warnings} == {
        MediaValidationCode.UNKNOWN_DURATION,
        MediaValidationCode.UNKNOWN_VIDEO_DIMENSIONS,
        MediaValidationCode.UNKNOWN_VIDEO_FRAME_RATE,
        MediaValidationCode.UNKNOWN_AUDIO_SAMPLE_RATE,
        MediaValidationCode.UNKNOWN_AUDIO_CHANNEL_COUNT,
    }


def test_partial_and_multiple_stream_metadata_warn_only_when_fields_are_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mock_inspection(
        monkeypatch,
        _metadata(
            _video(
                index=0,
                frame_rate=RationalValue(numerator=24, denominator=1),
                average_frame_rate=None,
            ),
            _video(index=2, width=None, frame_rate=None, average_frame_rate=None),
            _audio(index=1, sample_rate_hz=48000, channels=None),
            _audio(index=3, sample_rate_hz=None, channels=2),
        ),
    )

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert result.is_valid
    assert {issue.code for issue in result.warnings} == {
        MediaValidationCode.UNKNOWN_VIDEO_DIMENSIONS,
        MediaValidationCode.UNKNOWN_VIDEO_FRAME_RATE,
        MediaValidationCode.UNKNOWN_AUDIO_SAMPLE_RATE,
        MediaValidationCode.UNKNOWN_AUDIO_CHANNEL_COUNT,
    }


@pytest.mark.parametrize(
    "frame_rate,average_frame_rate",
    [
        (RationalValue(numerator=30, denominator=1), None),
        (None, RationalValue(numerator=30000, denominator=1001)),
    ],
)
def test_partial_frame_rate_metadata_is_not_unknown(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    frame_rate: RationalValue | None,
    average_frame_rate: RationalValue | None,
) -> None:
    _mock_inspection(
        monkeypatch,
        _metadata(
            _video(frame_rate=frame_rate, average_frame_rate=average_frame_rate)
        ),
    )

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert result.is_valid
    assert MediaValidationCode.UNKNOWN_VIDEO_FRAME_RATE not in {
        issue.code for issue in result.warnings
    }


def test_metadata_warnings_only_apply_to_present_stream_types(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _mock_inspection(monkeypatch, _metadata(_audio(sample_rate_hz=None)))

    result = validate_media(MediaValidationRequest(path=_file(tmp_path)))

    assert [issue.code for issue in result.warnings] == [
        MediaValidationCode.UNKNOWN_AUDIO_SAMPLE_RATE
    ]


def test_missing_file_returns_structured_error(tmp_path: Path) -> None:
    result = validate_media(MediaValidationRequest(path=tmp_path / "missing.mp4"))

    assert not result.is_valid
    assert result.errors[0].code == MediaValidationCode.FILE_NOT_FOUND
    assert len(result.errors) == 1
    assert result.metadata is None


def test_directory_returns_structured_error(tmp_path: Path) -> None:
    result = validate_media(MediaValidationRequest(path=tmp_path))

    assert result.errors[0].code == MediaValidationCode.NOT_REGULAR_FILE
    assert result.metadata is None


def test_empty_file_returns_structured_error(tmp_path: Path) -> None:
    empty = tmp_path / "empty.mp4"
    empty.touch()

    result = validate_media(MediaValidationRequest(path=empty))

    assert result.errors[0].code == MediaValidationCode.EMPTY_FILE
    assert result.metadata is None


def test_empty_path_is_not_treated_as_the_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    result = validate_media(MediaValidationRequest(path=""))

    assert not result.is_valid
    assert [issue.code for issue in result.errors] == [MediaValidationCode.NOT_REGULAR_FILE]
    assert result.metadata is None


def test_path_stat_permission_error_is_unreadable_not_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    original_stat = Path.stat

    def deny_stat(path: Path, *args: object, **kwargs: object):
        if path.name == media.name:
            raise PermissionError("stat denied")
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", deny_stat)
    result = validate_media(MediaValidationRequest(path=media))

    assert not result.is_valid
    assert [issue.code for issue in result.errors] == [MediaValidationCode.FILE_UNREADABLE]
    assert result.metadata is None


def test_unreadable_file_returns_structured_error_when_permissions_allow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    original_open = Path.open

    def deny_read(path: Path, *args: object, **kwargs: object):
        if path == media:
            raise PermissionError("read denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_read)
    result = validate_media(MediaValidationRequest(path=media))

    assert result.errors[0].code == MediaValidationCode.FILE_UNREADABLE
    assert result.metadata is None


def test_ffprobe_media_rejection_becomes_validation_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    error = MediaToolError(MediaToolErrorCategory.MEDIA_REJECTED, "corrupt media")

    def reject(*args: object, **kwargs: object) -> MediaMetadata:
        raise error

    monkeypatch.setattr(validation, "inspect_media", reject)

    result = validate_media(MediaValidationRequest(path=media))

    assert result.errors[0].code == MediaValidationCode.MEDIA_REJECTED
    assert "corrupt media" in result.errors[0].message
    assert len(result.errors) == 1
    assert result.metadata is None


def test_inspection_media_not_found_becomes_file_validation_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    error = MediaToolError(
        MediaToolErrorCategory.MEDIA_NOT_FOUND,
        "media disappeared before inspection",
        path=str(media.resolve()),
    )

    def reject(*args: object, **kwargs: object) -> MediaMetadata:
        raise error

    monkeypatch.setattr(validation, "inspect_media", reject)
    result = validate_media(MediaValidationRequest(path=media))

    assert not result.is_valid
    assert [issue.code for issue in result.errors] == [MediaValidationCode.FILE_NOT_FOUND]
    assert result.metadata is None
    assert result.path == Path(error.path)


def test_relative_media_not_found_error_path_is_normalized_to_absolute(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    relative_error_path = "relative/missing-media.mp4"
    error = MediaToolError(
        MediaToolErrorCategory.MEDIA_NOT_FOUND,
        "media disappeared before inspection",
        path=relative_error_path,
    )

    def reject(*args: object, **kwargs: object) -> MediaMetadata:
        raise error

    monkeypatch.setattr(validation, "inspect_media", reject)
    result = validate_media(MediaValidationRequest(path=media))

    assert not result.is_valid
    assert result.path.is_absolute()
    assert result.path == Path(os.path.abspath(relative_error_path))


@pytest.mark.parametrize(
    "category",
    [
        MediaToolErrorCategory.TOOL_UNAVAILABLE,
        MediaToolErrorCategory.TIMEOUT,
        MediaToolErrorCategory.OUTPUT_LIMIT,
        MediaToolErrorCategory.INVALID_OUTPUT,
        MediaToolErrorCategory.PROCESS_FAILED,
        MediaToolErrorCategory.INVALID_ARGUMENT,
    ],
)
def test_inspection_infrastructure_failures_propagate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, category: MediaToolErrorCategory
) -> None:
    media = _file(tmp_path)
    error = MediaToolError(category, "inspection failed")

    def fail(*args: object, **kwargs: object) -> MediaMetadata:
        raise error

    monkeypatch.setattr(validation, "inspect_media", fail)

    with pytest.raises(MediaToolError) as raised:
        validate_media(MediaValidationRequest(path=media))

    assert raised.value is error


def test_validation_forwards_probe_configuration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    metadata = _metadata(_video())
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def inspect(*args: object, **kwargs: object) -> MediaMetadata:
        calls.append((args, kwargs))
        return metadata

    monkeypatch.setattr(validation, "inspect_media", inspect)
    result = validate_media(
        MediaValidationRequest(path=media),
        ffprobe_path="ffprobe-custom.exe",
        timeout_seconds=12.5,
    )

    assert result.is_valid
    assert calls[0][1] == {
        "ffprobe_path": "ffprobe-custom.exe",
        "tool_info": None,
        "timeout_seconds": 12.5,
    }


def test_validation_forwards_tool_info(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    metadata = _metadata(_video())
    tool_info = ToolInfo(
        name="ffprobe",
        executable_path="C:/tools/ffprobe.exe",
        available=True,
        version="ffprobe version test",
    )
    calls: list[dict[str, object]] = []

    def inspect(*args: object, **kwargs: object) -> MediaMetadata:
        calls.append(kwargs)
        return metadata

    monkeypatch.setattr(validation, "inspect_media", inspect)
    result = validate_media(MediaValidationRequest(path=media), tool_info=tool_info)

    assert result.is_valid
    assert calls == [
        {"ffprobe_path": None, "tool_info": tool_info, "timeout_seconds": 30.0}
    ]


def test_result_path_matches_metadata_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    metadata = _metadata(_video())
    metadata.path = str(media.resolve())
    _mock_inspection(monkeypatch, metadata)

    result = validate_media(MediaValidationRequest(path=media))

    assert result.path == Path(result.metadata.path)  # type: ignore[union-attr]


def test_relative_metadata_path_is_normalized_to_absolute(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    metadata = _metadata(_video())
    metadata.path = "relative/inspected-media.mp4"
    _mock_inspection(monkeypatch, metadata)

    result = validate_media(MediaValidationRequest(path=media))

    assert result.is_valid
    assert result.path.is_absolute()
    assert result.path == Path(os.path.abspath(metadata.path))


def test_unhandled_future_role_is_not_general_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = _file(tmp_path)
    _mock_inspection(monkeypatch, _metadata(_video()))
    request = MediaValidationRequest.model_construct(path=media, role="future_role")

    with pytest.raises(MediaToolError) as error:
        validate_media(request)

    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_is_valid_always_reflects_errors(tmp_path: Path) -> None:
    result = MediaValidationResult(path=tmp_path / "sample", role=None)
    assert result.is_valid

    result.errors.append(
        MediaValidationIssue(code=MediaValidationCode.FILE_NOT_FOUND, message="failure")
    )
    assert not result.is_valid
    result.errors.clear()
    assert result.is_valid


def test_validation_issue_codes_keep_stable_string_serialization() -> None:
    issue = MediaValidationIssue(
        code=MediaValidationCode.FILE_NOT_FOUND,
        message="missing",
    )

    assert issue.model_dump(mode="json")["code"] == "FILE_NOT_FOUND"


def test_real_ffprobe_inspects_local_fixture() -> None:
    fixture = Path(__file__).parents[1] / "test_media" / "normal_video.mp4"
    tool = discovery.discover_tool("ffprobe")
    if not fixture.is_file():
        pytest.skip("local normal_video.mp4 fixture is unavailable")
    if not tool.available:
        pytest.skip(f"FFprobe is unavailable: {tool.error}")

    result = validate_media(MediaValidationRequest(path=fixture))

    assert result.is_valid, result.errors
    assert result.metadata is not None
    assert result.metadata.video_streams
    assert result.metadata.audio_streams


def _available_tools() -> tuple[str, str]:
    ffmpeg = discovery.discover_tool("ffmpeg")
    ffprobe_tool = discovery.discover_tool("ffprobe")
    if not ffmpeg.available or not ffmpeg.executable_path:
        pytest.skip(
            "FFmpeg is unavailable for temporary fixture generation: "
            f"{ffmpeg.error}"
        )
    if not ffprobe_tool.available or not ffprobe_tool.executable_path:
        pytest.skip(f"FFprobe is unavailable: {ffprobe_tool.error}")
    return ffmpeg.executable_path, ffprobe_tool.executable_path


def _run_ffmpeg(ffmpeg: str, args: list[str]) -> None:
    result = run_process([ffmpeg, *args], timeout_seconds=20.0)
    assert result.exit_code == 0, result.stderr


def _generate_video_only(ffmpeg: str, path: Path) -> None:
    _run_ffmpeg(
        ffmpeg,
        [
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=10",
            "-t", "0.4", "-an", "-c:v", "mpeg4", str(path),
        ],
    )


def _generate_audio_only(ffmpeg: str, path: Path) -> None:
    _run_ffmpeg(
        ffmpeg,
        [
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", "0.3", "-vn", "-c:a", "aac", str(path),
        ],
    )


def test_real_ffprobe_audio_only_role_and_incorrect_role(tmp_path: Path) -> None:
    ffmpeg, _ = _available_tools()
    audio = tmp_path / "audio-only.m4a"
    _generate_audio_only(ffmpeg, audio)

    accepted = validate_media(
        MediaValidationRequest(path=audio, role=MediaRole.BACKGROUND_MUSIC)
    )
    rejected = validate_media(
        MediaValidationRequest(path=audio, role=MediaRole.MAIN_FOOTAGE)
    )

    assert accepted.is_valid
    assert accepted.metadata is not None and accepted.metadata.video_streams == []
    assert not rejected.is_valid
    assert [issue.code for issue in rejected.errors] == [
        MediaValidationCode.REQUIRED_VIDEO_STREAM_MISSING
    ]


def test_real_ffprobe_video_only_role_and_incorrect_role(tmp_path: Path) -> None:
    ffmpeg, _ = _available_tools()
    video = tmp_path / "video-only.mp4"
    _generate_video_only(ffmpeg, video)

    accepted = validate_media(MediaValidationRequest(path=video, role=MediaRole.BROLL))
    rejected = validate_media(
        MediaValidationRequest(path=video, role=MediaRole.VOICEOVER)
    )

    assert accepted.is_valid
    assert accepted.metadata is not None and accepted.metadata.audio_streams == []
    assert not rejected.is_valid
    assert [issue.code for issue in rejected.errors] == [
        MediaValidationCode.REQUIRED_AUDIO_STREAM_MISSING
    ]


def test_real_ffprobe_rejects_corrupt_media(tmp_path: Path) -> None:
    ffprobe_tool = discovery.discover_tool("ffprobe")
    if not ffprobe_tool.available:
        pytest.skip(f"FFprobe is unavailable: {ffprobe_tool.error}")
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not a media container")

    result = validate_media(MediaValidationRequest(path=corrupt))

    assert not result.is_valid
    assert [issue.code for issue in result.errors] == [MediaValidationCode.MEDIA_REJECTED]
    assert result.metadata is None


def test_real_ffprobe_attached_picture_plus_audio(tmp_path: Path) -> None:
    ffmpeg, _ = _available_tools()
    media = tmp_path / "cover-audio.mp3"
    _run_ffmpeg(
        ffmpeg,
        [
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.3",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-map", "1:a", "-map", "0:v", "-c:a", "libmp3lame", "-c:v", "mjpeg",
            "-disposition:v:0", "attached_pic", "-t", "0.3", str(media),
        ],
    )

    metadata = validation.inspect_media(media)
    audio_role = validate_media(
        MediaValidationRequest(path=media, role=MediaRole.BACKGROUND_MUSIC)
    )
    general = validate_media(MediaValidationRequest(path=media))
    video_role = validate_media(
        MediaValidationRequest(path=media, role=MediaRole.MAIN_FOOTAGE)
    )

    assert any(stream.is_attached_picture for stream in metadata.video_streams)
    assert metadata.audio_streams
    assert audio_role.is_valid and general.is_valid
    assert not video_role.is_valid
    assert [issue.code for issue in video_role.errors] == [
        MediaValidationCode.REQUIRED_VIDEO_STREAM_MISSING
    ]


def test_real_ffprobe_vfr_fixture_when_available() -> None:
    fixture = Path(__file__).parents[1] / "test_media" / "smartphone_video.mp4"
    ffprobe_tool = discovery.discover_tool("ffprobe")
    if not fixture.is_file():
        pytest.skip("local smartphone_video.mp4 VFR fixture is unavailable")
    if not ffprobe_tool.available:
        pytest.skip(f"FFprobe is unavailable: {ffprobe_tool.error}")

    result = validate_media(
        MediaValidationRequest(path=fixture, role=MediaRole.REFERENCE_VIDEO)
    )

    assert result.is_valid
    assert result.metadata is not None and result.metadata.video_streams
    stream = result.metadata.video_streams[0]
    probe = run_process(
        [
            ffprobe_tool.executable_path or "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "frame=best_effort_timestamp",
            "-read_intervals",
            "%+#20",
            "-of",
            "csv=p=0",
            str(fixture),
        ]
    )
    assert probe.exit_code == 0, probe.stderr
    frame_pts = [int(value) for value in probe.stdout.splitlines() if value.strip()]
    pts_deltas = {
        right - left for left, right in zip(frame_pts, frame_pts[1:])
    }
    assert len(frame_pts) > 2
    assert len(pts_deltas) > 1
    # Keep the stream-rate comparison as a cheap metadata consistency check too.
    assert stream.frame_rate != stream.average_frame_rate


def test_missing_ffprobe_path_propagates_tool_unavailable(tmp_path: Path) -> None:
    media = _file(tmp_path)
    missing_ffprobe = tmp_path / "missing-ffprobe.exe"

    with pytest.raises(MediaToolError) as error:
        validate_media(MediaValidationRequest(path=media), ffprobe_path=missing_ffprobe)

    assert error.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE
