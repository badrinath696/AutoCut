import io
import subprocess
import sys
import threading
from fractions import Fraction

import pytest

from app.media_tools.decoded_evidence import (
    CompactRecords,
    EvidenceJob,
    EvidenceParseError,
    EvidenceResourceError,
    FrameAccumulator,
    header_facts,
)
from app.media_tools.evidence import EvidenceTimeline
from app.media_tools.process import (
    MediaToolError,
    MediaToolErrorCategory,
    run_process_incremental,
)
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceLimit,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)
from app.media_tools.resources import ResourceDimension as D


def tracker():
    return ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d, maximum=2000000 if d == D.MEMORY_BYTES else 100000
                )
                for d in D
            )
        )
    )


def test_expired_deadline_never_spawns(monkeypatch):
    import time
    from app.media_tools import process
    monkeypatch.setattr(process.subprocess, 'Popen', lambda *a, **k: pytest.fail('spawned'))
    with pytest.raises(MediaToolError) as error:
        run_process_incremental(['fixture'], lambda _: None, resource_tracker=tracker(),
                                deadline_monotonic=time.monotonic() - 1)
    assert error.value.category == MediaToolErrorCategory.TIMEOUT
    assert 'job' in str(error.value).lower()


@pytest.mark.parametrize('missing', [D.MEMORY_BYTES, D.EVIDENCE_BYTES])
def test_header_missing_budget_before_open(monkeypatch, missing):
    from pathlib import Path
    budget = ResourceBudgetTracker(ResourceBudget(limits=tuple(
        ResourceLimit(dimension=d, maximum=10000) for d in D if d != missing)))
    monkeypatch.setattr(Path, 'open', lambda *a, **k: pytest.fail('opened'))
    with pytest.raises(EvidenceResourceError) as error:
        header_facts(Path('unused'), budget)
    assert isinstance(error.value.__cause__, ResourceNotBudgetedError)
    assert error.value.__cause__.dimension == missing


def test_mid_process_shared_deadline_chain():
    import time
    budget = ResourceBudgetTracker(ResourceBudget(limits=tuple(
        ResourceLimit(dimension=d, maximum=100 if d == D.EVIDENCE_JOB_MS else 2000000) for d in D)))
    job = EvidenceJob(budget)
    job.started = time.monotonic()
    with pytest.raises(ResourceLimitExceededError) as error:
        run_process_incremental([sys.executable, '-c', 'import time; time.sleep(2)'],
            lambda _: None, resource_tracker=budget, deadline_check=job.check,
            deadline_monotonic=job.started + .1)
    assert error.value.dimension == D.EVIDENCE_JOB_MS


