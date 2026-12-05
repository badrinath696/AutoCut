"""Standalone trim request contracts and stream selection."""

from .models import TrimQualityReport, TrimRequest, TrimResult, TrimStrategy
from .preflight import TrimExecutionPlan, preflight_trim
from .command import TrimCommand, TrimEncodingConfig, build_trim_command
from .execution import TrimExecutionResult, execute_trim_command
from .service import TrimOutputMetadata, TrimWorkflowResult, trim_media
from .selection import select_audio_stream, select_video_stream
from .timeline import ResolvedPresentationTimeline, audio_sample_bounds, resolve_presentation_timeline

__all__ = [
    "TrimQualityReport",
    "TrimExecutionPlan",
    "TrimRequest",
    "TrimResult",
    "TrimStrategy",
    "select_audio_stream",
    "select_video_stream",
    "ResolvedPresentationTimeline",
    "preflight_trim",
    "TrimCommand",
    "TrimEncodingConfig",
    "build_trim_command",
    "TrimExecutionResult",
    "execute_trim_command",
    "TrimOutputMetadata",
    "TrimWorkflowResult",
    "trim_media",
    "resolve_presentation_timeline",
    "audio_sample_bounds",
]
