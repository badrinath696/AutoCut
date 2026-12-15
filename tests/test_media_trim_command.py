from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.media_tools.models import AudioStreamMetadata, MediaMetadata, RationalValue, VideoStreamMetadata
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import (
    TrimEncodingConfig,
    TrimRequest,
    TrimStrategy,
    audio_sample_bounds,
    build_trim_command,
    preflight_trim,
)


def _rv(value: Fraction) -> RationalValue:
    return RationalValue(numerator=value.numerator, denominator=value.denominator)


def _metadata(
    source: Path,
    *,
    with_audio: bool,
    audio_time_base: Fraction = Fraction(1, 48_000),
    sample_rate_hz: int = 48_000,
    channel_layout: str = "stereo",
) -> MediaMetadata:
    video = VideoStreamMetadata(
        index=2,
        codec_name="h264",
        time_base=_rv(Fraction(1, 90_000)),
        start_pts=45_000,
        duration_ts=360_000,
        width=640,
        height=360,
        frame_rate=_rv(Fraction(30)),
    )
    streams: list[VideoStreamMetadata | AudioStreamMetadata] = [video]
    if with_audio:
        streams.append(AudioStreamMetadata(
            index=5,
            codec_name="aac",
            time_base=_rv(audio_time_base),
            start_pts=int(Fraction(1, 4) / audio_time_base),
            duration_ts=int(Fraction(17, 4) / audio_time_base),
            sample_rate_hz=sample_rate_hz,
            channels=2,
            channel_layout=channel_layout,
        ))
    return MediaMetadata(
        path=str(source),
        format_name="matroska,webm",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(5)),
        streams=streams,
    )


def _plan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    with_audio: bool = True,
    start_time_us: int = 250_000,
    end_time_us: int = 1_250_000,
    audio_time_base: Fraction = Fraction(1, 48_000),
    sample_rate_hz: int = 48_000,
    channel_layout: str = "stereo",
):
    source = tmp_path / "interview source.mkv"
    source.touch()
    monkeypatch.setattr(
        "app.media_tools.trim.preflight.inspect_media",
        lambda *_args, **_kwargs: _metadata(
            source,
            with_audio=with_audio,
            audio_time_base=audio_time_base,
            sample_rate_hz=sample_rate_hz,
            channel_layout=channel_layout,
        ),
    )
    return preflight_trim(TrimRequest(
        source_path=source,
        output_path=tmp_path / "finished interview.mp4",
        start_time_us=start_time_us,
        end_time_us=end_time_us,
        strategy=TrimStrategy.AUTO,
    ))


def _negative_origin_plan(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    source = tmp_path / "negative origin.mkv"
    source.touch()
    video = VideoStreamMetadata(
        index=2,
        codec_name="h264",
        time_base=_rv(Fraction(1, 90_000)),
        start_pts=-180_000,
        duration_ts=360_000,
        width=640,
        height=360,
    )
    audio = AudioStreamMetadata(
        index=5,
        codec_name="aac",
        time_base=_rv(Fraction(1, 48_000)),
        start_pts=-96_000,
        duration_ts=192_000,
        sample_rate_hz=48_000,
        channels=2,
        channel_layout="stereo",
    )
    metadata = MediaMetadata(
        path=str(source),
        format_name="matroska",
        start_time_seconds_exact=_rv(Fraction(-2)),
        duration_seconds_exact=_rv(Fraction(4)),
        streams=[video, audio],
    )
    monkeypatch.setattr(
        "app.media_tools.trim.preflight.inspect_media", lambda *_args, **_kwargs: metadata
    )
    return preflight_trim(TrimRequest(
        source_path=source,
        output_path=tmp_path / "negative output.mkv",
        start_time_us=250_000,
        end_time_us=1_250_000,
        strategy=TrimStrategy.AUTO,
    ))


def _encoding(*, audio: bool = True, **updates: object) -> TrimEncodingConfig:
    values: dict[str, object] = {
        "container_format": "matroska",
        "video_codec": "libx264",
        "audio_codec": "aac" if audio else None,
        "video_encoder_options": (),
        "audio_encoder_options": (),
        "video_codec_supported_by_container": True,
        "audio_codec_supported_by_container": audio,
        "preserves_dimensions": True,
        "preserves_vfr": True,
        "preserves_audio_sample_rate": audio,
        "preserves_audio_channel_layout": audio,
    }
    values.update(updates)
    return TrimEncodingConfig(**values)


def test_video_only_command_maps_original_video_stream_and_keeps_output_path_one_arg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path, with_audio=False)
    command = build_trim_command(plan, _encoding(audio=False), ffmpeg_executable="ffmpeg.exe")

    assert command.argv[0] == "ffmpeg.exe"
    assert command.argv[1:4] == ("-copyts", "-i", str(plan.source_path))
    assert command.argv.count("-map") == 1
    assert command.argv[command.argv.index("-map") + 1] == "[vout]"
    assert "[0:2]trim=start_pts=67500:end_pts=157500" in command.filter_complex
    fps_index = command.argv.index("-fps_mode:v:0")
    assert command.argv[fps_index:fps_index + 2] == ("-fps_mode:v:0", "passthrough")
    timebase_index = command.argv.index("-enc_time_base:v:0")
    assert command.argv[timebase_index:timebase_index + 2] == ("-enc_time_base:v:0", "filter")
    assert command.argv[-1] == str(plan.output_path)
    assert len([arg for arg in command.argv if "finished interview" in arg]) == 1
    assert "shell" not in " ".join(command.argv).lower()


