from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.media_tools.models import (
    AudioStreamMetadata,
    MediaMetadata,
    OtherStreamMetadata,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import (
    ResolvedPresentationTimeline,
    TrimEncodingConfig,
    TrimExecutionPlan,
    TrimQualityReport,
    TrimStrategy,
    evaluate_trim_output,
    inspect_trim_output,
)
from app.media_tools.trim import quality_control as qc


def _rv(value: Fraction) -> RationalValue:
    return RationalValue(numerator=value.numerator, denominator=value.denominator)


def _plan(*, audio: bool = False, output: Path | None = None) -> TrimExecutionPlan:
    video = VideoStreamMetadata(
        index=4,
        codec_name="h264",
        time_base=_rv(Fraction(1, 30)),
        start_pts=0,
        duration_ts=120,
        duration_seconds_exact=_rv(Fraction(4)),
        width=640,
        height=360,
    )
    selected_audio = (
        AudioStreamMetadata(
            index=7,
            codec_name="aac",
            time_base=_rv(Fraction(1, 48_000)),
            start_pts=0,
            duration_ts=192_000,
            duration_seconds_exact=_rv(Fraction(4)),
            sample_rate_hz=48_000,
            channels=2,
            channel_layout="stereo",
        )
        if audio
        else None
    )
    timeline = ResolvedPresentationTimeline(
        start_seconds=_rv(Fraction(0)),
        end_seconds=_rv(Fraction(4)),
        container_start_seconds=_rv(Fraction(0)),
        container_end_seconds=_rv(Fraction(4)),
        video_start_seconds=_rv(Fraction(0)),
        video_end_seconds=_rv(Fraction(4)),
        audio_start_seconds=_rv(Fraction(0)) if audio else None,
        audio_end_seconds=_rv(Fraction(4)) if audio else None,
        audio_included=audio,
    )
    return TrimExecutionPlan(
        source_path="C:/media/source interview.mkv",
        output_path=str(output or Path("C:/media/finished interview.mkv")),
        start_time_us=1_000_000,
        end_time_us=3_000_000,
        actual_strategy=TrimStrategy.REENCODE,
        video_stream_index=4,
        audio_stream_index=7 if audio else None,
        timeline=timeline,
        absolute_start_seconds=_rv(Fraction(1)),
        absolute_end_seconds=_rv(Fraction(3)),
        selected_video=video,
        selected_audio=selected_audio,
    )


def _encoding(*, audio: bool = False, **updates: object) -> TrimEncodingConfig:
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


def _video(*, codec: str | None = "h264", width: int | None = 640, height: int | None = 360, attached: bool = False) -> VideoStreamMetadata:
    return VideoStreamMetadata(
        index=0,
        codec_name=codec,
        time_base=_rv(Fraction(1, 30)),
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(2)),
        duration_ts=60,
        width=width,
        height=height,
        frame_rate=_rv(Fraction(30)),
        average_frame_rate=_rv(Fraction(30)),
        is_attached_picture=attached,
    )


def _audio(*, codec: str | None = "aac", rate: int | None = 48_000, channels: int | None = 2, layout: str | None = "stereo") -> AudioStreamMetadata:
    return AudioStreamMetadata(
        index=1,
        codec_name=codec,
        time_base=_rv(Fraction(1, 48_000)),
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(2)),
        duration_ts=96_000,
        sample_rate_hz=rate,
        channels=channels,
        channel_layout=layout,
    )


def _metadata(*streams: object, format_name: str = "matroska,webm", start: Fraction | None = Fraction(0), duration: Fraction | None = Fraction(2)) -> MediaMetadata:
    return MediaMetadata(
        path="C:/media/finished interview.mkv",
        format_name=format_name,
        start_time_seconds_exact=_rv(start) if start is not None else None,
        duration_seconds_exact=_rv(duration) if duration is not None else None,
        streams=list(streams),  # type: ignore[arg-type]
    )


