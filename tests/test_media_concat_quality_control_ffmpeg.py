"""Real decoder and publication integration; adapters do not prove native isolation."""

import hashlib
import struct
from dataclasses import replace
from fractions import Fraction as F
from threading import Event
from types import SimpleNamespace

import pytest
from media_tool_capabilities import media_tool_or_skip
from test_media_concat_execution import tracker
from test_media_concat_execution_ffmpeg import (
    DisposableOperations,
    _assert_timing,
    _fixture,
    _inspect,
)
from test_media_concat_preflight import request_data
from test_media_staging import native_private_root

from app.media_tools import staging
from app.media_tools.concatenation import quality_control, service
from app.media_tools.concatenation.models import AudioPolicy, Output, Request, Source
from app.media_tools.process import MediaToolError, run_process
from app.media_tools.resources import ResourceDimension as D

private_root = native_private_root

_ARTIFACT_FAILURES = {
    "foreign": "foreign preflight",
    "missing-handle": "Render protection",
    "missing-source-handle": "no longer has a verified protection handle",
    "wrong-identity": "QC filesystem inspection",
    "wrong-size": "Render output changed",
    "header": "Contradictory output header",
    "redirected": "protected regular file",
    "unreadable": "QC filesystem inspection",
    "nonregular": "protected regular file",
    "missing-output": "QC filesystem inspection",
    "empty-output": "Render output changed",
}


def _emit_metadata_diagnostic(
    ffprobe, ffmpeg, target, tmp_path, label, *, with_chapter
):
    import json
    import sys

    base_entries = (
        "format=format_name,nb_streams:format_tags:stream=index,codec_type,codec_name,width,height,"
        "sample_aspect_ratio,display_aspect_ratio,pix_fmt,field_order,color_space,color_transfer,"
        "color_primaries,color_range,time_base,start_pts,sample_rate,channels,channel_layout:"
        "stream_disposition=attached_pic:stream_tags:stream_side_data=side_data_type,rotation"
    )
    variants = (
        ("prod", f"{base_entries}:chapter"),
        ("no_chapter_entry", base_entries),
        ("chapter_fields", f"{base_entries}:chapter=id,time_base,start,end:chapter_tags"),
        ("chapters_plural", f"{base_entries}:chapters"),
    )

    def emit(record):
        sys.__stderr__.write("METADATA_DIAG|" + json.dumps(record, sort_keys=True) + "\n")
        sys.__stderr__.flush()

    def probe_all(media_path, media_label):
        for variant, entries in variants:
            argv = [
                ffprobe,
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_format",
                "-show_streams",
                "-show_chapters",
                "-show_entries",
                entries,
                "-of",
                "json",
                "-i",
                media_path,
            ]
            res = run_process(argv, timeout_seconds=15)
            parsed_info = {}
            try:
                parsed = json.loads(res.stdout)
                if isinstance(parsed, dict):
                    parsed_info = {
                        "top_keys": sorted(parsed.keys()),
                        "top_types": {k: type(v).__name__ for k, v in parsed.items()},
                    }
            except ValueError as err:
                parsed_info = {"json_error": type(err).__name__}
            emit(
                {
                    "label": f"{label}/{media_label}",
                    "variant": variant,
                    "argv_redacted": [
                        "ffprobe" if i == 0 else ("<synthetic.nut>" if a == media_path else str(a))
                        for i, a in enumerate(argv)
                    ],
                    "exit_code": res.exit_code,
                    "stderr": res.stderr,
                    "stdout": res.stdout,
                    **parsed_info,
                }
            )

    try:
        ver = run_process([ffprobe, "-version"], timeout_seconds=15)
        emit(
            {
                "label": label,
                "variant": "version",
                "exit_code": ver.exit_code,
                "first_line": ver.stdout.splitlines()[0] if ver.stdout else "",
                "stderr": ver.stderr,
            }
        )
        probe_all(target, "render")
        if with_chapter:
            ffmeta = tmp_path / "diag-chapter.ffmeta"
            chap_nut = tmp_path / "diag-chapter.nut"
            try:
                ffmeta.write_text(
                    ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=120\ntitle=DiagChapter\n",
                    encoding="utf-8",
                )
                mux = run_process(
                    [
                        ffmpeg,
                        "-nostdin",
                        "-v",
                        "error",
                        "-i",
                        target,
                        "-i",
                        ffmeta,
                        "-map",
                        "0",
                        "-map_chapters",
                        "1",
                        "-c",
                        "copy",
                        "-f",
                        "nut",
                        chap_nut,
                    ],
                    timeout_seconds=15,
                )
                emit(
                    {
                        "label": f"{label}/chapter_mux",
                        "variant": "chapter_mux",
                        "exit_code": mux.exit_code,
                        "stderr": mux.stderr,
                    }
                )
                if mux.exit_code == 0:
                    probe_all(chap_nut, "with_chapter")
            finally:
                for p in (ffmeta, chap_nut):
                    p.unlink(missing_ok=True)
    except Exception as diag_error:  # noqa: BLE001
        emit({"label": label, "variant": "diag_error", "error_type": type(diag_error).__name__})


