from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import media_fixtures as fixtures
import pytest
from media_tool_capabilities import (
    symlink_or_skip,
)
from pydantic import ValidationError

from app.media_tools import ffprobe
from app.media_tools.models import (
    AudioStreamMetadata,
    MediaMetadata,
    ProcessResult,
    RationalValue,
    VideoStreamMetadata,
)
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import (
    ResolvedPresentationTimeline,
    TrimExecutionPlan,
    TrimRequest,
    TrimStrategy,
    audio_sample_bounds,
    preflight_trim,
    resolve_presentation_timeline,
    select_audio_stream,
    select_video_stream,
)


def _video(index: int, *, default: bool = False, attached: bool = False) -> VideoStreamMetadata:
    return VideoStreamMetadata(
        index=index,
        codec_name="h264",
        time_base=RationalValue(numerator=1, denominator=1000),
        width=640,
        height=360,
        is_default=default,
        is_attached_picture=attached,
    )


def _audio(index: int, *, default: bool = False) -> AudioStreamMetadata:
    return AudioStreamMetadata(
        index=index,
        codec_name="aac",
        time_base=RationalValue(numerator=1, denominator=48000),
        sample_rate_hz=48000,
        channels=2,
        is_default=default,
    )


def _metadata(*streams: object) -> MediaMetadata:
    return MediaMetadata(
        path="source.mp4",
        format_name="mp4",
        streams=list(streams),  # type: ignore[arg-type]
    )


def _request(**updates: object) -> TrimRequest:
    values: dict[str, object] = {
        "source_path": Path("source.mp4"),
        "output_path": Path("output.mp4"),
        "start_time_us": 0,
        "end_time_us": 1_000_000,
    }
    values.update(updates)
    return TrimRequest(**values)


@pytest.fixture
def synthetic_preflight_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.mp4").touch()


@pytest.mark.parametrize("values", [(True, 1), (0.5, 1), (0, 2.5)])
def test_trim_timestamps_require_strict_integers(values: tuple[object, object]) -> None:
    with pytest.raises(ValidationError):
        _request(start_time_us=values[0], end_time_us=values[1])


def test_trim_rejects_negative_start() -> None:
    with pytest.raises(ValidationError):
        _request(start_time_us=-1)


@pytest.mark.parametrize("end", [0, -1])
def test_trim_rejects_zero_length_and_reversed_intervals(end: int) -> None:
    with pytest.raises(ValidationError):
        _request(end_time_us=end)


def test_trim_rejects_same_source_and_output_path() -> None:
    with pytest.raises(ValidationError, match="different files"):
        _request(output_path=Path("./source.mp4"))


def test_trim_request_expands_user_home_for_path_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "source.mp4"
    source.touch()
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValidationError, match="different files"):
        TrimRequest(
            source_path=Path("~/source.mp4"), output_path=source,
            start_time_us=0, end_time_us=1,
        )


