import json
import wave
from fractions import Fraction

import pytest
from media_tool_capabilities import media_tool_or_skip

from app.media_tools.decoded_evidence import (
    EvidenceJob,
    EvidenceResourceError,
    FrameAccumulator,
)
from app.media_tools.evidence import EvidencePhase, EvidenceTimeline
from app.media_tools.process import run_process
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceDimension,
    ResourceLimit,
    ResourceLimitExceededError,
)


def test_real_video(tmp_path):
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    path = tmp_path / "video.mkv"
    result = run_process(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=32x24:r=25:d=0.12",
            "-c:v",
            "ffv1",
            "-threads",
            "1",
            path,
        ]
    )
    assert result.exit_code == 0
    tracker = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
            )
        )
    )
    accumulator = FrameAccumulator(
        0, "video", Fraction(1, 1000), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
    )
    outcome = EvidenceJob(tracker).collect(
        ffprobe, path, accumulator, EvidencePhase.INPUT_PREFLIGHT
    )
    assert outcome.is_complete, outcome.diagnostics
    assert outcome.value.frame_count == 3
    assert (outcome.value.first_pts, outcome.value.last_pts) == (0, 80)
    assert Fraction(
        outcome.value.endpoint.seconds.numerator,
        outcome.value.endpoint.seconds.denominator,
    ) == Fraction(3, 25)
    wrong_base = EvidenceJob(tracker).collect(
        ffprobe,
        path,
        FrameAccumulator(
            0, "video", Fraction(1, 25), timeline=EvidenceTimeline.PER_CLIP_PRESENTATION
        ),
        EvidencePhase.INPUT_PREFLIGHT,
    )
    assert not wrong_base.is_complete

    # A later traversal shares the same deadline and cannot start a new job.
    job = EvidenceJob(tracker)
    job.started -= job.evidence_ms / 1000 + 1
    with pytest.raises(EvidenceResourceError) as expired:
        job.collect(
            ffprobe,
            path,
            FrameAccumulator(
                0,
                "video",
                Fraction(1, 1000),
                timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
            ),
            EvidencePhase.INPUT_PREFLIGHT,
        )
    assert isinstance(expired.value.__cause__, ResourceLimitExceededError)


