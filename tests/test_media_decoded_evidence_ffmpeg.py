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
from app.media_tools.evidence import (
    EvidenceDiagnosticCode,
    EvidenceDiagnosticSeverity,
    EvidencePhase,
    EvidenceStatus,
    EvidenceTimeline,
)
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


_AAC_EXPECTED_PTS = (-1024, 0, 1024, 2048)
_AAC_EXPECTED_FRAME_PTS = (0, 1024, 2048)
_AAC_EXPECTED_FRAME_DURATIONS = (1024, 1024, 352)
_AAC_POSITIVE_ORACLE = (
    (1024, 1024, 1024, 1024),  # packet durations
    1024,  # explicit skip_samples sum
    672,  # explicit discard_padding sum
    (1024, 1024, 352),  # decoded frame nb_samples
    2400,  # independently decoded s16le PCM samples
)
_AAC_CONTRADICTORY_ORACLE = (
    (1024, 1024, 1024, 352),  # packet durations
    1024,  # explicit skip_samples sum
    0,  # explicit discard_padding sum
    (1024, 1024, 1024),  # decoded frame nb_samples
    3072,  # independently decoded s16le PCM samples
)


_AAC_POSITIVE_CORRECTIONS = (((1024, 0),), (), (), ((0, 672),))
_AAC_NEGATIVE_CORRECTIONS_VARIANTS = (
    (((1024, 0),), (), (), ()),
    (((1024, 0),), (), (), ((0, 0),)),
)


def _packet_corrections(packets):
    """Extract per-packet Skip Samples (skip, discard) tuples, rejecting unexpected side data."""
    per_packet = []
    for index, packet in enumerate(packets):
        entries = []
        for side in packet.get("side_data_list", []):
            assert side.get("side_data_type") == "Skip Samples", (
                f"Unexpected packet {index} side_data_type: {side.get('side_data_type')!r}"
            )
            entries.append((int(side["skip_samples"]), int(side["discard_padding"])))
        per_packet.append(tuple(entries))
    return tuple(per_packet)


def _select_aac_oracle(streams, packets, frames, pcm_samples):
    """Classify the observed AAC fixture solely from independent probe and PCM evidence."""
    assert len(streams) == 1
    stream = streams[0]
    stream_index = int(stream["index"])
    assert stream_index == 0
    assert stream["codec_type"] == "audio"
    assert stream["codec_name"] == "aac"
    assert int(stream["sample_rate"]) == 48000
    assert stream["time_base"] == "1/48000"
    assert int(stream["start_pts"]) == 0
    assert int(stream["duration_ts"]) == 2400

    assert all(
        int(packet["stream_index"]) == stream_index for packet in packets
    ), "Packet stream_index mismatch"
    assert all(
        packet["codec_type"] == "audio" for packet in packets
    ), "Packet codec_type mismatch"
    assert all(
        int(frame["stream_index"]) == stream_index for frame in frames
    ), "Frame stream_index mismatch"
    assert all(
        frame["media_type"] == "audio" for frame in frames
    ), "Frame media_type mismatch"

    packet_pts = tuple(int(packet["pts"]) for packet in packets)
    packet_durations = tuple(int(packet["duration"]) for packet in packets)
    frame_pts = tuple(int(frame["pts"]) for frame in frames)
    frame_durations = tuple(int(frame["duration"]) for frame in frames)
    frame_samples = tuple(int(frame["nb_samples"]) for frame in frames)
    corrections = _packet_corrections(packets)
    skip_samples = sum(skip for entries in corrections for skip, _ in entries)
    discard_padding = sum(discard for entries in corrections for _, discard in entries)

    assert packet_pts == _AAC_EXPECTED_PTS, f"Unexpected AAC packet PTS: {packet_pts}"
    assert frame_pts == _AAC_EXPECTED_FRAME_PTS, f"Unexpected AAC frame PTS: {frame_pts}"
    assert frame_durations == _AAC_EXPECTED_FRAME_DURATIONS, (
        f"Unexpected AAC frame durations: {frame_durations}"
    )

    observed = (packet_durations, skip_samples, discard_padding, frame_samples, pcm_samples)
    if observed == _AAC_POSITIVE_ORACLE and corrections == _AAC_POSITIVE_CORRECTIONS:
        return "explicit_padding"
    if (
        observed == _AAC_CONTRADICTORY_ORACLE
        and corrections in _AAC_NEGATIVE_CORRECTIONS_VARIANTS
    ):
        return "contradictory_untrimmed"
    raise AssertionError(
        "Unexpected AAC evidence representation: "
        f"packet_durations={packet_durations}, skip_samples={skip_samples}, "
        f"discard_padding={discard_padding}, corrections={corrections}, "
        f"frame_samples={frame_samples}, pcm_samples={pcm_samples}"
    )


def test_real_aac_reconciles_priming_and_padding(tmp_path):
    # Independent evidence defines which D06 oracle applies before invoking
    # EvidenceJob: explicit trailing discard_padding (complete, 2400 samples,
    # 1/20 s) or shortened final packet with untrimmed decoded frames and zero
    # explicit discard_padding (failed contradictory_evidence).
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
    # Independent JSON probes and raw PCM decode establish the oracle before
    # evaluating the production adapter.
    stream_probe = run_process(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", path]
    )
    packet_probe = run_process(
        [ffprobe, "-v", "error", "-show_packets", "-of", "json", path]
    )
    frame_probe = run_process(
        [ffprobe, "-v", "error", "-show_frames", "-of", "json", path]
    )
    assert stream_probe.exit_code == 0, stream_probe.stderr
    assert packet_probe.exit_code == 0, packet_probe.stderr
    assert frame_probe.exit_code == 0, frame_probe.stderr
    streams = json.loads(stream_probe.stdout)["streams"]
    packets = json.loads(packet_probe.stdout)["packets"]
    frames = json.loads(frame_probe.stdout)["frames"]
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
    pcm_bytes = pcm.stat().st_size
    assert pcm_bytes % 2 == 0, f"Unexpected odd s16le PCM byte count: {pcm_bytes}"
    pcm_samples = pcm_bytes // 2
    expected_kind = _select_aac_oracle(streams, packets, frames, pcm_samples)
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
    if expected_kind == "explicit_padding":
        assert outcome.is_complete, outcome.diagnostics
        assert outcome.diagnostics == ()
        assert outcome.value.frame_count == 3
        assert (outcome.value.first_pts, outcome.value.last_pts) == (0, 2048)
        assert outcome.value.samples == 2400
        assert outcome.value.sample_rate == 48000
        assert (
            outcome.value.effective_audio_start.seconds.numerator,
            outcome.value.effective_audio_start.seconds.denominator,
        ) == (0, 1)
        assert (
            outcome.value.effective_audio_start.timeline
            == EvidenceTimeline.PER_CLIP_PRESENTATION
        )
        assert outcome.value.endpoint.seconds.numerator == 1
        assert outcome.value.endpoint.seconds.denominator == 20
        assert (
            outcome.value.endpoint.timeline == EvidenceTimeline.PER_CLIP_PRESENTATION
        )
    else:
        assert not outcome.is_complete
        assert outcome.status == EvidenceStatus.FAILED
        assert outcome.value is None
        assert len(outcome.diagnostics) == 1
        diagnostic = outcome.diagnostics[0]
        assert diagnostic.phase == EvidencePhase.INPUT_PREFLIGHT
        assert diagnostic.code == EvidenceDiagnosticCode.CONTRADICTORY_EVIDENCE
        assert diagnostic.severity == EvidenceDiagnosticSeverity.ERROR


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