def test_existing_symlink_alias_is_same_file_when_supported(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    alias = tmp_path / "alias.mp4"
    source.touch()
    try:
        alias.symlink_to(source)
    except (OSError, NotImplementedError) as exc:
        symlink_or_skip(exc, "file symlink for source-alias validation")
    with pytest.raises(ValidationError, match="different files"):
        TrimRequest(
            source_path=source, output_path=alias,
            start_time_us=0, end_time_us=1,
        )


def test_samefile_alias_detection_is_tested_without_symlink_privilege(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.media_tools.trim import models as trim_models

    source = tmp_path / "source.mp4"
    alias = tmp_path / "alias.mp4"
    source.touch()
    alias.touch()
    monkeypatch.setattr(trim_models.os.path, "samefile", lambda left, right: True)
    assert trim_models.paths_identify_same_file(source, alias)


def test_nonexistent_output_resolves_symlinked_parent_without_creation(tmp_path: Path) -> None:
    from app.media_tools.trim.models import normalize_path

    actual = tmp_path / "actual"
    actual.mkdir()
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(actual, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        symlink_or_skip(exc, "directory symlink for output-parent validation")
    output = alias / "new-output.mp4"
    assert normalize_path(output) == actual / "new-output.mp4"
    assert not (actual / "new-output.mp4").exists()


def test_nonexistent_output_under_resolved_parent_does_not_create_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.media_tools.trim.models import normalize_path

    actual = tmp_path / "actual"
    actual.mkdir()
    alias = tmp_path / "alias"
    original_resolve = Path.resolve

    def resolve_alias(path: Path, strict: bool = False) -> Path:
        if path == alias / "new.mp4":
            return actual / "new.mp4"
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_alias)
    resolved = normalize_path(alias / "new.mp4")
    assert resolved == actual / "new.mp4"
    assert not resolved.exists()


def test_trim_rejects_explicit_audio_when_audio_disabled() -> None:
    with pytest.raises(ValidationError, match="include_audio is false"):
        _request(include_audio=False, audio_stream_index=2)


def test_trim_strategy_defaults_to_auto() -> None:
    assert _request().strategy is TrimStrategy.AUTO


def test_video_selection_prefers_first_default_stream() -> None:
    metadata = _metadata(_video(9), _video(3, default=True), _video(5, default=True))
    assert select_video_stream(metadata).index == 3


def test_video_selection_uses_first_eligible_in_probe_order() -> None:
    metadata = _metadata(_video(9), _video(3, attached=True), _video(5))
    assert select_video_stream(metadata).index == 9


def test_explicit_video_selection_uses_original_index() -> None:
    metadata = _metadata(_video(9), _video(3))
    assert select_video_stream(metadata, 3).index == 3


@pytest.mark.parametrize("index", [88, 3])
def test_invalid_or_attached_explicit_video_selection_fails(index: int) -> None:
    metadata = _metadata(_video(3, attached=True), _audio(7))
    with pytest.raises(MediaToolError) as error:
        select_video_stream(metadata, index)
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_no_eligible_video_fails_clearly() -> None:
    with pytest.raises(MediaToolError, match="No eligible actual video") as error:
        select_video_stream(_metadata(_video(4, attached=True), _audio(7)))
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_audio_selection_prefers_first_default() -> None:
    metadata = _metadata(_audio(8), _audio(2, default=True), _audio(4, default=True))
    assert select_audio_stream(metadata).index == 2  # type: ignore[union-attr]


def test_audio_selection_falls_back_to_first_in_probe_order() -> None:
    metadata = _metadata(_audio(8), _audio(2))
    assert select_audio_stream(metadata).index == 8  # type: ignore[union-attr]


def test_explicit_audio_selection_uses_original_index() -> None:
    metadata = _metadata(_audio(8), _audio(2))
    assert select_audio_stream(metadata, stream_index=2).index == 2  # type: ignore[union-attr]


def test_invalid_explicit_audio_selection_fails_without_fallback() -> None:
    with pytest.raises(MediaToolError) as error:
        select_audio_stream(_metadata(_audio(8)), stream_index=99)
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_audio_disabled_and_audio_missing_return_none() -> None:
    assert select_audio_stream(_metadata(_audio(8)), include_audio=False) is None
    assert select_audio_stream(_metadata(_video(0))) is None


def test_trim_result_strategy_type_excludes_auto() -> None:
    from app.media_tools.trim.models import TrimResult

    output_metadata = _metadata(_video(0))
    base = {
        "source_path": "source.mp4",
        "output_path": "output.mp4",
        "start_time_us": 0,
        "end_time_us": 1,
        "video_stream_index": 0,
        "output_metadata": output_metadata,
        "quality_report": {"passed": True, "checks": {"fixture": True}},
        "processing_duration_seconds": 0.1,
    }
    with pytest.raises(ValidationError):
        TrimResult.model_validate({**base, "actual_strategy": "AUTO"})
    valid = TrimResult.model_validate({**base, "actual_strategy": "REENCODE", "end_time_us": 1})
    assert valid.end_time_us > valid.start_time_us
    with pytest.raises(ValidationError):
        TrimResult.model_validate({**base, "actual_strategy": "REENCODE", "end_time_us": 0})


def _payload(stream: dict[str, object]) -> str:
    return json.dumps(
        {
            "format": {"format_name": "mp4"},
            "streams": [
                {
                    "index": 0,
                    "codec_type": stream["codec_type"],
                    "time_base": "1/1000",
                    **stream,
                }
            ],
        }
    )


@pytest.mark.parametrize(
    ("stream", "expected_type"),
    [
        ({"codec_type": "video", "disposition": {"default": 1, "attached_pic": 0}}, VideoStreamMetadata),
        ({"codec_type": "audio", "disposition": {"default": 1}}, AudioStreamMetadata),
    ],
)
def test_parser_preserves_default_disposition(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stream: dict[str, object],
    expected_type: type[VideoStreamMetadata] | type[AudioStreamMetadata],
) -> None:
    media = tmp_path / "input.mp4"
    media.touch()
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",), exit_code=0, stdout=_payload(stream), stderr="", duration_seconds=0
        ),
    )
    parsed = ffprobe.inspect_media(media).streams[0]
    assert isinstance(parsed, expected_type)
    assert parsed.is_default


