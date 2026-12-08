"""Validated, bounded subprocess execution for media-tool adapters."""

from __future__ import annotations

import math
import os
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from .models import IncrementalProcessResult, ProcessResult
from .resources import ResourceBudgetTracker, ResourceDimension, ResourceLimitExceededError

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
    CANCELLED = "cancelled"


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


def run_process_incremental(
    args: Sequence[str | os.PathLike[str]],
    consumer: Callable[[bytes], None],
    *,
    resource_tracker: ResourceBudgetTracker,
    cancel_event: threading.Event | None = None,
    finalize_consumer: Callable[[], None] | None = None,
    cwd: str | Path | None = None,
    hide_console: bool = False,
) -> IncrementalProcessResult:
    """Deliver stdout chunks incrementally with bounded buffering and accounting.

    The consumer runs synchronously and must return promptly. A successful
    result is emitted only after stdout EOF, process reaping, and optional
    consumer finalization. Evidence completeness/parsing remains the caller's
    responsibility.
    """
    if not callable(consumer):
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, "consumer must be callable")
    if not isinstance(resource_tracker, ResourceBudgetTracker):
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, "resource_tracker is required")
    command = _validated_command(args)
    started = time.perf_counter()
    budget = resource_tracker.budget
    try:
        timeout_ms = budget.maximum_for(ResourceDimension.FFPROBE_PROCESS_MS)
        grace_ms = budget.maximum_for(ResourceDimension.TERMINATION_GRACE_MS)
        cleanup_ms = budget.maximum_for(ResourceDimension.CLEANUP_DEADLINE_MS)
        # Force required dimensions to be present before starting an external process.
        if timeout_ms is None or grace_ms is None or cleanup_ms is None or budget.maximum_for(ResourceDimension.EVIDENCE_BYTES) is None:
            raise ValueError("incremental process requires evidence, process, termination, and cleanup budgets")
    except (AttributeError, TypeError, ValueError) as exc:
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, str(exc), command=command) from exc
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if hide_console and sys.platform == "win32" else 0
    try:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, shell=False, cwd=cwd, creationflags=flags)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise MediaToolError(MediaToolErrorCategory.TOOL_UNAVAILABLE,
                             f"Could not execute {command[0]}: {exc}", command=command) from exc

    chunks: queue.Queue[bytes | None] = queue.Queue(maxsize=1)
    stop_reader = threading.Event()
    stderr_buffer = bytearray()
    stderr_truncated = threading.Event()
    reader_errors: list[OSError] = []
    stderr_lock = threading.Lock()

    def read_stdout() -> None:
        assert child.stdout is not None
        try:
            while not stop_reader.is_set():
                # BufferedReader.read() may wait to fill the requested size.
                # read1() performs at most one underlying pipe read and returns
                # the currently available bytes, capped at 64 KiB.
                data = child.stdout.read1(_READ_CHUNK_BYTES)
                if not data:
                    break
                while not stop_reader.is_set():
                    try:
                        chunks.put(data, timeout=_POLL_INTERVAL_SECONDS)
                        break
                    except queue.Full:
                        continue
        except OSError as exc:
            reader_errors.append(exc)
        finally:
            while not stop_reader.is_set():
                try:
                    chunks.put(None, timeout=_POLL_INTERVAL_SECONDS)
                    break
                except queue.Full:
                    continue

    def read_stderr() -> None:
        assert child.stderr is not None
        try:
            while True:
                data = child.stderr.read(_READ_CHUNK_BYTES)
                if not data:
                    break
                with stderr_lock:
                    stderr_buffer.extend(data)
                    if len(stderr_buffer) > MAX_STDERR_BYTES:
                        del stderr_buffer[:len(stderr_buffer) - MAX_STDERR_BYTES]
                        stderr_truncated.set()
        except OSError as exc:
            reader_errors.append(exc)

    readers = [threading.Thread(target=read_stdout, name="media-stdout", daemon=True),
               threading.Thread(target=read_stderr, name="media-stderr", daemon=True)]
    for reader in readers:
        reader.start()
    deadline = started + timeout_ms / 1000
    stdout_bytes = 0
    eof = False
    finalized = False
    try:
        while not eof:
            if cancel_event is not None and cancel_event.is_set():
                raise MediaToolError(MediaToolErrorCategory.CANCELLED, "Process was cancelled", command=command)
            remaining = deadline - time.perf_counter()
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            try:
                resource_tracker.check_value(ResourceDimension.FFPROBE_PROCESS_MS, elapsed_ms)
            except ResourceLimitExceededError as exc:
                raise MediaToolError(MediaToolErrorCategory.TIMEOUT, str(exc), command=command,
                                     timeout_seconds=timeout_ms / 1000) from exc
            if remaining <= 0:
                raise MediaToolError(MediaToolErrorCategory.TIMEOUT,
                                     f"Process exceeded its {timeout_ms} ms budget", command=command,
                                     timeout_seconds=timeout_ms / 1000)
            try:
                chunk = chunks.get(timeout=min(_POLL_INTERVAL_SECONDS, remaining))
            except queue.Empty:
                if child.poll() is not None and not readers[0].is_alive() and chunks.empty():
                    raise MediaToolError(MediaToolErrorCategory.PROCESS_FAILED,
                                         "Stdout reader ended without signaling EOF", command=command)
                continue
            if chunk is None:
                eof = True
                break
            try:
                resource_tracker.consume(ResourceDimension.EVIDENCE_BYTES, len(chunk))
            except ResourceLimitExceededError as exc:
                raise MediaToolError(MediaToolErrorCategory.OUTPUT_LIMIT, str(exc), command=command) from exc
            stdout_bytes += len(chunk)
            consumer(chunk)
        try:
            child.wait(timeout=max(0.001, deadline - time.perf_counter()))
        except subprocess.TimeoutExpired as exc:
            raise MediaToolError(MediaToolErrorCategory.TIMEOUT,
                                 f"Process exceeded its {timeout_ms} ms budget", command=command,
                                 timeout_seconds=timeout_ms / 1000) from exc
        try:
            resource_tracker.check_value(ResourceDimension.FFPROBE_PROCESS_MS,
                                         int((time.perf_counter() - started) * 1000))
        except ResourceLimitExceededError as exc:
            raise MediaToolError(MediaToolErrorCategory.TIMEOUT, str(exc), command=command,
                                 timeout_seconds=timeout_ms / 1000) from exc
        for reader in readers:
            reader.join(timeout=max(0.001, cleanup_ms / 1000))
        if any(reader.is_alive() for reader in readers):
            raise MediaToolError(MediaToolErrorCategory.PROCESS_FAILED, "Output drain exceeded cleanup deadline", command=command)
        if reader_errors:
            raise MediaToolError(MediaToolErrorCategory.PROCESS_FAILED,
                                 f"Could not collect process output: {reader_errors[0]}", command=command)
        if child.returncode != 0:
            raise MediaToolError(MediaToolErrorCategory.PROCESS_FAILED,
                                 f"Process exited with code {child.returncode}: {command[0]}",
                                 command=command, exit_code=child.returncode,
                                 stderr=_decode_stderr(bytes(stderr_buffer), truncated=stderr_truncated.is_set()))
        if finalize_consumer is not None:
            finalize_consumer()
        finalized = True
    except BaseException as exc:
        cleanup_errors = _cleanup_incremental(child, readers, chunks, stop_reader,
                                              grace_ms=grace_ms, cleanup_ms=cleanup_ms)
        for cleanup_error in cleanup_errors:
            try:
                exc.add_note(f"Subprocess cleanup also failed: {cleanup_error!r}")
            except BaseException:
                pass
        raise
    finally:
        stop_reader.set()
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                try:
                    stream.close()
                except BaseException:
                    pass
    return IncrementalProcessResult(command=command, exit_code=child.returncode or 0,
                                    stdout_bytes=stdout_bytes,
                                    stderr=_decode_stderr(bytes(stderr_buffer), truncated=stderr_truncated.is_set()),
                                    duration_seconds=time.perf_counter() - started,
                                    stdout_eof=eof, consumer_finalized=finalized)


