from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from media_tool_capabilities import (
    encoders_or_skip,
    local_fixture_or_skip,
    media_tool_or_skip,
)
from app.media_tools import discovery, ffprobe, process
from app.media_tools.models import (
    AudioStreamMetadata,
    MediaMetadata,
    OtherStreamMetadata,
    ProcessResult,
    RationalValue,
    ToolInfo,
    VideoStreamMetadata,
)
from app.media_tools.process import MediaToolError, MediaToolErrorCategory, run_process

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "test_media"
NORMAL_VIDEO = FIXTURES / "normal_video.mp4"
SMARTPHONE_VIDEO = FIXTURES / "smartphone_video.mp4"


def _result(
    *,
    exit_code: int = 0,
    stdout: str = "",
    stderr: str = "",
    command: tuple[str, ...] = ("ffprobe",),
) -> ProcessResult:
    return ProcessResult(
        command=command,
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        duration_seconds=0.01,
    )


def _tool(name: str = "ffprobe", path: str = "ffprobe.exe") -> ToolInfo:
    return ToolInfo(
        name=name, executable_path=path, available=True, version=f"{name} version test"
    )  # type: ignore[arg-type]


def _base_payload(streams: list[dict[str, object]]) -> dict[str, object]:
    return {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "format_long_name": "QuickTime / MOV",
            "start_time": "0.125000",
            "duration": "2.5",
            "size": "12345",
            "bit_rate": "40000",
        },
        "streams": streams,
    }


def _video_stream(**updates: object) -> dict[str, object]:
    stream: dict[str, object] = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "h264",
        "width": 1280,
        "height": 720,
        "pix_fmt": "yuv420p",
        "r_frame_rate": "30/1",
        "avg_frame_rate": "30000/1001",
        "time_base": "1/90000",
        "start_pts": 1125,
        "start_time": "0.012500",
        "duration_ts": 225000,
        "duration": "2.5",
        "nb_frames": "75",
        "disposition": {"attached_pic": 0},
    }
    stream.update(updates)
    return stream


def _audio_stream(**updates: object) -> dict[str, object]:
    stream: dict[str, object] = {
        "index": 1,
        "codec_type": "audio",
        "codec_name": "aac",
        "sample_rate": "48000",
        "sample_fmt": "fltp",
        "channels": 2,
        "channel_layout": "stereo",
        "time_base": "1/48000",
        "start_pts": 0,
        "duration_ts": 120000,
        "start_time": "0.000000",
    }
    stream.update(updates)
    return stream


def _mock_probe(
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, object] | None = None,
    *,
    stdout: str | None = None,
    stderr: str = "",
    exit_code: int = 0,
    tool: ToolInfo | None = None,
) -> None:
    monkeypatch.setattr(
        ffprobe,
        "discover_tool",
        lambda *args, **kwargs: tool or _tool(),
    )
    if stdout is None:
        stdout = json.dumps(payload if payload is not None else _base_payload([_video_stream()]))
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda args, **kwargs: _result(
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            command=tuple(str(arg) for arg in args),
        ),
    )


def test_discovery_finds_tool_and_checks_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(discovery, "_find_on_path", lambda name: Path(r"C:\Tools\ffprobe.exe"))
    monkeypatch.setattr(
        discovery,
        "run_process",
        lambda args, **kwargs: _result(stdout="ffprobe version 9.1\nconfig details\n"),
    )

    found = discovery.discover_tool("ffprobe")

    assert found.available
    assert found.version == "ffprobe version 9.1"


def test_discovery_reports_missing_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(discovery, "_find_on_path", lambda name: None)

    found = discovery.discover_tool("ffmpeg")

    assert not found.available
    assert "not found" in (found.error or "")


def test_discovery_rejects_unsupported_tool_name() -> None:
    with pytest.raises(MediaToolError) as error:
        discovery.discover_tool("ffplay")
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert "ffplay" in str(error.value)


