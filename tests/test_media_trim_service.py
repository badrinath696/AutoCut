from __future__ import annotations

from fractions import Fraction
from types import SimpleNamespace
from pathlib import Path

import pytest

from app.media_tools.models import MediaMetadata, RationalValue, ToolInfo, VideoStreamMetadata
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import (
    TrimEncodingConfig,
    TrimExecutionResult,
    TrimRequest,
    TrimStrategy,
    trim_media,
)
from app.media_tools.trim import preflight as preflight_module
from app.media_tools.trim import service as service_module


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

    monkeypatch.setattr(service_module, "discover_tool", discover)
    monkeypatch.setattr(service_module, "preflight_trim", preflight)
    monkeypatch.setattr(preflight_module, "inspect_media", lambda path, **kwargs: _metadata(source))
    monkeypatch.setattr(service_module, "build_trim_command", build)
    monkeypatch.setattr(service_module, "execute_trim_command", execute)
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

    assert events == ["discover:ffmpeg", "discover:ffprobe", "preflight", "build", "execute"]
    assert discovered == [
        ("ffmpeg", None, 77.0),
        ("ffprobe", None, 77.0),
    ]
    assert result.source_path == source.resolve()
    assert result.output_path == destination.resolve()
    assert result.output_metadata.size_bytes == len(b"rendered video bytes")
    assert result.execution.stderr == "encoded with test double"
    assert result.start_time_us == 200_000
    assert result.end_time_us == 1_200_000
    assert result.video_stream_index == 0
    assert result.audio_stream_index is None
    assert source.read_bytes() == source_before
    assert destination.read_bytes() == b"rendered video bytes"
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
            pytest.skip(f"File symlink creation is unavailable: {exc}")
    else:
        target = tmp_path / "missing-target.mkv"
        try:
            destination.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            pytest.skip(f"File symlink creation is unavailable: {exc}")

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
    monkeypatch.setattr(
        service_module,
        "_cleanup_temporary_paths",
        lambda *a, **k: [PermissionError("cleanup denied")],
    )
    result = trim_media(_request(source, destination), _encoding())
    assert result.output_path == destination.resolve()
    assert result.cleanup_warnings == ("cleanup denied",)
    assert destination.read_bytes() == b"rendered video bytes"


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
