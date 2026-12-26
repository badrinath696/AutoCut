"""Independent Task 5 oracles, written before the implementation."""

from fractions import Fraction as F

import pytest

from app.media_tools.concat_validation import CadenceObserver, ValidationError
from app.media_tools.decoded_evidence import FrameAccumulator
from app.media_tools.evidence import EvidenceOutcome, EvidenceStatus, EvidenceTimeline
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceLimit,
)
from app.media_tools.resources import ResourceDimension as D

GRID = [
    (F(24000, 1001), 5005),
    (F(24), 5000),
    (F(25), 4800),
    (F(30000, 1001), 4004),
    (F(30), 4000),
    (F(50), 2400),
    (F(60000, 1001), 2002),
    (F(60), 2000),
]


def tracker():
    return ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d,
                    maximum=65536 if d == D.EVIDENCE_RECORD_BYTES else 10000000,
                )
                for d in D
            )
        )
    )


def classify(
    pts,
    duration,
    base=F(1, 120000),
    supported=(
        F(24000, 1001),
        F(24),
        F(25),
        F(30000, 1001),
        F(30),
        F(50),
        F(60000, 1001),
        F(60),
    ),
):
    context = object()
    observer = CadenceObserver(tracker(), context, 0, base, supported)
    accumulator = FrameAccumulator(
        0,
        "video",
        base,
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        observer=observer.accept,
    )
    for i, pts_value in enumerate(pts):
        fields = {"stream_index": "0", "media_type": "video", "pts": str(pts_value)}
        value = duration[i] if isinstance(duration, list) else duration
        if value is not None:
            fields["duration"] = str(value)
        accumulator.accept(("frame", fields))
    outcome = EvidenceOutcome(
        status=EvidenceStatus.COMPLETE, value=accumulator.summary()
    )
    return observer.finish(outcome, context)


@pytest.mark.parametrize("rate,delta", GRID)
def test_t5_01_exact_grid(rate, delta):
    result = classify([0, delta, 2 * delta], delta)
    assert result.rate == rate and result.count == 3
    assert result.end == F(3 * delta, 120000)


def test_t5_02_nonzero_origin():
    result = classify([600000, 604800, 609600], 4800)
    assert (result.rate, result.start, result.end, result.duration) == (
        F(25),
        F(5),
        F(128, 25),
        F(3, 25),
    )


@pytest.mark.parametrize(
    "pts,duration,base",
    [
        ([0], 4800, F(1, 120000)),
        ([0, 4800], 4800, F(1, 120000)),
        ([0, 4800, 14400, 19200], 4800, F(1, 120000)),
        ([0, 4800, 9601, 14400], 4800, F(1, 120000)),
        ([0, 4800, 10800, 15600], 4800, F(1, 120000)),
        ([0, 2000, 4000, 6000], 2000, F(1, 51000)),
        (list(range(10)), 1, F(1, 25)),
        ([0, 1, 2, 3, 4, 6, 7, 8, 9, 10], 1, F(1, 25)),
        ([0, 500, 1000], 500, F(1, 15000)),
        ([0, 33, 67, 100, 133], 33, F(1, 1000)),
        ([0, 4800, 9600], None, F(1, 120000)),
        ([0, 4800, 9600], 0, F(1, 120000)),
        ([0, 4800, 9600], -1, F(1, 120000)),
        ([0, 4800, 9600], 4799, F(1, 120000)),
        ([0, 4800, 9600], 4801, F(1, 120000)),
        ([0, 4800, 9600], [4799, 4800, 4800], F(1, 120000)),
    ],
)
def test_t5_03_05_to_12_16_to_18_reject(pts, duration, base):
    with pytest.raises(ValidationError):
        classify(pts, duration, base)


def test_t5_11_inclusive_boundary_and_subset():
    with pytest.raises(ValidationError):
        classify([0, 500, 1000], 500, F(1, 15000), (F(30),))
    assert classify([0, 500, 1000, 1500], 500, F(1, 15000)).rate == F(30)


def test_t5_15_18_direct_endpoint_optional_duration():
    assert classify([0, 4800, 9600], [None, None, 4800]).end == F(3, 25)


# Additional tests use explicit trusted-context fixtures, never filenames as proof.
from dataclasses import replace

