"""T5-41..44: fixed real-media oracles independent of EvidenceJob."""

import json
from fractions import Fraction as F

import pytest
from media_tool_capabilities import media_tool_or_skip

from app.media_tools.process import run_process


@pytest.mark.parametrize(
    "audio,origin,frames,samples",
    [
        (False, 0, 5, 0),
        (True, 0, 5, 9600),
        (True, 5, 5, 9600),
        (True, 0, 10, 21120),
    ],
    ids=["T5-41", "T5-42", "T5-43", "T5-44"],
)
def test_reference_fixture(tmp_path, audio, origin, frames, samples):
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    path = tmp_path / "reference.nut"
    args = [
        ffmpeg,
        "-v",
        "error",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s=64x48:r=25:d={frames / 25}",
    ]
    if audio:
        args += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono:d={samples / 48000}"]
    args += ["-map", "0:v:0", "-c:v", "ffv1", "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-map", "1:a:0", "-c:a", "pcm_s16le"]
    args += ["-output_ts_offset", str(origin), "-f", "nut", str(path)]
    made = run_process(args, timeout_seconds=15)
    assert made.exit_code == 0, made.stderr
    independent = run_process(
        [
            ffprobe,
            "-v",
            "error",
            "-show_streams",
            "-show_frames",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        timeout_seconds=15,
    )
    assert independent.exit_code == 0, independent.stderr
    facts = json.loads(independent.stdout)
    assert facts["format"]["format_name"] == "nut"
    video = facts["streams"][0]
    vb = F(video["time_base"])
    vf = [f for f in facts["frames"] if f["media_type"] == "video"]
    assert len(vf) == frames
    assert [int(f["pts"]) * vb for f in vf] == [
        F(origin) + F(k, 25) for k in range(frames)
    ]
    assert all(int(f["duration"]) * vb == F(1, 25) for f in vf)
    if audio:
        af = [f for f in facts["frames"] if f["media_type"] == "audio"]
        ab = F(facts["streams"][1]["time_base"])
        assert sum(int(f["nb_samples"]) for f in af) == samples
        assert int(af[0]["pts"]) * ab == F(origin)
        assert int(af[-1]["pts"]) * ab + F(int(af[-1]["nb_samples"]), 48000) == F(
            origin
        ) + F(samples, 48000)
    # The independent fixture oracle must succeed before adapter evaluation.
    from test_media_concat_validation import tracker

    from app.media_tools.decoded_evidence import EvidenceJob, FrameAccumulator
    from app.media_tools.evidence import EvidencePhase, EvidenceTimeline

    t = tracker()
    context = object()
    from app.media_tools.concat_validation import collect_video

    job = EvidenceJob(t)
    result, v = collect_video(job, ffprobe, path, context, 0, vb, (F(25),))
    assert (result.rate, result.count, result.start, result.end) == (
        F(25),
        frames,
        F(origin),
        F(origin) + F(frames, 25),
    )
    from app.media_tools.concat_validation import (
        MappedInterval,
        MappingEvidence,
        ValidationError,
        common_interval,
        mapped_audio,
    )

    v = MappedInterval(
        context, 0, EvidenceTimeline.PER_CLIP_PRESENTATION, result.start, result.end
    )
    if not audio:
        assert common_interval(v, None, "video_only", None) == v
    else:
        audio_accumulator = FrameAccumulator(
            1,
            "audio",
            ab,
            sample_rate=48000,
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
        )
        audio_outcome = job.collect(
            ffprobe, path, audio_accumulator, EvidencePhase.INPUT_PREFLIGHT
        )
        assert audio_outcome.is_complete, audio_outcome.diagnostics
        a = mapped_audio(audio_outcome, context)
        assert a.start == F(origin) and a.end == F(origin) + F(samples, 48000)
        # Independent generator/probe oracles above establish these anchors;
        # never derive mapping evidence from the adapter summaries.
        video_end = F(origin) + F(frames, 25)
        audio_end = F(origin) + F(samples, 48000)
        mapping = MappingEvidence(
            context,
            0,
            1,
            EvidenceTimeline.PER_CLIP_PRESENTATION,
            ((F(origin), F(origin)), (video_end, video_end)),
            ((F(origin), F(origin)), (audio_end, audio_end)),
        )
        if frames == 10:
            with pytest.raises(ValidationError):
                common_interval(v, a, "require_audio", mapping)
        else:
            assert common_interval(v, a, "require_audio", mapping) == v
