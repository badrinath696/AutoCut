"""Exact cumulative placement and logical duration limits."""

from fractions import Fraction
from math import ceil

from ..resources import ResourceBudgetTracker
from ..resources import ResourceDimension as D
from .models import Placement


def schedule(
    intervals: tuple[tuple[Fraction, Fraction], ...], tracker: ResourceBudgetTracker
) -> tuple[Placement, ...]:
    cursor = Fraction(0)
    placements = []
    for start, end in intervals:
        if (
            type(start) is not Fraction
            or type(end) is not Fraction
            or start < 0
            or end <= start
        ):
            raise ValueError("Expected a positive exact source interval")
        duration = end - start
        tracker.check_value(D.SOURCE_DURATION_US, ceil(duration * 1_000_000))
        next_cursor = cursor + duration
        tracker.check_value(D.AGGREGATE_DURATION_US, ceil(next_cursor * 1_000_000))
        placements.append(Placement(start, end, cursor, next_cursor))
        cursor = next_cursor
    return tuple(placements)
