from __future__ import annotations

import errno
import os
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest
from media_tool_capabilities import symlink_or_skip

from app.media_tools.models import (
    MediaMetadata,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import (
    TrimEncodingConfig,
    TrimExecutionResult,
    TrimQualityControlError,
    TrimQualityReport,
    TrimRequest,
    TrimStrategy,
    trim_media,
)
from app.media_tools.trim import preflight as preflight_module
from app.media_tools.trim import service as service_module


@pytest.mark.parametrize("source_kind", ["directory", "dot", "missing"])
def test_invalid_source_never_reaches_discovery_or_render(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source_kind: str
) -> None:
    if source_kind == "dot":
        monkeypatch.chdir(tmp_path)
    source = (Path(".") if source_kind == "dot" else
              tmp_path if source_kind == "directory" else tmp_path / "missing")
    destination = tmp_path / "output.mkv"
    calls: list[str] = []
    monkeypatch.setattr(service_module, "discover_tool", lambda *a, **k: calls.append("discover"))
    monkeypatch.setattr(service_module, "execute_trim_command", lambda *a, **k: calls.append("render"))
    with pytest.raises(MediaToolError) as error:
        trim_media(_request(source, destination), _encoding())
    assert error.value.category in (MediaToolErrorCategory.INVALID_ARGUMENT, MediaToolErrorCategory.MEDIA_NOT_FOUND)
    assert not calls and not destination.exists()


@pytest.mark.parametrize("kind", ["directory", "missing_parent", "file_parent"])
def test_invalid_destination_never_renders(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, kind: str
) -> None:
    source = tmp_path / "source"
    source.write_bytes(b"source")
    parent = tmp_path / "parent"
    destination = parent / "output.mkv"
    if kind == "directory":
        destination.mkdir(parents=True)
    elif kind == "file_parent":
        parent.write_bytes(b"parent")
    calls: list[str] = []
    monkeypatch.setattr(service_module, "discover_tool", lambda *a, **k: calls.append("discover"))
    with pytest.raises(MediaToolError) as error:
        trim_media(_request(source, destination), _encoding())
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert not calls and source.read_bytes() == b"source"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_normalization_failure_is_structured_before_discovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "source"
    source.touch()
    request = _request(source, tmp_path / "output")
    def denied(path: Path) -> Path:
        raise PermissionError("normalization denied")
    monkeypatch.setattr(preflight_module, "normalize_path", denied)
    calls: list[str] = []
    monkeypatch.setattr(service_module, "discover_tool", lambda *a, **k: calls.append("discover"))
    with pytest.raises(MediaToolError, match="normalization denied") as error:
        trim_media(request, _encoding())
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert isinstance(error.value.__cause__, PermissionError)
    assert not calls


@pytest.mark.parametrize("error_type", [PermissionError, NotADirectoryError])
def test_identity_inspection_failure_is_not_different(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error_type: type[OSError]
) -> None:
    from app.media_tools.trim.models import paths_identify_same_file

    source, other = tmp_path / "source", tmp_path / "other"
    source.touch()
    other.touch()
    def denied(*args: object) -> bool:
        raise error_type("identity denied")
    monkeypatch.setattr(service_module.os.path, "samefile", denied)
    with pytest.raises(error_type, match="identity denied"):
        paths_identify_same_file(source, other)


def test_stat_failure_is_structured_and_missing_output_is_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.media_tools.trim.models import paths_identify_same_file

    source, output = tmp_path / "source", tmp_path / "output"
    source.touch()
    assert not paths_identify_same_file(source, output)
    request = _request(source, output)
    original_stat = Path.stat

    def denied(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == source:
            raise PermissionError("source stat denied")
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", denied)
    monkeypatch.setattr(service_module, "discover_tool", lambda *a, **k: pytest.fail("discovery reached"))
    with pytest.raises(MediaToolError, match="source stat denied") as error:
        trim_media(request, _encoding())
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert not output.exists()


@pytest.mark.parametrize("operation", ["resolve", "stat"])
def test_posix_not_a_directory_reaches_preflight_boundary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, operation: str
) -> None:
    from app.media_tools.trim.models import normalize_path, paths_identify_same_file

    source, parent = tmp_path / "source", tmp_path / "file-parent"
    source.write_bytes(b"source")
    parent.write_bytes(b"parent")
    output = parent / "output.mkv"
    original_resolve, original_stat, original_lstat = Path.resolve, Path.stat, Path.lstat

    def not_directory() -> NotADirectoryError:
        return NotADirectoryError(errno.ENOTDIR, "not a directory", os.fspath(output))

    def resolve(path: Path, *, strict: bool = False) -> Path:
        if path == output and operation == "resolve":
            raise not_directory()
        return original_resolve(path, strict=strict)

    def stat_path(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == output and operation == "stat":
            raise not_directory()
        return original_stat(path, follow_symlinks=follow_symlinks)

    def lstat_path(path: Path) -> os.stat_result:
        if path == output:
            raise not_directory()
        return original_lstat(path)

    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(Path, "stat", stat_path)
    monkeypatch.setattr(Path, "lstat", lstat_path)
    if operation == "resolve":
        with pytest.raises(NotADirectoryError):
            normalize_path(output)
    assert not paths_identify_same_file(source, output)
    request = _request(source, output)
    monkeypatch.setattr(service_module, "discover_tool", lambda *a, **k: pytest.fail("discovery reached"))
    monkeypatch.setattr(service_module, "_create_temporary_output", lambda *a: pytest.fail("temporary output created"))
    monkeypatch.setattr(service_module, "execute_trim_command", lambda *a, **k: pytest.fail("render reached"))
    with pytest.raises(MediaToolError) as error:
        trim_media(request, _encoding())
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert isinstance(error.value.__cause__, NotADirectoryError)
    assert source.read_bytes() == b"source" and parent.read_bytes() == b"parent"
    assert not list(tmp_path.glob("autocut-trim-*"))


@pytest.mark.parametrize("operation", ["resolve", "stat"])
def test_destination_permission_error_is_not_missing_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, operation: str
) -> None:
    from app.media_tools.trim.models import paths_identify_same_file

    source, output = tmp_path / "source", tmp_path / "output"
    source.touch()
    original_resolve, original_stat = Path.resolve, Path.stat

    def resolve(path: Path, *, strict: bool = False) -> Path:
        if path == output and operation == "resolve":
            raise PermissionError("destination denied")
        return original_resolve(path, strict=strict)

    def stat_path(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == output and operation == "stat":
            raise PermissionError("destination denied")
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(Path, "stat", stat_path)
    with pytest.raises(PermissionError, match="destination denied"):
        paths_identify_same_file(source, output)


@pytest.mark.parametrize("operation", ["resolve", "stat"])
def test_unexplained_enotdir_does_not_establish_missing_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, operation: str
) -> None:
    from app.media_tools.trim.models import paths_identify_same_file

    source, output = tmp_path / "source", tmp_path / "output"
    source.touch()
    original_resolve, original_stat = Path.resolve, Path.stat

    def resolve(path: Path, *, strict: bool = False) -> Path:
        if path == output and operation == "resolve":
            raise NotADirectoryError(errno.ENOTDIR, "unexpected ENOTDIR")
        return original_resolve(path, strict=strict)

    def stat_path(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == output and operation == "stat":
            raise NotADirectoryError(errno.ENOTDIR, "unexpected ENOTDIR")
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(Path, "stat", stat_path)
    with pytest.raises(NotADirectoryError, match="unexpected ENOTDIR"):
        paths_identify_same_file(source, output)


def test_publication_identity_failure_is_reported_and_never_unlinks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rendered, destination = tmp_path / "rendered", tmp_path / "destination"
    rendered.write_bytes(b"rendered")
    destination.write_bytes(b"competitor")
    identity = rendered.stat()
    def denied(*args: object, **kwargs: object):
        raise PermissionError("identity denied")
    monkeypatch.setattr(Path, "lstat", denied)
    with pytest.raises(PermissionError, match="identity denied"):
        service_module._is_published_file(rendered, destination, (identity.st_dev, identity.st_ino))
    error = service_module._rollback_published_output(rendered, destination, (identity.st_dev, identity.st_ino))
    assert isinstance(error, PermissionError)
    assert destination.read_bytes() == b"competitor"


def test_publication_and_rollback_identity_errors_preserve_output_and_primary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    def denied(*args: object) -> bool:
        raise PermissionError("publication identity denied")
    monkeypatch.setattr(service_module, "_is_published_file", denied)
    with pytest.raises(MediaToolError, match="Cannot verify") as error:
        trim_media(_request(source, destination), _encoding())
    assert error.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert isinstance(error.value.__cause__, PermissionError)
    assert any("publication identity denied" in note for note in error.value.__notes__)
    assert destination.read_bytes() == b"rendered video bytes"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_unexpected_cleanup_failure_does_not_mask_primary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = RuntimeError("result failed")
    def fail_result(**kwargs: object) -> None:
        raise failure
    cleanup = service_module._cleanup_temporary_paths
    def fail_cleanup(output: Path, directory: Path):
        cleanup(output, directory)
        raise RuntimeError("cleanup failed")
    monkeypatch.setattr(service_module, "TrimWorkflowResult", fail_result)
    monkeypatch.setattr(service_module, "_cleanup_temporary_paths", fail_cleanup)
    with pytest.raises(RuntimeError) as error:
        trim_media(_request(source, destination), _encoding())
    assert error.value is failure
    assert any("cleanup failed" in note for note in failure.__notes__)
    assert not destination.exists() and not list(tmp_path.glob("autocut-trim-*"))


@pytest.mark.parametrize("failure", [PermissionError("probe denied"), RuntimeError("probe failed")])
def test_publication_probe_cleanup_preserves_primary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: Exception
) -> None:
    destination = tmp_path / "output.mkv"
    cleanup = service_module._cleanup_temporary_paths

    def fail_probe(directory: Path) -> None:
        raise failure

    def fail_cleanup(output: Path, directory: Path):
        cleanup(output, directory)
        raise RuntimeError("cleanup failed")

    monkeypatch.setattr(service_module, "_verify_atomic_publication", fail_probe)
    monkeypatch.setattr(service_module, "_cleanup_temporary_paths", fail_cleanup)
    with pytest.raises(Exception) as error:
        service_module._create_temporary_output(destination)
    if isinstance(failure, OSError):
        assert isinstance(error.value, MediaToolError)
        assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
        assert error.value.__cause__ is failure
    else:
        assert error.value is failure
    assert any("cleanup failed" in note for note in error.value.__notes__)
    assert not destination.exists() and not list(tmp_path.glob("autocut-trim-*"))


def _rv(value: Fraction) -> RationalValue:
    return RationalValue(numerator=value.numerator, denominator=value.denominator)


def _metadata(source: Path) -> MediaMetadata:
    video = VideoStreamMetadata(
        index=0,
        codec_name="h264",
        time_base=_rv(Fraction(1, 1000)),
        start_pts=0,
        duration_ts=2000,
        width=640,
        height=360,
    )
    return MediaMetadata(
        path=str(source),
        format_name="matroska",
        start_time_seconds_exact=_rv(Fraction(0)),
        duration_seconds_exact=_rv(Fraction(2)),
        streams=[video],
    )


def _encoding() -> TrimEncodingConfig:
    return TrimEncodingConfig(
        container_format="matroska",
        video_codec="libx264",
        audio_codec=None,
        video_encoder_options=(),
        audio_encoder_options=(),
        video_codec_supported_by_container=True,
        audio_codec_supported_by_container=False,
        preserves_dimensions=True,
        preserves_vfr=True,
        preserves_audio_sample_rate=False,
        preserves_audio_channel_layout=False,
    )


def _install_components(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    render: str | None = "rendered video bytes",
    fail_execute: BaseException | None = None,
    calls: list[str] | None = None,
) -> tuple[Path, Path, list[object]]:
    source = tmp_path / "source interview.mkv"
    source.write_bytes(b"source stays untouched")
    destination = tmp_path / "final cut.MKV"
    tools: list[object] = []
    event_log = calls if calls is not None else []
    ffmpeg = ToolInfo(
        name="ffmpeg",
        executable_path=str(tmp_path / "ffmpeg.exe"),
        available=True,
        version="ffmpeg version unit-test",
    )
    ffprobe = ToolInfo(
        name="ffprobe",
        executable_path=str(tmp_path / "ffprobe.exe"),
        available=True,
        version="ffprobe version unit-test",
    )

    def discover(name: str, executable: object = None, *, timeout_seconds: object = None) -> ToolInfo:
        event_log.append(f"discover:{name}")
        tools.append((name, executable, timeout_seconds))
        return ffmpeg if name == "ffmpeg" else ffprobe

    real_preflight = service_module.preflight_trim

    def preflight(*args: object, **kwargs: object):
        event_log.append("preflight")
        return real_preflight(*args, **kwargs)  # type: ignore[arg-type]

    real_build = service_module.build_trim_command

    def build(plan, encoding, *, ffmpeg_executable: str):
        event_log.append("build")
        return real_build(plan, encoding, ffmpeg_executable=ffmpeg_executable)

    def execute(command, tool, *, timeout_seconds: float | None):
        event_log.append("execute")
        if fail_execute is not None:
            raise fail_execute
        output = Path(command.argv[-1])
        if render is not None:
            output.write_bytes(render.encode("utf-8"))
        return TrimExecutionResult(
            success=True,
            command=command.argv,
            exit_code=0,
            stdout="",
            stderr="encoded with test double",
            duration_seconds=1.25,
        )

    def inspect_output(output_path, plan, encoding, *, tool_info, timeout_seconds):
        event_log.append("qc")
        assert Path(output_path) == Path(plan.output_path)
        assert Path(output_path).exists()
        assert Path(output_path) != destination
        assert encoding is not None
        assert tool_info == ffprobe
        assert timeout_seconds is not None
        return TrimQualityReport(passed=True, checks={"fixture.mandatory": True})

    monkeypatch.setattr(service_module, "discover_tool", discover)
    monkeypatch.setattr(service_module, "preflight_trim", preflight)
    monkeypatch.setattr(preflight_module, "inspect_media", lambda path, **kwargs: _metadata(source))
    monkeypatch.setattr(service_module, "build_trim_command", build)
    monkeypatch.setattr(service_module, "execute_trim_command", execute)
    monkeypatch.setattr(service_module, "inspect_trim_output", inspect_output)
    return source, destination, tools


def _request(source: Path, destination: Path) -> TrimRequest:
    return TrimRequest(
        source_path=source,
        output_path=destination,
        start_time_us=200_000,
        end_time_us=1_200_000,
        strategy=TrimStrategy.AUTO,
        include_audio=False,
    )


def test_trim_service_runs_components_in_order_and_publishes_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    events: list[str] = []
    source, destination, discovered = _install_components(monkeypatch, tmp_path, calls=events)
    source_before = source.read_bytes()

    result = trim_media(_request(source, destination), _encoding(), timeout_seconds=77.0)

    assert events == ["discover:ffmpeg", "discover:ffprobe", "preflight", "build", "execute", "qc"]
    assert discovered == [
        ("ffmpeg", None, 77.0),
        ("ffprobe", None, 77.0),
    ]
    assert result.source_path == source.resolve()
    assert result.output_path == destination.resolve()
    assert result.output_metadata.size_bytes == len(b"rendered video bytes")
    assert result.execution.stderr == "encoded with test double"
    assert result.quality_report.passed
    assert result.quality_report.checks == {"fixture.mandatory": True}
    assert result.start_time_us == 200_000
    assert result.end_time_us == 1_200_000
    assert result.video_stream_index == 0
    assert result.audio_stream_index is None
    assert source.read_bytes() == source_before
    assert destination.read_bytes() == b"rendered video bytes"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_qc_receives_temp_output_and_actual_report_survives_successful_publication(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    events: list[str] = []
    source, destination, _ = _install_components(monkeypatch, tmp_path, calls=events)
    report = TrimQualityReport(
        passed=True,
        checks={"video.codec": True, "container.compatibility": True},
        warnings=("metadata-only inspection",),
        unavailable_checks={"timing.expected_elapsed_duration": "endpoint not proven"},
    )
    real_publish = service_module._publish_no_replace
    observed: list[tuple[Path, Path, object, ToolInfo, float | None]] = []

    def inspect_output(output_path, plan, encoding, *, tool_info, timeout_seconds):
        events.append("qc")
        path = Path(output_path)
        assert path == Path(plan.output_path)
        assert path.exists() and path != destination
        observed.append((path, Path(plan.output_path), encoding, tool_info, timeout_seconds))
        return report

    def publish(output_path: Path, final_path: Path) -> None:
        events.append("publish")
        real_publish(output_path, final_path)

    monkeypatch.setattr(service_module, "inspect_trim_output", inspect_output)
    monkeypatch.setattr(service_module, "_publish_no_replace", publish)
    result = trim_media(_request(source, destination), _encoding(), timeout_seconds=19.0)

    assert events == ["discover:ffmpeg", "discover:ffprobe", "preflight", "build", "execute", "qc", "publish"]
    assert len(observed) == 1
    assert observed[0][0] == observed[0][1]
    assert observed[0][2] == _encoding()
    assert observed[0][3].name == "ffprobe"
    assert observed[0][4] == 19.0
    assert result.quality_report is report
    assert result.quality_report.warnings == ("metadata-only inspection",)
    assert result.quality_report.unavailable_checks["timing.expected_elapsed_duration"] == "endpoint not proven"
    assert destination.read_bytes() == b"rendered video bytes"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_failed_qc_preserves_report_and_never_publishes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    report = TrimQualityReport(
        passed=False,
        checks={"video.codec": False, "video.width": True},
        warnings=("codec mismatch",),
        unavailable_checks={"video.vfr_preservation": "no frame sequence"},
    )
    monkeypatch.setattr(service_module, "inspect_trim_output", lambda *a, **k: report)
    monkeypatch.setattr(service_module, "_publish_no_replace", lambda *a, **k: pytest.fail("must not publish"))

    with pytest.raises(TrimQualityControlError, match="video.codec") as raised:
        trim_media(_request(source, destination), _encoding())

    assert raised.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert raised.value.quality_report is report
    assert raised.value.quality_report.failed_checks == ("video.codec",)
    assert raised.value.quality_report.warnings == ("codec mismatch",)
    assert raised.value.quality_report.unavailable_checks["video.vfr_preservation"] == "no frame sequence"
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))
    assert source.read_bytes() == b"source stays untouched"


