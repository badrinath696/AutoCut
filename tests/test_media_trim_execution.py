from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.media_tools import process as process_module
from app.media_tools.models import ProcessResult, ToolInfo
from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim import TrimCommand, TrimExecutionResult, execute_trim_command
from app.media_tools.trim import execution as execution_module


def _tool(executable: str = sys.executable) -> ToolInfo:
    return ToolInfo(
        name="ffmpeg",
        executable_path=executable,
        available=True,
        version="ffmpeg version test-double",
    )


def _command(
    executable: str = sys.executable,
    *,
    input_path: str = "C:\\media files\\interview & source (take 1).mp4",
    output_path: str = "C:\\media files\\trimmed #1.mp4",
    extra_args: tuple[str, ...] = (),
) -> TrimCommand:
    graph = "[0:2]trim=start_pts=100:end_pts=200,setpts=PTS-100[vout]"
    return TrimCommand(
        argv=(
            executable,
            *extra_args,
            "-copyts",
            "-i",
            input_path,
            "-filter_complex",
            graph,
            "-map",
            "[vout]",
            output_path,
        ),
        filter_complex=graph,
    )


def _process_result(command: tuple[str, ...], **updates: object) -> ProcessResult:
    values: dict[str, object] = {
        "command": command,
        "exit_code": 0,
        "stdout": "",
        "stderr": "ffmpeg completed",
        "duration_seconds": 0.25,
    }
    values.update(updates)
    return ProcessResult(**values)


def test_successful_execution_returns_result_and_passes_exact_argv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command()
    calls: list[tuple[tuple[str, ...], dict[str, object]]] = []

    def fake_run(args: object, **kwargs: object) -> ProcessResult:
        assert isinstance(args, tuple)
        calls.append((args, kwargs))
        return _process_result(args)

    monkeypatch.setattr(execution_module, "run_process", fake_run)
    result = execute_trim_command(command, _tool(), timeout_seconds=120.0)

    assert isinstance(result, TrimExecutionResult)
    assert result.success is True
    assert result.exit_code == 0
    assert result.stderr == "ffmpeg completed"
    assert result.duration_seconds == 0.25
    assert calls == [(command.argv, {"timeout_seconds": 120.0})]
    assert calls[0][0][calls[0][0].index("-i") + 1] == (
        "C:\\media files\\interview & source (take 1).mp4"
    )
    assert calls[0][0][-1] == "C:\\media files\\trimmed #1.mp4"


def test_nonzero_exit_preserves_stderr_and_process_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command()
    monkeypatch.setattr(
        execution_module,
        "run_process",
        lambda args, **kwargs: _process_result(
            args, exit_code=1, stdout="partial", stderr="encoder rejected frame"
        ),
    )

    with pytest.raises(MediaToolError, match="encoder rejected frame") as raised:
        execute_trim_command(command, _tool(), timeout_seconds=30.0)
    assert raised.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert raised.value.command == command.argv
    assert raised.value.exit_code == 1
    assert raised.value.stdout == "partial"
    assert raised.value.stderr == "encoder rejected frame"


def test_process_startup_failure_maps_to_tool_unavailable(tmp_path: Path) -> None:
    executable = str(tmp_path / "missing ffmpeg.exe")
    command = _command(executable)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(command, _tool(executable), timeout_seconds=10.0)
    assert raised.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE
    assert raised.value.command == command.argv


@pytest.mark.parametrize(
    "category",
    [
        MediaToolErrorCategory.TOOL_UNAVAILABLE,
        MediaToolErrorCategory.TIMEOUT,
        MediaToolErrorCategory.OUTPUT_LIMIT,
    ],
)
def test_process_runner_errors_are_propagated_with_context(
    monkeypatch: pytest.MonkeyPatch, category: MediaToolErrorCategory
) -> None:
    command = _command()
    failure = MediaToolError(
        category,
        "runner failure",
        command=command.argv,
        exit_code=-9,
        stdout="bounded stdout",
        stderr="bounded stderr tail",
        timeout_seconds=1.0 if category == MediaToolErrorCategory.TIMEOUT else None,
    )

    def fail(*args: object, **kwargs: object) -> ProcessResult:
        raise failure

    monkeypatch.setattr(execution_module, "run_process", fail)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(command, _tool(), timeout_seconds=30.0)
    assert raised.value is failure
    assert raised.value.category == category
    assert raised.value.stderr == "bounded stderr tail"


