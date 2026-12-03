"""Validate imported media using the existing FFprobe inspection adapter."""

from __future__ import annotations

import os
import stat
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from .ffprobe import inspect_media
from .models import AudioStreamMetadata, MediaMetadata, ToolInfo, VideoStreamMetadata
from .process import MediaToolError, MediaToolErrorCategory


class MediaRole(StrEnum):
    """Optional purpose assigned to an imported media file."""

    MAIN_FOOTAGE = "main_footage"
    BROLL = "broll"
    VOICEOVER = "voiceover"
    BACKGROUND_MUSIC = "background_music"
    REFERENCE_VIDEO = "reference_video"


class MediaValidationCode(StrEnum):
    """Stable codes used by media validation errors and warnings."""

    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    NOT_REGULAR_FILE = "NOT_REGULAR_FILE"
    EMPTY_FILE = "EMPTY_FILE"
    FILE_UNREADABLE = "FILE_UNREADABLE"
    MEDIA_REJECTED = "MEDIA_REJECTED"
    REQUIRED_VIDEO_STREAM_MISSING = "REQUIRED_VIDEO_STREAM_MISSING"
    REQUIRED_AUDIO_STREAM_MISSING = "REQUIRED_AUDIO_STREAM_MISSING"
    NO_USABLE_STREAMS = "NO_USABLE_STREAMS"
    UNKNOWN_DURATION = "UNKNOWN_DURATION"
    UNKNOWN_VIDEO_DIMENSIONS = "UNKNOWN_VIDEO_DIMENSIONS"
    UNKNOWN_VIDEO_FRAME_RATE = "UNKNOWN_VIDEO_FRAME_RATE"
    UNKNOWN_AUDIO_SAMPLE_RATE = "UNKNOWN_AUDIO_SAMPLE_RATE"
    UNKNOWN_AUDIO_CHANNEL_COUNT = "UNKNOWN_AUDIO_CHANNEL_COUNT"


class MediaValidationRequest(BaseModel):
    """Input to validation for one media file."""

    path: Path
    role: MediaRole | None = None


class MediaValidationIssue(BaseModel):
    """A stable validation code with a user-readable explanation."""

    code: MediaValidationCode
    message: str


class MediaValidationResult(BaseModel):
    """Inspection metadata and validation findings for one media file."""

    path: Path
    role: MediaRole | None
    metadata: MediaMetadata | None = None
    errors: list[MediaValidationIssue] = Field(default_factory=list)
    warnings: list[MediaValidationIssue] = Field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


_VIDEO_ROLES = {
    MediaRole.MAIN_FOOTAGE,
    MediaRole.BROLL,
    MediaRole.REFERENCE_VIDEO,
}
_AUDIO_ROLES = {MediaRole.VOICEOVER, MediaRole.BACKGROUND_MUSIC}


