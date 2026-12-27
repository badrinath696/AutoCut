from fractions import Fraction

import pytest
from pydantic import ValidationError

from app.media_tools.concatenation.models import AudioPolicy, Output, Request, Source


def request_data():
    return {
        "sources": (
            Source(path="a", video="auto", audio=None),
            Source(path="b", video=0, audio=None),
        ),
        "destination": "out",
        "audio_policy": AudioPolicy.VIDEO_ONLY,
        "output": Output(
            container="nut",
            video_codec="ffv1",
            width=64,
            height=48,
            sar=Fraction(1),
            dar=Fraction(4, 3),
            pixel_format="yuv420p",
            rate=Fraction(25),
            color_space=None,
            color_transfer=None,
            color_primaries=None,
            color_range=None,
            field_order=None,
            rotation=None,
            audio_codec=None,
            sample_rate=None,
            channels=None,
            layout=None,
        ),
        "strategy": "reencode",
    }


def test_t6_01_typed_request():
    request = Request(**request_data())
    assert tuple(item.path for item in request.sources) == ("a", "b")


@pytest.mark.parametrize(
    "override",
    [
        {"sources": ()},
        {"sources": []},
        {"strategy": "stream_copy"},
        {"audio_policy": "preserve_if_present"},
        {"ffmpeg": "anything"},
    ],
)
def test_t6_02_03_04_invalid_request(override):
    with pytest.raises(ValidationError):
        Request(**(request_data() | override))


@pytest.mark.parametrize("index", [True, -1, 0.0, "0"])
def test_t6_03_invalid_stream_index(index):
    with pytest.raises(ValidationError):
        Source(path="source", video=index, audio=None)


@pytest.mark.parametrize(
    "packets",
    [
        [(0, 1, 2)],
        [(0, 0, 0)],
        [(0, 0, 2), (3, 3, 2)],
        [(0, 0, 2), (1, 1, 2)],
    ],
)
def test_t6_26_28_packet_rejections(packets):
    from app.media_tools.concatenation.compatibility import PacketSpan

    span = PacketSpan(Fraction(1, 51200), 0)
    with pytest.raises(ValueError):
        for pts, dts, duration in packets:
            span.accept({"pts": str(pts), "dts": str(dts), "duration": str(duration)})


def test_t6_26_packet_exact_positive_origin():
    from app.media_tools.concatenation.compatibility import PacketSpan

    video = PacketSpan(Fraction(1, 51200), 256000)
    audio = PacketSpan(Fraction(1, 48000), 240000)
    video.accept({"pts": "256000", "dts": "256000", "duration": "10240"})
    audio.accept({"pts": "240000", "dts": "240000", "duration": "9600"})
    assert video.interval() == audio.interval() == (Fraction(5), Fraction(26, 5))


@pytest.mark.parametrize(
    "flags", [("1", "1"), ("1", "0"), ("0", "1"), ("0", ""), ("x", "0")]
)
def test_t6_21_25_picture_rejects(flags):
    from app.media_tools.concatenation.compatibility import observe_picture

    with pytest.raises(ValueError):
        observe_picture(
            dict(zip(("interlaced_frame", "top_field_first"), flags, strict=True))
        )


def test_t6_38_enclosing_deadline(monkeypatch):
    from app.media_tools.decoded_evidence import EvidenceJob
    from app.media_tools.resources import (
        ResourceBudget,
        ResourceBudgetTracker,
        ResourceLimit,
    )
    from app.media_tools.resources import ResourceDimension as D

    tracker = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(ResourceLimit(dimension=d, maximum=1000) for d in D)
        )
    )
    monkeypatch.setattr("app.media_tools.decoded_evidence.time.monotonic", lambda: 10.7)
    job = EvidenceJob(tracker, wall_started=10.0)
    assert job.deadline == 11.0


def _video(index=0, attached=0):
    return {
        "index": index,
        "codec_type": "video",
        "disposition": {"attached_pic": attached},
        "codec_name": "ffv1",
        "width": 64,
        "height": 48,
        "sample_aspect_ratio": "1:1",
        "display_aspect_ratio": "4:3",
        "pix_fmt": "yuv420p",
    }


def _audio(index=1):
    return {
        "index": index,
        "codec_type": "audio",
        "codec_name": "pcm_s16le",
        "sample_rate": "48000",
        "channels": 1,
    }