def test_keyboard_interrupt_is_propagated_for_runner_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command()

    def interrupt(*args: object, **kwargs: object) -> ProcessResult:
        raise KeyboardInterrupt("cancelled by user")

    monkeypatch.setattr(execution_module, "run_process", interrupt)
    with pytest.raises(KeyboardInterrupt, match="cancelled by user"):
        execute_trim_command(command, _tool(), timeout_seconds=None)


def test_timeout_reaps_spawned_process_through_shared_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command(
        extra_args=("-c", "import time; time.sleep(10)"),
    )
    real_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def capture_child(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        child = real_popen(*args, **kwargs)  # type: ignore[arg-type]
        children.append(child)
        return child

    monkeypatch.setattr(process_module.subprocess, "Popen", capture_child)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(command, _tool(), timeout_seconds=0.15)

    assert raised.value.category == MediaToolErrorCategory.TIMEOUT
    assert children and children[0].poll() is not None


def test_output_limit_failure_is_propagated_and_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command(extra_args=("-c", "print('x' * 1024)"))
    monkeypatch.setattr(process_module, "MAX_STDOUT_BYTES", 64)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(command, _tool(), timeout_seconds=10.0)
    assert raised.value.category == MediaToolErrorCategory.OUTPUT_LIMIT
    assert len(raised.value.stdout.encode("utf-8")) == 64


def test_bounded_stderr_tail_and_success_diagnostics_are_returned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command(extra_args=("-c", "import sys; sys.stderr.write('e' * 1024)"))
    monkeypatch.setattr(process_module, "MAX_STDERR_BYTES", 64)
    result = execute_trim_command(command, _tool(), timeout_seconds=10.0)
    assert result.stderr == "e" * 64
    assert len(result.stderr.encode("utf-8")) <= 64


@pytest.mark.parametrize(
    "invalid_command",
    [
        "ffmpeg -i source.mp4 -filter_complex graph output.mp4",
        TrimCommand.model_construct(argv="ffmpeg -i source", filter_complex="graph"),
        TrimCommand.model_construct(argv=(sys.executable,), filter_complex=""),
        TrimCommand.model_construct(
            argv=(sys.executable, "-filter_complex", "different"),
            filter_complex="declared",
        ),
    ],
)
def test_invalid_command_is_rejected_before_process_runner(
    monkeypatch: pytest.MonkeyPatch, invalid_command: object
) -> None:
    called = False

    def forbidden(*args: object, **kwargs: object) -> ProcessResult:
        nonlocal called
        called = True
        raise AssertionError("process runner must not be called")

    monkeypatch.setattr(execution_module, "run_process", forbidden)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(invalid_command, _tool(), timeout_seconds=10.0)  # type: ignore[arg-type]
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert not called


def test_invalid_or_mismatched_tool_is_rejected_before_process_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    command = _command()
    called = False

    def forbidden(*args: object, **kwargs: object) -> ProcessResult:
        nonlocal called
        called = True
        raise AssertionError("process runner must not be called")

    monkeypatch.setattr(execution_module, "run_process", forbidden)
    with pytest.raises(MediaToolError) as wrong_name:
        execute_trim_command(
            command,
            ToolInfo(name="ffprobe", executable_path=sys.executable, available=True, version="test"),
            timeout_seconds=10.0,
        )
    assert wrong_name.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE
    with pytest.raises(MediaToolError) as mismatch:
        execute_trim_command(command, _tool(str(Path(sys.executable).with_name("other.exe"))), timeout_seconds=10.0)
    assert mismatch.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert not called


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf"), True])
def test_invalid_timeout_is_rejected_before_process_runner(
    monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    command = _command()
    called = False

    def forbidden(*args: object, **kwargs: object) -> ProcessResult:
        nonlocal called
        called = True
        raise AssertionError("process runner must not be called")

    monkeypatch.setattr(execution_module, "run_process", forbidden)
    with pytest.raises(MediaToolError) as raised:
        execute_trim_command(command, _tool(), timeout_seconds=timeout)
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert not called
