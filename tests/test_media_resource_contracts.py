from __future__ import annotations

from threading import Barrier, Thread

import pytest
from pydantic import ValidationError

from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceCounter,
    ResourceDimension,
    ResourceLimit,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
    ResourceUsage,
)


def _budget(*limits: tuple[ResourceDimension, int]) -> ResourceBudget:
    return ResourceBudget(
        limits=tuple(
            ResourceLimit(dimension=dimension, maximum=maximum)
            for dimension, maximum in limits
        )
    )


def test_injected_budget_accepts_explicit_values_and_is_immutable() -> None:
    budget = _budget(
        (ResourceDimension.EVIDENCE_BYTES, 32),
        (ResourceDimension.FFPROBE_PROCESS_MS, 500),
    )

    assert budget.maximum_for(ResourceDimension.EVIDENCE_BYTES) == 32
    assert budget.maximum_for(ResourceDimension.CLEANUP_DEADLINE_MS) is None
    with pytest.raises(ValidationError):
        budget.limits = ()  # type: ignore[misc]
    with pytest.raises(ValidationError):
        budget.limits[0].maximum = 10  # type: ignore[misc]


@pytest.mark.parametrize("maximum", [0, -1, True, 1.5, "5", float("inf"), float("nan")])
def test_resource_limit_rejects_invalid_maxima(maximum: object) -> None:
    with pytest.raises(ValidationError):
        ResourceLimit(
            dimension=ResourceDimension.EVIDENCE_BYTES,
            maximum=maximum,
        )


def test_resource_budget_requires_at_least_one_unique_dimension() -> None:
    with pytest.raises(ValidationError):
        ResourceBudget(limits=())
    with pytest.raises(ValidationError, match="must be unique"):
        _budget(
            (ResourceDimension.OUTPUT_BYTES, 10),
            (ResourceDimension.OUTPUT_BYTES, 20),
        )


def test_cumulative_accounting_accepts_boundary_and_rejects_overage_atomically() -> None:
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.EVIDENCE_BYTES, 10))
    )

    assert tracker.consume(ResourceDimension.EVIDENCE_BYTES, 4) == 4
    assert tracker.consume(ResourceDimension.EVIDENCE_BYTES, 6) == 10
    with pytest.raises(ResourceLimitExceededError) as raised:
        tracker.consume(ResourceDimension.EVIDENCE_BYTES, 1)

    assert raised.value.maximum == 10
    assert raised.value.current == 10
    assert raised.value.requested == 1
    assert raised.value.resulting_value == 11
    assert tracker.snapshot().counters[0].used == 10


def test_zero_increment_is_valid_but_negative_bool_and_float_are_rejected() -> None:
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.EVIDENCE_RECORD_COUNT, 2))
    )

    assert tracker.consume(ResourceDimension.EVIDENCE_RECORD_COUNT, 0) == 0
    for invalid in (-1, True, 1.0, "1"):
        with pytest.raises(ValueError):
            tracker.consume(ResourceDimension.EVIDENCE_RECORD_COUNT, invalid)  # type: ignore[arg-type]


def test_unbudgeted_resource_fails_closed() -> None:
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.EVIDENCE_BYTES, 10))
    )

    with pytest.raises(ResourceNotBudgetedError):
        tracker.check_value(ResourceDimension.OUTPUT_BYTES, 1)


def test_single_value_checks_are_inclusive_and_track_observed_high_water() -> None:
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.FFPROBE_PROCESS_MS, 100))
    )

    assert tracker.check_value(ResourceDimension.FFPROBE_PROCESS_MS, 100) is None
    assert tracker.check_value(ResourceDimension.FFPROBE_PROCESS_MS, 90) is None
    with pytest.raises(ResourceLimitExceededError) as raised:
        tracker.check_value(ResourceDimension.FFPROBE_PROCESS_MS, 101)
    assert raised.value.observed_value == 101
    assert raised.value.current == 100
    assert raised.value.requested is None
    assert tracker.snapshot().counters[0].used == 100


def test_peak_accounting_tracks_high_water_mark_and_rejects_overage() -> None:
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.MEMORY_BYTES, 8))
    )

    assert tracker.observe_peak(ResourceDimension.MEMORY_BYTES, 5) == 5
    assert tracker.observe_peak(ResourceDimension.MEMORY_BYTES, 3) == 5
    assert tracker.observe_peak(ResourceDimension.MEMORY_BYTES, 8) == 8
    with pytest.raises(ResourceLimitExceededError):
        tracker.observe_peak(ResourceDimension.MEMORY_BYTES, 9)
    assert tracker.snapshot().counters[0].used == 8


