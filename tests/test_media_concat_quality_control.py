import json
import sys
from fractions import Fraction
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from test_media_concat_execution import tracker
from test_media_concat_preflight import request_data

from app.media_tools import process
from app.media_tools.concatenation import quality_control as qc
from app.media_tools.concatenation.models import AudioPolicy, Output
from app.media_tools.concatenation.quality_control import (
    _digest_record,
    _integer_boundary,
)
from app.media_tools.resources import ResourceDimension as D
from app.media_tools.resources import ResourceLimitExceededError


def test_t8_27_28_digest_syntax():
    hex_value = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert _digest_record(f"SHA256={hex_value}\n".encode()) == hex_value


@pytest.mark.parametrize(
    "record",
    [
        b"",
        b"SHA256=0\n",
        b"MD5=" + b"0" * 64 + b"\n",
        b"SHA256=" + b"z" * 64 + b"\n",
        b"SHA256=" + b"0" * 64,
        (b"SHA256=" + b"0" * 64 + b"\n") * 2,
    ],
)
def test_t8_28_malformed_digest(record):
    with pytest.raises(ValueError):
        _digest_record(record)


def test_t8_25_integral_slice_boundary():
    assert _integer_boundary(Fraction(3, 25), Fraction(25)) == 3
    assert _integer_boundary(Fraction(3, 25), Fraction(48000)) == 5760
    with pytest.raises(ValueError):
        _integer_boundary(Fraction(1, 48000), Fraction(25))


@pytest.mark.parametrize(
    "mutation",
    [
        "missing-video",
        "extra-video",
        "attached",
        "unexpected-audio",
        "subtitle",
        "data",
        "attachment",
        "other-stream",
        "duplicate-index",
        "wrong-sar",
        "wrong-pixel",
        "wrong-codec",
        "wrong-dimensions",
        "missing-dar",
        "wrong-dar",
        "global-tag",
        "stream-tag",
        "chapter",
        "audio-layout",
        "audio-rate",
        "audio-codec",
        "audio-channels",
        "audio-tag",
        "missing-audio",
        "video-encoder-tag",
    ],
)
def test_t8_07_13_29_32_topology_properties_and_metadata(mutation):
    from test_media_concat_preflight import request_data

    from app.media_tools.concatenation.models import Output
    from app.media_tools.concatenation.quality_control import _streams

    output = request_data()["output"]
    audio = mutation in {
        "duplicate-index",
        "audio-layout",
        "audio-rate",
        "audio-codec",
        "audio-channels",
        "audio-tag",
        "missing-audio",
    }
    if audio:
        output = Output(
            **(
                dict(output)
                | {
                    "audio_codec": "pcm_s16le",
                    "sample_rate": 48000,
                    "channels": 1,
                }
            )
        )
    v = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "ffv1",
        "width": 64,
        "height": 48,
        "sample_aspect_ratio": "1:1",
        "display_aspect_ratio": "4:3",
        "pix_fmt": "yuv420p",
        "disposition": {"attached_pic": 0},
        "tags": {"encoder": "Lavc63.24.100 ffv1"},
    }
    a = {
        "index": 1,
        "codec_type": "audio",
        "codec_name": "pcm_s16le",
        "sample_rate": "48000",
        "channels": 1,
        "tags": {"encoder": "Lavc63.24.100 pcm_s16le"},
    }
    fmt = {"format_name": "nut", "tags": {"encoder": "Lavf63.8.100"}}
    report = {
        "streams": [v, a] if audio else [v],
        "format": fmt,
        "chapters": [],
        "programs": [],
    }
    assert _streams(report, output, audio) == (v, a if audio else None)
    match mutation:
        case "missing-video" | "missing-audio":
            report["streams"].pop()
        case "extra-video":
            report["streams"].append(v | {"index": 2})
        case "attached":
            v["disposition"]["attached_pic"] = 1
        case "unexpected-audio":
            report["streams"].append(a)
        case "subtitle":
            v["codec_type"] = "subtitle"
        case "data" | "attachment" | "other-stream":
            v["codec_type"] = mutation
        case "duplicate-index":
            a["index"] = 0
        case "wrong-sar":
            v.update(sample_aspect_ratio="2:1", display_aspect_ratio="8:3")
        case "wrong-pixel":
            v["pix_fmt"] = "yuv422p"
        case "wrong-codec":
            v["codec_name"] = "h264"
        case "wrong-dimensions":
            v["width"] = 66
        case "missing-dar":
            del v["display_aspect_ratio"]
        case "wrong-dar":
            v["display_aspect_ratio"] = "16:9"
        case "global-tag":
            fmt["tags"]["title"] = "inherited"
        case "stream-tag":
            v["tags"]["language"] = "eng"
        case "chapter":
            report["chapters"].append({"id": 0})
        case "audio-layout":
            a["channel_layout"] = "stereo"
        case "audio-rate":
            a["sample_rate"] = "44100"
        case "audio-codec":
            a["codec_name"] = "aac"
        case "audio-channels":
            a["channels"] = 2
        case "audio-tag":
            a["tags"]["title"] = "inherited"
        case "video-encoder-tag":
            v["tags"]["encoder"] = "Lavc63.24.100 libx264"
    with pytest.raises(ValueError):
        _streams(report, output, audio)


