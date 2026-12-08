"""Injected resource budgets and deterministic per-job accounting contracts.

These contracts do not supply production limits or enforce operating-system,
process, or media-tool behavior. Callers provide explicit limits for tests or
for a future approved job configuration.
"""

from __future__ import annotations

from enum import StrEnum
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator


class ResourceDimension(StrEnum):
    """Resource counters named with their authoritative units and scope."""

    SOURCE_CLIP_COUNT = "source_clip_count_per_job"
    SOURCE_DURATION_US = "source_duration_us_per_clip"
    # The limit slot is available; the stream-endpoint aggregation basis stays
    # unresolved in the concatenation design and is not calculated here.
    AGGREGATE_DURATION_US = "aggregate_duration_us_per_job"
    SOURCE_WIDTH_PX = "source_width_px_per_clip"
    SOURCE_HEIGHT_PX = "source_height_px_per_clip"
    SOURCE_PIXEL_COUNT = "source_pixel_count_per_frame"
    OUTPUT_WIDTH_PX = "output_width_px"
    OUTPUT_HEIGHT_PX = "output_height_px"
    OUTPUT_PIXEL_COUNT = "output_pixel_count_per_frame"
    STAGED_SOURCE_BYTES = "staged_source_bytes_per_clip"
    AGGREGATE_STAGED_SOURCE_BYTES = "aggregate_staged_source_bytes_per_job"
    TEMPORARY_DISK_BYTES = "temporary_disk_bytes_peak_per_job"
    OUTPUT_BYTES = "output_bytes"
    EVIDENCE_BYTES = "evidence_bytes_per_job"
    EVIDENCE_RECORD_COUNT = "evidence_record_count_per_job"
    EVIDENCE_RECORD_BYTES = "evidence_record_bytes"
    EVIDENCE_SPOOL_BYTES = "evidence_spool_bytes_per_job"
    FFPROBE_PROCESS_MS = "ffprobe_process_ms"
    EVIDENCE_JOB_MS = "evidence_job_ms"
    FFMPEG_PROCESS_MS = "ffmpeg_process_ms"
    JOB_WALL_MS = "job_wall_ms"
    TERMINATION_GRACE_MS = "termination_grace_ms"
    CLEANUP_DEADLINE_MS = "cleanup_deadline_ms"
    MEMORY_BYTES = "memory_bytes_per_job"
    EVIDENCE_QUEUE_RECORD_COUNT = "evidence_queue_record_count"
    CONCURRENT_JOB_COUNT = "concurrent_job_count"


class ResourceBudgetError(ValueError):
    """Base class for invalid or exceeded injected resource budgets."""


class ResourceNotBudgetedError(ResourceBudgetError):
    """Raised when accounting is requested for a missing budget dimension."""

    def __init__(self, dimension: ResourceDimension) -> None:
        self.dimension = dimension
        super().__init__(f"No resource limit is configured for {dimension.value}")


class ResourceLimitExceededError(ResourceBudgetError):
    """Raised when an observed value or increment exceeds an inclusive bound."""

    def __init__(
        self,
        dimension: ResourceDimension,
        *,
        maximum: int,
        observed_value: int,
        current: int | None = None,
        requested: int | None = None,
    ) -> None:
        self.dimension = dimension
        self.maximum = maximum
        self.current = current
        self.requested = requested
        self.observed_value = observed_value
        self.resulting_value = observed_value
        if requested is None:
            message = f"observed {observed_value} > {maximum}"
        else:
            message = f"{current} + {requested} = {observed_value} > {maximum}"
        super().__init__(f"Resource limit exceeded for {dimension.value}: {message}")


class ResourceLimit(BaseModel):
    """One positive, explicitly unit-scoped maximum for a resource counter."""

    dimension: ResourceDimension
    maximum: StrictInt = Field(gt=0)

    model_config = ConfigDict(frozen=True, extra="forbid")


class ResourceBudget(BaseModel):
    """Immutable explicitly injected limits; it has no production defaults."""

    limits: tuple[ResourceLimit, ...] = Field(min_length=1)

    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("limits")
    @classmethod
    def dimensions_are_unique(
        cls, value: tuple[ResourceLimit, ...]
    ) -> tuple[ResourceLimit, ...]:
        dimensions = [limit.dimension for limit in value]
        if len(dimensions) != len(set(dimensions)):
            raise ValueError("resource budget dimensions must be unique")
        return value

    def maximum_for(self, dimension: ResourceDimension) -> int | None:
        """Return the configured maximum, or ``None`` when not budgeted."""
        for limit in self.limits:
            if limit.dimension == dimension:
                return limit.maximum
        return None


class ResourceCounter(BaseModel):
    """An immutable used-value snapshot for one explicitly budgeted dimension."""

    dimension: ResourceDimension
    used: StrictInt = Field(ge=0)

    model_config = ConfigDict(frozen=True, extra="forbid")


