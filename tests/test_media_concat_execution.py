import io
import sys

import pytest

from app.media_tools.concatenation.execution import BoundedOutput
from app.media_tools.process import MediaToolError, run_process_incremental
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceLimit,
    ResourceLimitExceededError,
)
from app.media_tools.resources import ResourceDimension as D


def tracker(**overrides):
    return ResourceBudgetTracker(
        ResourceBudget(
            limits=tuple(
                ResourceLimit(dimension=d, maximum=overrides.get(d.name, 10_000_000))
                for d in D
            )
        )
    )


@pytest.mark.parametrize(
    "limit,previous,chunks,expected,dimension",
    [
        (5, 4, (b"a\r\n\x00\xff",), b"a\r\n\x00\xff", None),
        (4, 4, (b"ab", b"cde"), b"ab", D.OUTPUT_BYTES),
        (1, 4, (b"ab",), b"", D.OUTPUT_BYTES),
        (5, 6, (b"ab", b"cd"), b"ab", D.TEMPORARY_DISK_BYTES),
    ],
)
def test_t7_25_30_prospective_output_and_live_disk(
    limit, previous, chunks, expected, dimension
):
    sink = io.BytesIO()
    writer = BoundedOutput(
        sink.write,
        tracker(OUTPUT_BYTES=limit, TEMPORARY_DISK_BYTES=9),
        previous,
        lambda: None,
    )
    if dimension is None:
        for chunk in chunks:
            writer.write(chunk)
    else:
        with pytest.raises(ResourceLimitExceededError) as caught:
            for chunk in chunks:
                writer.write(chunk)
        assert caught.value.dimension == dimension
    assert sink.getvalue() == expected and writer.written == len(expected)


def test_t7_29_32_binary_runner_uses_render_budget():
    resources = tracker(EVIDENCE_BYTES=1, FFPROBE_PROCESS_MS=1, FFMPEG_PROCESS_MS=5000)
    chunks = []
    result = run_process_incremental(
        [
            sys.executable,
            "-c",
            "import sys;sys.stdout.buffer.write(bytes([0,10,13,255]));sys.stderr.write('side-channel')",
        ],
        chunks.append,
        resource_tracker=resources,
        rendering=True,
    )
    assert b"".join(chunks) == bytes([0, 10, 13, 255])
    assert result.stderr == "side-channel"
    used = {item.dimension: item.used for item in resources.snapshot().counters}
    assert used[D.EVIDENCE_BYTES] == used[D.FFPROBE_PROCESS_MS] == 0
    assert used[D.FFMPEG_PROCESS_MS] > 0


def test_t7_34_short_write_counts_only_confirmed_bytes():
    writer = BoundedOutput(lambda data: 1, tracker(), 0, lambda: None)
    with pytest.raises(MediaToolError, match="short"):
        writer.write(b"abc")
    assert writer.written == 1


def test_t7_35_partial_nonzero_is_not_success():
    received = []
    with pytest.raises(MediaToolError) as error:
        run_process_incremental(
            [
                sys.executable,
                "-c",
                "import sys;sys.stdout.buffer.write(b'partial');sys.exit(7)",
            ],
            received.append,
            resource_tracker=tracker(),
            rendering=True,
        )
    assert error.value.exit_code == 7 and b"".join(received) == b"partial"


def test_t7_31_missing_render_process_budget_rejects_before_spawn(monkeypatch):
    from app.media_tools.resources import ResourceNotBudgetedError

    limits = tuple(
        ResourceLimit(dimension=d, maximum=5000)
        for d in D
        if d is not D.FFMPEG_PROCESS_MS
    )
    resources = ResourceBudgetTracker(ResourceBudget(limits=limits))
    monkeypatch.setattr(
        "app.media_tools.process.subprocess.Popen",
        lambda *a, **k: pytest.fail("render child was started"),
    )
    with pytest.raises(ResourceNotBudgetedError) as error:
        run_process_incremental(
            ["unused"], lambda _: None, resource_tracker=resources, rendering=True
        )
    assert error.value.dimension is D.FFMPEG_PROCESS_MS


def test_t7_33_physical_exhaustion_retains_os_error():
    import errno

    from app.media_tools.staging import StagingDiskFullError

    cause = OSError(errno.ENOSPC, "injected full volume")

    def fail(_):
        raise cause

    writer = BoundedOutput(fail, tracker(), 0, lambda: None)
    with pytest.raises(StagingDiskFullError) as error:
        writer.write(b"fixture")
    assert error.value.__cause__ is cause
    assert writer.written == 0 and writer.attempted == 7