def test_valid_video_only_output_passes_mandatory_checks() -> None:
    report = evaluate_trim_output(_metadata(_video()), _plan(), _encoding())
    assert report.passed
    assert "video.codec" in report.passed_checks
    assert "timing.expected_elapsed_duration" in report.unavailable_checks
    assert "video.vfr_preservation" in report.unavailable_checks
    assert any("VFR preservation was not verified" in warning for warning in report.warnings)


def test_valid_video_plus_audio_output_passes_audio_checks() -> None:
    report = evaluate_trim_output(_metadata(_video(), _audio()), _plan(audio=True), _encoding(audio=True))
    assert report.passed
    assert {"audio.codec", "audio.sample_rate", "audio.channels", "audio.channel_layout"}.issubset(report.passed_checks)


@pytest.mark.parametrize(
    ("streams", "audio", "check"),
    [
        ((_audio(),), False, "streams.video_count"),
        ((_video(attached=True),), False, "streams.video_count"),
        ((_video(), _video()), False, "streams.no_extra_video"),
        ((_video(), _audio()), False, "streams.audio_count"),
        ((_video(),), True, "streams.audio_count"),
        ((_video(), _audio(), _audio()), True, "streams.audio_count"),
        ((_video(), OtherStreamMetadata(index=2, codec_name="subrip", time_base=_rv(Fraction(1, 1000)), source_stream_type="subtitle")), False, "streams.no_unexpected_types"),
    ],
)
def test_stream_structure_failures(streams: tuple[object, ...], audio: bool, check: str) -> None:
    report = evaluate_trim_output(_metadata(*streams), _plan(audio=audio), _encoding(audio=audio))
    assert not report.passed
    assert check in report.failed_checks


@pytest.mark.parametrize(
    ("stream", "audio", "check"),
    [
        (_video(codec="hevc"), False, "video.codec"),
        (_video(width=1280), False, "video.width"),
        (_video(height=720), False, "video.height"),
        (_video(codec=None), False, "video.codec"),
        (_video(width=None), False, "video.width"),
        (_video(height=None), False, "video.height"),
        (_audio(codec="opus"), True, "audio.codec"),
        (_audio(rate=44_100), True, "audio.sample_rate"),
        (_audio(channels=1), True, "audio.channels"),
        (_audio(layout="mono"), True, "audio.channel_layout"),
        (_audio(rate=None), True, "audio.sample_rate"),
        (_audio(channels=None), True, "audio.channels"),
    ],
)
def test_stream_property_mismatches_fail(stream: object, audio: bool, check: str) -> None:
    streams = (_video(), stream) if audio else (stream,)
    report = evaluate_trim_output(_metadata(*streams), _plan(audio=audio), _encoding(audio=audio))
    assert not report.passed
    assert check in report.failed_checks


def test_channel_layout_check_is_unavailable_when_metadata_is_missing() -> None:
    report = evaluate_trim_output(_metadata(_video(), _audio(layout=None)), _plan(audio=True), _encoding(audio=True))
    assert report.passed
    assert "audio.channel_layout" in report.unavailable_checks


def test_unregistered_codec_mapping_is_unavailable() -> None:
    report = evaluate_trim_output(
        _metadata(_video(codec="prores")),
        _plan(),
        _encoding(video_codec="prores_ks"),
    )
    assert report.passed
    assert "video.codec" in report.unavailable_checks