def _substitute_decoded_content(ffmpeg, ffprobe, path, mode, directory):
    raw = directory / "decoded.raw"
    changed = directory / "independent-output.nut"
    video = mode == "pixel"
    extract = ["-map", "0:v", "-c:v", "rawvideo", "-threads:v", "1", "-f", "rawvideo"]
    if not video:
        extract = ["-map", "0:a", "-c:a", "pcm_s16le", "-f", "s16le"]

    def execute(*args):
        result = run_process(
            [ffmpeg, "-nostdin", "-v", "error", *args], timeout_seconds=15
        )
        assert result.exit_code == 0, result.stderr

    execute("-i", path, *extract, raw)
    content = bytearray(raw.read_bytes())
    if video:
        assert len(content) == 6 * 64 * 48 * 3 // 2
        interior = 64 * 48 * 3 // 2 + 16 * 64 + 16
        content[interior] ^= 1
        raw_input = [
            "-f",
            "rawvideo",
            "-pixel_format",
            "yuv420p",
            "-video_size",
            "64x48",
            "-framerate",
            "25",
        ]
        maps = [
            "-map",
            "1:v",
            "-map",
            "0:a",
            "-vf",
            "setsar=4/3",
            "-c:v",
            "ffv1",
            "-level",
            "3",
            "-c:a",
            "copy",
        ]
    else:
        assert len(content) == 11520 * 2
        if mode == "sample":
            (value,) = struct.unpack_from("<h", content, 2 * 2000)
            struct.pack_into("<h", content, 2 * 2000, value + 1)
        elif mode == "sample-boundary":
            left, right = struct.unpack_from("<hh", content, 2 * 5759)
            assert left != right
            struct.pack_into("<hh", content, 2 * 5759, right, left)
        raw_input = ["-f", "s16le", "-ar", "48000", "-ac", "1"]
        maps = [
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "pcm_s16le",
            "-af",
            "asetnsamples=n=1000:p=0",
        ]
    raw.write_bytes(content)
    execute(
        "-i",
        path,
        *raw_input,
        "-i",
        raw,
        *maps,
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-f",
        "nut",
        changed,
    )
    before = _inspect(ffprobe, path)
    after = _inspect(ffprobe, changed)
    for report in (before, after):
        _assert_timing(report, F(0), F(25), 6, 11520, "yuv420p")
    if not video:

        def grouping(report):
            return [
                frame["nb_samples"]
                for frame in report["frames"]
                if frame["media_type"] == "audio"
            ]

        assert grouping(before) != grouping(after)
    return changed.read_bytes()