class ResourceUsage(BaseModel):
    """Immutable counters; tracker snapshots use stable enum-value ordering.

    Direct construction preserves the tuple order supplied by the caller.
    """

    counters: tuple[ResourceCounter, ...]

    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("counters")
    @classmethod
    def dimensions_are_unique(
        cls, value: tuple[ResourceCounter, ...]
    ) -> tuple[ResourceCounter, ...]:
        dimensions = [counter.dimension for counter in value]
        if len(dimensions) != len(set(dimensions)):
            raise ValueError("resource usage dimensions must be unique")
        return value


class ResourceBudgetTracker:
    """Thread-safe accounting against an explicitly supplied test/job budget.

    The maximum itself is inclusive: an increment reaching it succeeds, while
    an increment that would exceed it fails without changing the counter.
    ``consume`` is for cumulative dimensions; ``check_value`` is for an
    individual bounded value such as one process duration; ``observe_peak``
    records a high-water mark. This class does not measure time, interrupt
    work, or perform cleanup.
    """

    __slots__ = ("_budget", "_lock", "_used")

    _CUMULATIVE_DIMENSIONS = frozenset(
        {
            ResourceDimension.SOURCE_CLIP_COUNT,
            ResourceDimension.AGGREGATE_STAGED_SOURCE_BYTES,
            ResourceDimension.EVIDENCE_BYTES,
            ResourceDimension.EVIDENCE_RECORD_COUNT,
            ResourceDimension.EVIDENCE_SPOOL_BYTES,
        }
    )

    _PEAK_DIMENSIONS = frozenset(
        {
            ResourceDimension.TEMPORARY_DISK_BYTES,
            ResourceDimension.MEMORY_BYTES,
            ResourceDimension.EVIDENCE_QUEUE_RECORD_COUNT,
            ResourceDimension.CONCURRENT_JOB_COUNT,
        }
    )

    def __init__(self, budget: ResourceBudget) -> None:
        if not isinstance(budget, ResourceBudget):
            raise TypeError("budget must be a ResourceBudget")
        self._budget = budget
        self._lock = Lock()
        self._used = {limit.dimension: 0 for limit in budget.limits}

    @property
    def budget(self) -> ResourceBudget:
        return self._budget

    def consume(self, dimension: ResourceDimension, amount: int) -> int:
        """Add a non-negative amount and return the new total, atomically."""
        self._validate_amount(dimension, amount)
        if dimension not in self._CUMULATIVE_DIMENSIONS:
            raise ValueError(f"{dimension.value} is not a cumulative resource dimension")
        maximum = self._require_maximum(dimension)
        with self._lock:
            current = self._used[dimension]
            resulting_value = current + amount
            self._raise_if_over_limit(
                dimension, maximum, current=current, requested=amount
            )
            self._used[dimension] = resulting_value
            return resulting_value

    def check_value(self, dimension: ResourceDimension, value: int) -> None:
        """Check and record a non-cumulative observed high-water value."""
        self._validate_amount(dimension, value)
        if dimension in self._CUMULATIVE_DIMENSIONS:
            raise ValueError(f"{dimension.value} is cumulative; use consume")
        maximum = self._require_maximum(dimension)
        with self._lock:
            current = self._used[dimension]
            if value > maximum:
                raise ResourceLimitExceededError(
                    dimension,
                    maximum=maximum,
                    observed_value=value,
                    current=current,
                )
            if value > current:
                self._used[dimension] = value

    def observe_peak(self, dimension: ResourceDimension, value: int) -> int:
        """Record the largest observed value for a peak-scoped dimension."""
        self._validate_amount(dimension, value)
        if dimension not in self._PEAK_DIMENSIONS:
            raise ValueError(f"{dimension.value} is not a peak resource dimension")
        maximum = self._require_maximum(dimension)
        with self._lock:
            current = self._used[dimension]
            if value > maximum:
                raise ResourceLimitExceededError(
                    dimension,
                    maximum=maximum,
                    observed_value=value,
                    current=current,
                )
            if value > current:
                self._used[dimension] = value
            return self._used[dimension]

    def _require_maximum(self, dimension: ResourceDimension) -> int:
        maximum = self._budget.maximum_for(dimension)
        if maximum is None:
            raise ResourceNotBudgetedError(dimension)
        return maximum

    @staticmethod
    def _validate_amount(dimension: ResourceDimension, amount: int) -> None:
        if not isinstance(dimension, ResourceDimension):
            raise TypeError("dimension must be a ResourceDimension")
        if type(amount) is not int or amount < 0:
            raise ValueError("amount must be a non-negative integer")

    @staticmethod
    def _raise_if_over_limit(
        dimension: ResourceDimension,
        maximum: int,
        *,
        current: int,
        requested: int,
    ) -> None:
        if current + requested > maximum:
            raise ResourceLimitExceededError(
                dimension,
                maximum=maximum,
                observed_value=current + requested,
                current=current,
                requested=requested,
            )

    def snapshot(self) -> ResourceUsage:
        """Return a stable snapshot with one counter per configured dimension."""
        with self._lock:
            counters = tuple(
                ResourceCounter(dimension=dimension, used=used)
                for dimension, used in sorted(
                    self._used.items(), key=lambda item: item[0].value
                )
            )
        return ResourceUsage(counters=counters)