@pytest.mark.parametrize("disposition", [None, {}, {"default": 0}])
def test_missing_default_disposition_is_non_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, disposition: object
) -> None:
    media = tmp_path / "input.mp4"
    media.touch()
    stream: dict[str, object] = {"codec_type": "audio"}
    if disposition is not None:
        stream["disposition"] = disposition
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",), exit_code=0, stdout=_payload(stream), stderr="", duration_seconds=0
        ),
    )
    assert not ffprobe.inspect_media(media).audio_streams[0].is_default


def test_malformed_disposition_is_invalid_ffprobe_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "input.mp4"
    media.touch()
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",),
            exit_code=0,
            stdout=_payload({"codec_type": "audio", "disposition": []}),
            stderr="",
            duration_seconds=0,
        ),
    )
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


def test_parser_preserves_decimal_timing_as_exact_rationals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "precise.mp4"
    media.touch()
    payload = {
        "format": {
            "format_name": "mp4",
            "start_time": "0.123456789",
            "duration": "1.000000001",
        },
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "time_base": "1/1000000000",
                "start_time": "0.123456789",
                "duration": "1.000000001",
            }
        ],
    }
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",), exit_code=0, stdout=json.dumps(payload), stderr="", duration_seconds=0
        ),
    )
    result = ffprobe.inspect_media(media)
    assert result.start_time_seconds_exact == _rv(Fraction(123456789, 1_000_000_000))
    assert result.duration_seconds_exact == _rv(Fraction(1_000_000_001, 1_000_000_000))
    assert result.video_streams[0].start_time_seconds_exact == result.start_time_seconds_exact


@pytest.mark.parametrize(
    "timing_json,expected",
    [
        ('0.123456789', Fraction(123456789, 1_000_000_000)),
        ('-0.25', Fraction(-1, 4)),
        ('7', Fraction(7)),
    ],
)
def test_parser_preserves_numeric_json_timing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    timing_json: str,
    expected: Fraction,
) -> None:
    media = tmp_path / "numeric.mp4"
    media.touch()
    payload = (
        '{"format":{"format_name":"mp4","start_time":' + timing_json
        + ',"duration":2},"streams":[{"index":0,"codec_type":"video",'
        '"time_base":"1/1000","start_time":' + timing_json
        + ',"duration":2}]}'
    )
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",), exit_code=0, stdout=payload, stderr="", duration_seconds=0
        ),
    )
    parsed = ffprobe.inspect_media(media)
    assert parsed.start_time_seconds_exact == _rv(expected)


@pytest.mark.parametrize("duration_json", ["-1", '"-1"', "1e101", "NaN"])
def test_parser_rejects_negative_nonfinite_or_extreme_duration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, duration_json: str
) -> None:
    media = tmp_path / "bad-time.mp4"
    media.touch()
    payload = (
        '{"format":{"format_name":"mp4","start_time":0,"duration":'
        + duration_json
        + '},"streams":[{"index":0,"codec_type":"video","time_base":"1/1000",'
        '"start_time":0,"duration":1}]}'
    )
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda *args, **kwargs: ProcessResult(
            command=("ffprobe",), exit_code=0, stdout=payload, stderr="", duration_seconds=0
        ),
    )
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


def _rv(value: Fraction) -> RationalValue:
    return RationalValue(numerator=value.numerator, denominator=value.denominator)


def _timed_metadata(
    *,
    start: Fraction = Fraction(1, 2),
    duration: Fraction = Fraction(4),
    video_start: Fraction = Fraction(1, 2),
    video_duration: Fraction = Fraction(4),
    audio_start: Fraction | None = None,
    audio_duration: Fraction | None = None,
) -> MediaMetadata:
    video_base = Fraction(1, 90000)
    video = VideoStreamMetadata(
        index=2,
        time_base=_rv(video_base),
        start_pts=int(video_start / video_base),
        duration_ts=int(video_duration / video_base),
        width=640,
        height=360,
    )
    streams: list[object] = [video]
    if audio_start is not None and audio_duration is not None:
        audio_base = Fraction(1, 48000)
        streams.append(
            AudioStreamMetadata(
                index=5,
                time_base=_rv(audio_base),
                start_pts=int(audio_start / audio_base),
                duration_ts=int(audio_duration / audio_base),
                sample_rate_hz=48000,
                channels=2,
            )
        )
    return MediaMetadata(
        path="source.mp4",
        format_name="mp4",
        start_time_seconds_exact=_rv(start),
        duration_seconds_exact=_rv(duration),
        streams=streams,  # type: ignore[arg-type]
    )