from app.media_tools.concat_validation import (
    CompatibilityFacts,
    MappedInterval,
    MappingEvidence,
    MetadataObservation,
    common_interval,
    compare_interval,
    require_compatible,
    validate_metadata,
)
from app.media_tools.decoded_evidence import EvidenceResourceError
from app.media_tools.evidence import (
    EvidenceDiagnostic,
    EvidenceDiagnosticSeverity,
    EvidencePhase,
)
from app.media_tools.evidence import EvidenceDiagnosticCode as Code
from app.media_tools.resources import (
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)


def mapped(start=F(0), end=F(1, 5), context=None, stream=0):
    context = context if context is not None else object()
    return MappedInterval(
        context, stream, EvidenceTimeline.PER_CLIP_PRESENTATION, start, end
    )


def proof(video, audio):
    return MappingEvidence(
        video.context,
        video.stream,
        audio.stream,
        video.timeline,
        ((video.start, video.start), (video.end, video.end)),
        ((audio.start, audio.start), (audio.end, audio.end)),
    )


@pytest.mark.parametrize(
    "start,end",
    [
        (F(5), F(26, 5)),
        (F(0), F(1, 5)),
        (F(0), F(2, 5)),
        (F(0), F(1001, 2000)),
        (F(0), F(1, 20)),
    ],
)
def test_t5_22_23_28_29_30_common_intervals(start, end):
    context = object()
    v = mapped(start, end, context)
    a = mapped(start, end, context, 1)
    assert common_interval(v, a, "require_audio", proof(v, a)) == v


@pytest.mark.parametrize(
    "vs,ve,as_,ae",
    [
        (F(-1), F(1), F(-1), F(1)),
        (F(0), F(2, 5), F(1, 48000), F(2, 5)),
        (F(0), F(2, 5), F(0), F(11, 25)),
        (F(0), F(2, 5), F(0), F(19199, 48000)),
        (F(0), F(2, 5), F(0), F(19201, 48000)),
        (F(0), F(1001, 2500), F(0), F(19219, 48000)),
        (F(0), F(1001, 2500), F(0), F(19220, 48000)),
    ],
)
def test_t5_24_25_27_28_29_reject_intervals(vs, ve, as_, ae):
    context = object()
    v = mapped(vs, ve, context)
    a = mapped(as_, ae, context, 1)
    with pytest.raises(ValidationError):
        common_interval(v, a, "require_audio", proof(v, a))


def test_t5_26_mapping_and_t5_31_policy():
    v = mapped()
    a = mapped(context=v.context, stream=1)
    for evidence in (
        None,
        True,
        replace(proof(v, a), context=object()),
        replace(proof(v, a), audio_anchors=((F(0), F(1)), (F(1, 5), F(6, 5)))),
    ):
        with pytest.raises(ValidationError):
            common_interval(v, a, "require_audio", evidence)
    with pytest.raises(ValidationError):
        common_interval(v, mapped(stream=1), "require_audio", proof(v, a))
    assert common_interval(v, None, "video_only", None) == v
    for policy in ("require_audio", "preserve_if_present"):
        with pytest.raises(ValidationError):
            common_interval(v, None, policy, None)


def facts(rate=F(25)):
    return CompatibilityFacts(
        "nut",
        None,
        "ffv1",
        64,
        48,
        F(1),
        F(4, 3),
        "yuv420p",
        "progressive",
        "bt709",
        "bt709",
        "bt709",
        "tv",
        0,
        rate,
        "pcm_s16le",
        48000,
        "mono",
    )


def test_t5_32_33_reference():
    require_compatible(facts(), facts(F(50, 2)), "require_audio")
    for rate in (F(30000, 1001), F(30)):
        with pytest.raises(ValidationError):
            require_compatible(facts(), facts(rate), "require_audio")
    require_compatible(
        replace(facts(), audio_codec=None, sample_rate=None, layout=None),
        replace(facts(), audio_codec=None, sample_rate=None, layout=None),
        "video_only",
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("container", "mov,mp4,m4a,3gp,3g2,mj2"),
        ("container", "matroska,webm"),
        ("container", "mp4"),
        ("header", "ebml"),
        ("video_codec", "h264"),
        ("width", 128),
        ("height", 96),
        ("sar", F(2)),
        ("dar", F(16, 9)),
        ("pixel_format", "yuv444p"),
        ("sample_rate", 44100),
        ("layout", "stereo"),
        ("color_space", None),
        ("rotation", 90),
        ("audio_codec", "aac"),
        ("field_order", "interlaced"),
        ("color_range", "pc"),
    ],
)
def test_t5_34_35_36_compatibility_reject(field, value):
    with pytest.raises(ValidationError):
        require_compatible(facts(), replace(facts(), **{field: value}), "require_audio")