def test_audio_and_video_use_original_streams_exact_samples_and_common_origin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    command = build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")

    assert "[0:2]trim=start_pts=67500:end_pts=157500" in command.filter_complex
    assert "setpts=PTS-(67500)" in command.filter_complex
    assert "[0:5]atrim=start_sample=24000:end_sample=72000" in command.filter_complex
    assert "asetpts=PTS-(36000)" in command.filter_complex
    assert command.argv.count("-map") == 2
    map_positions = [index for index, arg in enumerate(command.argv) if arg == "-map"]
    assert [command.argv[index + 1] for index in map_positions] == ["[vout]", "[aout]"]
    sample_rate_index = command.argv.index("-ar:a:0")
    assert command.argv[sample_rate_index:sample_rate_index + 2] == ("-ar:a:0", "48000")
    layout_index = command.argv.index("-channel_layout:a:0")
    assert command.argv[layout_index:layout_index + 2] == ("-channel_layout:a:0", "stereo")
    assert "-shortest" not in command.argv
    assert "fps=" not in command.filter_complex
    assert "scale=" not in command.filter_complex
    assert "DTS" not in command.filter_complex.upper()
    assert "STARTPTS" not in command.filter_complex


def test_negative_absolute_start_uses_negative_pts_without_clamping(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _negative_origin_plan(monkeypatch, tmp_path)
    command = build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")
    assert plan.absolute_start_seconds == _rv(Fraction(-7, 4))
    assert "trim=start_pts=-157500:end_pts=-67500" in command.filter_complex
    assert "setpts=PTS-(-157500)" in command.filter_complex
    assert "atrim=start_sample=12000:end_sample=60000" in command.filter_complex
    assert "asetpts=PTS-(-84000)" in command.filter_complex


def test_command_is_deterministic(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plan = _plan(monkeypatch, tmp_path)
    config = _encoding()
    first = build_trim_command(plan, config, ffmpeg_executable="ffmpeg")
    second = build_trim_command(plan, config, ffmpeg_executable="ffmpeg")
    assert first == second


def test_encoder_options_are_ordered_without_overriding_builder_options(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    config = _encoding(
        video_encoder_options=("-preset", "slow"),
        audio_encoder_options=("-b:a", "192k"),
    )
    command = build_trim_command(plan, config, ffmpeg_executable="ffmpeg")
    video_index = command.argv.index("-c:v")
    assert command.argv[video_index:video_index + 4] == (
        "-c:v", "libx264", "-preset", "slow"
    )
    audio_index = command.argv.index("-c:a")
    assert command.argv[audio_index:audio_index + 4] == ("-c:a", "aac", "-b:a", "192k")


def test_non_tick_aligned_boundaries_use_ceiling_and_exact_audio_helper(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path, start_time_us=250_001, end_time_us=1_250_001)
    command = build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")
    assert "trim=start_pts=67501:end_pts=157501" in command.filter_complex
    assert "atrim=start_sample=24001:end_sample=72001" in command.filter_complex
    assert "settb=expr=1/9000000" in command.filter_complex
    assert "asettb=expr=1/6000000" in command.filter_complex
    assert "setpts=PTS-(6750009)" in command.filter_complex
    assert "asetpts=PTS-(4500006)" in command.filter_complex


def test_audio_sample_bounds_with_1000hz_time_base_and_44100hz_samples(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(
        monkeypatch,
        tmp_path,
        audio_time_base=Fraction(1, 1000),
        sample_rate_hz=44_100,
    )
    command = build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")
    expected = audio_sample_bounds(
        Fraction(3, 4), Fraction(7, 4), Fraction(1, 4), 44_100
    )
    assert expected == (22_050, 66_150)
    assert f"atrim=start_sample={expected[0]}:end_sample={expected[1]}" in command.filter_complex
    assert "asettb=expr=1/441000" in command.filter_complex


def test_inconsistent_plan_that_bypassed_model_validation_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path).model_copy(
        update={"absolute_end_seconds": _rv(Fraction(99))}
    )
    with pytest.raises(MediaToolError, match="plan is inconsistent"):
        build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")


def test_stream_copy_is_rejected_defensively(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plan = _plan(monkeypatch, tmp_path).model_copy(update={"actual_strategy": TrimStrategy.STREAM_COPY})
    with pytest.raises(MediaToolError) as error:
        build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_unresolved_auto_is_rejected_defensively(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plan = _plan(monkeypatch, tmp_path).model_copy(update={"actual_strategy": TrimStrategy.AUTO})
    with pytest.raises(MediaToolError, match="AUTO"):
        build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("preserves_dimensions", "dimension"),
        ("preserves_vfr", "variable-frame-rate"),
        ("preserves_audio_sample_rate", "sample-rate"),
        ("preserves_audio_channel_layout", "channel-layout"),
    ],
)
def test_unsupported_preservation_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, message: str
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    config = _encoding(**{field: False})
    with pytest.raises(MediaToolError, match=message):
        build_trim_command(plan, config, ffmpeg_executable="ffmpeg")


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("video_codec_supported_by_container", "video codec"),
        ("audio_codec_supported_by_container", "audio codec"),
    ],
)
def test_codec_container_support_must_be_declared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, message: str
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    with pytest.raises(MediaToolError, match=message):
        build_trim_command(plan, _encoding(**{field: False}), ffmpeg_executable="ffmpeg")


@pytest.mark.parametrize("layout", ["", "  \t", "stereo\x00invalid"])
def test_invalid_audio_channel_layouts_are_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, layout: str
) -> None:
    plan = _plan(monkeypatch, tmp_path, channel_layout=layout)
    with pytest.raises(MediaToolError, match="channel layout"):
        build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")