def test_timeline_resolves_different_time_bases_and_legitimate_offsets() -> None:
    metadata = _timed_metadata(
        audio_start=Fraction(3, 4), audio_duration=Fraction(15, 4)
    )
    timeline = resolve_presentation_timeline(
        metadata, metadata.video_streams[0], metadata.audio_streams[0]
    )
    assert timeline.start_seconds == _rv(Fraction(1, 2))
    assert timeline.end_seconds == _rv(Fraction(9, 2))
    assert timeline.audio_start_seconds == _rv(Fraction(3, 4))
    assert timeline.duration_seconds == _rv(Fraction(4))


def test_timeline_supports_negative_nonzero_origin_and_video_only() -> None:
    metadata = _timed_metadata(start=Fraction(-2), video_start=Fraction(-2), duration=Fraction(3), video_duration=Fraction(3))
    timeline = resolve_presentation_timeline(metadata, metadata.video_streams[0])
    assert timeline.start_seconds == _rv(Fraction(-2))
    assert timeline.end_seconds == _rv(Fraction(1))


def test_timeline_accepts_sub_microsecond_decimal_rounding() -> None:
    ticks = 195586
    base = Fraction(1, 48000)
    stream = VideoStreamMetadata(
        index=0,
        time_base=_rv(base),
        start_pts=0,
        duration_ts=ticks,
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(4_074_708, 1_000_000)),
    )
    metadata = MediaMetadata(
        path="rounded.mp4",
        format_name="mp4",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(4_074_708, 1_000_000)),
        streams=[stream],
    )
    result = resolve_presentation_timeline(metadata, stream)
    assert result.video_end_seconds == _rv(Fraction(ticks, 48000))


@pytest.mark.parametrize(
    "stream_start,stream_duration",
    [(Fraction(1, 1_000_000), Fraction(1)), (Fraction(0), Fraction(1, 1_000_000))],
)
def test_timeline_rejects_tick_decimal_conflicts_beyond_tolerance(
    stream_start: Fraction, stream_duration: Fraction
) -> None:
    stream = VideoStreamMetadata(
        index=0,
        time_base=_rv(Fraction(1, 1000)),
        start_pts=0,
        duration_ts=1000,
        start_time_seconds_exact=_rv(stream_start),
        duration_seconds_exact=_rv(stream_duration),
    )
    metadata = MediaMetadata(
        path="contradiction.mp4", format_name="mp4",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(1)),
        streams=[stream],
    )
    with pytest.raises(MediaToolError, match="conflict"):
        resolve_presentation_timeline(metadata, stream)


def test_timeline_accepts_tick_decimal_difference_within_rounding_tolerance() -> None:
    stream = VideoStreamMetadata(
        index=0,
        time_base=_rv(Fraction(1, 90000)),
        start_pts=1,
        duration_ts=89_999,
        start_time_seconds_exact=_rv(Fraction(11, 1_000_000)),
        duration_seconds_exact=_rv(Fraction(999_989, 1_000_000)),
    )
    metadata = MediaMetadata(
        path="rounded-start.mp4", format_name="mp4",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(1)),
        streams=[stream],
    )
    result = resolve_presentation_timeline(metadata, stream)
    assert result.start_seconds == _rv(Fraction(1, 90000))