def test_qc_inspection_exception_propagates_and_cleans_temp(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = MediaToolError(MediaToolErrorCategory.TIMEOUT, "FFprobe timed out")
    monkeypatch.setattr(
        service_module,
        "inspect_trim_output",
        lambda *a, **k: (_ for _ in ()).throw(failure),
    )
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))
    assert source.read_bytes() == b"source stays untouched"


def test_qc_inspection_exception_survives_file_and_directory_cleanup_failures(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    events: list[str] = []
    source, destination, _ = _install_components(monkeypatch, tmp_path, calls=events)
    qc_failure = MediaToolError(MediaToolErrorCategory.TIMEOUT, "recognizable QC inspection failure")
    file_cleanup_failure = OSError("temporary output unlink failed")
    directory_cleanup_failure = OSError("temporary directory removal failed")
    cleanup_failures: list[OSError] = []
    real_unlink = Path.unlink
    real_rmdir = Path.rmdir

    def inspect_and_fail(output_path, plan, encoding, *, tool_info, timeout_seconds):
        events.append("qc")
        temporary_output = Path(output_path)
        assert temporary_output == Path(plan.output_path)
        assert temporary_output.is_file()
        assert temporary_output.stat().st_size > 0
        raise qc_failure

    def fail_temp_output_unlink(path: Path, *args, **kwargs):
        if path.name.startswith("render") and path.parent.name.startswith("autocut-trim-"):
            cleanup_failures.append(file_cleanup_failure)
            raise file_cleanup_failure
        return real_unlink(path, *args, **kwargs)

    def fail_temp_directory_removal(path: Path, *args, **kwargs):
        if path.name.startswith("autocut-trim-"):
            cleanup_failures.append(directory_cleanup_failure)
            raise directory_cleanup_failure
        return real_rmdir(path, *args, **kwargs)

    monkeypatch.setattr(service_module, "inspect_trim_output", inspect_and_fail)
    monkeypatch.setattr(Path, "unlink", fail_temp_output_unlink)
    monkeypatch.setattr(Path, "rmdir", fail_temp_directory_removal)
    try:
        with pytest.raises(MediaToolError) as raised:
            trim_media(_request(source, destination), _encoding())

        assert events[-2:] == ["execute", "qc"]
        assert raised.value is qc_failure
        assert raised.value is not file_cleanup_failure
        assert raised.value is not directory_cleanup_failure
        assert cleanup_failures == [file_cleanup_failure, directory_cleanup_failure]
        assert len(raised.value.__notes__) == 2
        assert "temporary output unlink failed" in raised.value.__notes__[0]
        assert "temporary directory removal failed" in raised.value.__notes__[1]
        assert not destination.exists()
    finally:
        monkeypatch.undo()
        for temporary_directory in tmp_path.glob("autocut-trim-*"):
            temporary_output = temporary_directory / "render.MKV"
            if temporary_output.exists():
                temporary_output.unlink()
            temporary_directory.rmdir()


def test_control_flow_exception_during_qc_is_preserved_and_cleaned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    interrupt = KeyboardInterrupt()
    monkeypatch.setattr(
        service_module,
        "inspect_trim_output",
        lambda *a, **k: (_ for _ in ()).throw(interrupt),
    )
    with pytest.raises(KeyboardInterrupt) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is interrupt
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


@pytest.mark.parametrize("cleanup_target", ["temporary file", "temporary directory"])
def test_qc_failure_cleanup_error_keeps_error_and_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cleanup_target: str
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    report = TrimQualityReport(passed=False, checks={"video.height": False})
    monkeypatch.setattr(service_module, "inspect_trim_output", lambda *a, **k: report)
    real_unlink = Path.unlink
    real_rmdir = Path.rmdir

    def fail_output_unlink(path: Path, *args, **kwargs):
        if cleanup_target == "temporary file" and path.name.startswith("render"):
            raise PermissionError("temporary file cleanup denied")
        return real_unlink(path, *args, **kwargs)

    def fail_temp_directory_rmdir(path: Path, *args, **kwargs):
        if cleanup_target == "temporary directory" and path.name.startswith("autocut-trim-"):
            raise PermissionError("temporary directory cleanup denied")
        return real_rmdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_output_unlink)
    monkeypatch.setattr(Path, "rmdir", fail_temp_directory_rmdir)
    with pytest.raises(TrimQualityControlError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.quality_report is report
    assert any(cleanup_target in note for note in raised.value.__notes__)
    assert not destination.exists()
    temporary_directories = list(tmp_path.glob("autocut-trim-*"))
    assert len(temporary_directories) == 1
    monkeypatch.undo()
    temporary_output = temporary_directories[0] / "render.MKV"
    if temporary_output.exists():
        temporary_output.unlink()
    temporary_directories[0].rmdir()


def test_publication_failure_cleanup_error_preserves_publication_exception(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = MediaToolError(MediaToolErrorCategory.PROCESS_FAILED, "publish failed")
    real_cleanup = service_module._cleanup_temporary_paths

    def cleanup_then_report_failure(output: Path, directory: Path):
        errors = real_cleanup(output, directory)
        errors.append(PermissionError("cleanup failed after publication error"))
        return errors

    monkeypatch.setattr(service_module, "_publish_no_replace", lambda *a, **k: (_ for _ in ()).throw(failure))
    monkeypatch.setattr(service_module, "_cleanup_temporary_paths", cleanup_then_report_failure)
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert any("cleanup failed after publication error" in note for note in raised.value.__notes__)
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_control_flow_exception_during_execution_is_preserved_and_cleaned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    interrupt = KeyboardInterrupt()
    monkeypatch.setattr(
        service_module,
        "execute_trim_command",
        lambda *a, **k: (_ for _ in ()).throw(interrupt),
    )
    with pytest.raises(KeyboardInterrupt) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is interrupt
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_command_builder_receives_private_temp_path_with_exact_extension(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    actual_build = service_module.build_trim_command
    observed: list[Path] = []

    def inspect_build(plan, encoding, *, ffmpeg_executable: str):
        output_path = Path(plan.output_path)
        observed.append(output_path)
        assert output_path.parent.parent == destination.parent
        assert output_path.suffix == destination.suffix
        assert not output_path.exists()
        return actual_build(plan, encoding, ffmpeg_executable=ffmpeg_executable)

    monkeypatch.setattr(service_module, "build_trim_command", inspect_build)
    trim_media(_request(source, destination), _encoding())
    assert len(observed) == 1
    assert observed[0] != destination


def test_preflight_failure_propagates_and_does_not_start_execution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, "bad timeline")
    execute_calls: list[str] = []
    monkeypatch.setattr(service_module, "preflight_trim", lambda *a, **k: (_ for _ in ()).throw(failure))
    monkeypatch.setattr(service_module, "execute_trim_command", lambda *a, **k: execute_calls.append("execute"))

    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())

    assert raised.value is failure
    assert execute_calls == []
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


@pytest.mark.parametrize("destination_kind", ["same", "existing", "missing-parent"])
def test_unsafe_destinations_are_rejected_before_discovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, destination_kind: str
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    discover_calls: list[str] = []
    monkeypatch.setattr(
        service_module,
        "discover_tool",
        lambda name, *a, **k: discover_calls.append(name),
    )
    if destination_kind == "same":
        request = TrimRequest.model_construct(
            source_path=source,
            output_path=source,
            start_time_us=0,
            end_time_us=1,
            strategy=TrimStrategy.AUTO,
            include_audio=False,
            video_stream_index=None,
            audio_stream_index=None,
        )
    elif destination_kind == "existing":
        destination.write_bytes(b"do not replace")
        request = _request(source, destination)
    else:
        request = _request(source, tmp_path / "missing" / "out.mp4")

    with pytest.raises(MediaToolError) as raised:
        trim_media(request, _encoding())

    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert discover_calls == []
    if destination_kind == "existing":
        assert destination.read_bytes() == b"do not replace"


@pytest.mark.parametrize("entry_kind", ["file", "directory", "valid-symlink", "dangling-symlink"])
def test_existing_requested_destination_entries_are_rejected_before_execution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_kind: str
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    if entry_kind == "file":
        destination.write_bytes(b"existing data")
    elif entry_kind == "directory":
        destination.mkdir()
    elif entry_kind == "valid-symlink":
        target = tmp_path / "existing-target.mkv"
        target.write_bytes(b"target data")
        try:
            destination.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            symlink_or_skip(exc, "existing destination symlink")
    else:
        target = tmp_path / "missing-target.mkv"
        try:
            destination.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            symlink_or_skip(exc, "dangling destination symlink")

    execute_calls: list[str] = []
    monkeypatch.setattr(service_module, "execute_trim_command", lambda *a, **k: execute_calls.append("run"))
    before_link = destination.readlink() if entry_kind.endswith("symlink") else None
    with pytest.raises(MediaToolError, match="destination already exists"):
        trim_media(_request(source, destination), _encoding())

    assert execute_calls == []
    if entry_kind == "file":
        assert destination.read_bytes() == b"existing data"
    elif entry_kind == "directory":
        assert destination.is_dir()
    elif entry_kind == "valid-symlink":
        assert destination.is_symlink() and destination.readlink() == before_link
        assert target.read_bytes() == b"target data"
    else:
        assert destination.is_symlink() and destination.readlink() == before_link
        assert not target.exists()


def test_posix_hard_link_publication_and_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    real_os = service_module.os

    def simulated_link(src, dst, *args, **kwargs):
        src_path, dst_path = Path(src), Path(dst)
        if dst_path.exists():
            raise FileExistsError(dst_path)
        # The sandbox denies actual hard-link creation on Windows. Exercise
        # the production POSIX call path while emulating its no-replace effect.
        dst_path.write_bytes(src_path.read_bytes())

    monkeypatch.setattr(
        service_module,
        "os",
        SimpleNamespace(name="posix", link=simulated_link, path=real_os.path, fspath=real_os.fspath),
    )
    monkeypatch.setattr(service_module, "_is_published_file", lambda *args: True)
    result = trim_media(_request(source, destination), _encoding())
    assert result.output_path == destination.resolve()
    assert destination.read_bytes() == b"rendered video bytes"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_posix_publication_race_preserves_existing_destination(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    real_os = service_module.os

    def link_with_race(src, dst, *args, **kwargs):
        if Path(dst).name == ".publication-probe-destination":
            Path(dst).write_bytes(Path(src).read_bytes())
            return
        destination.write_bytes(b"concurrent destination")
        raise FileExistsError(destination)

    monkeypatch.setattr(
        service_module,
        "os",
        SimpleNamespace(name="posix", link=link_with_race, path=real_os.path, fspath=real_os.fspath),
    )
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert destination.read_bytes() == b"concurrent destination"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_posix_hard_link_probe_failure_cleans_before_execution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    real_os = service_module.os
    execute_calls: list[str] = []
    def unsupported_link(src, dst, *args, **kwargs):
        raise OSError("hard links unsupported")

    monkeypatch.setattr(
        service_module,
        "os",
        SimpleNamespace(name="posix", link=unsupported_link, path=real_os.path, fspath=real_os.fspath),
    )
    monkeypatch.setattr(service_module, "execute_trim_command", lambda *a, **k: execute_calls.append("run"))
    with pytest.raises(MediaToolError, match="cannot safely publish") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert execute_calls == []
    assert source.read_bytes() == b"source stays untouched"
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_cleanup_error_is_attached_without_replacing_primary_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = MediaToolError(MediaToolErrorCategory.TIMEOUT, "primary render failure")
    source, destination, _ = _install_components(monkeypatch, tmp_path, fail_execute=failure)
    monkeypatch.setattr(
        service_module,
        "_cleanup_temporary_paths",
        lambda *a, **k: [PermissionError("cleanup denied")],
    )
    with pytest.raises(MediaToolError, match="primary render failure") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert any("cleanup denied" in note for note in raised.value.__notes__)
    assert not destination.exists()


def test_successful_publication_reports_cleanup_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    real_cleanup = service_module._cleanup_temporary_paths

    def cleanup_with_warning(output: Path, directory: Path):
        errors = real_cleanup(output, directory)
        errors.append(PermissionError("cleanup denied"))
        return errors

    monkeypatch.setattr(service_module, "_cleanup_temporary_paths", cleanup_with_warning)
    result = trim_media(_request(source, destination), _encoding())
    assert result.output_path == destination.resolve()
    assert result.cleanup_warnings == ("cleanup denied",)
    assert destination.read_bytes() == b"rendered video bytes"
    assert not list(tmp_path.glob("autocut-trim-*"))


@pytest.mark.parametrize("render", [None, ""])
def test_missing_or_empty_rendered_output_fails_and_cleans_temp(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, render: str | None
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path, render=render)
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))
    assert source.read_bytes() == b"source stays untouched"