@pytest.mark.parametrize("layout", ["stereo", "5.1(side)"])
def test_valid_audio_channel_layouts_are_passed_as_one_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, layout: str
) -> None:
    plan = _plan(monkeypatch, tmp_path, channel_layout=layout)
    command = build_trim_command(plan, _encoding(), ffmpeg_executable="ffmpeg")
    layout_index = command.argv.index("-channel_layout:a:0")
    assert command.argv[layout_index:layout_index + 2] == ("-channel_layout:a:0", layout)


def test_video_only_plan_does_not_require_or_map_audio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path, with_audio=False)
    config = _encoding(audio=False)
    command = build_trim_command(plan, config, ffmpeg_executable="ffmpeg")
    assert "atrim" not in command.filter_complex
    assert "[aout]" not in command.argv
    assert "-c:a" not in command.argv


def test_missing_audio_encoder_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    with pytest.raises(MediaToolError, match="audio_codec is required"):
        build_trim_command(plan, _encoding(audio=False), ffmpeg_executable="ffmpeg")


def test_invalid_codec_and_empty_executable_are_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="simple tokens"):
        _encoding(video_codec="libx264;touch-bad")
    with pytest.raises(ValueError, match="reserved"):
        _encoding(video_encoder_options=("-vf", "scale=1:1"))
    with pytest.raises(ValueError, match="reserved"):
        _encoding(video_encoder_options=("-fps_mode:v:0", "cfr"))
    with pytest.raises(ValueError, match="option/value pairs"):
        _encoding(video_encoder_options=("-preset",))
    with pytest.raises(MediaToolError, match="must not be empty"):
        build_trim_command(plan, _encoding(), ffmpeg_executable=" ")


@pytest.mark.parametrize("token", ["-preset", ".", ".."])
def test_codec_and_container_names_cannot_be_option_or_path_tokens(token: str) -> None:
    with pytest.raises(ValidationError, match="simple tokens"):
        _encoding(video_codec=token)
    with pytest.raises(ValidationError, match="simple tokens"):
        _encoding(container_format=token)


def test_valid_codec_and_container_names_are_accepted() -> None:
    config = _encoding(video_codec="libx264", container_format="matroska")
    assert config.video_codec == "libx264"
    assert config.container_format == "matroska"


@pytest.mark.parametrize("field", ["video_encoder_options", "audio_encoder_options"])
@pytest.mark.parametrize("alias", ["-codec:v", "-vcodec", "-acodec", "-ch_layout"])
def test_reserved_codec_and_channel_layout_aliases_are_rejected(
    field: str, alias: str
) -> None:
    with pytest.raises(ValidationError, match="reserved"):
        _encoding(**{field: (alias, "override")})


@pytest.mark.parametrize("field", ["video_encoder_options", "audio_encoder_options"])
@pytest.mark.parametrize("options", [("-preset",), ("-crf", "\x00")])
def test_invalid_audio_or_video_encoder_option_representation_is_rejected(
    field: str, options: tuple[str, ...]
) -> None:
    with pytest.raises(ValidationError):
        _encoding(**{field: options})