def test_mid_process_adapter_preserves_shared_deadline_cause(monkeypatch, tmp_path):
    from app.media_tools import decoded_evidence
    from app.media_tools.evidence import EvidencePhase
    real_runner = run_process_incremental
    def sleeping_probe(args, consumer, **kwargs):
        return real_runner([sys.executable, '-c', 'import time; time.sleep(2)'], consumer, **kwargs)
    monkeypatch.setattr(decoded_evidence, 'run_process_incremental', sleeping_probe)
    budget = ResourceBudgetTracker(ResourceBudget(limits=tuple(
        ResourceLimit(dimension=d, maximum=100 if d == D.JOB_WALL_MS else 2000000) for d in D)))
    with pytest.raises(EvidenceResourceError) as error:
        EvidenceJob(budget).collect(sys.executable, tmp_path / 'unused', FrameAccumulator(
            0, 'video', Fraction(1, 1000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION), EvidencePhase.INPUT_PREFLIGHT)
    assert isinstance(error.value.__cause__, ResourceLimitExceededError)
    assert error.value.__cause__.dimension == D.JOB_WALL_MS
    assert error.value.outcome.value is None


def test_header_memory_limit_before_open(monkeypatch):
    from pathlib import Path
    budget = ResourceBudgetTracker(ResourceBudget(limits=(
        ResourceLimit(dimension=D.MEMORY_BYTES, maximum=15),
        ResourceLimit(dimension=D.EVIDENCE_BYTES, maximum=100),
    )))
    monkeypatch.setattr(Path, 'open', lambda *a, **k: pytest.fail('opened'))
    with pytest.raises(EvidenceResourceError) as error:
        header_facts(Path('unused'), budget)
    assert isinstance(error.value.__cause__, ResourceLimitExceededError)
    assert error.value.__cause__.dimension == D.MEMORY_BYTES


@pytest.mark.parametrize('phase_name', ['INPUT_PREFLIGHT', 'OUTPUT_QC'])
def test_adapter_phase_and_sensitive_diagnostics(monkeypatch, tmp_path, phase_name):
    from app.media_tools import decoded_evidence
    from app.media_tools.evidence import EvidencePhase
    from app.media_tools.evidence import EvidenceDiagnosticCode as Code
    secret = 'private-path-and-metadata'
    def malformed(*args, **kwargs):
        raise EvidenceParseError(Code.MALFORMED_RECORD, secret)
    monkeypatch.setattr(decoded_evidence, 'run_process_incremental', malformed)
    phase = EvidencePhase[phase_name]
    result = EvidenceJob(tracker()).collect(sys.executable, tmp_path / secret,
        FrameAccumulator(0, 'video', Fraction(1, 1000),
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION), phase)
    assert result.value is None and not result.is_complete
    assert result.diagnostics[0].phase == phase
    assert result.diagnostics[0].code == Code.MALFORMED_RECORD
    assert secret not in result.model_dump_json()
    assert len(result.diagnostics[0].message) < 100


@pytest.mark.parametrize("split", range(1, 75))
def test_fragmented_records(split):
    data = b"frame|media_type=video|stream_index=0|pts=1001|duration=1001\n"
    records = []
    parser = CompactRecords(tracker(), records.append)
    parser.feed(data[:split])
    parser.feed(data[split:])
    parser.finish()
    assert records == [
        (
            "frame",
            {
                "media_type": "video",
                "stream_index": "0",
                "pts": "1001",
                "duration": "1001",
            },
        )
    ]
    assert Fraction(1001, 30000) * 3 == Fraction(3003, 30000)


@pytest.mark.parametrize(
    "data",
    [
        b"frame|pts=1",
        b"frame|pts=1|pts=2\n",
        b"frame|bad\n",
        b"frame|x=\\q\n",
        b"frame|x=\xff\n",
    ],
)
def test_bad_framing(data):
    parser = CompactRecords(tracker(), lambda _: None)
    with pytest.raises(EvidenceParseError):
        parser.feed(data)
        parser.finish()


def test_cancel_during_finalization():
    cancel = threading.Event()
    with pytest.raises(MediaToolError) as failure:
        run_process_incremental(
            [sys.executable, "-c", "print(1)"],
            lambda _: None,
            resource_tracker=tracker(),
            cancel_event=cancel,
            finalize_consumer=cancel.set,
        )
    assert failure.value.category == MediaToolErrorCategory.CANCELLED


def test_cancel_after_stdout_eof():
    cancel = threading.Event()
    code = "import os,time; os.close(1); time.sleep(2)"
    timer = threading.Timer(0.3, cancel.set)
    timer.start()
    try:
        with pytest.raises(MediaToolError) as failure:
            run_process_incremental(
                [sys.executable, "-c", code],
                lambda _: None,
                resource_tracker=tracker(),
                cancel_event=cancel,
            )
        assert failure.value.category == MediaToolErrorCategory.CANCELLED
    finally:
        timer.cancel()
        timer.join()


def test_video_exact_endpoint_and_observer():
    observed = []
    video = FrameAccumulator(
        2,
        "video",
        Fraction(1, 30000),
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        observer=observed.append,
    )
    for pts in (0, 1001, 2002):
        video.accept(
            (
                "frame",
                {
                    "media_type": "video",
                    "stream_index": "2",
                    "pts": str(pts),
                    "duration": "1001",
                },
            )
        )
    result = video.summary()
    assert result.frame_count == 3 and len(observed) == 3
    assert Fraction(
        result.endpoint.seconds.numerator, result.endpoint.seconds.denominator
    ) == Fraction(3003, 30000)


@pytest.mark.parametrize("pts", ["N/A", "0", "-1"])
def test_invalid_video_timestamps(pts):
    video = FrameAccumulator(
        0, "video", Fraction(1, 1000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    video.accept(("frame", {"media_type": "video", "stream_index": "0", "pts": "0"}))
    with pytest.raises(EvidenceParseError):
        video.accept(
            ("frame", {"media_type": "video", "stream_index": "0", "pts": pts})
        )
    assert video.summary().endpoint is None


def test_audio_sample_timeline():
    audio = FrameAccumulator(
        1,
        "audio",
        Fraction(1, 48000),
        sample_rate=48000,
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )
    for pts, samples in ((100, 1024), (1124, 480)):
        audio.accept(
            (
                "frame",
                {
                    "media_type": "audio",
                    "stream_index": "1",
                    "pts": str(pts),
                    "nb_samples": str(samples),
                },
            )
        )
    result = audio.summary(audio_corrections_confirmed=True)
    assert result.samples == 1504
    assert Fraction(
        result.endpoint.seconds.numerator, result.endpoint.seconds.denominator
    ) == Fraction(1604, 48000)
    with pytest.raises(EvidenceParseError):
        audio.accept(
            (
                "frame",
                {
                    "media_type": "audio",
                    "stream_index": "1",
                    "pts": "2000",
                    "nb_samples": "1",
                },
            )
        )


def test_record_limit_and_missing_budget():
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=(
                ResourceLimit(dimension=D.EVIDENCE_RECORD_BYTES, maximum=9),
                ResourceLimit(dimension=D.MEMORY_BYTES, maximum=100),
                ResourceLimit(dimension=D.EVIDENCE_RECORD_COUNT, maximum=1),
            )
        )
    )
    parser = CompactRecords(budget, lambda _: None)
    parser.feed(b"frame|a=1\n")
    with pytest.raises(ResourceLimitExceededError):
        parser.feed(b"frame|a=12")
    with pytest.raises(EvidenceResourceError):
        EvidenceJob(budget)


def test_header_facts_do_not_imply_compatibility(tmp_path):
    path = tmp_path / "header"
    path.write_bytes(b"\x1a\x45\xdf\xa3" + b"x" * 100)
    facts = header_facts(path, tracker())
    assert facts.signature == "ebml"
    assert facts.bytes_read == 16
    path.write_bytes(b"???")
    assert header_facts(path, tracker()).signature is None


@pytest.mark.parametrize(
    "record,code",
    [
        (("packet", {}), "unexpected_record"),
        (
            ("frame", {"media_type": "audio", "stream_index": "0", "pts": "0"}),
            "contradictory_evidence",
        ),
        (
            ("frame", {"media_type": "video", "stream_index": "1", "pts": "0"}),
            "contradictory_evidence",
        ),
        (
            ("frame", {"media_type": "video", "stream_index": "0"}),
            "missing_timeline_evidence",
        ),
        (
            ("frame", {"media_type": "video", "stream_index": "0", "pts": "1.5"}),
            "missing_timeline_evidence",
        ),
        (
            (
                "frame",
                {"media_type": "video", "stream_index": "0", "pts": "0", "extra": "x"},
            ),
            "unexpected_record",
        ),
    ],
    ids=[
        "T4-06-type",
        "T4-07-kind",
        "T4-07-index",
        "T4-05-missing",
        "T4-04-number",
        "T4-06-field",
    ],
)
def test_frame_schema_rejections(record, code):
    video = FrameAccumulator(
        0, "video", Fraction(1, 1000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    with pytest.raises(EvidenceParseError) as error:
        video.accept(record)
    assert error.value.code.value == code


def test_compact_escapes_and_utf8():
    data = "frame|label=é\\|x\\\\y\\n\\=z\n".encode()
    for split in range(len(data) + 1):
        result = []
        parser = CompactRecords(tracker(), result.append)
        parser.feed(data[:split])
        parser.feed(data[split:])
        parser.finish()
        assert result == [("frame", {"label": "é|x\\y\n=z"})]


def test_cumulative_records_and_bytes_not_double_charged():
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d, maximum=2 if d == D.EVIDENCE_RECORD_COUNT else 10000
                )
                for d in D
            )
        )
    )
    for _ in range(2):
        parser = CompactRecords(budget, lambda _: None)
        # The shared runner owns byte charging; the parser owns record charging.
        data = b"frame|pts=0\n"
        budget.consume(D.EVIDENCE_BYTES, len(data))
        parser.feed(data)
        parser.finish()
    with pytest.raises(ResourceLimitExceededError) as error:
        CompactRecords(budget, lambda _: None).feed(data)
    assert error.value.dimension == D.EVIDENCE_RECORD_COUNT
    used = {c.dimension: c.used for c in budget.snapshot().counters}
    assert used[D.EVIDENCE_RECORD_COUNT] == 2
    assert used[D.EVIDENCE_BYTES] == 2 * len(data)