def test_t5_37_exact_comparison():
    v = mapped(end=F(2, 5))
    compare_interval(v, replace(v, end=F(4, 10)))
    for invalid in (
        None,
        replace(v, end=F(2, 5) + F(1, 120000)),
        replace(v, timeline=EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION),
    ):
        with pytest.raises(ValidationError):
            compare_interval(v, invalid)


def test_t5_38_metadata():
    good = MetadataObservation(
        (),
        (),
        ("encoder",),
        ("color", "aspect", "rotation"),
        ("color", "aspect", "rotation"),
    )
    validate_metadata(good)
    for bad in (
        None,
        replace(good, inherited_tags=("title",)),
        replace(good, inherited_chapters=("chapter",)),
        replace(good, observed_semantics=("aspect",)),
        replace(good, structural_tags=("arbitrary",)),
    ):
        with pytest.raises(ValidationError):
            validate_metadata(bad)


def observer_fixture():
    context = object()
    o = CadenceObserver(tracker(), context, 0, F(1, 120000), (F(25),))
    a = FrameAccumulator(
        0,
        "video",
        F(1, 120000),
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        observer=o.accept,
    )
    for pts in (0, 4800, 9600):
        a.accept(
            (
                "frame",
                {
                    "stream_index": "0",
                    "media_type": "video",
                    "pts": str(pts),
                    "duration": "4800",
                },
            )
        )
    return o, context, a.summary()


@pytest.mark.parametrize(
    "field,value",
    [
        ("frame_count", 4),
        ("first_pts", 1),
        ("last_pts", 9601),
        ("stream_index", 1),
        ("media_type", "audio"),
        ("endpoint", None),
    ],
)
def test_t5_20_summary_reconciliation(field, value):
    o, c, s = observer_fixture()
    with pytest.raises(ValidationError):
        o.finish(
            EvidenceOutcome(
                status=EvidenceStatus.COMPLETE,
                value=s.model_copy(update={field: value}),
            ),
            c,
        )


def test_t5_19_21_failed_and_stale():
    for status in (
        EvidenceStatus.FAILED,
        EvidenceStatus.INCOMPLETE,
        EvidenceStatus.UNAVAILABLE,
    ):
        for code in (Code.CANCELLED, Code.TIMEOUT, Code.INCOMPLETE_OUTPUT):
            o, c, s = observer_fixture()
            outcome = EvidenceOutcome(
                status=status,
                diagnostics=(
                    EvidenceDiagnostic(
                        phase=EvidencePhase.INPUT_PREFLIGHT,
                        code=code,
                        severity=EvidenceDiagnosticSeverity.ERROR,
                        message="fixture",
                    ),
                ),
            )
            with pytest.raises(ValidationError) as error:
                o.finish(outcome, c)
            assert error.value.outcome is outcome
            with pytest.raises(ValidationError):
                o.finish(EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=s), c)
    o, c, s = observer_fixture()
    with pytest.raises(ValidationError):
        o.finish(EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=s), object())
    with pytest.raises(ValidationError):
        o.finish(EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=s), c)


@pytest.mark.parametrize(
    "rates,base",
    [
        ((F(25), F(50, 2)), F(1, 120000)),
        ((F(0),), F(1, 120000)),
        ((F(-25),), F(1, 120000)),
        ((F(51, 2),), F(1, 120000)),
        ((25.0,), F(1, 120000)),
        ((), F(1, 120000)),
        ((F(25),), F(0)),
        ((F(25),), 0.01),
    ],
)
def test_t5_14_invalid_configuration(rates, base):
    with pytest.raises(ValidationError):
        CadenceObserver(tracker(), object(), 0, base, rates)


@pytest.mark.parametrize("pts", ["0.1", None, 1.0, True, "", "x"])
def test_t5_04_14_missing_malformed_pts(pts):
    o = CadenceObserver(tracker(), object(), 0, F(1, 120000), (F(25),))
    with pytest.raises(ValidationError):
        o.accept(
            {"pts": pts, "duration": "4800", "stream_index": "0", "media_type": "video"}
        )