def _cleanup_incremental(child: subprocess.Popen[bytes], readers: list[threading.Thread],
                         chunks: queue.Queue[bytes | None], stop_reader: threading.Event,
                         *, grace_ms: int, cleanup_ms: int) -> list[BaseException]:
    """Terminate, reap, and join drainers within injected cleanup bounds."""
    errors: list[BaseException] = []
    cleanup_end = time.perf_counter() + cleanup_ms / 1000
    stop_reader.set()
    try:
        if child.poll() is None:
            child.terminate()
        try:
            grace_wait = min(grace_ms / 1000, max(0.0, cleanup_end - time.perf_counter()))
            child.wait(timeout=grace_wait)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=max(0.0, cleanup_end - time.perf_counter()))
    except BaseException as exc:
        errors.append(exc)
        try:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=max(0.0, cleanup_end - time.perf_counter()))
        except BaseException as nested:
            errors.append(nested)
    for reader in readers:
        try:
            reader.join(timeout=max(0.0, cleanup_end - time.perf_counter()))
            if reader.is_alive():
                errors.append(RuntimeError(f"reader {reader.name} exceeded cleanup deadline"))
        except BaseException as exc:
            errors.append(exc)
    for stream in (child.stdout, child.stderr):
        if stream is not None:
            try:
                stream.close()
            except BaseException as exc:
                errors.append(exc)
    return errors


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