def test_discover_tools_uses_real_ffmpeg_and_ffprobe() -> None:
    ffmpeg, ffprobe_tool = discovery.discover_tools()

    assert ffmpeg.available, ffmpeg.error
    assert ffprobe_tool.available, ffprobe_tool.error
    assert ffmpeg.version and ffmpeg.version.lower().startswith("ffmpeg version ")
    assert ffprobe_tool.version and ffprobe_tool.version.lower().startswith("ffprobe version ")
    assert Path(ffmpeg.executable_path or "").is_file()
    assert Path(ffprobe_tool.executable_path or "").is_file()


@pytest.mark.parametrize("name, banner", [("ffprobe", "ffmpeg version 9.1"), ("ffmpeg", "ffprobe version 9.1")])
def test_discovery_rejects_wrong_executable_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, banner: str
) -> None:
    executable = tmp_path / f"{name}.exe"
    executable.touch()
    monkeypatch.setattr(discovery, "run_process", lambda *a, **k: _result(stdout=banner))

    found = discovery.discover_tool(name, executable)

    assert not found.available
    assert "identity mismatch" in (found.error or "").lower()


def test_discovery_rejects_blank_configured_path() -> None:
    found = discovery.discover_tool("ffprobe", "  ")
    assert not found.available
    assert "blank" in (found.error or "")


def test_discovery_preserves_timeout_category(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    executable = tmp_path / "ffprobe.exe"
    executable.touch()

    def timeout(*args: object, **kwargs: object) -> ProcessResult:
        raise MediaToolError(
            MediaToolErrorCategory.TIMEOUT,
            "version lookup timed out",
            timeout_seconds=1.0,
        )

    monkeypatch.setattr(discovery, "run_process", timeout)
    with pytest.raises(MediaToolError) as error:
        discovery.discover_tool("ffprobe", executable)
    assert error.value.category == MediaToolErrorCategory.TIMEOUT


def test_configured_windows_path_resolves_exe_suffix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    executable = tmp_path / "ffprobe.exe"
    executable.touch()
    monkeypatch.setattr(discovery.sys, "platform", "win32")
    monkeypatch.setattr(discovery, "run_process", lambda *a, **k: _result(stdout="ffprobe version 9.1"))

    found = discovery.discover_tool("ffprobe", tmp_path / "ffprobe")

    assert found.available
    assert found.executable_path == str(executable.resolve())


def test_path_search_excludes_current_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "ffprobe.exe").touch()
    monkeypatch.setattr(discovery.sys, "platform", "win32")
    monkeypatch.setenv("PATH", str(tmp_path))

    assert discovery._find_on_path("ffprobe") is None


def test_run_process_executes_real_argument_vector_and_captures_streams() -> None:
    result = run_process(
        [
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr); sys.exit(4)",
        ]
    )

    assert result.exit_code == 4
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"


def test_real_invalid_windows_executable_becomes_contextual_error(tmp_path: Path) -> None:
    candidate = tmp_path / "invalid-media-tool.exe"
    candidate.write_bytes(b"This is not a Windows executable")

    with pytest.raises(MediaToolError) as error:
        run_process([candidate])

    assert error.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE
    assert error.value.command == (str(candidate),)
    assert "Could not execute" in str(error.value)