def test_t5_03_empty_and_t5_04_order():
    for values in ([], ["0", "0"], ["4800", "0"]):
        o = CadenceObserver(tracker(), object(), 0, F(1, 120000), (F(25),))
        with pytest.raises(ValidationError):
            for p in values:
                o.accept(
                    {
                        "pts": p,
                        "duration": "4800",
                        "stream_index": "0",
                        "media_type": "video",
                    }
                )
            o.finish(EvidenceOutcome(status=EvidenceStatus.NOT_COLLECTED), o.context)


@pytest.mark.parametrize("count", [5000, 20000])
def test_t5_39_bounded_state(count, tmp_path):
    result = classify(range(0, count * 4800, 4800), 4800)
    assert (result.count, result.end) == (count, F(count, 25))
    assert list(tmp_path.iterdir()) == []


def test_t5_40_memory_failure():
    for dimension in (D.MEMORY_BYTES, D.EVIDENCE_RECORD_BYTES):
        t = ResourceBudgetTracker(
            ResourceBudget(
                limits=tuple(
                    ResourceLimit(dimension=d, maximum=10000000)
                    for d in D
                    if d != dimension
                )
            )
        )
        with pytest.raises(EvidenceResourceError) as error:
            CadenceObserver(t, object(), 0, F(1, 120000), (F(25),))
        assert isinstance(error.value.__cause__, ResourceNotBudgetedError)
        assert error.value.__cause__.dimension == dimension
    t = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d, maximum=1 if d == D.MEMORY_BYTES else 10000000
                )
                for d in D
            )
        )
    )
    with pytest.raises(EvidenceResourceError) as error:
        CadenceObserver(t, object(), 0, F(1, 120000), (F(25),))
    assert isinstance(error.value.__cause__, ResourceLimitExceededError)
    assert error.value.__cause__.dimension == D.MEMORY_BYTES


def test_t5_30_effective_audio_adapter_and_failed_evidence():
    from app.media_tools.concat_validation import mapped_audio
    from app.media_tools.decoded_evidence import DecodedSummary
    from app.media_tools.evidence import EvidenceTime
    from app.media_tools.models import RationalValue

    start = EvidenceTime(
        seconds=RationalValue(numerator=0, denominator=1),
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )
    end = start.model_copy(
        update={"seconds": RationalValue(numerator=1, denominator=20)}
    )
    summary = DecodedSummary(
        stream_index=1,
        media_type="audio",
        frame_count=3,
        first_pts=-1024,
        last_pts=2048,
        time_base=RationalValue(numerator=1, denominator=48000),
        samples=2400,
        sample_rate=48000,
        effective_audio_start=start,
        endpoint=end,
    )
    outcome = EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=summary)
    context = object()
    interval = mapped_audio(outcome, context)
    assert (interval.start, interval.end) == (F(0), F(1, 20))
    assert summary.first_pts == -1024 and summary.samples == 2400
    diagnostic = EvidenceDiagnostic(
        phase=EvidencePhase.INPUT_PREFLIGHT,
        code=Code.CONTRADICTORY_EVIDENCE,
        severity=EvidenceDiagnosticSeverity.ERROR,
        message="fixture",
    )
    failed = EvidenceOutcome(status=EvidenceStatus.FAILED, diagnostics=(diagnostic,))
    with pytest.raises(ValidationError) as error:
        mapped_audio(failed, context)
    assert error.value.outcome is failed


def test_t5_20_time_base_and_coordinate_mismatch():
    from app.media_tools.models import RationalValue

    for update in ({"time_base": RationalValue(numerator=1, denominator=1000)},):
        o, c, s = observer_fixture()
        with pytest.raises(ValidationError):
            o.finish(
                EvidenceOutcome(
                    status=EvidenceStatus.COMPLETE, value=s.model_copy(update=update)
                ),
                c,
            )
    o, c, s = observer_fixture()
    endpoint = s.endpoint.model_copy(
        update={"timeline": EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION}
    )
    with pytest.raises(ValidationError):
        o.finish(
            EvidenceOutcome(
                status=EvidenceStatus.COMPLETE,
                value=s.model_copy(update={"endpoint": endpoint}),
            ),
            c,
        )