@pytest.mark.parametrize("duplicate", ['"programs":[]', '"index":0'])
def test_t8_32_d08_08_duplicate_metadata_fields_reject(monkeypatch, duplicate):
    payload = b'{"programs":[],"streams":[{"index":0}],"format":{},"chapters":[]}'
    field = duplicate.encode()
    payload = payload.replace(field, field + b"," + field, 1)
    monkeypatch.setattr(qc, "_read_evidence", lambda *args: payload)
    with pytest.raises(qc.ValidationError, match="Malformed output metadata evidence"):
        qc._inspect_metadata(
            Path("owned.nut"), "ffprobe", qc.EvidenceJob(tracker()), Event()
        )


def test_t8_33_35_hash_process_evidence_counter():
    import sys
    from threading import Event

    from test_media_concat_execution import tracker

    from app.media_tools.concatenation.quality_control import _read_evidence
    from app.media_tools.decoded_evidence import EvidenceJob
    from app.media_tools.process import MediaToolError
    from app.media_tools.resources import ResourceDimension as D
    from app.media_tools.resources import ResourceLimitExceededError

    meter = tracker(
        EVIDENCE_BYTES=74,
        EVIDENCE_RECORD_BYTES=128,
        EVIDENCE_QUEUE_RECORD_COUNT=1,
        FFMPEG_PROCESS_MS=5000,
        FFPROBE_PROCESS_MS=1,
    )
    meter.consume(D.EVIDENCE_BYTES, 2)
    job = EvidenceJob(meter)
    args = [
        sys.executable,
        "-c",
        "import sys;sys.stdout.buffer.write(b'SHA256='+b'0'*64+bytes([10]))",
    ]
    assert len(_read_evidence(args, job, Event(), ffmpeg=True)) == 72
    used = {entry.dimension: entry.used for entry in meter.snapshot().counters}
    assert used[D.EVIDENCE_BYTES] == 74 and used[D.OUTPUT_BYTES] == 0
    assert used[D.FFMPEG_PROCESS_MS] > 0 and used[D.FFPROBE_PROCESS_MS] == 0
    assert used[D.EVIDENCE_QUEUE_RECORD_COUNT] == 1
    with pytest.raises(MediaToolError) as failure:
        _read_evidence(args, job, Event(), ffmpeg=True)
    assert isinstance(failure.value.__cause__, ResourceLimitExceededError)
    assert failure.value.__cause__.dimension is D.EVIDENCE_BYTES


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (
            b'"streams":[],"format":{"format_name":"matroska","nb_streams":0},"chapters":[]',
            "Unverified",
        ),
        (
            b'"streams":[],"format":{"format_name":"nut,matroska","nb_streams":0},"chapters":[]',
            "Unverified",
        ),
        (b'"streams":[],"format":{"nb_streams":0},"chapters":[]', "Unverified"),
        (
            b'"streams":[],"format":{"format_name":"nut","nb_streams":1},"chapters":[]',
            "Unverified",
        ),
        (b'"streams":[],"format":{"format_name":"nut","nb_streams":0}', "Incomplete"),
        (
            b'"streams":[],"format":{"format_name":"nut","nb_streams":0},"chapters":[',
            "Malformed",
        ),
        (b'"format":{"format_name":"nut","nb_streams":0},"chapters":[]', "Incomplete"),
        (b'"streams":[],"chapters":[]', "Incomplete"),
        (
            b'"streams":null,"format":{"format_name":"nut","nb_streams":0},"chapters":[]',
            "Unverified",
        ),
        (b'"streams":[],"format":null,"chapters":[]', "Unverified"),
        (
            b'"streams":[],"format":{"format_name":"nut","nb_streams":0},"chapters":null',
            "Unverified",
        ),
    ],
)
def test_t8_08_32_invalid_probe_collection(monkeypatch, payload, message):
    payload = b'{"programs":[],' + payload + b"}"
    monkeypatch.setattr(qc, "_read_evidence", lambda *args: payload)
    with pytest.raises(qc.ValidationError, match=message):
        qc._inspect_metadata(
            Path("owned.nut"), "ffprobe", qc.EvidenceJob(tracker()), Event()
        )