@pytest.mark.parametrize(
    ("format_name", "expected", "outcome"),
    [
        ("matroska", "matroska", True),
        ("webm", "webm", True),
        ("mp4", "mp4", True),
        ("mov", "mov", True),
        ("avi", "matroska", False),
        ("matroska,webm", "matroska", None),
        ("matroska,webm", "webm", None),
        ("mov,mp4,m4a,3gp,3g2,mj2", "mp4", None),
        ("mov,mp4,m4a,3gp,3g2,mj2", "mov", None),
    ],
)
def test_container_compatibility_requires_distinguishable_evidence(
    format_name: str, expected: str, outcome: bool | None
) -> None:
    report = evaluate_trim_output(_metadata(_video(), format_name=format_name), _plan(), _encoding(container_format=expected))
    if outcome is None:
        assert "container.compatibility" not in report.checks
        assert "container.compatibility" in report.unavailable_checks
        assert "compatibility with the requested format" in report.unavailable_checks["container.compatibility"]
    else:
        assert report.checks["container.compatibility"] is outcome
        assert report.passed is outcome


def test_unknown_container_mapping_is_unavailable_not_silently_passed() -> None:
    report = evaluate_trim_output(_metadata(_video()), _plan(), _encoding(container_format="custommux"))
    assert report.passed
    assert "container.compatibility" in report.unavailable_checks


def test_blank_container_metadata_is_a_mandatory_failure() -> None:
    report = evaluate_trim_output(_metadata(_video(), format_name=" "), _plan(), _encoding())
    assert not report.passed
    assert "container.format_present" in report.failed_checks


def test_rational_timing_checks_are_exact_and_do_not_require_zero_start() -> None:
    report = evaluate_trim_output(
        _metadata(_video(), start=Fraction(-1, 90_000), duration=Fraction(2)),
        _plan(),
        _encoding(),
    )
    assert report.checks["timing.container.start_valid"]
    assert report.checks["timing.container.duration_positive"]
    assert report.checks["timing.video.duration_positive"]
    assert "timing.expected_elapsed_duration" in report.unavailable_checks


def test_missing_timing_is_reported_unavailable() -> None:
    video = _video()
    video = video.model_copy(update={"start_time_seconds_exact": None, "duration_seconds_exact": None, "duration_ts": None})
    report = evaluate_trim_output(_metadata(video, start=None, duration=None), _plan(), _encoding())
    assert "timing.container.start" in report.unavailable_checks
    assert "timing.video.duration" in report.unavailable_checks
    assert report.passed


def test_warnings_do_not_fail_and_mandatory_failures_cannot_pass() -> None:
    report = evaluate_trim_output(_metadata(_video()), _plan(), _encoding())
    assert report.passed and report.warnings
    with pytest.raises(ValidationError):
        TrimQualityReport(passed=True, checks={"mandatory": False})
    with pytest.raises(ValidationError):
        TrimQualityReport(passed=False, checks={})
    with pytest.raises(ValidationError, match="at least one evaluated check"):
        TrimQualityReport(passed=True, checks={}, unavailable_checks={"container": "not checked"})
    assert TrimQualityReport(passed=True, checks={"verified": True}).passed


def test_report_collections_are_immutable_and_serialize_as_plain_values() -> None:
    report = evaluate_trim_output(_metadata(_video()), _plan(), _encoding())
    with pytest.raises(TypeError):
        report.checks["video.codec"] = False  # type: ignore[index]
    with pytest.raises(TypeError):
        report.unavailable_checks["new"] = "cannot mutate"  # type: ignore[index]
    with pytest.raises(AttributeError):
        report.warnings.append("cannot mutate")  # type: ignore[attr-defined]
    with pytest.raises(ValidationError):
        report.passed = False  # type: ignore[misc]
    assert isinstance(report.warnings, tuple)
    dumped = report.model_dump()
    assert isinstance(dumped["checks"], dict)
    assert isinstance(dumped["unavailable_checks"], dict)
    rebuilt = TrimQualityReport.model_validate(dumped)
    assert rebuilt.passed == report.passed
    assert rebuilt.checks == report.checks
    assert rebuilt.warnings == report.warnings
    assert '"checks"' in report.model_dump_json()