def test_t5_40_simultaneous_memory_and_no_duplicate_charges():
    t = tracker()
    observer = CadenceObserver(t, object(), 0, F(1, 120000), (F(25),))
    used = {c.dimension: c.used for c in t.snapshot().counters}
    assert used[D.MEMORY_BYTES] == observer.memory_allowance
    assert observer.memory_allowance > observer.state_allowance + 8 * 65536
    assert used[D.EVIDENCE_BYTES] == used[D.EVIDENCE_RECORD_COUNT] == 0
    limits = tuple(
        ResourceLimit(
            dimension=limit.dimension,
            maximum=observer.memory_allowance - 1
            if limit.dimension == D.MEMORY_BYTES
            else limit.maximum,
        )
        for limit in t.budget.limits
    )
    with pytest.raises(EvidenceResourceError) as error:
        CadenceObserver(
            ResourceBudgetTracker(ResourceBudget(limits=limits)),
            object(),
            0,
            F(1, 120000),
            (F(25),),
        )
    assert error.value.__cause__.dimension == D.MEMORY_BYTES


@pytest.mark.parametrize("hint", [None, "999/1", "0/0", "30000/1001"])
def test_t5_13_metadata_hint_cannot_establish_cadence(hint):
    context = object()
    observer = CadenceObserver(tracker(), context, 0, F(1, 120000), (F(25),))
    accumulator = FrameAccumulator(
        0, "video", F(1, 120000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    for pts in (0, 4800, 9600):
        record = {
            "pts": str(pts),
            "duration": "4800",
            "stream_index": "0",
            "media_type": "video",
        }
        accumulator.accept(("frame", record))
        observer.accept(dict(record, r_frame_rate=hint, avg_frame_rate=hint))
    result = observer.finish(
        EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=accumulator.summary()),
        context,
    )
    assert result.rate == F(25)
    with pytest.raises(ValidationError):
        classify([0, 4800, 9601], 4800)


def test_t5_39_retained_candidate_state_and_allocations():
    import tracemalloc

    context = object()
    o = CadenceObserver(tracker(), context, 0, F(1, 120000), (F(25),))
    tracemalloc.start()
    try:
        for k in range(20000):
            o.accept(
                {
                    "pts": str(k * 4800),
                    "duration": "4800",
                    "stream_index": "0",
                    "media_type": "video",
                }
            )
            if k in (4999, 19999):
                assert (
                    len(o.low)
                    == len(o.high)
                    == len(o.periods)
                    == len(o.duration_ok)
                    == 8
                )
        current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert current < 100000 and peak < 100000
    assert o.count == 20000 and o.last == 95995200


def test_t5_21_completed_observer_cannot_finalize_twice():
    o, c, s = observer_fixture()
    result = EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=s)
    o.finish(result, c)
    with pytest.raises(ValidationError):
        o.finish(result, c)


@pytest.mark.parametrize(
    "field,value",
    [("color_space", "unknown"), ("field_order", "unknown"), ("sample_rate", 48000.0)],
)
def test_t5_35_unavailable_required_facts(field, value):
    invalid = replace(facts(), **{field: value})
    with pytest.raises(ValidationError):
        require_compatible(invalid, invalid, "require_audio")


def test_t5_38_missing_inspection_field_is_not_empty_observation():
    missing = MetadataObservation(None, (), ("encoder",), ("color",), ("color",))
    with pytest.raises(ValidationError):
        validate_metadata(missing)


def test_t5_19_21_owned_traversal_preserves_original_resource_failure(
    monkeypatch, tmp_path
):
    from app.media_tools.concat_validation import collect_video
    from app.media_tools.decoded_evidence import EvidenceJob

    job = EvidenceJob(tracker())
    failure = EvidenceResourceError(EvidencePhase.INPUT_PREFLIGHT)
    failure.add_note(
        "Subprocess cleanup also failed (1 secondary diagnostic; details redacted)."
    )

    def fail(*args, **kwargs):
        raise failure

    monkeypatch.setattr(job, "collect", fail)
    with pytest.raises(EvidenceResourceError) as caught:
        collect_video(
            job, "unused", tmp_path / "unused", object(), 0, F(1, 120000), (F(25),)
        )
    assert caught.value is failure and caught.value.__notes__ == failure.__notes__


def test_t5_32_independently_classified_rate_equality():
    from app.media_tools.concat_validation import require_same_rate

    left = classify([0, 4800, 9600], 4800)
    equal = classify([600000, 604800, 609600], 4800)
    require_same_rate(left, equal)
    for delta in (4004, 4000):
        with pytest.raises(ValidationError):
            require_same_rate(left, classify([0, delta, 2 * delta], delta))