def test_t6_07_14_stream_selection():
    from app.media_tools.concatenation.compatibility import select

    video, audio = _video(3), _audio()
    for index in ("auto", 3):
        assert select(
            [video, _video(8, 1), audio],
            Source(path="a", video=index, audio=1),
            AudioPolicy.REQUIRE_AUDIO,
        ) == (video, audio)
        assert select(
            [video, audio],
            Source(path="a", video=index, audio=None),
            AudioPolicy.VIDEO_ONLY,
        ) == (video, None)
    for streams, selected in [
        ([_video(8, 1), audio], "auto"),
        ([video, _video(4), audio], 3),
        ([video, audio], 8),
        ([video, audio], 1),
        ([video], 3),
        ([video, audio, _audio(2)], 3),
        ([video, audio, {"index": 2, "codec_type": "subtitle"}], 3),
    ]:
        with pytest.raises(ValueError):
            select(
                streams,
                Source(path="a", video=selected, audio=1),
                AudioPolicy.REQUIRE_AUDIO,
            )


def test_t6_21_25_explicit_facts():
    from app.media_tools.concatenation.compatibility import reference_facts

    expected = request_data()["output"]
    assert reference_facts(_video(), None, Fraction(25)) == expected
    assert (
        reference_facts(_video() | {"tags": {"rotate": "0"}}, None, Fraction(25))
        != expected
    )
    mono = reference_facts(_video(), _audio(), Fraction(25))
    assert mono.channels == 1 and mono.layout is None
    for video in (
        _video() | {"width": True},
        _video() | {"sample_aspect_ratio": "1:0"},
        _video() | {"color_space": "  unknown"},
        _video() | {"pix_fmt": "unknown"},
        _video()
        | {
            "tags": {"rotate": "0"},
            "side_data_list": [{"side_data_type": "Display Matrix", "rotation": 90}],
        },
    ):
        with pytest.raises(ValueError):
            reference_facts(video, None, Fraction(25))


def test_t6_36_40_missing_budget_and_cancel_before_staging(tmp_path, monkeypatch):
    from threading import Event

    from app.media_tools.concatenation.preflight import Preflight
    from app.media_tools.process import MediaToolError, MediaToolErrorCategory
    from app.media_tools.resources import (
        ResourceBudget,
        ResourceLimit,
        ResourceNotBudgetedError,
    )
    from app.media_tools.resources import ResourceDimension as D

    monkeypatch.setattr(
        "app.media_tools.concatenation.preflight.StagingSession",
        lambda *a, **k: pytest.fail("staging started"),
    )
    limits = tuple(ResourceLimit(dimension=d, maximum=1000) for d in D)
    request = Request(**request_data())
    budget = ResourceBudget(
        limits=tuple(limit for limit in limits if limit.dimension != D.MEMORY_BYTES)
    )
    with (
        pytest.raises(ResourceNotBudgetedError) as error,
        Preflight(request, root=tmp_path, budget=budget, ffprobe="unused"),
    ):
        pass
    assert error.value.dimension is D.MEMORY_BYTES
    cancel = Event()
    cancel.set()
    with (
        pytest.raises(MediaToolError) as error,
        Preflight(
            request,
            root=tmp_path,
            budget=ResourceBudget(limits=limits),
            ffprobe="unused",
            cancel=cancel,
        ),
    ):
        pass
    assert error.value.category is MediaToolErrorCategory.CANCELLED


def test_t6_40_incremental_boundary_pre_cancel_does_not_spawn(monkeypatch):
    from threading import Event

    from app.media_tools.process import (
        MediaToolError,
        MediaToolErrorCategory,
        run_process_incremental,
    )
    from app.media_tools.resources import (
        ResourceBudget,
        ResourceBudgetTracker,
        ResourceLimit,
    )
    from app.media_tools.resources import ResourceDimension as D

    cancel = Event()
    cancel.set()
    monkeypatch.setattr(
        "app.media_tools.process.subprocess.Popen",
        lambda *a, **k: pytest.fail("subprocess started"),
    )
    tracker = ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(ResourceLimit(dimension=d, maximum=1000) for d in D)
        )
    )
    with pytest.raises(MediaToolError) as error:
        run_process_incremental(
            ["fixture"], lambda _: None, resource_tracker=tracker, cancel_event=cancel
        )
    assert error.value.category is MediaToolErrorCategory.CANCELLED


