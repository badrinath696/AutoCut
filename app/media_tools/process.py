"""Validated, bounded subprocess execution for media-tool adapters."""

from __future__ import annotations

import io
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

from .models import IncrementalProcessResult, ProcessResult
from .resources import (
    ResourceBudgetTracker,
    ResourceDimension,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)

MAX_STDOUT_BYTES = 16 * 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024
_READ_CHUNK_BYTES = 64 * 1024
_POLL_INTERVAL_SECONDS = 0.05
_TERMINATE_GRACE_SECONDS = 0.5
# One shared post-exit/cleanup budget: grace plus bounded reap and drain time.
_CLEANUP_DEADLINE_SECONDS = 1.0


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
    started = time.monotonic()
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
    reader_errors: list[BaseException] = []
    lock = threading.Lock()
    readers: list[threading.Thread] = []

    def collect(stream: io.BufferedReader, buffer: bytearray, limit: int, *, tail: bool) -> None:
        try:
            while True:
                chunk = stream.read1(_READ_CHUNK_BYTES)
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
        finally:
            try:
                stream.close()
            except BaseException as exc:
                reader_errors.append(exc)

    did_timeout = False
    drain_incomplete = False
    cleanup_deadline: float | None = None
    cleanup_attempted = False
    cleanup_diagnostics: list[BaseException] = []
    try:
        stdout_stream = child.stdout
        stderr_stream = child.stderr
        assert isinstance(stdout_stream, io.BufferedReader)
        assert isinstance(stderr_stream, io.BufferedReader)
        readers.extend(
            [
                threading.Thread(
                    target=collect,
                    args=(stdout_stream, stdout_buffer, MAX_STDOUT_BYTES),
                    kwargs={"tail": False},
                    daemon=True,
                ),
                threading.Thread(
                    target=collect,
                    args=(stderr_stream, stderr_buffer, MAX_STDERR_BYTES),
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
                cleanup_deadline = time.monotonic() + _CLEANUP_DEADLINE_SECONDS
                break
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    did_timeout = True
                    _kill_process(child)
                    cleanup_deadline = time.monotonic() + _CLEANUP_DEADLINE_SECONDS
                    break
                wait_for = min(_POLL_INTERVAL_SECONDS, remaining)
            else:
                wait_for = _POLL_INTERVAL_SECONDS
            try:
                child.wait(timeout=wait_for)
            except subprocess.TimeoutExpired:
                continue

        if cleanup_deadline is None:
            cleanup_deadline = time.monotonic() + _CLEANUP_DEADLINE_SECONDS
        cleanup_attempted = True
        if child.poll() is None:
            try:
                child.wait(timeout=max(0.0, cleanup_deadline - time.monotonic()))
            except subprocess.TimeoutExpired as exc:
                cleanup_diagnostics.append(RuntimeError(f"child was not reaped before cleanup deadline: {exc}"))
        for reader in readers:
            if reader.ident is not None:
                try:
                    reader.join(timeout=max(0.0, cleanup_deadline - time.monotonic()))
                except BaseException as exc:
                    cleanup_diagnostics.append(exc)
        alive = [reader.name for reader in readers if reader.is_alive()]
        if alive:
            drain_incomplete = True
            cleanup_diagnostics.append(RuntimeError("Output collection incomplete; readers remain active: " + ", ".join(alive)))
    except BaseException as original_error:
        cleanup_errors: list[BaseException] = []
        if not cleanup_attempted:
            cleanup_attempted = True
            try:
                if cleanup_deadline is None:
                    cleanup_errors = _cleanup_interrupted_child(child, readers)
                else:
                    cleanup_errors = _cleanup_interrupted_child(
                        child, readers, deadline=cleanup_deadline
                    )
            except BaseException as cleanup_failure:
                cleanup_errors = [cleanup_failure]
            cleanup_errors.extend(reader_errors)
        for cleanup_diagnostic in cleanup_errors:
            try:
                original_error.add_note(f"Subprocess cleanup also failed: {cleanup_diagnostic!r}")
            except BaseException:
                pass
        raise

    with lock:
        stdout = bytes(stdout_buffer).decode("utf-8", errors="replace")
        stderr_bytes = bytes(stderr_buffer)
    stderr = _decode_stderr(stderr_bytes, truncated=stderr_truncated.is_set())
    primary_error: MediaToolError | None = None
    if output_exceeded.is_set():
        primary_error = MediaToolError(
            MediaToolErrorCategory.OUTPUT_LIMIT,
            f"Process stdout exceeded the {MAX_STDOUT_BYTES}-byte limit",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    elif did_timeout:
        primary_error = MediaToolError(
            MediaToolErrorCategory.TIMEOUT,
            f"Process timed out after {timeout_seconds} seconds: {command[0]}",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
            timeout_seconds=timeout_seconds,
        )
    elif reader_errors:
        primary_error = MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            f"Could not collect process output: {reader_errors[0]}",
            command=command,
            exit_code=child.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    elif drain_incomplete:
        primary_error = MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            "Output collection incomplete after process exit",
            command=command, exit_code=child.returncode, stdout=stdout, stderr=stderr,
        )
    if primary_error is not None:
        for diagnostic in cleanup_diagnostics:
            try:
                primary_error.add_note(f"Subprocess cleanup also failed: {diagnostic!r}")
            except BaseException:
                pass
        raise primary_error

    return ProcessResult(
        command=command,
        exit_code=child.returncode,
        stdout=stdout,
        stderr=stderr,
        duration_seconds=time.monotonic() - started,
    )


def run_process_incremental(
    args: Sequence[str | os.PathLike[str]],
    consumer: Callable[[bytes], None],
    *,
    resource_tracker: ResourceBudgetTracker,
    cancel_event: threading.Event | None = None,
    finalize_consumer: Callable[[], None] | None = None,
    deadline_monotonic: float | None = None,
    deadline_check: Callable[[], None] | None = None,
    failure_cleanup_deadline: Callable[[], float] | None = None,
    cwd: str | Path | None = None,
    hide_console: bool = False,
    rendering: bool = False,
    ffmpeg_evidence: bool = False,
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
    started = time.monotonic()
    if deadline_monotonic is not None and not math.isfinite(deadline_monotonic):
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, "Invalid deadline", command=command)
    if rendering and ffmpeg_evidence:
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, "Conflicting output accounting")
    budget = resource_tracker.budget
    ffmpeg_process = rendering or ffmpeg_evidence
    process_dimension = ResourceDimension.FFMPEG_PROCESS_MS if ffmpeg_process else ResourceDimension.FFPROBE_PROCESS_MS
    if ffmpeg_process:
        required: tuple[ResourceDimension, ...] = (
            process_dimension, ResourceDimension.TERMINATION_GRACE_MS,
            ResourceDimension.CLEANUP_DEADLINE_MS,
        )
        if ffmpeg_evidence:
            required += (ResourceDimension.EVIDENCE_BYTES,)
        for dimension in required:
            if budget.maximum_for(dimension) is None:
                raise ResourceNotBudgetedError(dimension)
    try:
        timeout_ms = budget.maximum_for(process_dimension)
        grace_ms = budget.maximum_for(ResourceDimension.TERMINATION_GRACE_MS)
        cleanup_ms = budget.maximum_for(ResourceDimension.CLEANUP_DEADLINE_MS)
        # Force required dimensions to be present before starting an external process.
        if timeout_ms is None or grace_ms is None or cleanup_ms is None or (not rendering and budget.maximum_for(ResourceDimension.EVIDENCE_BYTES) is None):
            raise ValueError("incremental process requires evidence, process, termination, and cleanup budgets")
    except (AttributeError, TypeError, ValueError) as exc:
        raise MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, str(exc), command=command) from exc
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if hide_console and sys.platform == "win32" else 0
    # Allocate cleanup state before creating the child so setup failures cannot
    # leave a process without the state needed to stop its readers.
    chunks: queue.Queue[bytes | None] = queue.Queue(maxsize=1)
    stop_reader = threading.Event()
    stderr_buffer = bytearray()
    stderr_truncated = threading.Event()
    reader_errors: list[BaseException] = []
    stderr_lock = threading.Lock()
    readers: list[threading.Thread] = []
    if deadline_check is not None:
        deadline_check()
    if cancel_event is not None and cancel_event.is_set():
        raise MediaToolError(MediaToolErrorCategory.CANCELLED, "Process was cancelled", command=command)
    if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
        raise MediaToolError(MediaToolErrorCategory.TIMEOUT, "Shared job deadline exceeded", command=command)
    if ffmpeg_process and time.monotonic() >= started + timeout_ms / 1000:
        try:
            resource_tracker.check_value(process_dimension, math.ceil((time.monotonic() - started) * 1000))
        except ResourceLimitExceededError as exc:
            raise MediaToolError(MediaToolErrorCategory.TIMEOUT, "Render deadline expired before start",
                                 command=command, timeout_seconds=timeout_ms / 1000) from exc
        raise MediaToolError(MediaToolErrorCategory.TIMEOUT, "Render deadline expired before start",
                             command=command, timeout_seconds=timeout_ms / 1000)
    try:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, shell=False, cwd=cwd, creationflags=flags)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise MediaToolError(MediaToolErrorCategory.TOOL_UNAVAILABLE,
                             f"Could not execute {command[0]}: {exc}", command=command) from exc

    deadline = started + timeout_ms / 1000
    if deadline_monotonic is not None:
        deadline = min(deadline, deadline_monotonic)
    cleanup_deadline: float | None = None
    cleanup_attempted = False
    stdout_bytes = 0
    eof = False
    finalized = False
    stdout_stream = child.stdout
    stderr_stream = child.stderr
    def read_stdout(stream: io.BufferedReader) -> None:
        try:
            while not stop_reader.is_set():
                # BufferedReader.read() may wait to fill the requested size.
                # read1() performs at most one underlying pipe read and returns
                # the currently available bytes, capped at 64 KiB.
                data = stream.read1(_READ_CHUNK_BYTES)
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
            try:
                stream.close()
            except BaseException as exc:
                reader_errors.append(exc)

    def read_stderr(stream: io.BufferedReader) -> None:
        try:
            while True:
                data = stream.read(_READ_CHUNK_BYTES)
                if not data:
                    break
                with stderr_lock:
                    stderr_buffer.extend(data)
                    if len(stderr_buffer) > MAX_STDERR_BYTES:
                        del stderr_buffer[:len(stderr_buffer) - MAX_STDERR_BYTES]
                        stderr_truncated.set()
        except OSError as exc:
            reader_errors.append(exc)
        finally:
            try:
                stream.close()
            except BaseException as exc:
                reader_errors.append(exc)

    try:
        assert isinstance(stdout_stream, io.BufferedReader)
        assert isinstance(stderr_stream, io.BufferedReader)
        readers.append(threading.Thread(target=read_stdout, args=(stdout_stream,),
                                        name="media-stdout", daemon=True))
        readers.append(threading.Thread(target=read_stderr, args=(stderr_stream,),
                                        name="media-stderr", daemon=True))
        for reader in readers:
            reader.start()
    except BaseException as startup_error:
        cleanup_deadline = time.monotonic() + cleanup_ms / 1000
        cleanup_attempted = True
        try:
            if failure_cleanup_deadline is not None:
                cleanup_deadline = min(cleanup_deadline, failure_cleanup_deadline())
            startup_cleanup_errors = _cleanup_incremental(
                child, readers, chunks, stop_reader,
                grace_ms=grace_ms, cleanup_ms=cleanup_ms,
                deadline=cleanup_deadline,
            )
        except BaseException as startup_cleanup_failure:
            startup_cleanup_errors = [startup_cleanup_failure]
        startup_cleanup_errors.extend(reader_errors)
        for startup_cleanup_diagnostic in startup_cleanup_errors:
            try:
                detail = (
                    type(startup_cleanup_diagnostic).__name__
                    if failure_cleanup_deadline is not None else repr(startup_cleanup_diagnostic)
                )
                startup_error.add_note(f"Subprocess cleanup also failed: {detail}")
            except BaseException:
                pass
        raise

    try:
        def check_completion() -> None:
            if deadline_check is not None:
                deadline_check()
            if cancel_event is not None and cancel_event.is_set():
                raise MediaToolError(MediaToolErrorCategory.CANCELLED, "Process was cancelled", command=command)
            if time.monotonic() >= deadline:
                message = "Shared job deadline exceeded" if deadline_monotonic is not None and deadline == deadline_monotonic else "Process deadline exceeded"
                if ffmpeg_process and deadline == started + timeout_ms / 1000:
                    try:
                        resource_tracker.check_value(process_dimension, math.ceil((time.monotonic() - started) * 1000))
                    except ResourceLimitExceededError as exc:
                        raise MediaToolError(MediaToolErrorCategory.TIMEOUT, message, command=command,
                                             timeout_seconds=timeout_ms / 1000) from exc
                raise MediaToolError(MediaToolErrorCategory.TIMEOUT, message, command=command,
                                     timeout_seconds=timeout_ms / 1000)

        while not eof:
            check_completion()
            if cancel_event is not None and cancel_event.is_set():
                raise MediaToolError(MediaToolErrorCategory.CANCELLED, "Process was cancelled", command=command)
            remaining = deadline - time.monotonic()
            elapsed_ms = int((time.monotonic() - started) * 1000)
            try:
                resource_tracker.check_value(process_dimension, elapsed_ms)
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
            if ffmpeg_process:
                check_completion()
            try:
                if not rendering:
                    resource_tracker.consume(ResourceDimension.EVIDENCE_BYTES, len(chunk))
            except ResourceLimitExceededError as exc:
                raise MediaToolError(MediaToolErrorCategory.OUTPUT_LIMIT, str(exc), command=command) from exc
            stdout_bytes += len(chunk)
            consumer(chunk)
        while True:
            check_completion()
            try:
                child.wait(timeout=min(_POLL_INTERVAL_SECONDS, max(0.001, deadline - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                continue
        check_completion()
        try:
            resource_tracker.check_value(process_dimension,
                                         int((time.monotonic() - started) * 1000))
        except ResourceLimitExceededError as exc:
            raise MediaToolError(MediaToolErrorCategory.TIMEOUT, str(exc), command=command,
                                 timeout_seconds=timeout_ms / 1000) from exc
        cleanup_deadline = time.monotonic() + cleanup_ms / 1000
        cleanup_attempted = True
        for reader in readers:
            check_completion()
            reader.join(timeout=max(0.0, min(cleanup_deadline, deadline) - time.monotonic()))
        check_completion()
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
        check_completion()
        finalized = True
    except BaseException as exc:
        cleanup_errors: list[BaseException] = []
        if not cleanup_attempted:
            if cleanup_deadline is None:
                cleanup_deadline = time.monotonic() + cleanup_ms / 1000
            cleanup_attempted = True
            if failure_cleanup_deadline is not None:
                cleanup_deadline = min(cleanup_deadline, failure_cleanup_deadline())
            cleanup_errors = _cleanup_incremental(
                child, readers, chunks, stop_reader,
                grace_ms=grace_ms, cleanup_ms=cleanup_ms,
                deadline=cleanup_deadline,
            )
        for cleanup_diagnostic in cleanup_errors:
            try:
                detail = (
                    type(cleanup_diagnostic).__name__
                    if failure_cleanup_deadline is not None else repr(cleanup_diagnostic)
                )
                exc.add_note(f"Subprocess cleanup also failed: {detail}")
            except BaseException:
                pass
        raise
    finally:
        stop_reader.set()
        # Started readers own and close their streams. Unstarted streams are
        # closed by the cleanup path; never close a stream under a blocked read.
    return IncrementalProcessResult(command=command, exit_code=child.returncode or 0,
                                    stdout_bytes=stdout_bytes,
                                    stderr=_decode_stderr(bytes(stderr_buffer), truncated=stderr_truncated.is_set()),
                                    duration_seconds=time.monotonic() - started,
                                    stdout_eof=eof, consumer_finalized=finalized)


def _cleanup_incremental(child: subprocess.Popen[bytes], readers: list[threading.Thread],
                         chunks: queue.Queue[bytes | None], stop_reader: threading.Event,
                         *, grace_ms: int, cleanup_ms: int,
                         deadline: float | None = None) -> list[BaseException]:
    """Terminate, reap, and join drainers within injected cleanup bounds."""
    errors: list[BaseException] = []
    if deadline is None:
        deadline = time.monotonic() + cleanup_ms / 1000
    stop_reader.set()
    try:
        child_running = child.poll() is None
    except BaseException as exc:
        errors.append(exc)
        child_running = True
    if child_running:
        try:
            child.terminate()
        except BaseException as exc:
            errors.append(exc)
        try:
            grace_wait = min(grace_ms / 1000, max(0.0, deadline - time.monotonic()))
            child.wait(timeout=grace_wait)
        except subprocess.TimeoutExpired:
            try:
                if child.poll() is None:
                    child.kill()
            except BaseException as exc:
                errors.append(exc)
            try:
                child.wait(timeout=max(0.0, deadline - time.monotonic()))
            except BaseException as exc:
                errors.append(exc)
        except BaseException as exc:
            errors.append(exc)
            try:
                if child.poll() is None:
                    child.kill()
            except BaseException as kill_error:
                errors.append(kill_error)
            try:
                child.wait(timeout=max(0.0, deadline - time.monotonic()))
            except BaseException as wait_error:
                errors.append(wait_error)
    for reader in readers:
        if reader.ident is None:
            continue
        try:
            reader.join(timeout=max(0.0, deadline - time.monotonic()))
            if reader.is_alive():
                errors.append(RuntimeError(f"reader {reader.name} exceeded cleanup deadline"))
        except BaseException as exc:
            errors.append(exc)
    errors.extend(_close_unstarted_streams(child, readers))
    return errors


def _close_unstarted_streams(
    child: subprocess.Popen[bytes], readers: list[threading.Thread]
) -> list[BaseException]:
    """Close only streams whose corresponding reader never acquired ownership."""
    errors: list[BaseException] = []
    for index, stream in enumerate((child.stdout, child.stderr)):
        if stream is None or (index < len(readers) and readers[index].ident is not None):
            continue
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
    child: subprocess.Popen[bytes], readers: list[threading.Thread],
    *, deadline: float | None = None,
) -> list[BaseException]:
    """Bound termination, reaping, and reader joins with one shared deadline."""
    errors: list[BaseException] = []
    if deadline is None:
        deadline = time.monotonic() + _CLEANUP_DEADLINE_SECONDS
    try:
        if child.poll() is None:
            child.terminate()
    except BaseException as exc:
        errors.append(exc)
    try:
        grace = min(_TERMINATE_GRACE_SECONDS, max(0.0, deadline - time.monotonic()))
        child.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        try:
            if child.poll() is None:
                child.kill()
        except BaseException as exc:
            errors.append(exc)
    except BaseException as exc:
        errors.append(exc)
        try:
            if child.poll() is None:
                child.kill()
        except BaseException as kill_error:
            errors.append(kill_error)
    try:
        if child.poll() is None:
            child.wait(timeout=max(0.0, deadline - time.monotonic()))
    except BaseException as exc:
        errors.append(exc)
    for reader in readers:
        if reader.ident is None:
            continue
        try:
            reader.join(timeout=max(0.0, deadline - time.monotonic()))
            if reader.is_alive():
                errors.append(RuntimeError(f"reader {reader.name} exceeded cleanup deadline"))
        except BaseException as exc:
            errors.append(exc)
    errors.extend(_close_unstarted_streams(child, readers))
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
