"""Validated, bounded subprocess execution for media-tool adapters."""

from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from .models import ProcessResult

MAX_STDOUT_BYTES = 16 * 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024
_READ_CHUNK_BYTES = 64 * 1024
_POLL_INTERVAL_SECONDS = 0.05
_TERMINATE_GRACE_SECONDS = 0.5


class MediaToolErrorCategory(StrEnum):
    INVALID_ARGUMENT = "invalid_argument"
    TOOL_UNAVAILABLE = "tool_unavailable"
    TIMEOUT = "timeout"
    OUTPUT_LIMIT = "output_limit"
    INVALID_OUTPUT = "invalid_output"
    MEDIA_NOT_FOUND = "media_not_found"
    MEDIA_REJECTED = "media_rejected"
    PROCESS_FAILED = "process_failed"


class MediaToolError(RuntimeError):
    """One contextual error type shared by discovery, execution, and probing."""

    def __init__(
        self,
        category: MediaToolErrorCategory,
        message: str,
        *,
        path: str | None = None,
        command: tuple[str, ...] = (),
        exit_code: int | None = None,
        stdout: str = "",
        stderr: str = "",
        timeout_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.path = path
        self.command = command
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.timeout_seconds = timeout_seconds


def run_process(
    args: Sequence[str | os.PathLike[str]],
    *,
    timeout_seconds: float | None = 30.0,
    cwd: str | Path | None = None,
    hide_console: bool = False,
) -> ProcessResult:
    """Execute an argument vector with bounded stdout and stderr collection.

    Stdout over 16 MiB terminates the child and raises an explicit error.
    Stderr retains its latest 64 KiB. ``hide_console`` uses
    CREATE_NO_WINDOW on Windows only; it is disabled by default.
    """
    command = _validated_command(args)
    validate_timeout(timeout_seconds)
    started = time.perf_counter()
    creationflags = 0
    if hide_console and sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        child = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            cwd=cwd,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise MediaToolError(
            MediaToolErrorCategory.TOOL_UNAVAILABLE,
            f"Could not execute {command[0]}: {exc}",
            command=command,
        ) from exc

    stdout_buffer = bytearray()
    stderr_buffer = bytearray()
    output_exceeded = threading.Event()
    stderr_truncated = threading.Event()
    reader_errors: list[OSError] = []
    lock = threading.Lock()
    readers: list[threading.Thread] = []

    def collect(stream: BinaryIO, buffer: bytearray, limit: int, *, tail: bool) -> None:
        try:
            while True:
                chunk = stream.read(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                with lock:
                    if tail:
                        buffer.extend(chunk)
                        if len(buffer) > limit:
                            del buffer[: len(buffer) - limit]
                            stderr_truncated.set()
                    else:
                        remaining = limit - len(buffer)
                        if len(chunk) > remaining:
                            if remaining > 0:
                                buffer.extend(chunk[:remaining])
                            output_exceeded.set()
                        else:
                            buffer.extend(chunk)
        except OSError as exc:
            reader_errors.append(exc)

    did_timeout = False
    try:
        assert child.stdout is not None and child.stderr is not None
        readers.extend(
            [
                threading.Thread(
                    target=collect,
                    args=(child.stdout, stdout_buffer, MAX_STDOUT_BYTES),
                    kwargs={"tail": False},
                    daemon=True,
                ),
                threading.Thread(
                    target=collect,
                    args=(child.stderr, stderr_buffer, MAX_STDERR_BYTES),
                    kwargs={"tail": True},
                    daemon=True,
                ),
            ]
        )
        for reader in readers:
            reader.start()

        deadline = None if timeout_seconds is None else started + timeout_seconds
        while child.poll() is None:
            if output_exceeded.is_set():
                _kill_process(child)
                break
            if deadline is not None:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    did_timeout = True
                    _kill_process(child)
                    break
                wait_for = min(_POLL_INTERVAL_SECONDS, remaining)
            else:
                wait_for = _POLL_INTERVAL_SECONDS
            try:
                child.wait(timeout=wait_for)
            except subprocess.TimeoutExpired:
                continue

        child.wait()
        # Once the child is reaped its pipe handles are closed, so both reader
        # threads can consume EOF before the parent closes its own pipe handles.
        for reader in readers:
            if reader.ident is not None:
                reader.join()
        child.stdout.close()
        child.stderr.close()
    except BaseException as original_error:
        try:
            cleanup_errors = _cleanup_interrupted_child(child, readers)
        except BaseException as cleanup_error:
            cleanup_errors = [cleanup_error]
        for cleanup_error in cleanup_errors:
            try:
                original_error.add_note(f"Subprocess cleanup also failed: {cleanup_error!r}")
            except BaseException:
                pass
        raise

    stdout = bytes(stdout_buffer).decode("utf-8", errors="replace")
    stderr = _decode_stderr(bytes(stderr_buffer), truncated=stderr_truncated.is_set())
    if output_exceeded.is_set():
        raise MediaToolError(
            MediaToolErrorCategory.OUTPUT_LIMIT,
            f"Process stdout exceeded the {MAX_STDOUT_BYTES}-byte limit",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    if did_timeout:
        raise MediaToolError(
            MediaToolErrorCategory.TIMEOUT,
            f"Process timed out after {timeout_seconds} seconds: {command[0]}",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
            timeout_seconds=timeout_seconds,
        )
    if reader_errors:
        raise MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            f"Could not collect process output: {reader_errors[0]}",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
        )

    return ProcessResult(
        command=command,
        exit_code=child.returncode,
        stdout=stdout,
        stderr=stderr,
        duration_seconds=time.perf_counter() - started,
    )


def _kill_process(child: subprocess.Popen[bytes]) -> None:
    try:
        child.kill()
    except OSError:
        if child.poll() is None:
            raise


def _decode_stderr(data: bytes, *, truncated: bool) -> str:
    if truncated:
        while data and data[0] & 0b1100_0000 == 0b1000_0000:
            data = data[1:]
    return data.decode("utf-8", errors="replace")


def _cleanup_interrupted_child(
    child: subprocess.Popen[bytes], readers: list[threading.Thread]
) -> list[BaseException]:
    """Stop/reap a child and close its pipes without replacing the active error."""
    errors: list[BaseException] = []
    try:
        if child.poll() is None:
            child.terminate()
    except BaseException as exc:
        errors.append(exc)

    try:
        child.wait(timeout=_TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        try:
            child.kill()
        except BaseException as exc:
            errors.append(exc)
    except BaseException as exc:
        errors.append(exc)
        try:
            child.kill()
        except BaseException as kill_error:
            errors.append(kill_error)

    try:
        child.wait()
    except BaseException as exc:
        errors.append(exc)

    # Reaping closes the child-side pipe handles. Draining to EOF before close
    # avoids racing BufferedReader.close() against a reader blocked in read().
    for reader in readers:
        if reader.ident is not None:
            try:
                reader.join()
            except BaseException as exc:
                errors.append(exc)

    for stream in (child.stdout, child.stderr):
        if stream is not None:
            try:
                stream.close()
            except BaseException as exc:
                errors.append(exc)
    return errors


def _validated_command(args: Sequence[str | os.PathLike[str]]) -> tuple[str, ...]:
    if isinstance(args, (str, bytes)) or not isinstance(args, Sequence) or not args:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "Command must be a non-empty sequence of arguments",
        )
    values: list[str] = []
    for arg in args:
        try:
            value = os.fspath(arg)
        except TypeError as exc:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                f"Command arguments must be strings or path-like values: {arg!r}",
            ) from exc
        if not isinstance(value, str) or "\0" in value:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                "Command arguments must be NUL-free strings",
            )
        values.append(value)
    if not values[0].strip():
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "Executable path must not be blank",
            command=tuple(values),
        )
    return tuple(values)


def validate_timeout(timeout_seconds: float | None) -> None:
    if timeout_seconds is None:
        return
    try:
        finite = isinstance(timeout_seconds, (int, float)) and math.isfinite(timeout_seconds)
    except OverflowError:
        finite = False
    if (
        isinstance(timeout_seconds, bool)
        or not finite
        or timeout_seconds <= 0
    ):
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "timeout_seconds must be None or a finite positive number",
            timeout_seconds=timeout_seconds,
        )