@pytest.mark.parametrize("sample_rate", [44100, 48000])
def test_fractional_audio_sample_boundaries_use_ceiling(sample_rate: int) -> None:
    audio_origin = Fraction(1, 7)
    start = Fraction(2, 7)
    end = Fraction(5, 7)
    actual = audio_sample_bounds(start, end, audio_origin, sample_rate)

    def exact_ceil(value: Fraction) -> int:
        return -(-value.numerator // value.denominator)

    assert actual == (
        exact_ceil((start - audio_origin) * sample_rate),
        exact_ceil((end - audio_origin) * sample_rate),
    )
    assert actual[0] <= actual[1]


@pytest.mark.parametrize(
    "arguments",
    [
        (0.1, Fraction(1), Fraction(0), 48000),
        (Fraction(1), 2, Fraction(0), 48000),
        (Fraction(1), Fraction(2), 0, 48000),
        (Fraction(1), Fraction(2), Fraction(0), True),
        (Fraction(1), Fraction(2), Fraction(0), 0),
        (Fraction(1), Fraction(2), Fraction(0), 48000.0),
    ],
)
def test_audio_sample_bounds_rejects_non_fraction_timestamps_or_invalid_rates(
    arguments: tuple[object, object, object, object],
) -> None:
    with pytest.raises((TypeError, ValueError)):
        audio_sample_bounds(*arguments)  # type: ignore[arg-type]


def test_audio_sample_bounds_preserves_negative_large_rational_indexes() -> None:
    large_negative = Fraction(-(10**40), 3)
    assert audio_sample_bounds(
        large_negative, large_negative + Fraction(1, 10), Fraction(0), 48000
    )[0] < 0


def test_timeline_accepts_reconciled_negative_audio_priming() -> None:
    video = VideoStreamMetadata(
        index=0,
        time_base=_rv(Fraction(1, 90000)),
        start_pts=0,
        duration_ts=900_000,
    )
    audio = AudioStreamMetadata(
        index=1,
        time_base=_rv(Fraction(1, 48000)),
        start_pts=-1024,
        duration_ts=480_000,
        start_time_seconds_exact=_rv(Fraction(-21_333, 1_000_000)),
        sample_rate_hz=48000,
        channels=2,
    )
    metadata = MediaMetadata(
        path="primed.mp4",
        format_name="mp4",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(10)),
        streams=[video, audio],
    )
    timeline = resolve_presentation_timeline(metadata, video, audio)
    assert timeline.audio_start_seconds == _rv(Fraction(-1024, 48000))


def test_timeline_accepts_audio_preroll_with_entirely_negative_timestamps() -> None:
    metadata = _timed_metadata(
        start=Fraction(-2), duration=Fraction(3, 2),
        video_start=Fraction(-2), video_duration=Fraction(3, 2),
        audio_start=Fraction(-21, 10), audio_duration=Fraction(8, 5),
    )
    timeline = resolve_presentation_timeline(
        metadata, metadata.video_streams[0], metadata.audio_streams[0]
    )
    assert timeline.start_seconds == _rv(Fraction(-2))
    assert timeline.audio_start_seconds == _rv(Fraction(-21, 10))


def test_timeline_model_accepts_negative_preroll_consistently_with_resolver() -> None:
    model = ResolvedPresentationTimeline(
        start_seconds=_rv(Fraction(-2)),
        end_seconds=_rv(Fraction(-1, 2)),
        container_start_seconds=_rv(Fraction(-2)),
        container_end_seconds=_rv(Fraction(-1, 2)),
        video_start_seconds=_rv(Fraction(-2)),
        video_end_seconds=_rv(Fraction(-1, 2)),
        audio_start_seconds=_rv(Fraction(-21, 10)),
        audio_end_seconds=_rv(Fraction(-1, 2)),
        audio_included=True,
    )
    assert model.audio_start_seconds == _rv(Fraction(-21, 10))


def test_timeline_rejects_audio_far_before_and_disjoint_from_presentation() -> None:
    metadata = _timed_metadata(
        start=Fraction(-2), duration=Fraction(3, 2),
        video_start=Fraction(-2), video_duration=Fraction(3, 2),
        audio_start=Fraction(-100), audio_duration=Fraction(1),
    )
    with pytest.raises(MediaToolError):
        resolve_presentation_timeline(
            metadata, metadata.video_streams[0], metadata.audio_streams[0]
        )


@pytest.mark.parametrize(
    "metadata",
    [
        MediaMetadata(path="x", format_name="mp4", streams=[_video(2)]),
        _timed_metadata(start=Fraction(0), duration=Fraction(4), video_start=Fraction(5)),
    ],
)
def test_timeline_rejects_missing_or_contradictory_container_bounds(metadata: MediaMetadata) -> None:
    with pytest.raises(MediaToolError) as error:
        resolve_presentation_timeline(metadata, metadata.video_streams[0])
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