def test_real_aac_reconciles_priming_and_padding(tmp_path, capsys):
    # Independent FFprobe inspection of the 0.05 s fixture showed 1024
    # priming samples and 672 trailing samples, with 2400 decoded samples.
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    path = tmp_path / "audio.m4a"
    result = run_process(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=0.05",
            "-c:a",
            "aac",
            path,
        ]
    )
    assert result.exit_code == 0
    # Independent JSON inspection precedes the adapter and checks this build's
    # packet corrections and decoded frame sample counts.
    packet_probe = run_process(
        [ffprobe, "-v", "error", "-show_packets", "-of", "json", path]
    )
    frame_probe = run_process(
        [ffprobe, "-v", "error", "-show_frames", "-of", "json", path]
    )
    packets = json.loads(packet_probe.stdout)["packets"]
    frames = json.loads(frame_probe.stdout)["frames"]
    # Diagnostic capture before original assertions so hosted logs record full evidence.
    diag = ["=== AAC_DIAG_BEGIN ==="]
    try:
        for label, tool in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
            ver = run_process([tool, "-version"])
            diag.append(f"{label}_version_exit={ver.exit_code}")
            diag.extend(f"{label}: {line}" for line in ver.stdout.splitlines()[:12])
        stream_probe = run_process(
            [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path]
        )
        stream_json = json.loads(stream_probe.stdout)
        diag.append("streams=" + json.dumps(stream_json.get("streams", []), sort_keys=True))
        diag.append("format=" + json.dumps(stream_json.get("format", {}), sort_keys=True))
        diag.append(
            "packets_json="
            + json.dumps(
                [
                    {
                        k: pkt.get(k)
                        for k in ("stream_index", "pts", "pts_time", "dts", "duration", "duration_time", "size", "flags", "side_data_list")
                    }
                    for pkt in packets
                ],
                sort_keys=True,
            )
        )
        diag.append(
            "frames_json="
            + json.dumps(
                [
                    {
                        k: frm.get(k)
                        for k in ("media_type", "stream_index", "pts", "pts_time", "duration", "nb_samples", "sample_rate", "side_data_list")
                    }
                    for frm in frames
                ],
                sort_keys=True,
            )
        )
        diag_pcm = tmp_path / "diag_decoded.pcm"
        diag_dec = run_process(
            [ffmpeg, "-nostdin", "-v", "error", "-n", "-i", path, "-ac", "1", "-ar", "48000", "-f", "s16le", diag_pcm]
        )
        diag.append(
            f"diag_pcm_exit={diag_dec.exit_code} diag_pcm_stderr={diag_dec.stderr!r} "
            f"diag_pcm_samples={diag_pcm.stat().st_size // 2 if diag_pcm.exists() else None}"
        )
        compact_streams = run_process(
            [ffprobe, "-v", "error", "-select_streams", "0", "-show_streams",
             "-show_entries", "stream=index,codec_type,time_base,sample_rate:stream_disposition=:stream_tags=",
             "-of", "compact=p=1:nk=0:escape=c", path]
        )
        compact_packets = run_process(
            [ffprobe, "-v", "error", "-err_detect", "explode", "-select_streams", "0", "-show_packets",
             "-show_entries", "packet=stream_index,pts,duration:packet_side_data=side_data_type,skip_samples,discard_padding",
             "-of", "compact=p=1:nk=0:escape=c", path]
        )
        compact_frames = run_process(
            [ffprobe, "-v", "error", "-err_detect", "explode", "-select_streams", "0", "-show_frames",
             "-show_entries", "frame=media_type,stream_index,pts,duration,nb_samples,sample_rate:frame_side_data=",
             "-of", "compact=p=1:nk=0:escape=c", path]
        )
        diag.append(f"compact_streams={compact_streams.stdout!r} stderr={compact_streams.stderr!r}")
        diag.append(f"compact_packets={compact_packets.stdout!r} stderr={compact_packets.stderr!r}")
        diag.append(f"compact_frames={compact_frames.stdout!r} stderr={compact_frames.stderr!r}")
        raw_bytes = path.read_bytes()
        atoms = {name.decode("ascii"): (name in raw_bytes) for name in (b"elst", b"edts", b"stts", b"sgpd", b"sbgp", b"iTunSMPB")}
        diag.append(f"container_size_bytes={len(raw_bytes)} atoms={json.dumps(atoms, sort_keys=True)}")
        trace = run_process([ffprobe, "-v", "trace", "-show_format", path])
        trace_lines = [
            line for line in trace.stderr.splitlines()
            if any(k in line for k in ("elst", "edts", "stts", "sample_count", "sample_duration", "Processing st", "demuxer injecting", "skip", "discard", "duration="))
        ]
        diag.extend(f"trace: {line}" for line in trace_lines[:60])
        diag_tracker = ResourceBudgetTracker(
            ResourceBudget(
                limits=tuple(
                    ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
                )
            )
        )
        diag_audio = FrameAccumulator(
            0,
            "audio",
            Fraction(1, 48000),
            sample_rate=48000,
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        )
        diag_outcome = EvidenceJob(diag_tracker).collect(
            ffprobe, path, diag_audio, EvidencePhase.INPUT_PREFLIGHT
        )
        diag.append(f"evidence_job_outcome={diag_outcome.model_dump_json()}")
    except BaseException as exc:
        diag.append(f"diag_exception={type(exc).__name__}: {exc!r}")
        if getattr(exc, "__cause__", None) is not None:
            diag.append(f"diag_exception_cause={type(exc.__cause__).__name__}: {exc.__cause__!r}")
    diag.append("=== AAC_DIAG_END ===")
    with capsys.disabled():
        print("\n" + "\n".join(diag), flush=True)
    print("\n".join(diag), flush=True)
    corrections = [
        side
        for packet in packets
        for side in packet.get("side_data_list", [])
        if side.get("side_data_type") == "Skip Samples"
    ]
    assert sum(int(side["skip_samples"]) for side in corrections) == 1024
    assert sum(int(side["discard_padding"]) for side in corrections) == 672
    assert sum(int(frame["nb_samples"]) for frame in frames) == 2400
    pcm = tmp_path / "decoded.pcm"
    decoded = run_process(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-i",
            path,
            "-ac",
            "1",
            "-ar",
            "48000",
            "-f",
            "s16le",
            pcm,
        ]
    )
    assert decoded.exit_code == 0
    # The decoder may retain trailing padding in raw PCM. Packet side data
    # establishes how much is outside the presentation interval.
    assert pcm.stat().st_size // 2 in (2400, 2400 + 672)
    tracker = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
            )
        )
    )
    audio = FrameAccumulator(
        0,
        "audio",
        Fraction(1, 48000),
        sample_rate=48000,
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )
    outcome = EvidenceJob(tracker).collect(
        ffprobe, path, audio, EvidencePhase.INPUT_PREFLIGHT
    )
    assert outcome.is_complete, outcome.diagnostics
    assert outcome.value.samples == 2400
    assert outcome.value.endpoint.seconds.numerator == 1
    assert outcome.value.endpoint.seconds.denominator == 20