def test_t5_22_exact_stream_time_bases_and_t5_32_close_rates():
    from app.media_tools.concat_validation import mapped_audio, require_same_rate
    from app.media_tools.decoded_evidence import DecodedSummary
    from app.media_tools.evidence import EvidenceTime
    from app.media_tools.models import RationalValue

    context = object()
    cadence = classify([600000, 604800, 609600, 614400, 619200], 4800)
    summary = DecodedSummary(
        stream_index=1,
        media_type="audio",
        frame_count=1,
        first_pts=240000,
        last_pts=240000,
        time_base=RationalValue(numerator=1, denominator=48000),
        samples=9600,
        sample_rate=48000,
        effective_audio_start=EvidenceTime(
            seconds=RationalValue(numerator=5, denominator=1),
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
        endpoint=EvidenceTime(
            seconds=RationalValue(numerator=26, denominator=5),
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
    )
    audio = mapped_audio(
        EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=summary), context
    )
    video = mapped(cadence.start, cadence.end, context)
    mapping = MappingEvidence(
        context,
        0,
        1,
        EvidenceTimeline.PER_CLIP_PRESENTATION,
        ((F(5), F(5)), (F(26, 5), F(26, 5))),
        ((F(5), F(5)), (F(26, 5), F(26, 5))),
    )
    interval = common_interval(video, audio, "require_audio", mapping)
    assert (interval.start, interval.end, interval.end - interval.start) == (
        F(5),
        F(26, 5),
        F(1, 5),
    )
    with pytest.raises(ValidationError):
        require_same_rate(
            classify([0, 4000, 8000], 4000), classify([0, 4004, 8008], 4004)
        )


def test_t5_26_mapping_anchors_require_exact_rationals():
    v = mapped()
    a = mapped(context=v.context, stream=1)
    invalid = replace(proof(v, a), video_anchors=((0.0, 0.0), (F(1, 5), F(1, 5))))
    with pytest.raises(ValidationError):
        common_interval(v, a, "require_audio", invalid)


@pytest.mark.parametrize(
    "value", ["   ", "unknown", "unspecified", True, " N/A ", None]
)
def test_f01_layout(value):
    invalid = replace(facts(), layout=value)
    with pytest.raises(ValidationError):
        require_compatible(invalid, invalid, "require_audio")


@pytest.mark.parametrize(
    "field",
    [
        "pixel_format",
        "field_order",
        "color_space",
        "color_transfer",
        "color_primaries",
        "color_range",
    ],
)
def test_f01_unavailable_presentation(field):
    invalid = replace(facts(), **{field: " UnKnOwN "})
    with pytest.raises(ValidationError):
        require_compatible(invalid, invalid, "require_audio")


@pytest.mark.parametrize("stream", [False, -1, 0.0, "0"])
def test_f02_invalid_interval_stream(stream):
    with pytest.raises(ValidationError):
        common_interval(mapped(stream=stream), None, "video_only", None)


@pytest.mark.parametrize(
    "field,stream",
    [("video_stream", False), ("audio_stream", True), ("video_stream", -1)],
)
def test_f02_invalid_mapping_stream(field, stream):
    video = mapped()
    audio = mapped(context=video.context, stream=1)
    with pytest.raises(ValidationError):
        common_interval(
            video,
            audio,
            "require_audio",
            replace(proof(video, audio), **{field: stream}),
        )


@pytest.mark.parametrize("duration", [None, 0, -1])
def test_f03_t5_16_invalid_final_duration_only(duration):
    pts = [0, 4800, 9600]
    assert classify(pts, [4800, 4800, 4800]).end == F(3, 25)
    message = (
        "Insufficient direct cadence evidence"
        if duration is None
        else "Invalid explicit duration"
    )
    with pytest.raises(ValidationError, match=message):
        classify(pts, [4800, 4800, duration])


def test_f04_video_only_interval():
    video = mapped()
    audio = mapped(context=video.context, stream=1)
    assert common_interval(video, None, "video_only", None) == video
    for selected, mapping in ((audio, None), (None, proof(video, audio))):
        with pytest.raises(ValidationError):
            common_interval(video, selected, "video_only", mapping)


@pytest.mark.parametrize("field", ["audio_codec", "sample_rate", "layout"])
def test_f04_video_only_facts(field):
    clean = replace(facts(), audio_codec=None, sample_rate=None, layout=None)
    require_compatible(clean, clean, "video_only")
    with pytest.raises(ValidationError):
        require_compatible(
            clean, replace(clean, **{field: getattr(facts(), field)}), "video_only"
        )


@pytest.mark.parametrize(
    "codes,expected",
    [
        ((Code.CANCELLED,), Code.CANCELLED),
        ((Code.TIMEOUT,), Code.TIMEOUT),
        ((Code.INCOMPLETE_OUTPUT,), Code.INCOMPLETE_OUTPUT),
        ((Code.TIMEOUT, Code.CANCELLED), Code.INCOMPLETE_OUTPUT),
    ],
)
def test_f05_authoritative_failure(codes, expected):
    from app.media_tools.concat_validation import mapped_audio

    status = (
        EvidenceStatus.INCOMPLETE
        if codes == (Code.INCOMPLETE_OUTPUT,)
        else EvidenceStatus.FAILED
    )
    outcome = EvidenceOutcome(
        status=status,
        diagnostics=tuple(
            EvidenceDiagnostic(
                phase=EvidencePhase.OUTPUT_QC,
                code=code,
                severity=EvidenceDiagnosticSeverity.ERROR,
                message="Fixture failure",
            )
            for code in codes
        ),
    )
    observer, context, _ = observer_fixture()
    for validate in (observer.finish, mapped_audio):
        with pytest.raises(ValidationError) as error:
            validate(outcome, context)
        assert error.value.outcome is outcome
        assert error.value.code == expected


def test_f05_initialization_resource_phase(monkeypatch, tmp_path):
    from app.media_tools.concat_validation import collect_video
    from app.media_tools.decoded_evidence import EvidenceJob

    budget = tracker()
    job = EvidenceJob(budget)
    cause = ResourceLimitExceededError(D.MEMORY_BYTES, maximum=1, observed_value=806912)

    def reject(*args):
        raise cause

    monkeypatch.setattr(ResourceBudgetTracker, "observe_peak", reject)
    monkeypatch.setattr(job, "collect", lambda *a: pytest.fail("traversal started"))
    with pytest.raises(EvidenceResourceError) as error:
        collect_video(
            job,
            "unused",
            tmp_path / "unused",
            object(),
            0,
            F(1, 120000),
            (F(25),),
            phase=EvidencePhase.OUTPUT_QC,
        )
    assert error.value.__cause__ is cause
    outcome = error.value.outcome
    assert outcome.status == EvidenceStatus.FAILED and outcome.value is None
    assert outcome.diagnostics[0].phase == EvidencePhase.OUTPUT_QC
    assert outcome.diagnostics[0].code == Code.RESOURCE_LIMIT_EXCEEDED


def test_f02_negative_decoded_audio_stream():
    from app.media_tools.concat_validation import mapped_audio

    base = F(1, 48000)
    audio = FrameAccumulator(
        -1,
        "audio",
        base,
        sample_rate=48000,
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )
    audio.accept(
        (
            "frame",
            {
                "stream_index": "-1",
                "media_type": "audio",
                "pts": "0",
                "nb_samples": "2400",
            },
        )
    )
    summary = audio.summary(audio_corrections_confirmed=True)
    start = summary.endpoint.model_copy(
        update={"seconds": summary.endpoint.seconds.model_copy(update={"numerator": 0})}
    )
    outcome = EvidenceOutcome(
        status=EvidenceStatus.COMPLETE,
        value=summary.model_copy(update={"effective_audio_start": start}),
    )
    with pytest.raises(ValidationError):
        mapped_audio(outcome, object())


@pytest.mark.parametrize("limit", [806911, 806912])
def test_t5_40_exact_inclusive_resource_boundary(limit):
    budget = tracker()
    limits = tuple(
        item.model_copy(update={"maximum": limit})
        if item.dimension == D.MEMORY_BYTES
        else item
        for item in budget.budget.limits
    )
    budget = ResourceBudgetTracker(ResourceBudget(limits=limits))
    if limit == 806911:
        with pytest.raises(EvidenceResourceError) as error:
            CadenceObserver(budget, object(), 0, F(1, 120000), (F(25),))
        assert error.value.__cause__.dimension == D.MEMORY_BYTES
        assert error.value.__cause__.observed_value == 806912
    else:
        CadenceObserver(budget, object(), 0, F(1, 120000), (F(25),))
        usage = {
            counter.dimension: counter.used for counter in budget.snapshot().counters
        }
        assert usage[D.MEMORY_BYTES] == 806912
        assert usage[D.EVIDENCE_BYTES] == usage[D.EVIDENCE_RECORD_COUNT] == 0