def test_missing_video_duration_and_irregular_pts():
    video = FrameAccumulator(
        0, "video", Fraction(1, 30000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    for pts in (0, 1001, 2300):
        video.accept(
            ("frame", {"media_type": "video", "stream_index": "0", "pts": str(pts)})
        )
    assert video.summary().endpoint is None
    assert video.summary().last_pts == 2300


@pytest.mark.parametrize(
    "dimension",
    [
        D.EVIDENCE_BYTES,
        D.EVIDENCE_RECORD_COUNT,
        D.EVIDENCE_RECORD_BYTES,
        D.FFPROBE_PROCESS_MS,
        D.EVIDENCE_JOB_MS,
        D.JOB_WALL_MS,
        D.TERMINATION_GRACE_MS,
        D.CLEANUP_DEADLINE_MS,
        D.MEMORY_BYTES,
        D.EVIDENCE_QUEUE_RECORD_COUNT,
    ],
)
def test_each_missing_budget(dimension):
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000) for d in D if d != dimension
            )
        )
    )
    with pytest.raises(EvidenceResourceError) as error:
        EvidenceJob(budget)
    assert isinstance(error.value.__cause__, ResourceNotBudgetedError)
    assert error.value.__cause__.dimension == dimension


def test_cancel_while_waiting_after_eof(monkeypatch):
    from app.media_tools import process

    cancel = threading.Event()

    class Child:
        def __init__(self):
            self.stdout = io.BufferedReader(io.BytesIO(b""))
            self.stderr = io.BufferedReader(io.BytesIO(b""))
            self.returncode = None
            self.terminated = False

        def wait(self, timeout):
            if self.terminated:
                self.returncode = -1
                return -1
            cancel.set()
            raise subprocess.TimeoutExpired("fixture", timeout)

        def poll(self):
            return self.returncode

        def terminate(self):
            self.terminated = True

    child = Child()
    monkeypatch.setattr(process.subprocess, "Popen", lambda *args, **kwargs: child)
    with pytest.raises(MediaToolError) as failure:
        run_process_incremental(
            ["fixture"], lambda _: None, resource_tracker=tracker(), cancel_event=cancel
        )
    assert failure.value.category == MediaToolErrorCategory.CANCELLED
    assert child.terminated and child.returncode == -1
    assert child.stdout.closed and child.stderr.closed


