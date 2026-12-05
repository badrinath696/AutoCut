"""Typed contracts for standalone trim requests and completed results."""

from __future__ import annotations

import math
import os
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..models import MediaMetadata


class TrimStrategy(StrEnum):
    """Requested strategy for a standalone trim."""

    AUTO = "AUTO"
    REENCODE = "REENCODE"
    STREAM_COPY = "STREAM_COPY"


class TrimRequest(BaseModel):
    """Validated trim inputs; file and source-duration checks belong to preflight."""

    source_path: Path
    output_path: Path
    start_time_us: int = Field(strict=True, ge=0)
    end_time_us: int = Field(strict=True)
    strategy: TrimStrategy = TrimStrategy.AUTO
    video_stream_index: int | None = Field(default=None, strict=True, ge=0)
    include_audio: bool = True
    audio_stream_index: int | None = Field(default=None, strict=True, ge=0)

    model_config = ConfigDict(extra="forbid")

    @field_validator("source_path", "output_path", mode="before")
    @classmethod
    def path_not_empty(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            raise ValueError("path must not be empty")
        if isinstance(value, Path) and not str(value):
            raise ValueError("path must not be empty")
        return value

    @model_validator(mode="after")
    def validate_interval_and_paths(self) -> TrimRequest:
        if self.end_time_us <= self.start_time_us:
            raise ValueError("end_time_us must be greater than start_time_us")
        if paths_identify_same_file(self.source_path, self.output_path):
            raise ValueError(
                f"source_path and output_path must identify different files: "
                f"{normalize_path(self.source_path)} and {normalize_path(self.output_path)}"
            )
        if not self.include_audio and self.audio_stream_index is not None:
            raise ValueError("audio_stream_index cannot be set when include_audio is false")
        return self


class TrimQualityReport(BaseModel):
    """Structured QC outcome; this contract does not implement QC execution."""

    passed: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class TrimResult(BaseModel):
    """Result contract for a successfully completed standalone trim."""

    source_path: Path
    output_path: Path
    start_time_us: int = Field(strict=True, ge=0)
    end_time_us: int = Field(strict=True)
    actual_strategy: Literal[TrimStrategy.REENCODE, TrimStrategy.STREAM_COPY]
    video_stream_index: int = Field(ge=0)
    audio_stream_index: int | None = Field(default=None, ge=0)
    output_metadata: MediaMetadata
    quality_report: TrimQualityReport
    processing_duration_seconds: float = Field(ge=0, allow_inf_nan=False)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_result_contract(self) -> TrimResult:
        if self.end_time_us <= self.start_time_us:
            raise ValueError("end_time_us must be greater than start_time_us")
        if paths_identify_same_file(self.source_path, self.output_path):
            raise ValueError("source_path and output_path must identify different files")
        return self

    @field_validator("processing_duration_seconds")
    @classmethod
    def processing_duration_is_finite(cls, value: float) -> float:
        if not math.isfinite(value) or value < 0:
            raise ValueError("processing_duration_seconds must be finite and non-negative")
        return value


def _normalized_path(path: Path) -> str:
    return os.path.normcase(os.fspath(normalize_path(path)))


def normalize_path(path: str | os.PathLike[str]) -> Path:
    """Expand and resolve path aliases without creating files or directories."""
    return Path(path).expanduser().resolve(strict=False)


def _same_file_identity(source: Path, output: Path) -> bool:
    if _normalized_path(source) == _normalized_path(output):
        return True
    try:
        return source.exists() and output.exists() and os.path.samefile(source, output)
    except OSError:
        return False


def paths_identify_same_file(source: str | os.PathLike[str], output: str | os.PathLike[str]) -> bool:
    """Compare normalized paths and existing filesystem aliases without creating files."""
    return _same_file_identity(Path(source).expanduser(), Path(output).expanduser())
