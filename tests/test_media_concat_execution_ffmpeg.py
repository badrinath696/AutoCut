"""Independent real-media checks for the Task 7 pipe output."""

import json
import os
from dataclasses import replace
from fractions import Fraction as F

import pytest
from media_tool_capabilities import media_tool_or_skip
from test_media_concat_execution import tracker
from test_media_concat_preflight import request_data
from test_media_staging import LocalOperations, native_private_root

from app.media_tools.concatenation.execution import Renderer
from app.media_tools.concatenation.models import AudioPolicy, Output, Request, Source
from app.media_tools.concatenation.preflight import Preflight
from app.media_tools.process import MediaToolError, run_process

private_root = native_private_root

CASES = [
    ("24000/1001", 3, 4, 6006, 8008),
    ("24/1", 3, 4, 6000, 8000),
    ("25/1", 3, 4, 5760, 7680),
    ("30000/1001", 5, 10, 8008, 16016),
    ("30/1", 3, 4, 4800, 6400),
    ("50/1", 3, 4, 2880, 3840),
    ("60000/1001", 5, 10, 4004, 8008),
    ("60/1", 3, 4, 2400, 3200),
]


class DisposableOperations(LocalOperations):
    def same_volume(self, job, destination_parent):
        return job.stat().st_dev == destination_parent.stat().st_dev

    def size(self, stream):
        return os.fstat(stream.fileno()).st_size


def _fixture(executable, path, rate, frames, samples, color, audio, origin, pixel):
    args = [
        executable,
        "-nostdin",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color={color}:s=64x48:r={rate}",
    ]
    if audio:
        amplitude = "0.125" if color == "black" else "-0.125"
        args += ["-f", "lavfi", "-i", f"aevalsrc={amplitude}:s=48000:c=mono"]
    chapter_file = path.with_suffix(".ffmeta")
    chapter_file.write_text(
        ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=100\ntitle=SOURCE-CHAPTER\n",
        encoding="utf-8",
    )
    args += ["-i", chapter_file, "-map_chapters", "2" if audio else "1"]
    args += [
        "-map",
        "0:v",
        "-vf",
        f"setsar=4/3,format={pixel}",
        "-frames:v",
        str(frames),
        "-c:v",
        "ffv1",
        "-level",
        "3",
        "-metadata",
        "title=SOURCE-ONLY",
    ]
    if audio:
        args += [
            "-map",
            "1:a",
            "-af",
            f"atrim=end_sample={samples}",
            "-c:a",
            "pcm_s16le",
        ]
    if rate == "25/1" and color == "white":
        args += ["-enc_time_base:v:0", "1/100000"]
    args += ["-output_ts_offset", "0.125" if origin else "0", "-f", "nut", path]
    result = run_process(args, timeout_seconds=15)
    assert result.exit_code == 0, result.stderr


def _inspect(executable, path):
    result = run_process(
        [
            executable,
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-show_frames",
            "-show_chapters",
            "-of",
            "json",
            path,
        ],
        timeout_seconds=15,
    )
    assert result.exit_code == 0 and not result.stderr.strip()
    return json.loads(result.stdout)


def _assert_timing(report, origin, rate, frames, samples, pixel):
    streams = report["streams"]
    assert report["format"]["format_name"] == "nut"
    assert len(streams) == (2 if samples else 1)
    assert streams[0]["codec_name"] == "ffv1"
    assert (streams[0]["width"], streams[0]["height"], streams[0]["pix_fmt"]) == (
        64,
        48,
        pixel,
    )
    assert streams[0]["sample_aspect_ratio"] == "4:3"
    assert streams[0]["display_aspect_ratio"] == "16:9"
    video = [f for f in report["frames"] if f["media_type"] == "video"]
    tb = F(streams[0]["time_base"])
    assert [int(f["pts"]) * tb for f in video] == [
        origin + F(i) / rate for i in range(frames)
    ]
    assert [int(f["duration"]) * tb for f in video] == [1 / rate] * frames
    if samples:
        assert streams[1]["codec_name"] == "pcm_s16le"
        assert int(streams[1]["sample_rate"]) == 48000
        assert streams[1]["channels"] == 1
        atb = F(streams[1]["time_base"])
        cursor = 0
        for frame in report["frames"]:
            if frame["media_type"] == "audio":
                assert int(frame["pts"]) * atb == origin + F(cursor, 48000)
                cursor += frame["nb_samples"]
        assert cursor == samples and F(cursor, 48000) == F(frames) / rate