def test_empty_truncated_and_sensitive_records():
    video = FrameAccumulator(
        0, "video", Fraction(1, 1000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    with pytest.raises(EvidenceParseError) as empty:
        video.summary()
    assert empty.value.code.value == "incomplete_output"
    parser = CompactRecords(tracker(), video.accept)
    parser.feed(b"frame|secret=private-path")
    with pytest.raises(EvidenceParseError) as truncated:
        parser.finish()
    assert truncated.value.code.value == "truncated_record"
    assert "private-path" not in str(truncated.value)


def test_cancelled_and_failed_child_cannot_complete(tmp_path):
    from app.media_tools.evidence import EvidencePhase

    job = EvidenceJob(tracker())
    cancel = threading.Event()
    cancel.set()
    for executable, event in (
        (sys.executable, cancel),
        ("missing-ffprobe-fixture", None),
    ):
        result = job.collect(
            executable,
            tmp_path / "missing",
            FrameAccumulator(
                0,
                "video",
                Fraction(1, 1000),
                timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
            ),
            EvidencePhase.OUTPUT_QC,
            event,
        )
        assert not result.is_complete and result.value is None
    assert result.diagnostics[0].phase == EvidencePhase.OUTPUT_QC


def test_resource_error_preserves_cause(monkeypatch):
    from app.media_tools import decoded_evidence
    from app.media_tools.decoded_evidence import EvidenceResourceError
    from app.media_tools.evidence import EvidencePhase

    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d, maximum=1 if d == D.EVIDENCE_BYTES else 1000000
                )
                for d in D
            )
        )
    )

    def exceed(*args, **kwargs):
        budget.consume(D.EVIDENCE_BYTES, 2)

    monkeypatch.setattr(decoded_evidence, "run_process_incremental", exceed)
    with pytest.raises(EvidenceResourceError) as failure:
        EvidenceJob(budget).collect(
            sys.executable,
            __import__("pathlib").Path("unused"),
            FrameAccumulator(
                0,
                "video",
                Fraction(1, 1000),
                timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
            ),
            EvidencePhase.INPUT_PREFLIGHT,
        )
    assert isinstance(failure.value.__cause__, ResourceLimitExceededError)
    assert failure.value.__cause__.dimension == D.EVIDENCE_BYTES
    assert failure.value.outcome.value is None