def test_non_regular_rendered_output_fails_and_is_cleaned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)

    def execute_as_directory(command, tool, *, timeout_seconds: float | None):
        Path(command.argv[-1]).mkdir()
        return TrimExecutionResult(
            success=True,
            command=command.argv,
            exit_code=0,
            stdout="",
            stderr="",
            duration_seconds=0.1,
        )

    monkeypatch.setattr(service_module, "execute_trim_command", execute_as_directory)
    with pytest.raises(MediaToolError, match="not a regular file"):
        trim_media(_request(source, destination), _encoding())
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_execution_error_cleans_temporary_directory_and_preserves_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = MediaToolError(
        MediaToolErrorCategory.TIMEOUT,
        "render timed out",
        command=("ffmpeg",),
        stderr="last FFmpeg diagnostics",
    )
    source, destination, _ = _install_components(
        monkeypatch, tmp_path, fail_execute=failure
    )
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert raised.value.stderr == "last FFmpeg diagnostics"
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))
    assert source.read_bytes() == b"source stays untouched"


def test_publication_race_does_not_overwrite_concurrent_destination(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    real_execute = service_module.execute_trim_command

    def create_race(command, tool, *, timeout_seconds: float | None):
        result = real_execute(command, tool, timeout_seconds=timeout_seconds)
        destination.write_bytes(b"concurrent file")
        return result

    monkeypatch.setattr(service_module, "execute_trim_command", create_race)
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert destination.read_bytes() == b"concurrent file"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_publication_failure_cleans_temporary_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    monkeypatch.setattr(
        service_module,
        "_publish_no_replace",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            MediaToolError(MediaToolErrorCategory.PROCESS_FAILED, "simulated publish failure")
        ),
    )
    with pytest.raises(MediaToolError, match="simulated publish failure") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_temporary_directory_creation_failure_prevents_execution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    execute_calls: list[str] = []
    monkeypatch.setattr(
        service_module.tempfile,
        "mkdtemp",
        lambda **kwargs: (_ for _ in ()).throw(OSError("no space")),
    )
    monkeypatch.setattr(
        service_module,
        "execute_trim_command",
        lambda *args, **kwargs: execute_calls.append("execute"),
    )
    with pytest.raises(MediaToolError, match="temporary output directory") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert execute_calls == []
    assert not destination.exists()


