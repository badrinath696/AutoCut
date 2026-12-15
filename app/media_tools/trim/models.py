"""Typed contracts for standalone trim requests and completed results."""

from __future__ import annotations

import math
import os
import stat
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_serializer,
    field_validator,
    model_validator,
)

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
        try:
            same_file = paths_identify_same_file(self.source_path, self.output_path)
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"Cannot establish path identity: {exc}") from exc
        if same_file:
            raise ValueError(
                f"source_path and output_path must identify different files: "
                f"{normalize_path(self.source_path)} and {normalize_path(self.output_path)}"
            )
        if not self.include_audio and self.audio_stream_index is not None:
            raise ValueError("audio_stream_index cannot be set when include_audio is false")
        return self


class TrimQualityReport(BaseModel):
    """Metadata-level QC outcomes.

    ``checks`` contains evaluated mandatory checks, where true means passed.
    ``passed`` must equal whether all evaluated mandatory checks passed.
    ``warnings`` are advisory and do not affect the outcome. ``unavailable_checks``
    maps unevaluable check names to their reasons; those checks are not treated
    as passes or failures. The convenience properties expose names from checks.
    """

    passed: StrictBool = Field(description="True only when every evaluated mandatory check passed.")
    checks: Mapping[StrictStr, StrictBool] = Field(
        default_factory=dict,
        description="Immutable mapping of evaluated mandatory checks to strict boolean outcomes."
    )
    warnings: tuple[StrictStr, ...] = Field(
        default_factory=tuple,
        description="Immutable advisory limitations that do not independently fail QC.",
    )
    unavailable_checks: Mapping[StrictStr, StrictStr] = Field(
        default_factory=dict,
        description="Immutable mapping of unevaluated checks to the reason required evidence is unavailable."
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("checks", "unavailable_checks", mode="before")
    @classmethod
    def mappings_required(cls, value: object) -> object:
        if not isinstance(value, Mapping):
            raise ValueError("must be a mapping")
        return value

    @field_validator("checks", "unavailable_checks")
    @classmethod
    def freeze_mapping(cls, value: Mapping[str, object]) -> Mapping[str, object]:
        return MappingProxyType(dict(value))

    @field_serializer("checks", "unavailable_checks", return_type=dict[str, object])
    def serialize_mapping(self, value: Mapping[str, object]) -> dict[str, object]:
        return dict(value)

    @field_validator("warnings")
    @classmethod
    def warning_entries_are_nonblank(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not warning.strip() for warning in value):
            raise ValueError("warning entries must not be blank")
        return value

    @model_validator(mode="after")
    def outcome_matches_checks(self) -> TrimQualityReport:
        if not self.checks:
            raise ValueError("at least one evaluated check is required")
        if self.passed != all(self.checks.values()):
            raise ValueError("passed must be true exactly when all evaluated checks pass")
        if any(not name.strip() for name in self.checks):
            raise ValueError("check names must not be blank")
        if any(not name.strip() or not reason.strip() for name, reason in self.unavailable_checks.items()):
            raise ValueError("unavailable check names and reasons must not be blank")
        if set(self.checks).intersection(self.unavailable_checks):
            raise ValueError("a check cannot be both evaluated and unavailable")
        return self

    @property
    def passed_checks(self) -> tuple[str, ...]:
        """Names of mandatory checks that passed."""
        return tuple(name for name, passed in self.checks.items() if passed)

    @property
    def failed_checks(self) -> tuple[str, ...]:
        """Names of mandatory checks that failed."""
        return tuple(name for name, passed in self.checks.items() if not passed)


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
        try:
            same_file = paths_identify_same_file(self.source_path, self.output_path)
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"Cannot establish path identity: {exc}") from exc
        if same_file:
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
    expanded = Path(path).expanduser()
    try:
        return expanded.resolve(strict=True)
    except FileNotFoundError:
        return Path(os.path.realpath(expanded, strict=os.path.ALLOW_MISSING))


def _has_non_directory_parent(path: Path) -> bool:
    for parent in path.parents:
        try:
            info = parent.stat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        return not stat.S_ISDIR(info.st_mode)
    return False


def _same_file_identity(source: Path, output: Path) -> bool:
    normalized_source = _normalized_path(source)
    output_error: NotADirectoryError | None = None
    try:
        normalized_output = _normalized_path(output)
    except NotADirectoryError as exc:
        # An output below a non-directory cannot identify an existing file.
        # Preflight still rejects the invalid parent before execution.
        output_error = exc
        normalized_output = None
    if normalized_source == normalized_output:
        return True
    # Inspect both paths even when one is absent so access failures propagate.
    try:
        source.stat()
    except FileNotFoundError:
        source_missing = True
    else:
        source_missing = False
    try:
        output.stat()
    except NotADirectoryError:
        if not _has_non_directory_parent(output):
            raise
        return False
    except FileNotFoundError:
        if output_error is not None and not _has_non_directory_parent(output):
            raise output_error
        return False
    if output_error is not None:
        raise output_error
    return False if source_missing else os.path.samefile(source, output)


def paths_identify_same_file(source: str | os.PathLike[str], output: str | os.PathLike[str]) -> bool:
    """Compare normalized paths and existing filesystem aliases without creating files."""
    return _same_file_identity(Path(source).expanduser(), Path(output).expanduser())