@pytest.mark.parametrize(
    "payload",
    [
        {"passed": True, "checks": {" ": True}},
        {"passed": True, "checks": {"ok": 1}},
        {"passed": True, "checks": {"ok": True}, "unavailable_checks": {" ": "reason"}},
        {"passed": True, "checks": {"ok": True}, "unavailable_checks": {"x": "  "}},
        {"passed": True, "checks": {"same": True}, "unavailable_checks": {"same": "reason"}},
        {"passed": True, "checks": {"ok": True}, "warnings": ["  "]},
    ],
)
def test_report_rejects_invalid_contents(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TrimQualityReport.model_validate(payload)


def test_inconsistent_plan_and_audio_configuration_are_rejected() -> None:
    with pytest.raises(MediaToolError, match="selected audio contract"):
        evaluate_trim_output(_metadata(_video(), _audio()), _plan(audio=True), _encoding(audio=False))


def test_inspect_trim_output_validates_file_and_calls_existing_adapter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    output = tmp_path / "résumé final cut.mkv"
    output.write_bytes(b"media")
    plan = _plan(output=output)
    tool = ToolInfo(name="ffprobe", executable_path="ffprobe.exe", available=True, version="ffprobe version test")
    calls: list[tuple[object, object]] = []

    def inspect(path, **kwargs):
        calls.append((path, kwargs))
        return _metadata(_video())

    monkeypatch.setattr(qc, "inspect_media", inspect)
    report = inspect_trim_output(output, plan, _encoding(), tool_info=tool, timeout_seconds=12)
    assert report.passed
    assert calls[0][0] == output.resolve()
    assert calls[0][1]["tool_info"] == tool
    assert calls[0][1]["timeout_seconds"] == 12


@pytest.mark.parametrize("kind", ["missing", "empty", "directory"])
def test_inspect_trim_output_rejects_invalid_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, kind: str) -> None:
    output = tmp_path / "output.mkv"
    if kind == "empty":
        output.write_bytes(b"")
    elif kind == "directory":
        output.mkdir()
    monkeypatch.setattr(qc, "inspect_media", lambda *a, **k: pytest.fail("must not probe invalid output"))
    with pytest.raises(MediaToolError) as raised:
        inspect_trim_output(output, _plan(output=output), _encoding())
    expected = MediaToolErrorCategory.MEDIA_NOT_FOUND if kind == "missing" else MediaToolErrorCategory.INVALID_OUTPUT
    assert raised.value.category == expected


def test_probe_errors_propagate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    output = tmp_path / "output file.mkv"
    output.write_bytes(b"media")
    failure = MediaToolError(MediaToolErrorCategory.TIMEOUT, "probe timeout")
    monkeypatch.setattr(qc, "inspect_media", lambda *a, **k: (_ for _ in ()).throw(failure))
    with pytest.raises(MediaToolError) as raised:
        inspect_trim_output(output, _plan(output=output), _encoding())
    assert raised.value is failure


@pytest.mark.parametrize(
    "kwargs",
    [
        {"tool_info": ToolInfo(name="ffmpeg", executable_path="ffmpeg", available=True, version="ffmpeg version x")},
        {"tool_info": ToolInfo(name="ffprobe", executable_path=None, available=False, version=None)},
        {"timeout_seconds": 0},
    ],
)
def test_invalid_probe_configuration_is_rejected(kwargs: dict[str, object], tmp_path: Path) -> None:
    output = tmp_path / "output.mkv"
    output.write_bytes(b"media")
    with pytest.raises(MediaToolError):
        inspect_trim_output(output, _plan(output=output), _encoding(), **kwargs)  # type: ignore[arg-type]


def test_inspection_rejects_plan_output_mismatch(tmp_path: Path) -> None:
    output = tmp_path / "space and ünicode.mkv"
    output.write_bytes(b"media")
    other = tmp_path / "other.mkv"
    with pytest.raises(MediaToolError, match="plan's output_path"):
        inspect_trim_output(output, _plan(output=other), _encoding())