def test_wrapped_resource_failure_retains_safe_cleanup_note(monkeypatch, tmp_path):
    from app.media_tools import decoded_evidence
    from app.media_tools.evidence import EvidencePhase

    budget = tracker()
    with pytest.raises(ResourceLimitExceededError) as primary:
        budget.consume(D.EVIDENCE_BYTES, 100001)
    secret = 'private-path-and-payload-' * 1000
    wrapped = MediaToolError(MediaToolErrorCategory.OUTPUT_LIMIT, secret)
    wrapped.add_note(f'Subprocess cleanup also failed: {secret}')
    wrapped.add_note(f'Subprocess cleanup also failed: {secret}')

    def fail(*args, **kwargs):
        raise wrapped from primary.value

    monkeypatch.setattr(decoded_evidence, 'run_process_incremental', fail)
    with pytest.raises(EvidenceResourceError) as translated:
        EvidenceJob(budget).collect(sys.executable, tmp_path / 'unused',
            FrameAccumulator(0, 'video', Fraction(1, 1000),
                timeline=EvidenceTimeline.PER_CLIP_PRESENTATION),
            EvidencePhase.INPUT_PREFLIGHT)
    error = translated.value
    assert error.__cause__ is primary.value
    assert error.__cause__.dimension == D.EVIDENCE_BYTES
    assert error.outcome.value is None
    assert error.__notes__ == [
        'Subprocess cleanup also failed (2 secondary diagnostics; details redacted).'
    ]
    assert len(error.__notes__[0]) < 100
    assert 'private-path-and-payload' not in str(error) + repr(error.__notes__) + error.outcome.model_dump_json()


def test_reconciliation_applies_only_proven_corrections():
    from app.media_tools.decoded_evidence import reconcile_audio_interval

    # Raw packet interval [0, 3072), with 1024 leading and 672 trailing
    # samples, independently gives [1024, 2400) at one tick per sample.
    raw = (Fraction(0), Fraction(3072, 48000))
    effective = (Fraction(1024, 48000), Fraction(2400, 48000))
    assert reconcile_audio_interval(raw, raw, effective, 48000) == effective
    assert reconcile_audio_interval(effective, raw, effective, 48000) == effective
    with pytest.raises(EvidenceParseError):
        reconcile_audio_interval((Fraction(1, 48000), raw[1]), raw, effective, 48000)


def test_shared_deadline_does_not_restart():
    import time

    job = EvidenceJob(tracker())
    job.started = time.monotonic() - 101
    with pytest.raises(ResourceLimitExceededError) as failure:
        job.check()
    assert failure.value.dimension == D.EVIDENCE_JOB_MS


def test_deadline_after_finalization_rejects_success():
    import time

    deadline = time.monotonic() + 0.5

    def finalize():
        threading.Event().wait(max(0, deadline - time.monotonic()) + 0.01)

    with pytest.raises(MediaToolError) as failure:
        run_process_incremental(
            [sys.executable, "-c", "print(1)"],
            lambda _: None,
            resource_tracker=tracker(),
            deadline_monotonic=deadline,
            finalize_consumer=finalize,
        )
    assert failure.value.category == MediaToolErrorCategory.TIMEOUT


def test_streaming_state_does_not_retain_records():
    budget = tracker()
    seen = 0

    def observe(_record):
        nonlocal seen
        seen += 1

    parser = CompactRecords(budget, observe)
    for _ in range(5000):
        parser.feed(b"frame|pts=0\n")
        assert not parser.buffer
    parser.finish()
    assert seen == 5000


def test_large_pts_observer_order_and_phase():
    from app.media_tools.evidence import EvidencePhase, EvidenceTimeline

    seen = []
    video = FrameAccumulator(
        3,
        "video",
        Fraction(1001, 30000),
        timeline=EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION,
        observer=lambda f: seen.append(int(f["pts"])),
    )
    origin = 2**53 + 1
    for pts in (origin, origin + 1, origin + 3):
        video.accept(
            (
                "frame",
                {
                    "media_type": "video",
                    "stream_index": "3",
                    "pts": str(pts),
                    "duration": "1",
                },
            )
        )
    result = video.summary()
    assert seen == [origin, origin + 1, origin + 3]
    assert result.endpoint.timeline == EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION
    assert Fraction(
        result.endpoint.seconds.numerator, result.endpoint.seconds.denominator
    ) == (origin + 4) * Fraction(1001, 30000)
    assert EvidencePhase.INPUT_PREFLIGHT != EvidencePhase.OUTPUT_QC