def test_keyboard_interrupt_terminates_reaps_child_and_joins_readers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_popen = subprocess.Popen
    real_thread = threading.Thread
    children: list[subprocess.Popen[bytes]] = []
    reader_threads: list[threading.Thread] = []

    class InterruptedWaitPopen(real_popen):  # type: ignore[misc,valid-type]
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.interrupt_next_wait = True
            self.terminate_called = False
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]
            children.append(self)

        def wait(self, timeout: float | None = None) -> int:
            if self.interrupt_next_wait:
                self.interrupt_next_wait = False
                raise KeyboardInterrupt("simulated user interrupt")
            return super().wait(timeout=timeout)

        def terminate(self) -> None:
            self.terminate_called = True
            super().terminate()

    def track_thread(*args: object, **kwargs: object) -> threading.Thread:
        thread = real_thread(*args, **kwargs)  # type: ignore[arg-type]
        reader_threads.append(thread)
        return thread

    real_cleanup = process._cleanup_interrupted_child

    def cleanup_then_fail(
        child: subprocess.Popen[bytes], readers: list[threading.Thread]
    ) -> list[BaseException]:
        real_cleanup(child, readers)
        raise RuntimeError("simulated cleanup diagnostic")

    monkeypatch.setattr(process.subprocess, "Popen", InterruptedWaitPopen)
    monkeypatch.setattr(process.threading, "Thread", track_thread)
    monkeypatch.setattr(process, "_cleanup_interrupted_child", cleanup_then_fail)

    with pytest.raises(KeyboardInterrupt, match="simulated user interrupt") as interruption:
        run_process(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            timeout_seconds=None,
        )

    assert len(children) == 1
    assert children[0].terminate_called
    assert children[0].poll() is not None
    assert children[0].returncode is not None
    assert len(reader_threads) == 2
    assert all(not thread.is_alive() for thread in reader_threads)
    assert any(
        "simulated cleanup diagnostic" in note
        for note in getattr(interruption.value, "__notes__", [])
    )


def test_cleanup_uses_kill_fallback_when_terminate_does_not_finish() -> None:
    class UnresponsiveChild:
        stdout = None
        stderr = None
        returncode: int | None = None
        terminate_called = False
        kill_called = False

        def poll(self) -> int | None:
            return self.returncode

        def terminate(self) -> None:
            self.terminate_called = True

        def kill(self) -> None:
            self.kill_called = True
            self.returncode = -9

        def wait(self, timeout: float | None = None) -> int:
            if timeout is not None and self.returncode is None:
                raise subprocess.TimeoutExpired("fake-child", timeout)
            if self.returncode is None:
                raise AssertionError("wait without timeout before kill")
            return self.returncode

    child = UnresponsiveChild()

    errors = process._cleanup_interrupted_child(child, [])  # type: ignore[arg-type]

    assert errors == []
    assert child.terminate_called
    assert child.kill_called
    assert child.returncode == -9