def validate_media(
    request: MediaValidationRequest,
    *,
    ffprobe_path: str | os.PathLike[str] | None = None,
    tool_info: ToolInfo | None = None,
    timeout_seconds: float | None = 30.0,
) -> MediaValidationResult:
    """Check basic file conditions, inspect streams, and apply the optional role."""
    # Normalize relative paths without a filesystem lookup. In particular, an
    # empty Path becomes the working directory and will fail the regular-file check.
    path = Path(os.path.abspath(request.path.expanduser()))
    if request.role is not None and request.role not in _VIDEO_ROLES | _AUDIO_ROLES:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Unsupported media role: {request.role!r}",
            path=str(path),
        )
    result = MediaValidationResult(path=path, role=request.role)

    try:
        file_stat = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        _add_error(
            result,
            MediaValidationCode.FILE_NOT_FOUND,
            f"Media file does not exist: {path}",
        )
        return result
    except OSError as exc:
        _add_error(
            result,
            MediaValidationCode.FILE_UNREADABLE,
            f"Media file cannot be inspected: {path} ({exc})",
        )
        return result

    if not stat.S_ISREG(file_stat.st_mode):
        _add_error(
            result,
            MediaValidationCode.NOT_REGULAR_FILE,
            f"Media path is not a regular file: {path}",
        )
        return result
    if file_stat.st_size == 0:
        _add_error(result, MediaValidationCode.EMPTY_FILE, f"Media file is empty: {path}")
        return result

    try:
        with path.open("rb"):
            pass
    except (FileNotFoundError, NotADirectoryError):
        _add_error(
            result,
            MediaValidationCode.FILE_NOT_FOUND,
            f"Media file does not exist: {path}",
        )
        return result
    except OSError as exc:
        _add_error(
            result,
            MediaValidationCode.FILE_UNREADABLE,
            f"Media file cannot be read: {path} ({exc})",
        )
        return result

    try:
        metadata = inspect_media(
            path,
            ffprobe_path=ffprobe_path,
            tool_info=tool_info,
            timeout_seconds=timeout_seconds,
        )
    except MediaToolError as exc:
        if exc.category == MediaToolErrorCategory.MEDIA_REJECTED:
            if exc.path is not None:
                result.path = Path(os.path.abspath(exc.path))
            _add_error(result, MediaValidationCode.MEDIA_REJECTED, str(exc))
            return result
        if exc.category == MediaToolErrorCategory.MEDIA_NOT_FOUND:
            if exc.path is not None:
                result.path = Path(os.path.abspath(exc.path))
            _add_error(result, MediaValidationCode.FILE_NOT_FOUND, str(exc))
            return result
        raise

    result.metadata = metadata
    result.path = Path(os.path.abspath(metadata.path))
    video_streams = [
        stream
        for stream in metadata.video_streams
        if not stream.is_attached_picture
    ]
    audio_streams = metadata.audio_streams

    if request.role in _VIDEO_ROLES:
        if not video_streams:
            _add_error(
                result,
                MediaValidationCode.REQUIRED_VIDEO_STREAM_MISSING,
                f"{request.role.value} requires at least one actual video stream.",
            )
    elif request.role in _AUDIO_ROLES:
        if not audio_streams:
            _add_error(
                result,
                MediaValidationCode.REQUIRED_AUDIO_STREAM_MISSING,
                f"{request.role.value} requires at least one audio stream.",
            )
    elif request.role is None:
        if not video_streams and not audio_streams:
            _add_error(
                result,
                MediaValidationCode.NO_USABLE_STREAMS,
                "Media must contain an actual video stream or an audio stream.",
            )

    else:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Unsupported media role: {request.role!r}",
            path=str(path),
        )

    _add_metadata_warnings(result, video_streams, audio_streams)
    return result


def _add_error(
    result: MediaValidationResult, code: MediaValidationCode, message: str
) -> None:
    result.errors.append(MediaValidationIssue(code=code, message=message))


def _add_warning(
    result: MediaValidationResult, code: MediaValidationCode, message: str
) -> None:
    result.warnings.append(MediaValidationIssue(code=code, message=message))


def _add_metadata_warnings(
    result: MediaValidationResult,
    video_streams: list[VideoStreamMetadata],
    audio_streams: list[AudioStreamMetadata],
) -> None:
    metadata = result.metadata
    assert metadata is not None
    if metadata.duration_seconds is None:
        _add_warning(result, MediaValidationCode.UNKNOWN_DURATION, "Media duration is unknown.")

    if any(stream.width is None or stream.height is None for stream in video_streams):
        _add_warning(
            result,
            MediaValidationCode.UNKNOWN_VIDEO_DIMENSIONS,
            "One or more video streams have unknown dimensions.",
        )
    if any(
        stream.frame_rate is None and stream.average_frame_rate is None
        for stream in video_streams
    ):
        _add_warning(
            result,
            MediaValidationCode.UNKNOWN_VIDEO_FRAME_RATE,
            "One or more video streams have unknown frame rate.",
        )
    if any(stream.sample_rate_hz is None for stream in audio_streams):
        _add_warning(
            result,
            MediaValidationCode.UNKNOWN_AUDIO_SAMPLE_RATE,
            "One or more audio streams have unknown sample rate.",
        )
    if any(stream.channels is None for stream in audio_streams):
        _add_warning(
            result,
            MediaValidationCode.UNKNOWN_AUDIO_CHANNEL_COUNT,
            "One or more audio streams have unknown channel count.",
        )