def test_publication_support_failure_is_detected_before_execution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    execute_calls: list[str] = []
    monkeypatch.setattr(
        service_module,
        "_verify_atomic_publication",
        lambda directory: (_ for _ in ()).throw(OSError("no-overwrite publication unsupported")),
    )
    monkeypatch.setattr(
        service_module,
        "execute_trim_command",
        lambda *args, **kwargs: execute_calls.append("execute"),
    )
    with pytest.raises(MediaToolError, match="cannot safely publish") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert execute_calls == []
    assert not destination.exists()
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_real_destination_created_at_publication_is_preserved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    publish = service_module._publish_no_replace

    def create_competitor(rendered: Path, final: Path) -> None:
        assert rendered.read_bytes() == b"rendered video bytes"
        with final.open("xb") as contender:
            contender.write(b"competing destination")
        publish(rendered, final)

    monkeypatch.setattr(service_module, "_publish_no_replace", create_competitor)
    with pytest.raises(MediaToolError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert destination.read_bytes() == b"competing destination"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_real_published_output_is_rolled_back_on_result_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = RuntimeError("result construction failed")

    def fail_result(**kwargs: object) -> None:
        assert destination.read_bytes() == b"rendered video bytes"
        raise failure

    monkeypatch.setattr(service_module, "TrimWorkflowResult", fail_result)
    with pytest.raises(RuntimeError) as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert not destination.exists()
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_replaced_publication_is_preserved_on_identity_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    displaced = tmp_path / "displaced"
    publish = service_module._publish_no_replace

    def replace_after_publication(rendered: Path, final: Path) -> None:
        publish(rendered, final)
        # Keep the published inode alive while creating a different file at the path.
        final.rename(displaced)
        final.write_bytes(b"competing destination")

    monkeypatch.setattr(service_module, "_publish_no_replace", replace_after_publication)
    with pytest.raises(MediaToolError, match="no longer identifies") as raised:
        trim_media(_request(source, destination), _encoding())
    assert raised.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert destination.read_bytes() == b"competing destination"
    assert displaced.read_bytes() == b"rendered video bytes"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))


def test_rollback_failure_preserves_primary_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, destination, _ = _install_components(monkeypatch, tmp_path)
    failure = RuntimeError("result construction failed")
    unlink = Path.unlink

    def fail_result(**kwargs: object) -> None:
        raise failure

    def deny_destination_unlink(path: Path, missing_ok: bool = False) -> None:
        if path == destination:
            raise PermissionError("rollback denied")
        unlink(path, missing_ok=missing_ok)

    with monkeypatch.context() as patch:
        patch.setattr(service_module, "TrimWorkflowResult", fail_result)
        patch.setattr(Path, "unlink", deny_destination_unlink)
        with pytest.raises(RuntimeError) as raised:
            trim_media(_request(source, destination), _encoding())
    assert raised.value is failure
    assert any("rollback denied" in note for note in failure.__notes__)
    assert destination.read_bytes() == b"rendered video bytes"
    assert source.read_bytes() == b"source stays untouched"
    assert not list(tmp_path.glob("autocut-trim-*"))
    destination.unlink()