def test_t6_41_staging_physical_exhaustion_distinct(tmp_path, monkeypatch):
    from test_media_staging import LocalOperations, tracker

    from app.media_tools import staging

    root = tmp_path / "root"
    root.mkdir()
    source = tmp_path / "source"
    source.write_bytes(b"fixture")
    operations = LocalOperations()
    operations.capacity = 1
    monkeypatch.setattr(staging, "_native_operations", lambda: operations)
    with (
        pytest.raises(staging.StagingDiskFullError),
        staging.StagingSession(
            [source, source], tmp_path / "destination", root=root, tracker=tracker()
        ),
    ):
        pytest.fail("staged an input without sufficient space")
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("staging_fault", [False, True])
def test_t6_42_cleanup_shares_origin_and_preserves_primary(
    tmp_path, monkeypatch, staging_fault
):
    import sys

    from test_media_staging import LocalOperations

    from app.media_tools import process, staging
    from app.media_tools.concatenation.preflight import Preflight
    from app.media_tools.resources import ResourceBudget, ResourceLimit
    from app.media_tools.resources import ResourceDimension as D

    root = tmp_path / "staging"
    root.mkdir()
    source = tmp_path / "source"
    source.write_bytes(b"fixture")
    operations = LocalOperations()
    if staging_fault:
        remove = operations.remove

        def fail_remove(path, key, *, directory=False):
            if path.suffix == ".media":
                raise OSError("private staging detail")
            return remove(path, key, directory=directory)

        operations.remove = fail_remove
    monkeypatch.setattr(staging, "_native_operations", lambda: operations)
    primary = ValueError("fixture primary")
    observed = []
    original_cleanup = process._cleanup_incremental

    def cleanup(*args, **kwargs):
        observed.append(kwargs["deadline"])
        return [*original_cleanup(*args, **kwargs), OSError("private fixture detail")]

    def inspect(path, executable, job, cancel):
        assert path != source

        def reject(_):
            raise primary

        process.run_process_incremental(
            [sys.executable, "-c", 'print("fixture")'],
            reject,
            resource_tracker=job.tracker,
            cancel_event=cancel,
            deadline_monotonic=job.deadline,
            deadline_check=job.check,
            failure_cleanup_deadline=job.cleanup_deadline,
        )

    monkeypatch.setattr(process, "_cleanup_incremental", cleanup)
    monkeypatch.setattr("app.media_tools.concatenation.preflight._metadata", inspect)
    data = request_data()
    data["sources"] = (Source(path=str(source), video=0, audio=None),) * 2
    data["destination"] = str(tmp_path / "output")
    budget = ResourceBudget(
        limits=tuple(ResourceLimit(dimension=d, maximum=10000) for d in D)
    )
    job = Preflight(Request(**data), root=root, budget=budget, ffprobe="unused")
    with pytest.raises(ValueError) as caught, job:
        pytest.fail("failed preflight returned a plan")
    assert caught.value is primary
    assert primary.__notes__[0] == "Subprocess cleanup also failed: OSError"
    if staging_fault:
        assert "secondary staging cleanup: OSError" in primary.__notes__
        assert any(note.startswith("staging remains:") for note in primary.__notes__)
        assert "private staging detail" not in str(primary.__notes__)
    else:
        assert primary.__notes__ == ["Subprocess cleanup also failed: OSError"]
    assert len(observed) == 1
    assert abs(observed[0] - job._cleanup_deadline()) < 0.05
    assert source.read_bytes() == b"fixture"
    assert not (tmp_path / "output").exists()
    if staging_fault:
        assert len(list(root.rglob("*.media"))) == 2
    else:
        assert list(root.iterdir()) == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("disposition", None),
        ("disposition", []),
        ("tags", None),
        ("tags", []),
        ("tags", {"rotate": None}),
        ("side_data_list", None),
        ("side_data_list", {}),
        ("side_data_list", [None]),
        ("side_data_list", [{}]),
    ],
)
def test_f01_malformed_metadata(field, value):
    from app.media_tools.concat_validation import ValidationError as EvidenceError
    from app.media_tools.concatenation.compatibility import reference_facts, select

    video = _video() | {field: value}
    with pytest.raises(EvidenceError):
        selected, _ = select(
            [video], Source(path="clip", video=0, audio=None), AudioPolicy.VIDEO_ONLY
        )
        reference_facts(selected, None, Fraction(25))