_PROBE_COLLECTIONS = {
    "streams": [{"index": 0}],
    "format": {"format_name": "nut", "nb_streams": 1},
    "chapters": [],
    "programs": [],
}


@pytest.mark.parametrize("programs", [None, {}, "", 0, False, [{"program_id": 1}]])
def test_d08_04_06_require_empty_program_list(monkeypatch, programs):
    payload = json.dumps(_PROBE_COLLECTIONS | {"programs": programs}).encode()
    monkeypatch.setattr(qc, "_read_evidence", lambda *args: payload)
    with pytest.raises(qc.ValidationError, match="Unverified"):
        qc._inspect_metadata(
            Path("owned.nut"), "ffprobe", qc.EvidenceJob(tracker()), Event()
        )


@pytest.mark.parametrize("change", ["missing-programs", "unknown-collection"])
def test_d08_03_07_require_exact_collections(monkeypatch, change):
    report = _PROBE_COLLECTIONS.copy()
    if change == "missing-programs":
        del report["programs"]
    else:
        report["stream_groups"] = []
    monkeypatch.setattr(qc, "_read_evidence", lambda *args: json.dumps(report).encode())
    with pytest.raises(qc.ValidationError, match="Incomplete"):
        qc._inspect_metadata(
            Path("owned.nut"), "ffprobe", qc.EvidenceJob(tracker()), Event()
        )


def test_d08_01_02_explicit_program_probe_and_complete_report(monkeypatch):
    path, job, cancel = Path("owned.nut"), qc.EvidenceJob(tracker()), Event()

    def read(args, actual_job, actual_cancel):
        options = list(args)
        assert options.count("-show_programs") == 1
        options.remove("-show_programs")
        entries = options.pop(options.index("-show_entries") + 1)
        assert options == [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-show_entries",
            "-of",
            "json",
            "-i",
            path,
        ]
        assert {section.partition("=")[0] for section in entries.split(":")} == {
            "format",
            "format_tags",
            "stream",
            "stream_disposition",
            "stream_tags",
            "stream_side_data",
            "chapter",
        }
        assert actual_job is job and actual_cancel is cancel
        return json.dumps(_PROBE_COLLECTIONS).encode()

    monkeypatch.setattr(qc, "_read_evidence", read)
    assert qc._inspect_metadata(path, "ffprobe", job, cancel) == _PROBE_COLLECTIONS


@pytest.mark.parametrize(
    ("budget", "dimension", "payload"),
    [
        ({"EVIDENCE_RECORD_BYTES": 8}, D.EVIDENCE_RECORD_BYTES, b"012345678"),
        ({"MEMORY_BYTES": 262144}, D.MEMORY_BYTES, b"012345678"),
    ],
)
def test_t8_34_rejects_bounded_evidence(budget, dimension, payload):
    job = qc.EvidenceJob(tracker(**budget))
    with pytest.raises(ResourceLimitExceededError) as failure:
        qc._read_evidence(
            [sys.executable, "-c", f"print({payload.decode()!r}, end='')"],
            job,
            Event(),
        )
    assert failure.value.dimension is dimension


