"""T6-43/44 native staged reference acceptance."""

import json
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256

import pytest
from media_tool_capabilities import media_tool_or_skip
from test_media_concat_preflight import request_data
from test_media_staging import LocalOperations, native_private_root

private_root = native_private_root

from app.media_tools.process import run_process


@pytest.fixture
def local_adapter_root(tmp_path, monkeypatch):
    """Coverage of real FFprobe and preflight logic only; no native claim."""
    from app.media_tools import staging

    root = tmp_path / "adapter-root"
    root.mkdir()
    operations = LocalOperations()
    operations.capacity = 1 << 20
    monkeypatch.setattr(staging, "_native_operations", lambda: operations)
    return root


@pytest.mark.parametrize(
    "kind,origin",
    [("video", 0), ("equal", 0), ("equal", 5), ("offset", 0), ("unequal", 0)],
)
@pytest.mark.parametrize(
    "root_fixture", ["private_root", "local_adapter_root"], ids=["native", "adapter"]
)
def test_t6_43_44_protected_preflight(kind, origin, request, root_fixture, tmp_path):
    staging_root = request.getfixturevalue(root_fixture)
    from app.media_tools.concatenation.models import AudioPolicy, Request, Source
    from app.media_tools.concatenation.preflight import Preflight
    from app.media_tools.resources import ResourceBudget, ResourceLimit
    from app.media_tools.resources import ResourceDimension as D

    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    source = tmp_path / "source.nut"
    args = [
        ffmpeg,
        "-v",
        "error",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "color=black:s=64x48:r=25:d=0.2",
    ]
    if kind != "video":
        if kind == "offset":
            args += ["-itsoffset", "0.04"]
        length = "0.24" if kind == "unequal" else "0.2"
        args += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono:d={length}"]
    args += ["-map", "0:v", "-vf", "setsar=1", "-c:v", "ffv1"]
    if kind != "video":
        args += ["-map", "1:a", "-c:a", "pcm_s16le"]
    result = run_process(
        [*args, "-output_ts_offset", str(origin), "-f", "nut", source],
        timeout_seconds=15,
    )
    assert result.exit_code == 0, result.stderr
    probe = run_process(
        [
            ffprobe,
            "-v",
            "error",
            "-show_streams",
            "-show_frames",
            "-of",
            "json",
            source,
        ],
        timeout_seconds=15,
    )
    assert probe.exit_code == 0 and not probe.stderr.strip()
    raw = json.loads(probe.stdout)
    video = [frame for frame in raw["frames"] if frame["media_type"] == "video"]
    base = Fraction(raw["streams"][0]["time_base"])
    assert [int(frame["pts"]) * base for frame in video] == [
        Fraction(origin) + Fraction(index, 25) for index in range(5)
    ]
    assert all(int(frame["duration"]) * base == Fraction(1, 25) for frame in video)
    if kind != "video":
        audio = [frame for frame in raw["frames"] if frame["media_type"] == "audio"]
        assert sum(int(frame["nb_samples"]) for frame in audio) == (
            11520 if kind == "unequal" else 9600
        )
        assert int(audio[0]["pts"]) * Fraction(raw["streams"][1]["time_base"]) == (
            Fraction(origin) + (Fraction(1, 25) if kind == "offset" else 0)
        )
    data = request_data()
    dst = tmp_path / "output.nut"
    data.update(
        destination=str(dst),
        sources=(
            Source(path=str(source), video=0, audio=None if kind == "video" else 1),
        )
        * 2,
    )
    if kind != "video":
        data["audio_policy"] = AudioPolicy.REQUIRE_AUDIO
        data["output"] = data["output"].model_copy(
            update={"audio_codec": "pcm_s16le", "sample_rate": 48000, "channels": 1}
        )
    budget = ResourceBudget(
        limits=tuple(
            ResourceLimit(
                dimension=d,
                maximum=65536 if d == D.EVIDENCE_RECORD_BYTES else 10_000_000,
            )
            for d in D
        )
    )
    before = source.read_bytes()
    job = Preflight(Request(**data), root=staging_root, budget=budget, ffprobe=ffprobe)
    if kind in {"offset", "unequal"}:
        from app.media_tools.concat_validation import ValidationError

        with (
            pytest.raises(
                ValidationError, match="Effective audio and video intervals differ"
            ),
            job,
        ):
            pytest.fail("mismatched media produced a plan")
    else:
        with job as plan:
            paths = job.protected_paths(plan)
            assert len(set(paths)) == 2 and all(path != source for path in paths)
            assert all(
                sha256(path.read_bytes()).digest() == sha256(before).digest()
                for path in paths
            )
            with pytest.raises(ValueError):
                job.protected_paths(replace(plan))
            if root_fixture == "private_root":
                with pytest.raises(OSError), paths[0].open("r+b"):
                    pass
            assert len(plan.clips) == 2
            assert plan.clips[0].placement.source_start == origin
            assert plan.clips[0].placement.output_end == Fraction(1, 5)
            assert plan.clips[1].placement.output_end == Fraction(2, 5)
            # The probe's missing/unknown fields are not converted to values.
            expected_unavailable = {
                name
                for name in (
                    "rotation",
                    "field_order",
                    "color_space",
                    "color_transfer",
                    "color_primaries",
                    "color_range",
                )
                if getattr(plan.output, name) is None
            }
            expected_unavailable.add("not_interlaced_flagged")
            if kind != "video":
                expected_unavailable.add("layout")
            assert set(plan.unverified_properties) == expected_unavailable
        with pytest.raises(ValueError):
            job.protected_paths(plan)
    assert source.read_bytes() == before and not dst.exists()
    assert list(staging_root.iterdir()) == []