def _run_case(case, audio, root, tmp_path, native):
    rate, n, m, s1, s2 = case
    pixel = "yuv422p" if rate == "60000/1001" else "yuv420p"
    origin = F(1, 8) if rate == "24000/1001" else F(0)
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    a, b = tmp_path / "input α.nut", tmp_path / "input β.nut"
    source_bases = []
    for path, frames, samples, color in ((a, n, s1, "black"), (b, m, s2, "white")):
        _fixture(ffmpeg, path, rate, frames, samples, color, audio, origin, pixel)
        source_report = _inspect(ffprobe, path)
        source_bases.append(F(source_report["streams"][0]["time_base"]))
        assert source_report["format"]["tags"]["title"] == "SOURCE-ONLY"
        assert source_report["chapters"][0]["tags"]["title"] == "SOURCE-CHAPTER"
        _assert_timing(
            source_report, origin, F(rate), frames, samples if audio else 0, pixel
        )
    if rate == "25/1":
        assert source_bases[0] != source_bases[1]
    output = dict(request_data()["output"]) | {
        "rate": F(rate),
        "sar": F(4, 3),
        "dar": F(16, 9),
        "pixel_format": pixel,
    }
    if audio:
        output |= {"audio_codec": "pcm_s16le", "sample_rate": 48000, "channels": 1}
    destination = tmp_path / "unused.nut"
    request = Request(
        sources=tuple(
            Source(path=str(path), video=0, audio=1 if audio else None)
            for path in (a, b, a)
        ),
        destination=str(destination),
        audio_policy=AudioPolicy.REQUIRE_AUDIO if audio else AudioPolicy.VIDEO_ONLY,
        output=Output(**output),
        strategy="reencode",
    )
    job = Preflight(
        request,
        root=root,
        budget=tracker(EVIDENCE_RECORD_BYTES=65536).budget,
        ffprobe=ffprobe,
    )
    renderer = Renderer(job, ffmpeg)
    with job as plan:
        paths = job.protected_paths(plan)
        assert len(set(paths)) == 3 and all(path not in (a, b) for path in paths)
        with pytest.raises(ValueError):
            renderer.render(replace(plan))
        artifact = renderer.render(plan)
        path = renderer.protected_path(artifact)
        assert path.stat().st_size == artifact.bytes_written > 0
        if native:
            with pytest.raises(OSError), path.open("r+b"):
                pass
        report = _inspect(ffprobe, path)
        _assert_timing(
            report, F(0), F(rate), 2 * n + m, 2 * s1 + s2 if audio else 0, pixel
        )
        assert (
            "title" not in report["format"].get("tags", {}) and not report["chapters"]
        )
        raw = tmp_path / "video.raw"
        result = run_process(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-i",
                path,
                "-map",
                "0:v",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                raw,
            ],
            timeout_seconds=15,
        )
        assert result.exit_code == 0, result.stderr
        video_bytes = raw.read_bytes()
        assert len(video_bytes) == 64 * 48 * (2 * n + m)
        assert [value > 128 for value in video_bytes[:: 64 * 48]] == [False] * n + [
            True
        ] * m + [False] * n
        if audio:
            raw_audio = tmp_path / "audio.raw"
            result = run_process(
                [
                    ffmpeg,
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    path,
                    "-map",
                    "0:a",
                    "-c:a",
                    "pcm_s16le",
                    "-f",
                    "s16le",
                    raw_audio,
                ],
                timeout_seconds=15,
            )
            assert result.exit_code == 0, result.stderr
            import struct

            pcm = [x[0] for x in struct.iter_unpack("<h", raw_audio.read_bytes())]
            assert pcm == [4096] * s1 + [-4096] * s2 + [4096] * s1
        if rate == "25/1":
            seek_frame = tmp_path / "seek.raw"
            seek = run_process(
                [
                    ffmpeg,
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    "0.12",
                    "-i",
                    path,
                    "-map",
                    "0:v",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "gray",
                    "-f",
                    "rawvideo",
                    seek_frame,
                ],
                timeout_seconds=15,
            )
            assert seek.exit_code == 0, seek.stderr
            contents = seek_frame.read_bytes()
            assert len(contents) == 64 * 48 and contents[0] > 128
        with pytest.raises(MediaToolError):
            renderer.protected_path(replace(artifact))
        assert not destination.exists()
    with pytest.raises(ValueError):
        renderer.protected_path(artifact)
    assert list(root.iterdir()) == [] and not destination.exists()


@pytest.mark.parametrize("case", CASES, ids=[case[0] for case in CASES])
@pytest.mark.parametrize("audio", [False, True])
def test_pipe_render_adapter(case, audio, tmp_path, monkeypatch):
    from app.media_tools import staging

    root = tmp_path / "stage"
    root.mkdir()
    operations = DisposableOperations()
    operations.capacity = 1 << 20
    monkeypatch.setattr(staging, "_native_operations", lambda: operations)
    _run_case(case, audio, root, tmp_path, False)


@pytest.mark.parametrize("audio", [False, True])
def test_native_protected_pipe_render(audio, private_root, tmp_path):
    _run_case(CASES[0], audio, private_root, tmp_path, True)