@pytest.mark.parametrize(
    "fault",
    [
        None,
        D.EVIDENCE_BYTES,
        D.EVIDENCE_RECORD_BYTES,
        D.EVIDENCE_RECORD_COUNT,
        D.EVIDENCE_JOB_MS,
    ],
)
def test_t8_34_d08_11_12_metadata_uses_shared_exact_limits(monkeypatch, fault):
    payload = json.dumps(_PROBE_COLLECTIONS).encode()
    prior_bytes = 7
    job = qc.EvidenceJob(
        tracker(
            EVIDENCE_BYTES=prior_bytes + len(payload) - int(fault is D.EVIDENCE_BYTES),
            EVIDENCE_RECORD_BYTES=len(payload) - int(fault is D.EVIDENCE_RECORD_BYTES),
            EVIDENCE_RECORD_COUNT=3 - int(fault is D.EVIDENCE_RECORD_COUNT),
        )
    )
    job.tracker.consume(D.EVIDENCE_BYTES, prior_bytes)
    job.tracker.consume(D.EVIDENCE_RECORD_COUNT, 1)
    if fault is D.EVIDENCE_JOB_MS:
        job.started -= job.evidence_ms / 1000 + 1
        monkeypatch.setattr(
            process.subprocess,
            "Popen",
            lambda *a, **kw: pytest.fail("expired job spawned"),
        )
    run = qc.run_process_incremental

    def emit(_args, consumer, **options):
        assert options["resource_tracker"] is job.tracker
        assert options["deadline_monotonic"] == job.deadline
        assert options["deadline_check"] == job.check
        return run(
            [sys.executable, "-c", f"import sys;sys.stdout.buffer.write({payload!r})"],
            consumer,
            **options,
        )

    monkeypatch.setattr(qc, "run_process_incremental", emit)
    if fault is None:
        assert (
            qc._inspect_metadata(Path("owned.nut"), "ffprobe", job, Event())
            == _PROBE_COLLECTIONS
        )
        used = {
            entry.dimension: entry.used for entry in job.tracker.snapshot().counters
        }
        assert used[D.EVIDENCE_BYTES] == prior_bytes + len(payload)
        assert used[D.EVIDENCE_RECORD_COUNT] == 3
    else:
        with pytest.raises(
            (ResourceLimitExceededError, process.MediaToolError)
        ) as failure:
            qc._inspect_metadata(Path("owned.nut"), "ffprobe", job, Event())
        error = failure.value
        if fault is D.EVIDENCE_BYTES:
            assert error.category is process.MediaToolErrorCategory.OUTPUT_LIMIT
            error = error.__cause__
        assert isinstance(error, ResourceLimitExceededError)
        assert error.dimension is fault


@pytest.mark.parametrize("ffmpeg", [False, True])
def test_t8_35_process_cap_does_not_use_other_tool_budget(ffmpeg):
    caps = {"FFMPEG_PROCESS_MS": 250, "FFPROBE_PROCESS_MS": 3000}
    dimension = D.FFMPEG_PROCESS_MS
    if not ffmpeg:
        caps = {"FFMPEG_PROCESS_MS": 3000, "FFPROBE_PROCESS_MS": 250}
        dimension = D.FFPROBE_PROCESS_MS
    with pytest.raises(process.MediaToolError) as failure:
        qc._read_evidence(
            [sys.executable, "-c", "import time; time.sleep(1.5)"],
            qc.EvidenceJob(tracker(**caps)),
            Event(),
            ffmpeg=ffmpeg,
        )
    assert failure.value.category is process.MediaToolErrorCategory.TIMEOUT
    if ffmpeg:
        assert isinstance(failure.value.__cause__, ResourceLimitExceededError)
        assert failure.value.__cause__.dimension is dimension