def test_sustained_stdout_overflow_terminates_and_reaps_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(process, "MAX_STDOUT_BYTES", 4096)
    real_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def capture_child(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        child = real_popen(*args, **kwargs)  # type: ignore[arg-type]
        children.append(child)
        return child

    monkeypatch.setattr(process.subprocess, "Popen", capture_child)
    code = "import os; block=b'x'*8192\nwhile True: os.write(1, block)"

    try:
        with pytest.raises(MediaToolError) as error:
            run_process([sys.executable, "-c", code], timeout_seconds=10)
        assert error.value.category == MediaToolErrorCategory.OUTPUT_LIMIT
        assert len(error.value.stdout.encode()) == 4096
        assert children and children[0].poll() is not None
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait()


def test_successful_stderr_overflow_keeps_utf8_safe_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    limit = 17
    monkeypatch.setattr(process, "MAX_STDERR_BYTES", limit)
    payload = ("🙂abc" * 20).encode("utf-8")
    code = f"import sys; sys.stderr.buffer.write(bytes.fromhex('{payload.hex()}'))"

    result = run_process([sys.executable, "-c", code])

    expected = payload[-limit:]
    while expected and expected[0] & 0b1100_0000 == 0b1000_0000:
        expected = expected[1:]
    assert result.exit_code == 0
    assert result.stderr.encode("utf-8") == expected
    assert len(result.stderr.encode("utf-8")) <= limit
    assert "\ufffd" not in result.stderr


@pytest.mark.parametrize("args", ["python -c pass", [], [""], ["tool", "bad\0arg"]])
def test_process_rejects_invalid_arguments(args: object) -> None:
    with pytest.raises(MediaToolError) as error:
        run_process(args)  # type: ignore[arg-type]
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf"), True])
def test_process_rejects_invalid_timeout(timeout: float) -> None:
    with pytest.raises(MediaToolError) as error:
        run_process([sys.executable, "-c", "pass"], timeout_seconds=timeout)
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


def test_process_accepts_none_timeout() -> None:
    result = run_process([sys.executable, "-c", "print('ok')"], timeout_seconds=None)
    assert result.stdout.strip() == "ok"


def test_process_timeout_is_contextual() -> None:
    with pytest.raises(MediaToolError) as error:
        run_process([sys.executable, "-c", "import time; time.sleep(2)"], timeout_seconds=0.1)
    assert error.value.category == MediaToolErrorCategory.TIMEOUT
    assert error.value.command[0] == sys.executable
    assert error.value.timeout_seconds == 0.1


def test_process_enforces_stdout_bound_and_stderr_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(process, "MAX_STDOUT_BYTES", 64)
    monkeypatch.setattr(process, "MAX_STDERR_BYTES", 16)
    code = "import sys; sys.stdout.write('x'*1024); sys.stderr.write('0123456789abcdefghijklmnop')"

    with pytest.raises(MediaToolError) as error:
        run_process([sys.executable, "-c", code])

    assert error.value.category == MediaToolErrorCategory.OUTPUT_LIMIT
    assert len(error.value.stdout.encode()) == 64
    assert error.value.stderr == "abcdefghijklmnop"


def test_process_console_window_flag_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    real_popen = subprocess.Popen
    seen: list[int] = []

    def record_popen(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["shell"] is False
        seen.append(kwargs["creationflags"])  # type: ignore[arg-type]
        return real_popen(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(process.subprocess, "Popen", record_popen)
    run_process([sys.executable, "-c", "pass"])
    run_process([sys.executable, "-c", "pass"], hide_console=True)

    assert seen[0] == 0
    assert seen[1] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_models_validate_rational_values() -> None:
    value = RationalValue(numerator=30000, denominator=1001)
    assert value.as_float() == pytest.approx(29.97002997)
    with pytest.raises(ValueError):
        RationalValue(numerator=1, denominator=0)
    with pytest.raises(ValueError):
        RationalValue(numerator=1.5, denominator=2)  # type: ignore[arg-type]


def test_metadata_preserves_exact_timing_and_unit_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "timed.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream()]))

    metadata = ffprobe.inspect_media(media)
    video = metadata.video_streams[0]

    assert video.start_pts == 1125
    assert video.duration_ts == 225000
    assert video.start_time_seconds == 0.0125
    assert video.time_base == RationalValue(numerator=1, denominator=90000)
    assert video.frame_rate == RationalValue(numerator=30, denominator=1)
    assert video.average_frame_rate == RationalValue(numerator=30000, denominator=1001)
    assert metadata.bit_rate_bps == 40000


def test_invalid_optional_frame_rates_become_none_with_diagnostic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "unknown-rate.mp4"
    media.touch()
    _mock_probe(
        monkeypatch,
        _base_payload([_video_stream(r_frame_rate="0/0", avg_frame_rate="bad")]),
    )

    metadata = ffprobe.inspect_media(media)

    assert metadata.video_streams[0].frame_rate is None
    assert metadata.video_streams[0].average_frame_rate is None
    assert len(metadata.diagnostics) == 2


@pytest.mark.parametrize("time_base", ["0/0", "1/0", "bad", None])
def test_invalid_timebase_rejects_affected_stream(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, time_base: object
) -> None:
    media = tmp_path / "bad-timebase.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream(time_base=time_base)]))

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


@pytest.mark.parametrize(
    "stdout",
    ["", "{", "[]", "{}", '{"format": {}, "streams": []}', '{"format": {}, "streams": [null]}'],
)
def test_malformed_ffprobe_json_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stdout: str
) -> None:
    media = tmp_path / "bad.mp4"
    media.touch()
    _mock_probe(monkeypatch, stdout=stdout)

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


def test_extremely_long_integer_string_is_contextual_invalid_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "huge-integer.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream(start_pts="9" * 5000)]))

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert error.value.path == str(media.resolve())


def test_extremely_long_json_integer_is_contextual_invalid_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "huge-json-integer.mp4"
    media.touch()
    payload = json.dumps(_base_payload([_video_stream()]))
    payload = payload.replace('"start_pts": 1125', f'"start_pts": {"9" * 5000}')
    _mock_probe(monkeypatch, stdout=payload)

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert error.value.path == str(media.resolve())


def test_extremely_long_rational_is_contextual_invalid_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "huge-rational.mp4"
    media.touch()
    _mock_probe(
        monkeypatch,
        _base_payload([_video_stream(time_base=f'{"9" * 5000}/1')]),
    )

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert error.value.path == str(media.resolve())


def test_structural_ffprobe_error_keeps_path_and_diagnostics(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "empty-structure.mp4"
    media.touch()
    _mock_probe(monkeypatch, stdout="{}", stderr="warning from probe")

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)

    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT
    assert error.value.path == str(media.resolve())
    assert error.value.stderr == "warning from probe"
    assert error.value.exit_code == 0


def test_duplicate_stream_indexes_are_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "duplicate-index.mp4"
    media.touch()
    _mock_probe(
        monkeypatch,
        _base_payload([_video_stream(), _audio_stream(index=0)]),
    )
    with pytest.raises(MediaToolError, match="duplicate stream index"):
        ffprobe.inspect_media(media)


@pytest.mark.parametrize(
    "updates",
    [
        {"index": -1},
        {"index": "bad"},
        {"width": 0},
        {"height": -1},
        {"duration_ts": -1},
        {"start_time": "NaN"},
    ],
)
def test_invalid_stream_fields_are_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, updates: dict[str, object]
) -> None:
    media = tmp_path / "invalid-field.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream(**updates)]))

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)
    assert error.value.category == MediaToolErrorCategory.INVALID_OUTPUT