def test_t7_37_render_process_timeout():
    from app.media_tools.process import MediaToolErrorCategory

    with pytest.raises(MediaToolError) as error:
        run_process_incremental(
            [sys.executable, "-c", "import time;time.sleep(2)"],
            lambda _: None,
            resource_tracker=tracker(FFMPEG_PROCESS_MS=50),
            rendering=True,
        )
    assert error.value.category is MediaToolErrorCategory.TIMEOUT
    assert error.value.timeout_seconds == 0.05


@pytest.mark.parametrize(
    "mode",
    [
        "exact",
        "minus-one",
        "partial",
        "empty",
        "missing",
        "cancelled",
        "expired",
        "substituted",
        "cleanup",
        "parent-lost",
        "parent-lost-cleanup",
        "allocation-full",
        "competing-destination",
    ],
)
def test_render_artifact_boundaries(mode, monkeypatch, tmp_path):
    import errno
    import os

    from test_media_concat_preflight import request_data
    from test_media_staging import LocalOperations

    from app.media_tools import staging
    from app.media_tools.concatenation import execution, preflight
    from app.media_tools.concatenation.models import Request, Source
    from app.media_tools.evidence import (
        EvidenceOutcome,
        EvidenceStatus,
    )

    allocation_errors = []
    disk_full = OSError(errno.ENOSPC, "private volume detail")

    class Operations(LocalOperations):
        def same_volume(self, job, parent):
            try:
                return job.stat().st_dev == parent.stat().st_dev
            except FileNotFoundError as error:
                allocation_errors.append(error)
                raise

        def create_file(self, path):
            if mode == "allocation-full" and path.suffix == ".nut":
                allocation_errors.append(disk_full)
                raise disk_full
            return super().create_file(path)

        def size(self, handle):
            return os.fstat(handle.fileno()).st_size

        def remove(self, path, key, *, directory=False):
            if mode == "cleanup" and path.suffix == ".nut" and not path.stat().st_size:
                raise OSError("private cleanup detail")
            if mode == "parent-lost-cleanup" and path.suffix == ".media":
                raise OSError("private cleanup detail")
            return super().remove(path, key, directory=directory)

    root = tmp_path / "staging"
    root.mkdir()
    original = tmp_path / "original"
    original.write_bytes(b"fixture")
    video = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "ffv1",
        "width": 64,
        "height": 48,
        "sample_aspect_ratio": "1:1",
        "display_aspect_ratio": "4:3",
        "pix_fmt": "yuv420p",
        "time_base": "1/51200",
        "disposition": {"attached_pic": 0},
    }
    monkeypatch.setattr(staging, "_native_operations", Operations)
    monkeypatch.setattr(preflight, "_metadata", lambda *_: [video])

    def collect(job, executable, path, accumulator, phase, cancel):
        assert path != original
        for tick in range(3):
            accumulator.accept(
                (
                    "frame",
                    {
                        "media_type": "video",
                        "stream_index": "0",
                        "pts": str(tick * 2048),
                        "duration": "2048",
                        "width": "64",
                        "height": "48",
                        "pix_fmt": "yuv420p",
                        "interlaced_frame": "0",
                        "top_field_first": "0",
                    },
                )
            )
        return EvidenceOutcome(
            status=EvidenceStatus.COMPLETE, value=accumulator.summary()
        )

    monkeypatch.setattr(preflight.EvidenceJob, "collect", collect)
    data = request_data()
    destination_parent = tmp_path / "destination parent"
    destination_parent.mkdir()
    destination = destination_parent / "unused.nut"
    data.update(
        sources=(Source(path=str(original), video=0, audio=None),) * 2,
        destination=str(destination),
    )
    resources = tracker(
        OUTPUT_BYTES=4 if mode in {"minus-one", "cleanup"} else 5,
        EVIDENCE_RECORD_BYTES=65536,
    )
    budget = resources.budget
    if mode == "missing":
        budget = ResourceBudget(
            limits=tuple(
                limit for limit in budget.limits if limit.dimension != D.OUTPUT_BYTES
            )
        )

    spawned = []

    def child(argv, consumer, **kwargs):
        spawned.append(True)
        assert str(original) not in argv
        script = (
            ""
            if mode == "empty"
            else "import sys;sys.stdout.buffer.write(b'12345');sys.stdout.flush()"
        )
        if mode == "partial":
            script += ";sys.exit(7)"
        return run_process_incremental(
            [sys.executable, "-c", script], consumer, **kwargs
        )

    monkeypatch.setattr(execution, "run_process_incremental", child)
    owner = preflight.Preflight(
        Request(**data), root=root, budget=budget, ffprobe="unused"
    )
    renderer = execution.Renderer(owner, "fixture")
    with owner as plan:
        if mode == "exact":
            artifact = renderer.render(plan)
            assert renderer.protected_path(artifact).read_bytes() == b"12345"
            assert artifact.bytes_written == 5
        elif mode in {
            "parent-lost",
            "parent-lost-cleanup",
            "allocation-full",
            "competing-destination",
        }:
            from app.media_tools.process import MediaToolErrorCategory

            if mode.startswith("parent-lost"):
                destination_parent.rmdir()
            elif mode == "competing-destination":
                destination.write_bytes(b"competing bytes")
            expected_error = (
                staging.StagingDiskFullError
                if mode == "allocation-full"
                else MediaToolError
            )
            with pytest.raises(expected_error) as failure:
                renderer.render(plan)
            assert not spawned and not list(root.rglob("*.nut"))
            assert str(destination_parent) not in str(failure.value)
            if mode == "competing-destination":
                assert failure.value.category is MediaToolErrorCategory.INVALID_ARGUMENT
                assert destination.read_bytes() == b"competing bytes"
            else:
                assert failure.value.category is MediaToolErrorCategory.PROCESS_FAILED
                assert failure.value.__cause__ is allocation_errors[0]
                if mode.startswith("parent-lost"):
                    assert isinstance(failure.value.__cause__, FileNotFoundError)
            if mode == "parent-lost-cleanup":
                assert "secondary staging cleanup: OSError" in failure.value.__notes__
                assert "private cleanup detail" not in str(failure.value.__notes__)
                assert any(
                    note.startswith("staging remains:")
                    for note in failure.value.__notes__
                )
                assert len(list(root.rglob("*.media"))) == 2
            else:
                assert list(root.iterdir()) == []
        elif mode == "substituted":
            with monkeypatch.context() as patch:
                patch.setattr(owner, "_paths", (original, original))
                with pytest.raises(ValueError, match="binding"):
                    renderer.render(plan)
            assert not spawned
        elif mode in {"missing", "cancelled", "expired"}:
            from app.media_tools.resources import ResourceNotBudgetedError

            category = MediaToolError
            if mode == "cancelled":
                owner._cancel.set()
            elif mode == "expired":
                owner._wall_deadline = 0
            else:
                category = ResourceNotBudgetedError
            with pytest.raises(category):
                renderer.render(plan)
            assert not spawned
            assert not list(root.rglob("*.nut"))
        else:
            category = (
                ResourceLimitExceededError
                if mode in {"minus-one", "cleanup"}
                else MediaToolError
            )
            with pytest.raises(category) as failure:
                renderer.render(plan)
            assert spawned
            if mode == "cleanup":
                assert failure.value.dimension is D.OUTPUT_BYTES
                assert "secondary staging cleanup: OSError" in failure.value.__notes__
                assert "private cleanup detail" not in str(failure.value.__notes__)
                assert any(
                    note.startswith("staging remains:")
                    for note in failure.value.__notes__
                )
                assert [path.stat().st_size for path in root.rglob("*.nut")] == [0]
            else:
                assert list(root.iterdir()) == []
    if mode == "exact":
        from app.media_tools.concat_validation import ValidationError

        with pytest.raises(ValidationError, match="live preflight"):
            renderer.render(plan)
        assert len(spawned) == 1 and not list(root.rglob("*.nut"))
    assert (
        (mode in {"cleanup", "parent-lost-cleanup"} or list(root.iterdir()) == [])
        and (mode == "competing-destination" or not destination.exists())
        and original.read_bytes() == b"fixture"
    )


def test_f01_volume_revalidation_keeps_primary_when_close_fails(tmp_path, monkeypatch):
    from app.media_tools import staging

    operations = object.__new__(staging._WindowsOperations)
    parent = tmp_path / "parent"
    job = tmp_path / "job"
    cause = FileNotFoundError("private missing job directory")
    close_error = OSError("private release detail")

    def open_directory(path):
        if path == job:
            raise cause
        assert path == parent
        return 1

    def close(handle):
        assert handle == 1
        raise close_error

    monkeypatch.setattr(operations, "_directory_handle", open_directory)
    monkeypatch.setattr(operations, "_info", lambda _: (staging._DIRECTORY, (1, 1)))
    monkeypatch.setattr(operations, "_actual_path", lambda *_: None)
    monkeypatch.setattr(operations, "close_root", close)
    with pytest.raises(FileNotFoundError) as failure:
        operations.same_volume(job, parent)
    assert failure.value is cause
    assert failure.value.__notes__ == [
        "Render volume handle release uncertain: OSError"
    ]