@pytest.mark.parametrize(
    "field,value",
    [
        ("pixel_format", " yuv420p "),
        ("color_space", " bt709 "),
        ("color_transfer", " bt709 "),
        ("color_primaries", " bt709 "),
        ("color_range", " tv "),
        ("field_order", " progressive "),
    ],
)
def test_f02_padded_output_and_probe_facts(field, value):
    from app.media_tools.concat_validation import ValidationError as EvidenceError
    from app.media_tools.concatenation.compatibility import reference_facts

    output = request_data()["output"]
    with pytest.raises(EvidenceError):
        reference_facts(
            _video() | {("pix_fmt" if field == "pixel_format" else field): value},
            None,
            Fraction(25),
        )
    with pytest.raises(ValidationError):
        Output(**(dict(output) | {field: value}))


def test_f02_paths_and_t6_02_single_source():
    data = request_data()
    with pytest.raises(ValidationError):
        Source(path=" \t ", video=0, audio=None)
    with pytest.raises(ValidationError):
        Request(**(data | {"destination": " \t "}))
    with pytest.raises(ValidationError):
        Request(**(data | {"sources": data["sources"][:1]}))
    assert (
        Source(path="clip with spaces.nut", video=0, audio=None).path
        == "clip with spaces.nut"
    )
    assert (
        Request(**(data | {"destination": "output with spaces.nut"})).destination
        == "output with spaces.nut"
    )


def test_f03_audio_rejects_reference_video_mode():
    from app.media_tools.decoded_evidence import FrameAccumulator
    from app.media_tools.evidence import EvidenceTimeline

    with pytest.raises(ValueError, match="Invalid stream contract"):
        audio = FrameAccumulator(
            1,
            "audio",
            Fraction(1, 48000),
            sample_rate=48000,
            timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
            reference_video=True,
        )
        audio.accept(
            (
                "frame",
                {
                    "media_type": "audio",
                    "stream_index": "1",
                    "pts": "0",
                    "nb_samples": "1024",
                    "width": "64",
                    "interlaced_frame": "0",
                },
            )
        )


def test_f05_output_layout_consistency():
    properties = dict(request_data()["output"])
    audio = {"audio_codec": "pcm_s16le", "sample_rate": 48000}
    assert Output(**properties).channels is None
    assert Output(**(properties | audio | {"channels": 1})).layout is None
    assert (
        Output(**(properties | audio | {"channels": 2, "layout": "stereo"})).layout
        == "stereo"
    )
    with pytest.raises(ValidationError):
        Output(**(properties | audio | {"channels": 2}))


@pytest.mark.parametrize(
    "representations", [("cross-job",), ("cross-occurrence",), ("wrong-stream",)]
)
def test_t6_17_18_mapping_cannot_bind_substituted_evidence(representations):
    from app.media_tools.concat_validation import (
        MappedInterval,
        MappingEvidence,
        common_interval,
    )
    from app.media_tools.concat_validation import ValidationError as EvidenceError
    from app.media_tools.evidence import EvidenceTimeline

    owner_a, owner_b = object(), object()
    context = (owner_a, 0)
    timeline = EvidenceTimeline.PER_CLIP_PRESENTATION
    limits = (Fraction(0), Fraction(1, 5))
    anchors = ((limits[0], limits[0]), (limits[1], limits[1]))
    video = MappedInterval(context, 0, timeline, *limits)
    audio = MappedInterval(context, 1, timeline, *limits)
    proof = MappingEvidence(context, 0, 1, timeline, anchors, anchors)
    assert common_interval(video, audio, "require_audio", proof) == video
    if representations == ("cross-job",):
        audio = MappedInterval((owner_b, 0), 1, timeline, *limits)
    elif representations == ("cross-occurrence",):
        proof = MappingEvidence((owner_a, 1), 0, 1, timeline, anchors, anchors)
    else:
        proof = MappingEvidence(context, 0, 2, timeline, anchors, anchors)
    with pytest.raises(EvidenceError):
        common_interval(video, audio, "require_audio", proof)


@pytest.mark.parametrize("output", [False, True])
def test_t6_35_inclusive_source_and_output_dimensions(output):
    from app.media_tools.concatenation.preflight import _dimension_limits
    from app.media_tools.resources import (
        ResourceBudget,
        ResourceBudgetTracker,
        ResourceLimit,
        ResourceLimitExceededError,
    )
    from app.media_tools.resources import ResourceDimension as D

    dimensions = (
        (D.OUTPUT_WIDTH_PX, D.OUTPUT_HEIGHT_PX, D.OUTPUT_PIXEL_COUNT)
        if output
        else (D.SOURCE_WIDTH_PX, D.SOURCE_HEIGHT_PX, D.SOURCE_PIXEL_COUNT)
    )
    exact = (64, 48, 3072)
    for failing in (None, *dimensions):
        limits = tuple(
            ResourceLimit(dimension=d, maximum=value - (d == failing))
            for d, value in zip(dimensions, exact, strict=True)
        )
        tracker = ResourceBudgetTracker(ResourceBudget(limits=limits))
        if failing is None:
            _dimension_limits(tracker, 64, 48, output=output)
        else:
            with pytest.raises(ResourceLimitExceededError) as error:
                _dimension_limits(tracker, 64, 48, output=output)
            assert error.value.dimension == failing