def test_video_only_media_is_supported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    media = tmp_path / "video-only.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream()]))

    metadata = ffprobe.inspect_media(media)

    assert len(metadata.video_streams) == 1
    assert metadata.audio_streams == []


def test_audio_only_media_is_supported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    media = tmp_path / "audio-only.m4a"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_audio_stream(index=0)]))

    metadata = ffprobe.inspect_media(media)

    assert metadata.video_streams == []
    assert metadata.audio_streams[0].sample_rate_hz == 48000
    assert metadata.audio_streams[0].sample_format == "fltp"


def test_other_stream_has_explicit_discriminator(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "with-subtitle.mp4"
    media.touch()
    subtitle = {"index": 1, "codec_type": "subtitle", "time_base": "1/1000"}
    _mock_probe(monkeypatch, _base_payload([_video_stream(), subtitle]))

    metadata = ffprobe.inspect_media(media)

    assert isinstance(metadata.other_streams[0], OtherStreamMetadata)
    assert metadata.other_streams[0].kind == "other"
    assert metadata.other_streams[0].source_stream_type == "subtitle"
    reparsed = MediaMetadata.model_validate(metadata.model_dump())
    assert isinstance(reparsed.other_streams[0], OtherStreamMetadata)


def test_attached_picture_and_rotation_are_preserved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "cover.mp4"
    media.touch()
    video = _video_stream(
        disposition={"attached_pic": 1},
        side_data_list=[{"side_data_type": "Display Matrix", "rotation": -90.0}],
        tags={"rotate": "180"},
    )
    _mock_probe(monkeypatch, _base_payload([video]))

    metadata = ffprobe.inspect_media(media)
    stream = metadata.video_streams[0]

    assert stream.is_attached_picture
    assert stream.rotation_raw_degrees == -90.0
    assert stream.rotation_clockwise_degrees == 90.0


def test_legacy_rotation_tag_is_normalized_clockwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "rotated.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream(tags={"rotate": "450"})]))

    stream = ffprobe.inspect_media(media).video_streams[0]

    assert stream.rotation_raw_degrees == 450.0
    assert stream.rotation_clockwise_degrees == 90.0


def test_successful_stderr_is_preserved_as_diagnostic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "warning.mp4"
    media.touch()
    _mock_probe(monkeypatch, _base_payload([_video_stream()]), stderr="warning: partial metadata")

    metadata = ffprobe.inspect_media(media)

    assert metadata.diagnostics == ["warning: partial metadata"]


def test_missing_media_uses_contextual_error(tmp_path: Path) -> None:
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(tmp_path / "missing.mp4")
    assert error.value.category == MediaToolErrorCategory.MEDIA_NOT_FOUND
    assert error.value.path is not None and error.value.path.endswith("missing.mp4")


def test_directory_media_path_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(tmp_path)
    assert error.value.category == MediaToolErrorCategory.MEDIA_NOT_FOUND
    assert error.value.path == str(tmp_path)


def test_nonzero_ffprobe_exit_preserves_context(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "corrupt.mp4"
    media.write_bytes(b"not media")
    _mock_probe(monkeypatch, stdout="", stderr="Invalid data found", exit_code=1)

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media)

    assert error.value.category == MediaToolErrorCategory.MEDIA_REJECTED
    assert error.value.path == str(media.resolve())
    assert error.value.exit_code == 1
    assert error.value.stderr == "Invalid data found"


def test_reused_tool_info_avoids_discovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "sample.mp4"
    media.touch()
    monkeypatch.setattr(ffprobe, "discover_tool", lambda *a, **k: pytest.fail("rediscovered"))
    monkeypatch.setattr(
        ffprobe,
        "run_process",
        lambda args, **kwargs: _result(stdout=json.dumps(_base_payload([_video_stream()]))),
    )

    result = ffprobe.inspect_media(media, tool_info=_tool())
    assert result.video_streams


@pytest.mark.parametrize("tool", [ToolInfo(name="ffmpeg", available=True), ToolInfo(name="ffprobe", available=False)])
def test_reused_tool_info_must_be_validated_ffprobe(
    tmp_path: Path, tool: ToolInfo
) -> None:
    media = tmp_path / "sample.mp4"
    media.touch()
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media, tool_info=tool)
    assert error.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE


def test_conflicting_tool_configuration_is_rejected(tmp_path: Path) -> None:
    media = tmp_path / "sample.mp4"
    media.touch()
    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(media, ffprobe_path="ffprobe.exe", tool_info=_tool())
    assert error.value.category == MediaToolErrorCategory.INVALID_ARGUMENT


@pytest.mark.parametrize("name", ["ffmpeg", "ffprobe"])
def test_real_tool_identity_and_version(name: str) -> None:
    tool = media_tool_or_skip(name)
    assert tool.available
    assert tool.version is not None and tool.version.lower().startswith(f"{name} version ")


def test_real_ffprobe_normal_fixture() -> None:
    fixture = local_fixture_or_skip(NORMAL_VIDEO, "normal_video.mp4")
    tool = media_tool_or_skip("ffprobe")
    metadata = ffprobe.inspect_media(fixture, tool_info=tool)
    assert metadata.video_streams[0].width == 848
    assert metadata.audio_streams


def test_real_ffprobe_rejects_corrupt_media(tmp_path: Path) -> None:
    tool = media_tool_or_skip("ffprobe")
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not a media container")

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(corrupt, tool_info=tool)

    assert error.value.category == MediaToolErrorCategory.MEDIA_REJECTED
    assert error.value.exit_code not in (None, 0)
    assert error.value.stderr


def _real_ffmpeg_path() -> str:
    ffmpeg = media_tool_or_skip("ffmpeg")
    assert ffmpeg.executable_path is not None
    return ffmpeg.executable_path