def test_resource_accounting_modes_reject_misuse() -> None:
    tracker = ResourceBudgetTracker(
        _budget(
            (ResourceDimension.SOURCE_WIDTH_PX, 1920),
            (ResourceDimension.EVIDENCE_BYTES, 100),
            (ResourceDimension.AGGREGATE_DURATION_US, 1_000_000),
        )
    )

    with pytest.raises(ValueError, match="not a cumulative"):
        tracker.consume(ResourceDimension.SOURCE_WIDTH_PX, 1280)
    with pytest.raises(ValueError, match="not a peak"):
        tracker.observe_peak(ResourceDimension.EVIDENCE_BYTES, 10)
    tracker.check_value(ResourceDimension.SOURCE_WIDTH_PX, 1280)
    with pytest.raises(ValueError, match="cumulative; use consume"):
        tracker.check_value(ResourceDimension.EVIDENCE_BYTES, 10)
    # The budget exposes the unresolved aggregate-duration slot but does not
    # decide how independent A/V endpoints contribute to that total. The
    # future planner supplies the already-resolved observed total for checking.
    tracker.check_value(ResourceDimension.AGGREGATE_DURATION_US, 900_000)


def test_resource_usage_snapshot_is_frozen_and_deterministically_ordered() -> None:
    tracker = ResourceBudgetTracker(
        _budget(
            (ResourceDimension.OUTPUT_BYTES, 100),
            (ResourceDimension.EVIDENCE_BYTES, 50),
        )
    )
    tracker.consume(ResourceDimension.EVIDENCE_BYTES, 12)

    snapshot = tracker.snapshot()
    assert [counter.dimension for counter in snapshot.counters] == sorted(
        [ResourceDimension.OUTPUT_BYTES, ResourceDimension.EVIDENCE_BYTES],
        key=lambda dimension: dimension.value,
    )
    assert [counter.used for counter in snapshot.counters] == [12, 0]
    with pytest.raises(ValidationError):
        snapshot.counters[0].used = 9  # type: ignore[misc]


def test_direct_resource_usage_construction_preserves_caller_order() -> None:
    counters = (
        ResourceCounter(dimension=ResourceDimension.OUTPUT_BYTES, used=3),
        ResourceCounter(dimension=ResourceDimension.EVIDENCE_BYTES, used=2),
    )

    usage = ResourceUsage(counters=counters)

    assert usage.counters == counters
    assert [counter.dimension for counter in usage.counters] == [
        ResourceDimension.OUTPUT_BYTES,
        ResourceDimension.EVIDENCE_BYTES,
    ]


def test_concurrent_cumulative_consumption_is_atomic_and_exact() -> None:
    worker_count = 8
    attempts_per_worker = 25
    maximum = 97
    tracker = ResourceBudgetTracker(
        _budget((ResourceDimension.EVIDENCE_RECORD_COUNT, maximum))
    )
    start_barrier = Barrier(worker_count + 1)
    results: list[tuple[int, tuple[ResourceLimitExceededError, ...]] | None] = [
        None
    ] * worker_count
    unexpected_errors: list[BaseException] = []

    def consume_repeatedly(worker_index: int) -> None:
        successes = 0
        rejected: list[ResourceLimitExceededError] = []
        try:
            start_barrier.wait()
            for _ in range(attempts_per_worker):
                try:
                    tracker.consume(ResourceDimension.EVIDENCE_RECORD_COUNT, 1)
                    successes += 1
                except ResourceLimitExceededError as error:
                    rejected.append(error)
            results[worker_index] = (successes, tuple(rejected))
        except BaseException as error:
            unexpected_errors.append(error)

    workers = [
        Thread(target=consume_repeatedly, args=(index,))
        for index in range(worker_count)
    ]
    for worker in workers:
        worker.start()
    start_barrier.wait()
    for worker in workers:
        worker.join()

    assert not unexpected_errors
    assert all(not worker.is_alive() for worker in workers)
    completed = [result for result in results if result is not None]
    success_count = sum(successes for successes, _ in completed)
    rejected = [error for _, errors in completed for error in errors]
    snapshot = tracker.snapshot()
    final_count = snapshot.counters[0].used

    assert success_count == maximum
    assert len(rejected) == worker_count * attempts_per_worker - maximum
    assert final_count == maximum
    assert success_count == final_count
    assert all(
        error.current == maximum
        and error.requested == 1
        and error.resulting_value == maximum + 1
        for error in rejected
    )


def test_cancellation_timeout_and_cleanup_are_accountable_failure_reasons() -> None:
    # This contract records why evidence is incomplete; process interruption
    # and cleanup behavior remain responsibilities of future infrastructure.
    from app.media_tools.evidence import (
        EvidenceDiagnostic,
        EvidenceDiagnosticCode,
        EvidenceDiagnosticSeverity,
        EvidenceOutcome,
        EvidencePhase,
        EvidenceStatus,
    )

    for code in (
        EvidenceDiagnosticCode.CANCELLED,
        EvidenceDiagnosticCode.TIMEOUT,
        EvidenceDiagnosticCode.CLEANUP_DEADLINE_EXPIRED,
    ):
        outcome = EvidenceOutcome(
            status=EvidenceStatus.INCOMPLETE,
            diagnostics=(
                EvidenceDiagnostic(
                    phase=EvidencePhase.INPUT_PREFLIGHT,
                    code=code,
                    severity=EvidenceDiagnosticSeverity.ERROR,
                    message=code.value,
                ),
            ),
        )
        assert not outcome.is_complete