def test_real_pcm_and_video_streams_are_separate(tmp_path):
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    path = tmp_path / "streams.nut"
    result = run_process(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=32x24:r=25:d=0.04",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=0.04",
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "ffv1",
            "-threads",
            "1",
            "-c:a",
            "pcm_s16le",
            path,
        ]
    )
    assert result.exit_code == 0
    metadata = run_process(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", path]
    )
    streams = json.loads(metadata.stdout)["streams"]
    assert [s["codec_type"] for s in streams] == ["video", "audio"]
    tracker = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
            )
        )
    )
    job = EvidenceJob(tracker)
    video = job.collect(
        ffprobe,
        path,
        FrameAccumulator(
            0,
            "video",
            Fraction(streams[0]["time_base"]),
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
        EvidencePhase.INPUT_PREFLIGHT,
    )
    assert video.is_complete and video.value.frame_count == 1
    audio = job.collect(
        ffprobe,
        path,
        FrameAccumulator(
            1,
            "audio",
            Fraction(streams[1]["time_base"]),
            sample_rate=48000,
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
        EvidencePhase.INPUT_PREFLIGHT,
    )
    assert audio.is_complete, audio.diagnostics
    assert audio.value.stream_index == 1 and audio.value.samples == 1920


def test_real_pcm_exact_samples(tmp_path):
    # WAV construction independently fixes the sample count and time base.
    path = tmp_path / "pcm.wav"
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        output.writeframes(b"\x01\x00" * 1504)
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    probe = run_process([ffprobe, "-v", "error", "-show_streams", "-of", "json", path])
    stream = json.loads(probe.stdout)["streams"][0]
    assert stream["time_base"] == "1/48000" and int(stream["sample_rate"]) == 48000
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
            )
        )
    )
    result = EvidenceJob(budget).collect(
        ffprobe,
        path,
        FrameAccumulator(
            0,
            "audio",
            Fraction(1, 48000),
            sample_rate=48000,
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
        EvidencePhase.INPUT_PREFLIGHT,
    )
    assert result.is_complete, result.diagnostics
    assert result.value.samples == 1504
    assert Fraction(
        result.value.endpoint.seconds.numerator,
        result.value.endpoint.seconds.denominator,
    ) == Fraction(1504, 48000)


def test_real_probe_rejects_corrupt_media(tmp_path):
    path = tmp_path / "corrupt.mkv"
    path.write_bytes(b"not a media file")
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    budget = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=10000000) for d in ResourceDimension
            )
        )
    )
    result = EvidenceJob(budget).collect(
        ffprobe,
        path,
        FrameAccumulator(
            0,
            "video",
            Fraction(1, 1000),
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        ),
        EvidencePhase.INPUT_PREFLIGHT,
    )
    assert not result.is_complete and result.value is None
    assert result.diagnostics[0].phase == EvidencePhase.INPUT_PREFLIGHT