def _run_fixture(root, tmp_path, monkeypatch, *, audio, repeated, pixel, mode, native):
    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    ffprobe = media_tool_or_skip("ffprobe").executable_path
    a, b = tmp_path / "a.nut", tmp_path / "b.nut"
    origin = F(1, 8) if pixel == "yuv422p" else F(0)
    for path, color in ((a, "black"), (b, "white")):
        _fixture(ffmpeg, path, "25/1", 3, 5760, color, audio, origin, pixel)
        _assert_timing(
            _inspect(ffprobe, path), origin, F(25), 3, 5760 if audio else 0, pixel
        )
    source_paths = (a, b, a) if repeated else (a, b)
    digests = {path: hashlib.sha256(path.read_bytes()).digest() for path in (a, b)}
    output = dict(request_data()["output"]) | {
        "sar": F(4, 3),
        "dar": F(16, 9),
        "pixel_format": pixel,
    }
    if audio:
        output |= {"audio_codec": "pcm_s16le", "sample_rate": 48000, "channels": 1}
    destination = tmp_path / "final.nut"
    if mode == "parent-race":
        parent = tmp_path / "original-parent"
        parent.mkdir()
        destination = parent / "final.nut"
    request = Request(
        sources=tuple(
            Source(path=str(path), video=0, audio=1 if audio else None)
            for path in source_paths
        ),
        destination=str(destination),
        audio_policy=AudioPolicy.REQUIRE_AUDIO if audio else AudioPolicy.VIDEO_ONLY,
        output=Output(**output),
        strategy="reencode",
    )
    cancel = Event()
    removed = []
    active_owners = []
    qc_context = []
    cleanup_origins = []
    if mode == "source-cleanup":
        check = staging.StagingSession._check_time

        def trace_cleanup(session, dimension, started):
            if dimension is D.CLEANUP_DEADLINE_MS:
                cleanup_origins.append(started)
            return check(session, dimension, started)

        monkeypatch.setattr(staging.StagingSession, "_check_time", trace_cleanup)
    if mode in {"pixel", "sample", "sample-boundary", "repacketized"}:
        render = service.Renderer.render

        def altered_render(renderer, plan):
            artifact = render(renderer, plan)
            path = renderer.protected_path(artifact)
            contents = _substitute_decoded_content(
                ffmpeg, ffprobe, path, mode, tmp_path
            )
            path.write_bytes(contents)
            observed = replace(artifact, bytes_written=len(contents))
            renderer._artifact = observed
            return observed

        monkeypatch.setattr(service.Renderer, "render", altered_render)
    if mode == "ok":
        verify_without_trace = service.verify_output
        hash_slice = quality_control._hash_slice

        def trace_occurrences(owner, renderer, artifact, **options):
            qc_context.append((owner, renderer, artifact))
            staged = owner.protected_paths(artifact.plan)
            target = renderer.protected_path(artifact)
            assert len(set(staged)) == len(source_paths)
            assert all(path.is_relative_to(root) for path in (*staged, target))
            observed = []

            def trace(executable, path, index, start, end, *args, **kwargs):
                observed.append((path, start, end, kwargs["audio"]))
                return hash_slice(executable, path, index, start, end, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(quality_control, "_hash_slice", trace)
                meter = owner._evidence_job.tracker
                before = {
                    counter.dimension: counter.used
                    for counter in meter.snapshot().counters
                }
                if not native:
                    _emit_metadata_diagnostic(
                        options["ffprobe"],
                        ffmpeg,
                        target,
                        tmp_path,
                        f"clean-audio={audio}-pixel={pixel}",
                        with_chapter=not audio,
                    )
                verify_without_trace(owner, renderer, artifact, **options)
                after = {
                    counter.dimension: counter.used
                    for counter in meter.snapshot().counters
                }
            expected = []
            for occurrence, path in enumerate(staged):
                for is_audio, count in [(False, 3)] + ([(True, 5760)] if audio else []):
                    expected.extend(
                        [
                            (path, 0, count, is_audio),
                            (
                                target,
                                occurrence * count,
                                (occurrence + 1) * count,
                                is_audio,
                            ),
                        ]
                    )
            assert observed == expected
            assert before[D.EVIDENCE_BYTES] > 0
            assert after[D.EVIDENCE_BYTES] > before[D.EVIDENCE_BYTES] + 72 * len(
                expected
            )
            assert (
                after[D.OUTPUT_BYTES]
                == before[D.OUTPUT_BYTES]
                == artifact.bytes_written
            )
            assert after[D.TEMPORARY_DISK_BYTES] == before[D.TEMPORARY_DISK_BYTES]

        monkeypatch.setattr(service, "verify_output", trace_occurrences)
    if mode in {"pre-timeout", "post-timeout"}:
        original_preflight = service.Preflight

        def capture_owner(*args, **kwargs):
            owner = original_preflight(*args, **kwargs)
            active_owners.append(owner)
            return owner

        monkeypatch.setattr(service, "Preflight", capture_owner)
    publish = service._publish_no_replace

    def observe_commit(source, target):
        assert len([path for path in removed if path.suffix == ".media"]) == len(
            source_paths
        )
        assert not list(root.rglob("*.media"))
        if mode == "race":
            target.write_bytes(b"competing destination")
        publish(source, target)
        if mode == "post-cancel":
            cancel.set()
        if mode == "post-timeout":
            active_owners[0]._wall_deadline = 0
        if mode == "substitution":
            replacement = b"r" * target.stat().st_size
            replacement_path = target.with_suffix(".replacement")
            replacement_path.write_bytes(replacement)
            target.unlink()
            replacement_path.rename(target)

    monkeypatch.setattr(service, "_publish_no_replace", observe_commit)
    if native:
        verify = service.verify_output

        def verify_protection(owner, renderer, artifact, **options):
            paths = (
                *owner.protected_paths(artifact.plan),
                renderer.protected_path(artifact),
            )
            for path in paths:
                with pytest.raises(OSError), path.open("r+b"):
                    pass
            verify(owner, renderer, artifact, **options)
            for path in paths:
                with pytest.raises(OSError), path.open("r+b"):
                    pass

        monkeypatch.setattr(service, "verify_output", verify_protection)
    if mode == "evidence-deadline":
        verify = service.verify_output

        def expired_evidence(owner, renderer, artifact, **options):
            job = owner._evidence_job
            job.started -= job.evidence_ms / 1000 + 1

            def unexpected(*args, **kwargs):
                pytest.fail("expired evidence started metadata inspection")

            with monkeypatch.context() as patch:
                patch.setattr(
                    "app.media_tools.concatenation.quality_control._inspect_metadata",
                    unexpected,
                )
                verify(owner, renderer, artifact, **options)

        monkeypatch.setattr(service, "verify_output", expired_evidence)
    if mode in {"forged", "corrupt"}:
        verify = service.verify_output

        def inspect_invalid_artifact(owner, renderer, artifact, **options):
            if mode == "forged":
                return verify(owner, renderer, replace(artifact), **options)
            path = renderer.protected_path(artifact)
            size = path.stat().st_size
            assert 0 < size < 65536
            with path.open("r+b") as stream:
                stream.write(b"\x00" * size)
            assert path.stat().st_size == size
            return verify(owner, renderer, artifact, **options)

        monkeypatch.setattr(service, "verify_output", inspect_invalid_artifact)
    if mode == "swapped":
        hash_slice = quality_control._hash_slice
        verify = service.verify_output

        def corrupt_expected_binding(owner, renderer, artifact, **options):
            staged = owner.protected_paths(artifact.plan)

            def substitute(executable, path, *args, **kwargs):
                if path == staged[0]:
                    path = staged[1]
                return hash_slice(executable, path, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(quality_control, "_hash_slice", substitute)
                verify(owner, renderer, artifact, **options)

        monkeypatch.setattr(service, "verify_output", corrupt_expected_binding)
    if mode in _ARTIFACT_FAILURES:
        verify = service.verify_output

        def inspect_unsafe_output(owner, renderer, artifact, **options):
            path = renderer.protected_path(artifact)
            if mode == "foreign":
                foreign = service.Preflight(
                    request,
                    root=root,
                    budget=owner._tracker.budget,
                    ffprobe=options["ffprobe"],
                )
                return verify(foreign, renderer, artifact, **options)
            if mode in {"missing-handle", "missing-source-handle", "wrong-identity"}:
                owned = (
                    owner._session._files[0]
                    if mode == "missing-source-handle"
                    else renderer._output
                )
                if mode == "wrong-identity":
                    with (tmp_path / "a.nut").open("rb") as wrong:
                        original, owned.handle = owned.handle, wrong
                        try:
                            return verify(owner, renderer, artifact, **options)
                        finally:
                            owned.handle = original
                handle, owned.handle = owned.handle, None
                try:
                    return verify(owner, renderer, artifact, **options)
                finally:
                    owned.handle = handle
            if mode in {"header", "wrong-size", "empty-output"}:
                with path.open("r+b") as stream:
                    if mode == "header":
                        stream.write(b"\x1a\x45\xdf\xa3")
                    else:
                        stream.truncate(0 if mode == "empty-output" else 1)
                return verify(owner, renderer, artifact, **options)
            if mode == "unreadable":
                original_open = type(path).open

                def denied(candidate, *args, **kwargs):
                    if candidate == path:
                        raise PermissionError("simulated output read denial")
                    return original_open(candidate, *args, **kwargs)

                with monkeypatch.context() as patch:
                    patch.setattr(type(path), "open", denied)
                    return verify(owner, renderer, artifact, **options)
            # On Windows the real handle forbids these operations. Simulate
            # pathname observations without mutating the fixture's ownership.
            original_lstat = type(path).lstat

            def changed(candidate, *args, **kwargs):
                info = original_lstat(candidate, *args, **kwargs)
                if candidate != path:
                    return info
                if mode == "missing-output":
                    raise FileNotFoundError("simulated missing output path")
                return SimpleNamespace(
                    st_mode=info.st_mode if mode == "redirected" else 0o040000,
                    st_size=info.st_size,
                    st_file_attributes=0x400 if mode == "redirected" else 0,
                )

            with monkeypatch.context() as patch:
                patch.setattr(type(path), "lstat", changed)
                return verify(owner, renderer, artifact, **options)

        monkeypatch.setattr(service, "verify_output", inspect_unsafe_output)

    if mode in {"pre-cancel", "pre-timeout"}:
        release = staging.StagingSession._release_protection

        def cancel_after_release(self, owned):
            release(self, owned)
            if owned.role == "render":
                if mode == "pre-cancel":
                    cancel.set()
                else:
                    active_owners[0]._wall_deadline = 0

        monkeypatch.setattr(
            staging.StagingSession, "_release_protection", cancel_after_release
        )
    operations_class = staging._WindowsOperations if native else DisposableOperations
    remove = operations_class.remove
    if mode == "inspection-denied":
        protect = operations_class.protect

        def deny_published_inspection(self, path):
            if path == destination:
                raise PermissionError("private inspection diagnostic")
            return protect(self, path)

        monkeypatch.setattr(operations_class, "protect", deny_published_inspection)
    if mode == "parent-race":
        remove_sources = staging.StagingSession._remove_sources_before_publication

        def switch_parent(session):
            remove_sources(session)
            destination.parent.rename(tmp_path / "displaced-parent")
            destination.parent.mkdir()

        monkeypatch.setattr(
            staging.StagingSession, "_remove_sources_before_publication", switch_parent
        )

    def controlled_remove(self, path, key, *, directory=False):
        if mode == "source-cleanup" and path.suffix == ".media":
            assert not destination.exists()
            raise OSError("injected mandatory staged-input deletion failure")
        if mode == "aux-cleanup" and directory:
            assert destination.is_file()
            assert not list(root.rglob("*.media"))
            raise OSError("injected auxiliary job directory deletion failure")
        remove(self, path, key, directory=directory)
        removed.append(path)

    monkeypatch.setattr(operations_class, "remove", controlled_remove)
    if not native:
        operations = DisposableOperations()
        operations.capacity = 1 << 20
        monkeypatch.setattr(staging, "_native_operations", lambda: operations)
    budget = tracker(EVIDENCE_RECORD_BYTES=65536).budget
    if mode == "evidence-deadline":
        from app.media_tools.resources import ResourceLimitExceededError

        with pytest.raises(ResourceLimitExceededError) as failure:
            service.concatenate_internal(
                request,
                root=root,
                budget=budget,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                cancel=cancel,
            )
        assert failure.value.dimension is D.EVIDENCE_JOB_MS
        assert not destination.exists() and list(root.iterdir()) == []
    elif mode in _ARTIFACT_FAILURES:
        with pytest.raises(
            (MediaToolError, ValueError), match=_ARTIFACT_FAILURES[mode]
        ):
            service.concatenate_internal(
                request, root=root, budget=budget, ffmpeg=ffmpeg, ffprobe=ffprobe
            )
        assert not destination.exists() and list(root.iterdir()) == []
    elif mode == "forged":
        with pytest.raises(MediaToolError, match="Unknown rendering artifact"):
            service.concatenate_internal(
                request, root=root, budget=budget, ffmpeg=ffmpeg, ffprobe=ffprobe
            )
        assert not destination.exists() and list(root.iterdir()) == []
    elif mode == "corrupt":
        with pytest.raises(MediaToolError) as failure:
            service.concatenate_internal(
                request, root=root, budget=budget, ffmpeg=ffmpeg, ffprobe=ffprobe
            )
        assert failure.value.category.value == "process_failed"
        assert failure.value.exit_code and failure.value.command[0] == ffprobe
        assert not destination.exists() and list(root.iterdir()) == []
    elif mode in {"swapped", "pixel", "sample", "sample-boundary"}:
        with pytest.raises(ValueError, match="Decoded occurrence content differs"):
            service.concatenate_internal(
                request,
                root=root,
                budget=budget,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                cancel=cancel,
            )
        assert not destination.exists() and list(root.iterdir()) == []
    elif mode in ("source-cleanup", "race", "pre-cancel", "pre-timeout", "parent-race"):
        with pytest.raises(MediaToolError) as error:
            service.concatenate_internal(
                request,
                root=root,
                budget=budget,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                cancel=cancel,
            )
        if mode == "source-cleanup":
            assert isinstance(error.value.__cause__, OSError)
            assert not destination.exists() and not list(root.rglob("*.nut"))
            assert any(
                note.startswith("staging remains:") for note in error.value.__notes__
            )
            assert any(
                note == "secondary staging cleanup: OSError"
                for note in error.value.__notes__
            )
            assert "injected mandatory" not in str(error.value)
            assert not any(
                "injected mandatory" in note for note in error.value.__notes__
            )
            assert len(cleanup_origins) > 1 and len(set(cleanup_origins)) == 1
        elif mode == "parent-race":
            assert error.value.category.value == "invalid_argument"
            assert "parent changed" in str(error.value)
            assert not destination.exists() and list(root.iterdir()) == []
        elif mode in ("pre-cancel", "pre-timeout"):
            assert error.value.category.value == (
                "cancelled" if mode == "pre-cancel" else "timeout"
            )
            assert not destination.exists() and list(root.iterdir()) == []
        else:
            assert destination.read_bytes() == b"competing destination"
            assert list(root.iterdir()) == []
    else:
        result = service.concatenate_internal(
            request,
            root=root,
            budget=budget,
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            cancel=cancel,
        )
        if qc_context:
            with pytest.raises(ValueError, match="live preflight"):
                service.verify_output(*qc_context[0], ffprobe=ffprobe, ffmpeg=ffmpeg)
        assert result.destination == destination and destination.is_file()
        assert result.verified == (mode not in {"substitution", "inspection-denied"})
        assert bool(result.warnings) == (
            mode
            in {
                "aux-cleanup",
                "post-cancel",
                "post-timeout",
                "substitution",
                "inspection-denied",
            }
        )
        if mode == "aux-cleanup":
            assert any("auxiliary cleanup" in warning for warning in result.warnings)
        else:
            if mode != "post-timeout":
                assert list(root.iterdir()) == []
        if mode == "substitution":
            remaining = destination.read_bytes()
            assert remaining and remaining == b"r" * len(remaining)
        else:
            report = _inspect(ffprobe, destination)
            _assert_timing(
                report,
                F(0),
                F(25),
                3 * len(source_paths),
                5760 * len(source_paths) if audio else 0,
                pixel,
            )
            assert not report["chapters"] and "title" not in report["format"].get(
                "tags", {}
            )
    assert all(
        hashlib.sha256(path.read_bytes()).digest() == digest
        for path, digest in digests.items()
    )


@pytest.mark.parametrize(
    "audio,repeated,pixel,mode",
    [
        (False, False, "yuv420p", "ok"),
        (True, True, "yuv422p", "ok"),
        (True, True, "yuv420p", "source-cleanup"),
        (True, False, "yuv420p", "aux-cleanup"),
        (False, False, "yuv420p", "race"),
        (False, False, "yuv420p", "pre-cancel"),
        (False, False, "yuv420p", "post-cancel"),
        (False, False, "yuv420p", "substitution"),
        (False, False, "yuv420p", "inspection-denied"),
        (False, False, "yuv420p", "parent-race"),
        (True, True, "yuv420p", "swapped"),
        (False, False, "yuv420p", "pre-timeout"),
        (False, False, "yuv420p", "post-timeout"),
        (False, False, "yuv420p", "evidence-deadline"),
        (False, False, "yuv420p", "forged"),
        (False, False, "yuv420p", "corrupt"),
        *[
            (True, False, "yuv420p", mode)
            for mode in ("pixel", "sample", "sample-boundary", "repacketized")
        ],
        *[(False, False, "yuv420p", fault) for fault in _ARTIFACT_FAILURES],
    ],
)
def test_qc_publication_adapter(audio, repeated, pixel, mode, tmp_path, monkeypatch):
    root = tmp_path / "adapter"
    root.mkdir()
    _run_fixture(
        root,
        tmp_path,
        monkeypatch,
        audio=audio,
        repeated=repeated,
        pixel=pixel,
        mode=mode,
        native=False,
    )


@pytest.mark.parametrize(
    "mode",
    ["ok", "source-cleanup", "aux-cleanup", "race"],
    ids=["T8-40", "INT-T8-01", "INT-T8-02", "T8-42"],
)
def test_native_qc_publication(mode, private_root, tmp_path, monkeypatch):
    _run_fixture(
        private_root,
        tmp_path,
        monkeypatch,
        audio=True,
        repeated=True,
        pixel="yuv420p",
        mode=mode,
        native=True,
    )


@pytest.mark.parametrize("pixel,frame_bytes", [("yuv420p", 4835), ("yuv422p", 6419)])
def test_t8_21_23_27_raw_video_content(pixel, frame_bytes, tmp_path):
    from threading import Event

    from app.media_tools.concatenation.quality_control import _hash_slice
    from app.media_tools.decoded_evidence import EvidenceJob
    from app.media_tools.process import run_process

    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    # Odd 65x49: 3185 luma bytes; each chroma plane is 33x25 or 33x49.
    black = bytes([16]) * 3185 + bytes([128]) * (frame_bytes - 3185)
    white = bytes([235]) * 3185 + bytes([128]) * (frame_bytes - 3185)
    interior = black[:6] + bytes([100]) + black[7:]
    expected = [black, white, black]
    output = Output(
        **(
            dict(request_data()["output"])
            | {
                "width": 65,
                "height": 49,
                "sar": F(1),
                "dar": F(65, 49),
                "pixel_format": pixel,
            }
        )
    )
    resources = tracker(EVIDENCE_RECORD_BYTES=65536)
    job = EvidenceJob(resources)
    cancel = Event()
    for index, frames in enumerate(
        (expected, [black, white, interior], [white, black, black])
    ):
        raw, encoded = tmp_path / f"raw{index}", tmp_path / f"video{index}.nut"
        raw.write_bytes(b"".join(frames))
        result = run_process(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-f",
                "rawvideo",
                "-pixel_format",
                pixel,
                "-video_size",
                "65x49",
                "-framerate",
                "25",
                "-i",
                raw,
                "-c:v",
                "ffv1",
                "-pix_fmt",
                "+" + pixel,
                "-f",
                "nut",
                encoded,
            ],
            timeout_seconds=15,
        )
        assert result.exit_code == 0, result.stderr
        actual = [
            _hash_slice(ffmpeg, encoded, 0, i, i + 1, output, job, cancel, audio=False)
            for i in range(3)
        ]
        assert actual == [hashlib.sha256(frame).hexdigest() for frame in frames]
        assert (
            actual == [hashlib.sha256(frame).hexdigest() for frame in expected]
        ) == (index == 0)
        if pixel == "yuv422p" and index == 0:
            with pytest.raises(MediaToolError) as failure:
                _hash_slice(
                    ffmpeg,
                    encoded,
                    0,
                    0,
                    1,
                    output.model_copy(update={"pixel_format": "yuv420p"}),
                    job,
                    cancel,
                    audio=False,
                )
            assert failure.value.exit_code


def test_t8_24_26_27_pcm_digest_and_repacketization(tmp_path):
    import struct
    from threading import Event

    from app.media_tools.concatenation.quality_control import _hash_slice
    from app.media_tools.decoded_evidence import EvidenceJob
    from app.media_tools.process import run_process

    ffmpeg = media_tool_or_skip("ffmpeg").executable_path
    samples = [100] * 6 + [-100] * 6
    altered = samples[:3] + [101] + samples[4:]
    job = EvidenceJob(tracker(EVIDENCE_RECORD_BYTES=65536))
    output = request_data()["output"]
    outputs = []
    for index, (values, packet_size) in enumerate(
        ((samples, 3), (samples, 4), (altered, 3))
    ):
        raw, encoded = tmp_path / f"pcm{index}", tmp_path / f"audio{index}.nut"
        data = struct.pack("<12h", *values)
        raw.write_bytes(data)
        result = run_process(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-f",
                "s16le",
                "-ar",
                "48000",
                "-ac",
                "1",
                "-i",
                raw,
                "-af",
                f"asetnsamples=n={packet_size}:p=0",
                "-c:a",
                "pcm_s16le",
                "-f",
                "nut",
                encoded,
            ],
            timeout_seconds=15,
        )
        assert result.exit_code == 0, result.stderr
        digest = _hash_slice(
            ffmpeg, encoded, 0, 0, 12, output, job, Event(), audio=True
        )
        assert digest == hashlib.sha256(data).hexdigest()
        slice_digest = _hash_slice(
            ffmpeg, encoded, 0, 5, 11, output, job, Event(), audio=True
        )
        assert slice_digest == hashlib.sha256(data[10:22]).hexdigest()
        assert slice_digest != hashlib.sha256(data[12:24]).hexdigest()
        outputs.append(digest)
    assert outputs[0] == outputs[1] != outputs[2]
