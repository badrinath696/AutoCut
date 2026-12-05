"""Automatic and explicit FFprobe stream selection for trim requests."""

from __future__ import annotations

from ..models import AudioStreamMetadata, MediaMetadata, VideoStreamMetadata
from ..process import MediaToolError, MediaToolErrorCategory


def select_video_stream(
    metadata: MediaMetadata, stream_index: int | None = None
) -> VideoStreamMetadata:
    """Select an eligible actual video stream by original FFprobe index."""
    eligible = [
        stream
        for stream in metadata.streams
        if isinstance(stream, VideoStreamMetadata) and not stream.is_attached_picture
    ]
    if stream_index is not None:
        for stream in eligible:
            if stream.index == stream_index:
                return stream
        raise _selection_error(
            metadata,
            f"Video stream index {stream_index} is not an eligible actual video stream",
        )
    if not eligible:
        raise _selection_error(metadata, "No eligible actual video stream is available")
    return next((stream for stream in eligible if stream.is_default), eligible[0])


def select_audio_stream(
    metadata: MediaMetadata,
    *,
    include_audio: bool = True,
    stream_index: int | None = None,
) -> AudioStreamMetadata | None:
    """Select audio by original FFprobe index, or return None when omitted/absent."""
    if not include_audio:
        if stream_index is not None:
            raise _selection_error(metadata, "An audio stream index is invalid when audio is disabled")
        return None
    streams = [stream for stream in metadata.streams if isinstance(stream, AudioStreamMetadata)]
    if stream_index is not None:
        for stream in streams:
            if stream.index == stream_index:
                return stream
        raise _selection_error(metadata, f"Audio stream index {stream_index} is not an audio stream")
    if not streams:
        return None
    return next((stream for stream in streams if stream.is_default), streams[0])


def _selection_error(metadata: MediaMetadata, message: str) -> MediaToolError:
    return MediaToolError(
        MediaToolErrorCategory.INVALID_ARGUMENT,
        message,
        path=metadata.path,
    )