def test_timeline_rejects_missing_selected_stream_timing() -> None:
    metadata = MediaMetadata(
        path="source.mp4",
        format_name="mp4",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(4)),
        streams=[_video(2)],
    )
    with pytest.raises(MediaToolError, match="no exact start timestamp"):
        resolve_presentation_timeline(metadata, metadata.video_streams[0])


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_maps_relative_offsets_from_nonzero_absolute_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata(audio_start=Fraction(3, 4), audio_duration=Fraction(15, 4))
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    plan = preflight_trim(
        TrimRequest(
            source_path=Path("source.mp4"),
            output_path=Path("output.mp4"),
            start_time_us=250_000,
            end_time_us=3_750_000,
        )
    )
    assert plan.actual_strategy == TrimStrategy.REENCODE
    assert plan.absolute_start_seconds == _rv(Fraction(3, 4))
    assert plan.absolute_end_seconds == _rv(Fraction(17, 4))
    assert plan.video_stream_index == 2
    assert plan.audio_stream_index == 5


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_rejects_interval_beyond_source_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata()
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"),
        output_path=Path("output.mp4"),
        start_time_us=0,
        end_time_us=4_000_001,
    )
    with pytest.raises(MediaToolError) as error:
        preflight_trim(request)
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


@pytest.mark.parametrize("start,end", [(1, 1), (2, 1)])
def test_request_rejects_zero_length_or_reversed_interval(start: int, end: int) -> None:
    with pytest.raises(ValidationError):
        TrimRequest(
            source_path=Path("source.mp4"), output_path=Path("output.mp4"),
            start_time_us=start, end_time_us=end,
        )


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_accepts_exact_source_end_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata()
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    result = preflight_trim(
        TrimRequest(
            source_path=Path("source.mp4"), output_path=Path("output.mp4"),
            start_time_us=0, end_time_us=4_000_000, include_audio=False,
        )
    )
    assert result.absolute_end_seconds == _rv(Fraction(9, 2))
    with pytest.raises(ValidationError, match="absolute start"):
        TrimExecutionPlan.model_validate(
            {**result.model_dump(), "absolute_start_seconds": _rv(Fraction(1))}
        )
    invalid_plans = [
        {**result.model_dump(), "absolute_end_seconds": _rv(Fraction(5))},
        {
            **result.model_dump(),
            "selected_video": {**result.selected_video.model_dump(), "is_attached_picture": True},
        },
        {**result.model_dump(), "audio_stream_index": 99},
        {**result.model_dump(), "output_path": result.source_path},
        {**result.model_dump(), "actual_strategy": "AUTO"},
        {**result.model_dump(), "end_time_us": result.start_time_us},
        {**result.model_dump(), "unexpected": "field"},
    ]
    for invalid in invalid_plans:
        with pytest.raises(ValidationError):
            TrimExecutionPlan.model_validate(invalid)


def test_resolved_timeline_rejects_invalid_bounds_and_audio_state() -> None:
    valid = resolve_presentation_timeline(
        _timed_metadata(), _timed_metadata().video_streams[0]
    )
    values = valid.model_dump()
    with pytest.raises(ValidationError):
        ResolvedPresentationTimeline.model_validate(
            {**values, "end_seconds": values["start_seconds"]}
        )
    with pytest.raises(ValidationError):
        ResolvedPresentationTimeline.model_validate(
            {**values, "audio_start_seconds": _rv(Fraction(1)), "audio_included": False}
        )


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_rejects_request_outside_selected_video_coverage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata(video_duration=Fraction(2), duration=Fraction(10))
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=3_000_000, end_time_us=4_000_000,
    )
    with pytest.raises(MediaToolError, match="video coverage"):
        preflight_trim(request)


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_rejects_disjoint_selected_streams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata(
        duration=Fraction(10),
        video_duration=Fraction(2),
        audio_start=Fraction(4),
        audio_duration=Fraction(2),
    )
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=0, end_time_us=1_000_000,
    )
    with pytest.raises(MediaToolError, match="do not overlap"):
        preflight_trim(request)


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_rejects_audio_that_ends_before_requested_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata(
        duration=Fraction(10), video_duration=Fraction(10),
        audio_start=Fraction(1, 2), audio_duration=Fraction(2),
    )
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=5_000_000, end_time_us=9_000_000,
    )
    with pytest.raises(MediaToolError, match="audio coverage"):
        preflight_trim(request)


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_audio_starting_after_video_rejects_zero_relative_trim_without_audio_coverage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata(
        duration=Fraction(10), video_duration=Fraction(10),
        audio_start=Fraction(3, 2), audio_duration=Fraction(4),
    )
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=0, end_time_us=500_000,
    )
    with pytest.raises(MediaToolError, match="audio coverage"):
        preflight_trim(request)


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_rejects_stream_copy_and_preserves_reencode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata = _timed_metadata()
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    with pytest.raises(MediaToolError) as error:
        preflight_trim(TrimRequest(
            source_path=Path("source.mp4"), output_path=Path("output.mp4"),
            start_time_us=0, end_time_us=1, strategy=TrimStrategy.STREAM_COPY,
        ))
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    plan = preflight_trim(TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=0, end_time_us=1, strategy=TrimStrategy.REENCODE,
    ))
    assert plan.actual_strategy is TrimStrategy.REENCODE


