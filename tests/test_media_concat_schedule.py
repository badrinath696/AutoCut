from fractions import Fraction

import pytest
from test_media_staging import tracker

from app.media_tools.concatenation.schedule import schedule
from app.media_tools.resources import ResourceDimension as D
from app.media_tools.resources import ResourceLimitExceededError


def test_t6_31_32_order_and_shared_origin():
    intervals = (
        (Fraction(5), Fraction(26, 5)),
        (Fraction(0), Fraction(2, 5)),
        (Fraction(5), Fraction(26, 5)),
    )
    result = schedule(
        intervals,
        tracker({D.SOURCE_DURATION_US: 400000, D.AGGREGATE_DURATION_US: 800000}),
    )
    assert tuple((item.output_start, item.output_end) for item in result) == (
        (0, Fraction(1, 5)),
        (Fraction(1, 5), Fraction(3, 5)),
        (Fraction(3, 5), Fraction(4, 5)),
    )


@pytest.mark.parametrize(
    "clip,aggregate,dimension",
    [
        (333333, 666667, D.SOURCE_DURATION_US),
        (333334, 666666, D.AGGREGATE_DURATION_US),
        (333334, 666667, None),
    ],
)
def test_t6_33_34_ceiling(clip, aggregate, dimension):
    budget = tracker({D.SOURCE_DURATION_US: clip, D.AGGREGATE_DURATION_US: aggregate})
    intervals = ((Fraction(0), Fraction(1, 3)),) * 2
    if dimension is None:
        assert schedule(intervals, budget)[-1].output_end == Fraction(2, 3)
    else:
        with pytest.raises(ResourceLimitExceededError) as error:
            schedule(intervals, budget)
        assert error.value.dimension == dimension