@pytest.mark.parametrize(
    "stream,change",
    [
        ("video", {"width": 128, "sample_aspect_ratio": "1:2"}),
        ("video", {"height": 96, "sample_aspect_ratio": "2:1"}),
        ("video", {"sample_aspect_ratio": "2:1", "display_aspect_ratio": "8:3"}),
        ("video", {"pix_fmt": "yuv444p"}),
        ("video", {"field_order": "progressive"}),
        ("video", {"color_space": "bt709"}),
        ("video", {"color_transfer": "bt709"}),
        ("video", {"color_primaries": "bt709"}),
        ("video", {"color_range": "tv"}),
        ("video", {"tags": {"rotate": "0"}}),
        ("audio", {"sample_rate": "44100"}),
        ("audio", {"channel_layout": "mono"}),
        ("audio", {"channels": 2, "channel_layout": "stereo"}),
    ],
)
def test_t6_24_incompatible_facts_reject_before_decode(
    stream, change, tmp_path, monkeypatch
):
    from test_media_staging import LocalOperations

    from app.media_tools import staging
    from app.media_tools.concat_validation import ValidationError as EvidenceError
    from app.media_tools.concatenation import preflight
    from app.media_tools.resources import ResourceBudget, ResourceLimit
    from app.media_tools.resources import ResourceDimension as D

    root = tmp_path / "staging"
    root.mkdir()
    source = tmp_path / "source.nut"
    source.write_bytes(b"fixture bytes")
    video, audio = _video(), _audio()
    (video if stream == "video" else audio).update(change)
    monkeypatch.setattr(staging, "_native_operations", LocalOperations)
    monkeypatch.setattr(preflight, "_metadata", lambda *_: [video, audio])
    monkeypatch.setattr(
        preflight.EvidenceJob,
        "collect",
        lambda *_: pytest.fail("decoded incompatible input"),
    )
    data = request_data()
    data.update(
        sources=(Source(path=str(source), video=0, audio=1),) * 2,
        destination=str(tmp_path / "output"),
        audio_policy=AudioPolicy.REQUIRE_AUDIO,
    )
    data["output"] = Output(
        **(
            dict(data["output"])
            | {
                "audio_codec": "pcm_s16le",
                "sample_rate": 48000,
                "channels": 1,
            }
        )
    )
    budget = ResourceBudget(
        limits=tuple(ResourceLimit(dimension=d, maximum=10000) for d in D)
    )
    with (
        pytest.raises(EvidenceError),
        preflight.Preflight(
            Request(**data), root=root, budget=budget, ffprobe="unused"
        ),
    ):
        pytest.fail("accepted incompatible metadata")
    assert source.read_bytes() == b"fixture bytes"
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("boundary", ["config", "probe"])
@pytest.mark.parametrize(
    "channels,layout,accepted",
    [
        (1, "stereo", False),
        (2, "mono", False),
        (5, "5.1(side)", False),
        (None, "stereo", False),
        (2, "unverified-layout", False),
        (1, "mono", True),
        (2, "stereo", True),
        (6, "5.1(side)", True),
    ],
)
def test_t6_d12_explicit_layout_channel_count(boundary, channels, layout, accepted):
    from functools import partial

    from app.media_tools.concat_validation import ValidationError as EvidenceError
    from app.media_tools.concatenation.compatibility import reference_facts

    if boundary == "config":
        fields = dict(request_data()["output"]) | {
            "audio_codec": "pcm_s16le",
            "sample_rate": 48000,
            "channels": channels,
            "layout": layout,
        }
        validate = partial(Output, **fields)
        error = ValidationError
    else:
        audio = _audio() | {"channels": channels, "channel_layout": layout}
        validate = partial(reference_facts, _video(), audio, Fraction(25))
        error = EvidenceError
    if accepted:
        result = validate()
        assert (result.channels, result.layout) == (channels, layout)
    else:
        with pytest.raises(error):
            validate()
