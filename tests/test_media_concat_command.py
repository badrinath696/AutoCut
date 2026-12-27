from fractions import Fraction as F

import pytest
from test_media_concat_preflight import request_data

from app.media_tools.concatenation.command import build_command
from app.media_tools.concatenation.models import AudioPolicy, Clip, Placement, Plan
from app.media_tools.process import MediaToolError


def plan_for(*, audio=False, end=F(129, 25), base=F(1, 51200), pixel="yuv420p"):
    requested = request_data()["output"]
    options = {"pixel_format": pixel}
    if audio:
        options |= {"audio_codec": "pcm_s16le", "sample_rate": 48000, "channels": 1}
    output = type(requested)(**(dict(requested) | options))
    duration = end - 5
    clips = tuple(
        Clip(
            index,
            2,
            4 if audio else None,
            Placement(F(5), end, duration * index, duration * (index + 1)),
            base,
            F(1, 48000) if audio else None,
        )
        for index in range(2)
    )
    return Plan(
        clips,
        output,
        AudioPolicy.REQUIRE_AUDIO if audio else AudioPolicy.VIDEO_ONLY,
        "unused",
        ("not_interlaced_flagged",),
    )


def test_t7_03_07_command_streams_paths_and_scope(tmp_path):
    plan = plan_for(audio=True)
    paths = (tmp_path / "α source.media", tmp_path / "β source.media")
    argv = build_command("ffmpeg", plan, paths)
    assert argv == build_command("ffmpeg", plan, paths)
    assert tuple(argv[i + 1] for i, arg in enumerate(argv) if arg == "-i") == tuple(
        map(str, paths)
    )
    graph = argv[argv.index("-filter_complex") + 1]
    assert "[0:2]settb=" in graph and "[1:4]asettb=" in graph
    assert "setpts=PTS-(256000)" in graph and "asetpts=PTS-(240000)" in graph
    assert "concat=n=2:v=1:a=1" in graph
    assert argv[-3:] == ("-f", "nut", "pipe:1")
    assert "-copyts" in argv and "-noauto_conversion_filters" in argv
    assert "-map_metadata" in argv and "-map_chapters" in argv
    assert "+yuv420p" in argv
    assert "-channel_layout:a:0" not in argv


def test_t7_07_video_only(tmp_path):
    argv = build_command("ffmpeg", plan_for(), (tmp_path / "a", tmp_path / "b"))
    assert "-an" in argv and "-c:a" not in argv
    assert "concat=n=2:v=1:a=0" in argv[argv.index("-filter_complex") + 1]


@pytest.mark.parametrize(
    "options", [{"pixel": "rgb24"}, {"base": F(1, 2**31)}, {"end": F(5) + F(1, 13)}]
)
def test_t7_11_17_19_unsupported_configs(options, tmp_path):
    with pytest.raises(MediaToolError):
        build_command("ffmpeg", plan_for(**options), (tmp_path / "a", tmp_path / "b"))


def test_t7_11_exact_numeric_boundaries():
    from app.media_tools.concatenation.command import _shift

    base = F(1, 2**31 - 1)
    start = F(1)
    end = F(2**53) * base
    graph = _shift(0, 0, base, start, end, audio=False)
    assert graph == "[0:0]settb=expr=1/2147483647,setpts=PTS-(2147483647)[v0]"
    with pytest.raises(MediaToolError, match="precision"):
        _shift(0, 0, base, start, end + base, audio=False)
    with pytest.raises(MediaToolError, match="time base"):
        _shift(0, 0, F(1, 2**31), start, end, audio=False)