@pytest.mark.parametrize("invalid_rate", [None, 0])
@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_raises_contextual_error_for_invalid_audio_sample_rate(
    monkeypatch: pytest.MonkeyPatch, invalid_rate: int | None
) -> None:
    metadata = _timed_metadata(audio_start=Fraction(1, 2), audio_duration=Fraction(4))
    audio = metadata.audio_streams[0].model_copy(update={"sample_rate_hz": invalid_rate})
    metadata = metadata.model_copy(update={"streams": [metadata.video_streams[0], audio]})
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    with pytest.raises(MediaToolError) as error:
        preflight_trim(TrimRequest(
            source_path=Path("source.mp4"), output_path=Path("output.mp4"),
            start_time_us=0, end_time_us=1_000_000,
        ))
    assert type(error.value) is MediaToolError
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert "valid sample rate" in str(error.value)


@pytest.mark.parametrize(
    "field_updates",
    [
        {"start_pts": None, "start_time_seconds_exact": None},
        {"duration_ts": None, "duration_seconds_exact": None},
    ],
)
@pytest.mark.usefixtures("synthetic_preflight_source")
def test_execution_plan_rejects_video_without_timing_representation(
    monkeypatch: pytest.MonkeyPatch, field_updates: dict[str, object]
) -> None:
    metadata = _timed_metadata()
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    plan = preflight_trim(TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=0, end_time_us=1_000_000, include_audio=False,
    ))
    invalid_video = plan.selected_video.model_copy(update=field_updates)
    with pytest.raises(ValidationError):
        TrimExecutionPlan.model_validate(
            {**plan.model_dump(), "selected_video": invalid_video}
        )


@pytest.mark.parametrize(
    "field_updates",
    [
        {"start_pts": None, "start_time_seconds_exact": None},
        {"duration_ts": None, "duration_seconds_exact": None},
    ],
)
@pytest.mark.usefixtures("synthetic_preflight_source")
def test_execution_plan_rejects_audio_without_timing_representation(
    monkeypatch: pytest.MonkeyPatch, field_updates: dict[str, object]
) -> None:
    metadata = _timed_metadata(audio_start=Fraction(1, 2), audio_duration=Fraction(4))
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    plan = preflight_trim(TrimRequest(
        source_path=Path("source.mp4"), output_path=Path("output.mp4"),
        start_time_us=0, end_time_us=1_000_000,
    ))
    assert plan.selected_audio is not None
    invalid_audio = plan.selected_audio.model_copy(update=field_updates)
    with pytest.raises(ValidationError):
        TrimExecutionPlan.model_validate(
            {**plan.model_dump(), "selected_audio": invalid_audio}
        )


def test_real_ffprobe_to_preflight_integration(tmp_path: Path) -> None:
    tools = fixtures.verified_media_tools()
    fixture = fixtures.landscape_av(tmp_path, *tools)
    tool = tools[1]
    metadata = ffprobe.inspect_media(fixture.path, tool_info=tool)
    duration = metadata.duration_seconds_exact
    assert duration is not None
    assert Fraction(duration.numerator, duration.denominator) == 1
    end_us = 500_000
    plan = preflight_trim(
        TrimRequest(
            source_path=fixture.path,
            output_path=tmp_path / "preflight-output.mp4",
            start_time_us=0,
            end_time_us=max(1, end_us),
        ),
        tool_info=tool,
    )
    assert plan.video_stream_index == metadata.video_streams[0].index
    assert plan.actual_strategy == TrimStrategy.REENCODE