@pytest.mark.parametrize(
    "fault",
    ["cancel-before", "wall-before", "cancel-running", "wall-running", "nonzero"],
)
def test_t8_28_37_qc_child_completion_and_cleanup(monkeypatch, fault):
    job = qc.EvidenceJob(tracker(CLEANUP_DEADLINE_MS=3000, TERMINATION_GRACE_MS=1000))
    cancel = Event()
    children = []
    cleanup_checks = []
    spawn = process.subprocess.Popen
    run = qc.run_process_incremental

    def capture(*args, **kwargs):
        child = spawn(*args, **kwargs)
        children.append(child)
        return child

    def cleanup_deadline():
        cleanup_checks.append(True)
        return process.time.monotonic() + 3

    def interpose(args, consumer, **kwargs):
        def receive(chunk):
            consumer(chunk)
            if fault == "cancel-running":
                cancel.set()
            elif fault == "wall-running":
                job.wall_started -= job.wall_ms / 1000 + 1

        return run(args, receive, **kwargs)

    job.cleanup_deadline = cleanup_deadline
    monkeypatch.setattr(process.subprocess, "Popen", capture)
    monkeypatch.setattr(qc, "run_process_incremental", interpose)
    if fault == "cancel-before":
        cancel.set()
    elif fault == "wall-before":
        job.wall_started -= job.wall_ms / 1000 + 1
    script = "print('SHA256=' + '0' * 64, flush=True); "
    script += (
        "raise SystemExit(7)" if fault == "nonzero" else "import time; time.sleep(3)"
    )
    with pytest.raises((process.MediaToolError, ResourceLimitExceededError)) as failure:
        qc._read_evidence([sys.executable, "-c", script], job, cancel, ffmpeg=True)
    if fault.startswith("wall"):
        assert isinstance(failure.value, ResourceLimitExceededError)
        assert failure.value.dimension is D.JOB_WALL_MS
    elif fault.startswith("cancel"):
        assert failure.value.category is process.MediaToolErrorCategory.CANCELLED
    else:
        assert failure.value.exit_code == 7
    if fault.endswith("before"):
        assert not children and not cleanup_checks
    else:
        assert len(children) == 1 and children[0].poll() is not None
        if fault.endswith("running"):
            assert cleanup_checks == [True]


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("missing-duration", "Insufficient direct cadence"),
        ("zero-duration", "final|duration"),
        ("wrong-duration", "Cadence is unsupported"),
        ("duplicate", "Non-increasing"),
        ("one-tick", "exact output schedule"),
        ("boundary", "exact output schedule"),
        ("wrong-count", "interval does not match"),
        ("incomplete", "complete|cadence"),
        ("audio-count", "sample count"),
        ("audio-gap", "timeline discontinuity"),
        ("audio-offset", "intervals differ"),
        ("packet-end", "clock mapping"),
        ("packet-start", "clock mapping"),
        ("control", ""),
    ],
)
def test_t8_15_20_qc_reconciles_independent_observations(
    tmp_path, monkeypatch, fault, message
):
    from app.media_tools.evidence import (
        EvidenceOutcome,
        EvidenceStatus,
        EvidenceTime,
        RationalValue,
    )

    path = tmp_path / "owned.nut"
    path.write_bytes(b"fixture")
    endpoint = Fraction(6, 25)
    output = Output(
        **(
            dict(request_data()["output"])
            | {
                "audio_codec": "pcm_s16le",
                "sample_rate": 48000,
                "channels": 1,
            }
        )
    )
    # Two clips of three frames and 5760 samples each. A 51200 Hz video
    # clock makes a one-tick error distinct from a missing frame.
    ticks = [0, 2048, 4096, 6144, 8192, 10240]
    if fault == "duplicate":
        ticks[2] = ticks[1]
    elif fault == "one-tick":
        ticks[2] += 1
    elif fault == "boundary":
        ticks[3] += 2048
    elif fault == "wrong-count":
        ticks.pop()
    clips = tuple(
        SimpleNamespace(
            placement=SimpleNamespace(output_start=start, output_end=end),
            video_index=0,
            audio_index=1,
        )
        for start, end in [(Fraction(0), Fraction(3, 25)), (Fraction(3, 25), endpoint)]
    )
    plan = SimpleNamespace(
        clips=clips, output=output, audio_policy=AudioPolicy.REQUIRE_AUDIO
    )
    artifact = SimpleNamespace(plan=plan, bytes_written=7)
    job = qc.EvidenceJob(tracker(EVIDENCE_RECORD_BYTES=65536))
    owner = SimpleNamespace(
        _session=SimpleNamespace(_live=0),
        _evidence_job=job,
        _cancel=Event(),
        _check_live=lambda: None,
        protected_paths=lambda _: (tmp_path / "a.media", tmp_path / "b.media"),
    )
    renderer = SimpleNamespace(
        _owner=owner,
        _output=None,
        _artifact=artifact,
        protected_path=lambda _: path,
    )
    v = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "ffv1",
        "width": 64,
        "height": 48,
        "sample_aspect_ratio": "1:1",
        "display_aspect_ratio": "4:3",
        "pix_fmt": "yuv420p",
        "disposition": {"attached_pic": 0},
        "time_base": "1/51200",
    }
    a = {
        "index": 1,
        "codec_type": "audio",
        "codec_name": "pcm_s16le",
        "sample_rate": "48000",
        "channels": 1,
        "time_base": "1/48000",
    }
    report = {"streams": [v, a], "format": {}, "chapters": [], "programs": []}
    monkeypatch.setattr(qc, "_inspect_metadata", lambda *args: report)
    offset = int(fault == "audio-offset")
    packet_audio = (Fraction(offset, 48000), endpoint + Fraction(offset, 48000))
    if fault == "packet-end":
        packet_audio = (Fraction(0), endpoint + Fraction(1, 48000))
    elif fault == "packet-start":
        packet_audio = (Fraction(1, 48000), endpoint)
    monkeypatch.setattr(
        qc, "_packet_intervals", lambda *args: ((Fraction(0), endpoint), packet_audio)
    )

    def collect(_probe, _path, accumulator, phase, _cancel):
        assert phase is qc.EvidencePhase.OUTPUT_QC
        assert (
            accumulator.timeline is qc.EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION
        )
        if accumulator.kind == "video":
            for index, pts in enumerate(ticks):
                fields = {
                    "media_type": "video",
                    "stream_index": "0",
                    "pts": str(pts),
                    "duration": "2048",
                    "width": "64",
                    "height": "48",
                    "pix_fmt": "yuv420p",
                    "interlaced_frame": "0",
                    "top_field_first": "0",
                }
                if index == len(ticks) - 1:
                    if fault == "missing-duration":
                        del fields["duration"]
                    elif fault == "zero-duration":
                        fields["duration"] = "0"
                    elif fault == "wrong-duration":
                        fields["duration"] = "2049"
                accumulator.accept(("frame", fields))
        else:
            for pts, samples in (
                (offset, 5760),
                (
                    5760 + offset + int(fault == "audio-gap"),
                    5760 - int(fault == "audio-count"),
                ),
            ):
                accumulator.accept(
                    (
                        "frame",
                        {
                            "media_type": "audio",
                            "stream_index": "1",
                            "pts": str(pts),
                            "duration": str(samples),
                            "nb_samples": str(samples),
                        },
                    )
                )
        if fault == "incomplete":
            return EvidenceOutcome(status=EvidenceStatus.INCOMPLETE)
        value = accumulator.summary(audio_corrections_confirmed=True)
        if accumulator.kind == "audio":
            value = value.model_copy(
                update={
                    "effective_audio_start": EvidenceTime(
                        seconds=RationalValue(
                            numerator=offset, denominator=48000 if offset else 1
                        ),
                        timeline=accumulator.timeline,
                    )
                }
            )
        return EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=value)

    monkeypatch.setattr(job, "collect", collect)
    hashes = []

    def digest(*args, **kwargs):
        hashes.append(args[1])
        return "0" * 64

    monkeypatch.setattr(qc, "_hash_slice", digest)
    if message:
        with pytest.raises(ValueError, match=message):
            qc.verify_output(owner, renderer, artifact, ffprobe="probe", ffmpeg="mpeg")
        assert not hashes
    else:
        qc.verify_output(owner, renderer, artifact, ffprobe="probe", ffmpeg="mpeg")
        assert len(hashes) == 8