def test_audio_rate_mismatch():
    audio = FrameAccumulator(
        0,
        "audio",
        Fraction(1, 48000),
        sample_rate=48000,
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )
    with pytest.raises(EvidenceParseError) as failure:
        audio.accept(
            (
                "frame",
                {
                    "media_type": "audio",
                    "stream_index": "0",
                    "pts": "0",
                    "nb_samples": "1024",
                    "sample_rate": "44100",
                },
            )
        )
    assert failure.value.code.value == "contradictory_evidence"


def test_parser_creates_no_spool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    parser = CompactRecords(tracker(), lambda _: None)
    parser.feed(b"frame|pts=0\n")
    parser.finish()
    assert list(tmp_path.iterdir()) == []


def test_evidence_byte_overflow_is_atomic():
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(
                    dimension=d, maximum=10 if d == D.EVIDENCE_BYTES else 10000
                )
                for d in D
            )
        )
    )
    assert budget.consume(D.EVIDENCE_BYTES, 10) == 10
    with pytest.raises(ResourceLimitExceededError) as failure:
        budget.consume(D.EVIDENCE_BYTES, 1)
    assert failure.value.current == 10 and failure.value.requested == 1
    assert (
        next(
            c.used
            for c in budget.snapshot().counters
            if c.dimension == D.EVIDENCE_BYTES
        )
        == 10
    )


def test_valid_output_then_failed_exit_is_not_success():
    records = []
    parser = CompactRecords(tracker(), records.append)
    with pytest.raises(MediaToolError) as failure:
        run_process_incremental(
            [sys.executable, "-c", "print('frame|pts=1'); raise SystemExit(7)"],
            parser.feed,
            resource_tracker=tracker(),
            finalize_consumer=parser.finish,
        )
    assert records == [("frame", {"pts": "1"})]
    assert failure.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert failure.value.exit_code == 7


def test_multiple_records_preserve_sequence():
    records = []
    parser = CompactRecords(tracker(), records.append)
    parser.feed(b"frame|pts=0\nframe|pts=1001\nframe|pts=2002\n")
    parser.finish()
    assert records == [("frame", {"pts": str(pts)}) for pts in (0, 1001, 2002)]


def test_parser_failure_stops_active_child():
    parser = CompactRecords(tracker(), lambda _: None)
    with pytest.raises(EvidenceParseError) as failure:
        run_process_incremental(
            [
                sys.executable,
                "-c",
                "import time; print('bad', flush=True); time.sleep(5)",
            ],
            parser.feed,
            resource_tracker=tracker(),
            finalize_consumer=parser.finish,
        )
    assert failure.value.code.value == "malformed_record"


def test_deadline_while_waiting_after_eof(monkeypatch):
    from types import SimpleNamespace

    from app.media_tools import process

    clock = [0.0]

    class Child:
        def __init__(self):
            self.stdout = io.BufferedReader(io.BytesIO())
            self.stderr = io.BufferedReader(io.BytesIO())
            self.returncode = None
            self.terminated = False

        def wait(self, timeout):
            if self.terminated:
                self.returncode = -1
                return -1
            clock[0] = 2.0
            raise subprocess.TimeoutExpired("fixture", timeout)

        def poll(self):
            return self.returncode

        def terminate(self):
            self.terminated = True

    child = Child()
    monkeypatch.setattr(process, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(process.subprocess, "Popen", lambda *a, **k: child)
    with pytest.raises(MediaToolError) as failure:
        run_process_incremental(
            ["fixture"],
            lambda _: None,
            resource_tracker=tracker(),
            deadline_monotonic=1,
        )
    assert failure.value.category == MediaToolErrorCategory.TIMEOUT
    assert child.terminated and child.returncode == -1


def test_streaming_payload_memory_measurement():
    import tracemalloc

    budget = tracker()
    count = 0

    def observe(_):
        nonlocal count
        count += 1

    parser = CompactRecords(budget, observe)
    tracemalloc.start()
    try:
        for _ in range(20000):
            parser.feed(b"frame|pts=0\n")
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert count == 20000 and not parser.buffer
    # A generous fixture bound on traced Python allocations, not process RSS.
    assert peak < 2_000_000
    print(f"traced_python_peak_bytes={peak}")