def test_real_vfr_ffprobe_preflight_from_video_presentation_start(tmp_path: Path) -> None:
    tools = fixtures.verified_media_tools()
    fixture = fixtures.offset_vfr_av(tmp_path, *tools)
    tool = tools[1]
    metadata = ffprobe.inspect_media(fixture.path, tool_info=tool)
    video = metadata.video_streams[0]
    plan = preflight_trim(
        TrimRequest(
            source_path=fixture.path,
            output_path=tmp_path / "vfr-preflight-output.mp4",
            start_time_us=100_000,
            end_time_us=1_000_000,
        ),
        tool_info=tool,
    )
    assert video.start_time_seconds_exact is not None
    assert Fraction(video.start_time_seconds_exact.numerator, video.start_time_seconds_exact.denominator) == 2
    assert Fraction(plan.absolute_start_seconds.numerator, plan.absolute_start_seconds.denominator) == Fraction(21, 10)
    assert Fraction(plan.absolute_end_seconds.numerator, plan.absolute_end_seconds.denominator) == Fraction(3)
    assert plan.video_stream_index == video.index
    assert plan.selected_video.width == video.width
    assert plan.audio_stream_index == metadata.audio_streams[0].index

    assert video.start_pts is not None and video.duration_ts is not None
    assert metadata.start_time_seconds_exact is not None and metadata.duration_seconds_exact is not None
    video_duration = Fraction(video.duration_ts) * Fraction(
        video.time_base.numerator, video.time_base.denominator
    )
    last_representable_end_us = (video_duration.numerator * 1_000_000) // video_duration.denominator
    exact_boundary_plan = preflight_trim(
        TrimRequest(
            source_path=fixture.path,
            output_path=tmp_path / "vfr-end-boundary.mp4",
            start_time_us=0,
            end_time_us=last_representable_end_us,
        ),
        tool_info=tool,
    )
    assert exact_boundary_plan.end_time_us == last_representable_end_us

    with pytest.raises(MediaToolError, match="video coverage"):
        preflight_trim(
            TrimRequest(
                source_path=fixture.path,
                output_path=tmp_path / "vfr-past-end.mp4",
                start_time_us=0,
                end_time_us=last_representable_end_us + 1,
            ),
            tool_info=tool,
        )

    container_duration = Fraction(
        metadata.duration_seconds_exact.numerator,
        metadata.duration_seconds_exact.denominator,
    )
    video_origin = Fraction(video.start_pts) * Fraction(
        video.time_base.numerator, video.time_base.denominator
    )
    container_start = Fraction(metadata.start_time_seconds_exact.numerator, metadata.start_time_seconds_exact.denominator)
    container_relative_end = container_start + container_duration - video_origin
    assert container_relative_end > video_duration
    container_relative_end_us = (container_relative_end * 1_000_000) // 1
    with pytest.raises(MediaToolError, match="video coverage"):
        preflight_trim(
            TrimRequest(
                source_path=fixture.path,
                output_path=tmp_path / "vfr-container-end.mp4",
                start_time_us=0,
                end_time_us=container_relative_end_us,
            ),
            tool_info=tool,
        )


@pytest.mark.usefixtures("synthetic_preflight_source")
def test_video_only_preflight_works_without_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    metadata = _timed_metadata()
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    plan = preflight_trim(
        TrimRequest(
            source_path=Path("source.mp4"),
            output_path=Path("output.mp4"),
            start_time_us=0,
            end_time_us=1_000_000,
            include_audio=True,
        )
    )
    assert plan.audio_stream_index is None
    assert plan.selected_audio is None
    assert not plan.timeline.audio_included


@pytest.mark.parametrize(
    "video_index,audio_index",
    [(99, None), (None, 99)],
)
@pytest.mark.usefixtures("synthetic_preflight_source")
def test_preflight_propagates_invalid_explicit_stream_selection(
    monkeypatch: pytest.MonkeyPatch, video_index: int | None, audio_index: int | None
) -> None:
    metadata = _timed_metadata(audio_start=Fraction(1, 2), audio_duration=Fraction(4))
    monkeypatch.setattr("app.media_tools.trim.preflight.inspect_media", lambda *a, **k: metadata)
    request = TrimRequest(
        source_path=Path("source.mp4"),
        output_path=Path("output.mp4"),
        start_time_us=0,
        end_time_us=1_000_000,
        video_stream_index=video_index,
        audio_stream_index=audio_index,
    )
    with pytest.raises(MediaToolError) as error:
        preflight_trim(request)
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