def _generate_video_fixture(ffmpeg: str, output_path: Path) -> None:
    encoders_or_skip(ffmpeg, {"mpeg4"})
    result = run_process(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=160x90:r=10",
            "-t",
            "0.4",
            "-an",
            "-c:v",
            "mpeg4",
            str(output_path),
        ],
        timeout_seconds=20,
    )
    assert result.exit_code == 0, result.stderr
def test_real_ffprobe_zero_byte_file_returns_contextual_failure(tmp_path: Path) -> None:
    tool = media_tool_or_skip("ffprobe")
    empty = tmp_path / "empty.mp4"
    empty.touch()

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(empty, tool_info=tool)

    assert error.value.category in {
        MediaToolErrorCategory.MEDIA_REJECTED,
        MediaToolErrorCategory.INVALID_OUTPUT,
    }
    assert error.value.path == str(empty.resolve())


def test_real_ffprobe_audio_only_fixture(tmp_path: Path) -> None:
    ffprobe_tool = media_tool_or_skip("ffprobe")
    ffmpeg = _real_ffmpeg_path()
    encoders_or_skip(ffmpeg, {"aac"})
    audio = tmp_path / "audio-only.m4a"
    generated = run_process(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            "0.3",
            "-vn",
            "-c:a",
            "aac",
            str(audio),
        ],
        timeout_seconds=20,
    )
    assert generated.exit_code == 0, generated.stderr

    metadata = ffprobe.inspect_media(audio, tool_info=ffprobe_tool)

    assert metadata.audio_streams
    assert metadata.video_streams == []
    assert metadata.audio_streams[0].sample_rate_hz == 48000


def test_real_ffprobe_video_without_audio_fixture(tmp_path: Path) -> None:
    ffprobe_tool = media_tool_or_skip("ffprobe")
    ffmpeg = _real_ffmpeg_path()
    video = tmp_path / "video-only.mp4"
    _generate_video_fixture(ffmpeg, video)

    metadata = ffprobe.inspect_media(video, tool_info=ffprobe_tool)

    assert metadata.video_streams
    assert metadata.audio_streams == []


def test_real_ffprobe_handles_non_ascii_windows_path(tmp_path: Path) -> None:
    ffprobe_tool = media_tool_or_skip("ffprobe")
    ffmpeg = _real_ffmpeg_path()
    video = tmp_path / "média_日本.mp4"
    _generate_video_fixture(ffmpeg, video)

    metadata = ffprobe.inspect_media(video, tool_info=ffprobe_tool)

    assert metadata.path == str(video.resolve())
    assert metadata.video_streams


def test_directory_path_is_not_accepted_as_media(tmp_path: Path) -> None:
    directory = tmp_path / "media-directory"
    directory.mkdir()

    with pytest.raises(MediaToolError) as error:
        ffprobe.inspect_media(directory)

    assert error.value.category == MediaToolErrorCategory.MEDIA_NOT_FOUND
    assert error.value.path == str(directory)


def test_real_ffprobe_smartphone_vfr_and_nonzero_pts() -> None:
    fixture = local_fixture_or_skip(SMARTPHONE_VIDEO, "smartphone_video.mp4")
    tool = media_tool_or_skip("ffprobe")
    metadata = ffprobe.inspect_media(fixture, tool_info=tool)
    stream = metadata.video_streams[0]
    assert stream.start_pts == 1116
    assert stream.duration_ts == 364451
    assert stream.time_base == RationalValue(numerator=1, denominator=90000)
    assert stream.average_frame_rate != stream.frame_rate

    result = run_process(
        [
            tool.executable_path or "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "frame=best_effort_timestamp",
            "-read_intervals",
            "%+#20",
            "-of",
            "csv=p=0",
            str(fixture),
        ]
    )
    pts = [int(value) for value in result.stdout.splitlines() if value.strip()]
    assert pts[0] == 1116
    assert len(set(right - left for left, right in zip(pts, pts[1:]))) > 1
