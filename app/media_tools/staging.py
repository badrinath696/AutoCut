"""Private, job-owned source copies for the internal concatenation lifecycle.

The session proves equality with bytes observed during copying. It does not
lock the original. Deadlines are checked around bounded operations, but do
not interrupt a blocked kernel call. Same-user processes and privileged
actors are outside the isolation guarantee.
"""

from __future__ import annotations

import ctypes as ct
import errno
import hashlib
import os
import re
import stat
import struct
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from threading import Event
from typing import BinaryIO, NoReturn

from .process import MediaToolError
from .process import MediaToolErrorCategory as Category
from .resources import (
    ResourceBudgetTracker,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)
from .resources import ResourceDimension as Dimension

_IS_WINDOWS = os.name == "nt"
_REQUIRED = (
    Dimension.SOURCE_CLIP_COUNT,
    Dimension.STAGED_SOURCE_BYTES,
    Dimension.AGGREGATE_STAGED_SOURCE_BYTES,
    Dimension.TEMPORARY_DISK_BYTES,
    Dimension.JOB_WALL_MS,
    Dimension.CLEANUP_DEADLINE_MS,
)
_NS_PER_MS = 1_000_000
_MAX_CHUNK_BYTES = 1024 * 1024


class StagingDiskFullError(MediaToolError):
    """The staging volume lacks physical space."""


@dataclass(frozen=True, slots=True)
class _StagedSource:
    path: Path
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class _Source:
    path: Path
    identity: tuple[int, int]
    size: int


@dataclass(slots=True)
class _OwnedFile:
    path: Path
    identity: tuple[int, int]
    handle: _WindowsFile | None
    attempted: int = 0
    confirmed: int = 0
    close_uncertain: bool = False
    role: str = "source"


def _identity(info: os.stat_result) -> tuple[int, int]:
    if not info.st_ino:
        raise ValueError("filesystem did not report a file identity")
    return info.st_dev, info.st_ino


def _path(value: str | os.PathLike[str]) -> Path:
    name = os.fspath(value)
    if not isinstance(name, str) or not name or "\0" in name:
        raise ValueError("expected a nonempty text path")
    absolute = os.path.abspath(name)
    if _IS_WINDOWS and (absolute.startswith(("\\\\.\\", "\\\\?\\")) or os.path.isreserved(absolute)):
        raise ValueError("device, reserved or alternate-stream paths are unsupported")
    return Path(absolute)


class StagingSession:
    """One use, with media paths valid only inside the successful context.

    started_ns describes the enclosing job's monotonic start. The live
    temporary byte count includes the enclosing job's existing allocations.
    The caller must keep those allocations stable during staging and use
    the same monotonic clock and resource tracker for the enclosing job.
    """

    def __init__(
        self,
        sources: Sequence[str | os.PathLike[str]],
        destination: str | os.PathLike[str],
        *,
        root: str | os.PathLike[str],
        tracker: ResourceBudgetTracker,
        cancellation: Event | None = None,
        started_ns: int | None = None,
        live_temporary_bytes: int = 0,
        chunk_bytes: int = _MAX_CHUNK_BYTES,
        clock_ns: Callable[[], int] = time.monotonic_ns,
        cleanup_started_ns: Callable[[], int] | None = None,
    ) -> None:
        self._sources = sources
        self._destination = destination
        self._root_input = root
        self._tracker = tracker
        self._cancel = cancellation
        self._clock = clock_ns
        self._cleanup_started_ns = cleanup_started_ns
        self._started = started_ns
        self._live = live_temporary_bytes
        self._chunk = chunk_bytes
        self._limits: dict[Dimension, int] = {}
        self._used = False
        self._root_handles: list[int] = []
        self._job: tuple[Path, tuple[int, int]] | None = None
        self._files: list[_OwnedFile] = []
        self._ops: _WindowsOperations | None = None
        self._destination_parent: tuple[int, int] | None = None

    def __enter__(self) -> tuple[_StagedSource, ...]:
        if self._used:
            raise MediaToolError(Category.INVALID_ARGUMENT, "staging session is single-use")
        self._used = True
        try:
            return self._stage()
        except BaseException as primary:
            self._cleanup(primary)
            raise

    def __exit__(self, _type, exception, _traceback) -> None:
        self._cleanup(exception)

    def _configure(self) -> None:
        if (
            not isinstance(self._tracker, ResourceBudgetTracker)
            or type(self._chunk) is not int
            or not 0 < self._chunk <= _MAX_CHUNK_BYTES
            or type(self._live) is not int
            or self._live < 0
            or not isinstance(self._sources, Sequence)
            or isinstance(self._sources, (str, bytes, os.PathLike))
        ):
            raise MediaToolError(Category.INVALID_ARGUMENT, "invalid staging configuration")
        now = self._clock()
        self._started = now if self._started is None else self._started
        if type(self._started) is not int or not 0 <= self._started <= now:
            raise MediaToolError(Category.INVALID_ARGUMENT, "invalid monotonic job start")
        for dimension in _REQUIRED:
            maximum = self._tracker.budget.maximum_for(dimension)
            if maximum is None:
                cause = ResourceNotBudgetedError(dimension)
                raise MediaToolError(Category.INVALID_ARGUMENT, str(cause)) from cause
            if type(maximum) is not int or maximum <= 0:
                raise MediaToolError(Category.INVALID_ARGUMENT, f"malformed limit for {dimension.value}")
            self._limits[dimension] = maximum

    def _check_time(self, dimension: Dimension, started: int) -> None:
        elapsed = max(0, self._clock() - started)
        try:
            self._tracker.check_value(dimension, elapsed // _NS_PER_MS)
        except ResourceLimitExceededError as error:
            raise MediaToolError(Category.TIMEOUT, str(error)) from error
        if elapsed >= self._limits[dimension] * _NS_PER_MS:
            raise MediaToolError(Category.TIMEOUT, f"{dimension.value} deadline expired")

    def _check(self) -> None:
        if self._cancel is not None and self._cancel.is_set():
            raise MediaToolError(Category.CANCELLED, "source staging cancelled")
        assert self._started is not None
        self._check_time(Dimension.JOB_WALL_MS, self._started)

    def _stage(self) -> tuple[_StagedSource, ...]:
        self._configure()
        self._check()
        try:
            count = len(self._sources)
        except TypeError as error:
            raise MediaToolError(Category.INVALID_ARGUMENT, "expected ordered sources") from error
        if count < 2:
            raise MediaToolError(Category.INVALID_ARGUMENT, "at least two sources are required")
        self._ops = _native_operations()
        try:
            root_input = _path(self._root_input)
        except (OSError, ValueError, TypeError) as error:
            raise MediaToolError(Category.INVALID_ARGUMENT, "invalid staging root") from error
        try:
            self._tracker.consume(Dimension.SOURCE_CLIP_COUNT, count)
        except ResourceLimitExceededError as error:
            raise MediaToolError(Category.INVALID_ARGUMENT, str(error)) from error
        try:
            # Snapshot only after the count has been accepted. Limit reads
            # to the charged count even for a malformed Sequence.
            try:
                sources_requested = tuple(self._sources[index] for index in range(count))
            except (IndexError, KeyError, TypeError) as error:
                raise MediaToolError(Category.INVALID_ARGUMENT, "invalid ordered source sequence") from error
            if len(self._sources) != count:
                raise MediaToolError(Category.INVALID_ARGUMENT, "source sequence changed")
            sources = self._validate_paths(sources_requested)
            self._check()
            root = self._ops.verify_root(root_input, self._root_handles.append)
            self._check()
            capacity = self._ops.available(root)
            self._check()
            if capacity < sum(source.size for source in sources):
                raise StagingDiskFullError(Category.PROCESS_FAILED, "insufficient staging volume space")
            self._charge(0, 0)
            self._check()
            self._job = self._ops.create_job(root)
            self._check()
            verified = tuple(self._copy(index, source) for index, source in enumerate(sources))
            self._ops.check_directory(*self._job)
            for owned in self._files:
                self._check()
                assert owned.handle is not None
                self._ops.verify_file(owned.handle, owned.identity)
            self._check()
            return verified
        except OSError as error:
            if error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (39, 112):
                raise StagingDiskFullError(Category.PROCESS_FAILED, "staging volume is full") from error
            raise MediaToolError(Category.PROCESS_FAILED, "staging filesystem operation failed") from error

    def _validate_paths(self, values: Sequence[str | os.PathLike[str]]) -> list[_Source]:
        try:
            destination = _path(self._destination)
            parent = destination.parent.resolve(strict=True)
            parent_stat = parent.stat()
            if not stat.S_ISDIR(parent_stat.st_mode):
                raise ValueError("destination parent is not a directory")
            parent_id = _identity(parent_stat)
            try:
                destination.lstat()
            except FileNotFoundError:
                pass
            else:
                raise ValueError("destination entry already exists")
            self._destination_parent = parent_id
        except (OSError, TypeError, ValueError) as error:
            raise MediaToolError(Category.INVALID_ARGUMENT, "invalid staging destination") from error
        sources = []
        for value in values:
            self._check()
            try:
                entry = _path(value)
                try:
                    entry.lstat()
                except FileNotFoundError as error:
                    raise MediaToolError(Category.MEDIA_NOT_FOUND, "source entry is absent") from error
                resolved = entry.resolve(strict=True)
                info = resolved.stat()
                if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
                    raise ValueError("source must be a nonempty regular file")
                if (
                    _identity(resolved.parent.stat()) == parent_id
                    and os.path.normcase(resolved.name) == os.path.normcase(destination.name)
                ):
                    raise ValueError("source and destination alias via parent")
                source = _Source(resolved, _identity(info), info.st_size)
                with self._open_source(source):
                    self._check()
                sources.append(source)
            except (OSError, TypeError, ValueError) as error:
                raise MediaToolError(Category.INVALID_ARGUMENT, "invalid source or uncertain identity") from error
            self._check()
        return sources

    def _charge(self, prospective_file: int, amount: int) -> None:
        tracker = self._tracker
        try:
            next_live = self._live + amount
            if next_live > self._limits[Dimension.TEMPORARY_DISK_BYTES]:
                tracker.observe_peak(Dimension.TEMPORARY_DISK_BYTES, next_live)
            if prospective_file > self._limits[Dimension.STAGED_SOURCE_BYTES]:
                tracker.check_value(Dimension.STAGED_SOURCE_BYTES, prospective_file)
            tracker.consume(Dimension.AGGREGATE_STAGED_SOURCE_BYTES, amount)
            tracker.check_value(Dimension.STAGED_SOURCE_BYTES, prospective_file)
            tracker.observe_peak(Dimension.TEMPORARY_DISK_BYTES, next_live)
        except ResourceLimitExceededError as error:
            raise MediaToolError(Category.OUTPUT_LIMIT, str(error)) from error
        self._live += amount

    def _open_source(self, source: _Source) -> BinaryIO:
        try:
            current = source.path.stat()
            if not stat.S_ISREG(current.st_mode) or _identity(current) != source.identity:
                raise ValueError("source identity changed")
            stream = source.path.open("rb", buffering=0)
        except FileNotFoundError as error:
            raise MediaToolError(Category.MEDIA_NOT_FOUND, "source disappeared before copy") from error
        except (OSError, ValueError) as error:
            raise MediaToolError(Category.INVALID_ARGUMENT, "source could not be opened safely") from error
        try:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode) or _identity(info) != source.identity
                or info.st_size <= 0
            ):
                raise ValueError("opened source identity or size changed")
        except (OSError, ValueError) as error:
            primary = MediaToolError(Category.INVALID_ARGUMENT, "invalid opened source")
            try:
                stream.close()
            except OSError as close_error:
                primary.add_note(f"source handle close failed: {close_error}")
            raise primary from error
        return stream

    def _copy(self, index: int, source: _Source) -> _StagedSource:
        assert self._ops is not None and self._job is not None
        ops = self._ops
        job, job_id = self._job
        self._check()
        ops.check_directory(job, job_id)
        self._check()
        digest = hashlib.sha256()
        path = job / f"{index:08x}.media"
        source_stream = self._open_source(source)
        primary = None
        try:
            self._check()
            writer, key = ops.create_file(path)
            owned = _OwnedFile(path, key, writer)
            self._files.append(owned)
            ops.verify_file(writer, key)
            self._check()
            while chunk := source_stream.read(self._chunk):
                self._check()
                self._charge(owned.attempted + len(chunk), len(chunk))
                owned.attempted += len(chunk)
                written = writer.write(chunk)
                if written is not None and 0 < written <= len(chunk):
                    owned.confirmed += written
                if written != len(chunk):
                    raise MediaToolError(Category.PROCESS_FAILED, "short staged file write")
                digest.update(chunk)
                self._check()
            self._check()
            if not owned.confirmed:
                raise MediaToolError(Category.INVALID_ARGUMENT, "source became empty")
            try:
                ops.close(writer)
            except (OSError, MediaToolError):
                owned.close_uncertain = True
                raise
            owned.handle = None
            handle = ops.protect(path)
            owned.handle = handle
            self._check()
            ops.verify_file(handle, key)
            protected = hashlib.sha256()
            while True:
                self._check()
                chunk = handle.read(self._chunk)
                self._check()
                if not chunk:
                    break
                protected.update(chunk)
            if protected.digest() != digest.digest():
                raise MediaToolError(Category.INVALID_OUTPUT, "protected staging digest differs")
            self._check()
        except BaseException as error:
            primary = error
            raise
        finally:
            try:
                source_stream.close()
            except OSError as error:
                if primary is None:
                    raise
                primary.add_note(f"source handle close failed: {error}")
        return _StagedSource(path, digest.hexdigest(), owned.confirmed)

    def _create_render_output(self) -> _OwnedFile:
        """Allocate one destination-volume output inside the pinned private job."""
        self._check()
        if self._ops is None or self._job is None:
            raise MediaToolError(Category.INVALID_ARGUMENT, "No live staging directory")
        job, key = self._job
        destination = _path(self._destination)
        try:
            self._ops.check_directory(job, key)
            try:
                destination.lstat()
            except FileNotFoundError:
                pass
            else:
                raise MediaToolError(Category.INVALID_ARGUMENT, "Final destination already exists")
            if not self._ops.same_volume(job, destination.parent):
                raise MediaToolError(Category.INVALID_ARGUMENT, "Different or redirected output volume")
            path = job / f"render-{uuid.uuid4().hex}.nut"
            handle, identity = self._ops.create_file(path)
            owned = _OwnedFile(path, identity, handle, role="render")
            self._files.append(owned)
            self._ops.verify_file(handle, identity)
        except OSError as error:
            if error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (39, 112):
                raise StagingDiskFullError(Category.PROCESS_FAILED, "Render output volume is full") from error
            raise MediaToolError(Category.PROCESS_FAILED, "Render output allocation failed") from error
        return owned

    def _publication_destination(self) -> Path:
        self._check()
        assert self._ops is not None and self._job is not None
        destination = _path(self._destination)
        job, key = self._job
        parent = destination.parent
        self._ops.check_directory(job, key)
        if (_identity(parent.lstat()) != self._destination_parent
                or not self._ops.same_volume(job, parent)):
            raise MediaToolError(Category.INVALID_ARGUMENT, "Publication parent changed or is unsafe")
        try:
            destination.lstat()
        except FileNotFoundError:
            return destination
        raise MediaToolError(Category.INVALID_ARGUMENT, "Publication destination exists")

    def _release_protection(self, owned: _OwnedFile) -> None:
        assert self._ops is not None
        if owned.handle is None or owned.close_uncertain:
            raise MediaToolError(Category.PROCESS_FAILED, "Required protection is uncertain")
        try:
            self._ops.close(owned.handle)
        except OSError:
            owned.close_uncertain = True
            raise
        owned.handle = None

    def _remove_sources_before_publication(self) -> None:
        assert self._ops is not None and self._job is not None
        started = self._clock() if self._cleanup_started_ns is None else self._cleanup_started_ns()
        self._ops.check_directory(*self._job)
        for owned in self._files.copy():
            if owned.role != "source":
                continue
            self._check()
            self._check_time(Dimension.CLEANUP_DEADLINE_MS, started)
            self._release_protection(owned)
            self._check_time(Dimension.CLEANUP_DEADLINE_MS, started)
            self._ops.remove(owned.path, owned.identity)
            self._files.remove(owned)
            self._live -= owned.confirmed
        self._check_time(Dimension.CLEANUP_DEADLINE_MS, started)

    def _seal_render_output(self, owned: _OwnedFile, expected: int) -> None:
        self._check()
        assert self._ops is not None and owned.handle is not None
        self._ops.verify_file(owned.handle, owned.identity)
        if self._ops.size(owned.handle) != expected:
            raise MediaToolError(Category.INVALID_OUTPUT, "Render output length differs from its ledger")
        try:
            self._ops.close(owned.handle)
        except OSError:
            owned.close_uncertain = True
            raise
        owned.handle = None
        owned.handle = self._ops.protect(owned.path)
        self._ops.verify_file(owned.handle, owned.identity)
        if self._ops.size(owned.handle) != expected:
            raise MediaToolError(Category.INVALID_OUTPUT, "Protected render output size changed")
        self._check()

    def _cleanup(self, primary: BaseException | None) -> None:
        if self._ops is None or not (self._files or self._job or self._root_handles):
            return
        ops = self._ops
        started = self._clock() if self._cleanup_started_ns is None else self._cleanup_started_ns()
        problems: list[BaseException] = []
        uncertain = False

        def deadline() -> None:
            self._check_time(Dimension.CLEANUP_DEADLINE_MS, started)

        def perform(action: Callable[[], None]) -> bool:
            try:
                deadline()
                action()
            # A cleanup error may be arbitrary and must never mask the primary.
            except Exception as error:  # noqa: BLE001
                if isinstance(error, MediaToolError) and error.category == Category.INVALID_ARGUMENT:
                    # A failed revalidation here concerns an already acquired
                    # staging object, not caller input.
                    problem = MediaToolError(Category.PROCESS_FAILED, "unsafe staging cleanup target")
                    problem.__cause__ = error
                    problems.append(problem)
                else:
                    problems.append(error)
                return False
            return True

        for owned in self._files:
            if owned.handle is not None:
                handle = owned.handle
                if owned.close_uncertain:
                    uncertain = True
                    problems.append(OSError(f"prior release is uncertain for {owned.path.name}"))
                elif perform(partial(ops.close, handle)):
                    owned.handle = None
                else:
                    owned.close_uncertain = True
                    uncertain = True
        remaining = list(self._files)
        if self._job is not None and (
            not uncertain or any(owned.role == "render" for owned in self._files)
        ):
            job, key = self._job
            if perform(lambda: ops.check_directory(job, key)):
                for owned in self._files:
                    if uncertain and (owned.role != "render" or owned.handle is not None or owned.close_uncertain):
                        continue
                    if perform(partial(ops.remove, owned.path, owned.identity)):
                        remaining.remove(owned)
                if (
                    not remaining
                    and perform(ops.release_job_pin)
                    and perform(lambda: ops.remove(job, key, directory=True))
                ):
                    self._job = None
        if self._job is not None:
            perform(ops.release_job_pin)
        self._files = remaining
        for root_handle in reversed(self._root_handles.copy()):
            if perform(partial(ops.close_root, root_handle)):
                self._root_handles.remove(root_handle)
        try:
            deadline()
        except MediaToolError as error:
            problems.append(error)
        if not problems:
            return
        first = problems[0]
        if primary is None:
            primary = first if isinstance(first, MediaToolError) else MediaToolError(
                Category.PROCESS_FAILED, "staging cleanup failed",
            )
            if primary is not first:
                primary.__cause__ = first
            raise_now = True
        else:
            raise_now = False
        for problem in problems[:8]:
            if problem is not primary:
                detail = type(problem).__name__ if self._cleanup_started_ns else str(problem)
                primary.add_note(f"secondary staging cleanup: {detail}"[:400])
        primary.add_note(
            f"staging remains: job={self._job is not None}, files={len(self._files)}, "
            f"handles={sum(item.handle is not None for item in self._files) + len(self._root_handles) + ops.pinned_job_count()}, "
            f"charged bytes={sum(item.attempted for item in self._files)}, "
            f"confirmed bytes={sum(item.confirmed for item in self._files)}"
        )
        if raise_now:
            raise primary


# Win32 APIs are bound only when the Windows backend is requested. Handles and
# pointers have pointer width even when access masks and lengths are DWORDs.
_DWORD = ct.c_uint32
_HANDLE = ct.c_void_p
_POINTER = ct.c_void_p
_BOOL = ct.c_int
_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_READ_CONTROL = 0x00020000
_DELETE = 0x00010000
_READ_ATTRIBUTES = 0x80
_SHARE_READ = 1
_SHARE_WRITE = 2
_OPEN_EXISTING = 3
_CREATE_NEW = 1
_BACKUP_SEMANTICS = 0x02000000
_OPEN_REPARSE_POINT = 0x00200000
_DIRECTORY = 0x10
_REPARSE = 0x400
_INVALID_HANDLE = _HANDLE(-1).value
# Privileged Windows component servicing identity. It is recognized only at
# the volume root, where Windows commonly makes it the filesystem owner.
_TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"


class _UnicodeString(ct.Structure):
    _fields_ = [("length", ct.c_ushort), ("maximum_length", ct.c_ushort), ("buffer", _POINTER)]


class _ObjectAttributes(ct.Structure):
    _fields_ = [
        ("length", _DWORD), ("root", _HANDLE), ("name", ct.POINTER(_UnicodeString)),
        ("attributes", _DWORD), ("descriptor", _POINTER), ("qos", _POINTER),
    ]


class _IoStatus(ct.Structure):
    _fields_ = [("status", _POINTER), ("information", ct.c_size_t)]


class _WindowsFile:
    def __init__(self, backend: _WindowsOperations, handle: int) -> None:
        self.backend = backend
        self.handle = handle

    def read(self, length: int) -> bytes:
        buffer = ct.create_string_buffer(length)
        read = _DWORD()
        if not self.backend.read_file(self.handle, buffer, length, ct.byref(read), None):
            raise ct.WinError(ct.get_last_error())
        return buffer.raw[:read.value]

    def write(self, data: bytes) -> int:
        written = _DWORD()
        if not self.backend.write_file(self.handle, data, len(data), ct.byref(written), None):
            raise ct.WinError(ct.get_last_error())
        return written.value


class _WindowsOperations:
    def __init__(self) -> None:
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        advapi = ct.WinDLL("advapi32", use_last_error=True)
        nt = ct.WinDLL("ntdll")

        def bind(library, name, result, *arguments):
            func = getattr(library, name)
            func.restype = result
            func.argtypes = arguments
            return func

        handle, number, ptr, text = _HANDLE, _DWORD, _POINTER, ct.c_wchar_p
        self.create = bind(kernel, "CreateFileW", handle, text, number, number, ptr, number, number, handle)
        self.close_handle = bind(kernel, "CloseHandle", _BOOL, handle)
        self.read_file = bind(kernel, "ReadFile", _BOOL, handle, ptr, number, ptr, ptr)
        self.write_file = bind(kernel, "WriteFile", _BOOL, handle, ptr, number, ptr, ptr)
        self.file_info = bind(kernel, "GetFileInformationByHandle", _BOOL, handle, ptr)
        self.final_path = bind(kernel, "GetFinalPathNameByHandleW", number, handle, text, number, number)
        self.drive_type = bind(kernel, "GetDriveTypeW", number, text)
        self.volume_info = bind(kernel, "GetVolumeInformationByHandleW", _BOOL, handle, text, number, ptr, ptr, ptr, text, number)
        self.free_space = bind(kernel, "GetDiskFreeSpaceExW", _BOOL, text, ptr, ptr, ptr)
        self.disposition = bind(kernel, "SetFileInformationByHandle", _BOOL, handle, ct.c_int, ptr, number)
        self.free = bind(kernel, "LocalFree", handle, handle)
        self.process = bind(kernel, "GetCurrentProcess", handle)
        self.thread = bind(kernel, "GetCurrentThread", handle)
        self.open_thread_token = bind(advapi, "OpenThreadToken", _BOOL, handle, number, _BOOL, ptr)
        self.open_token = bind(advapi, "OpenProcessToken", _BOOL, handle, number, ptr)
        self.token_info = bind(advapi, "GetTokenInformation", _BOOL, handle, ct.c_int, ptr, number, ptr)
        self.security = bind(advapi, "GetSecurityInfo", number, handle, ct.c_int, number, ptr, ptr, ptr, ptr, ptr)
        self.sid_text = bind(advapi, "ConvertSidToStringSidW", _BOOL, ptr, ptr)
        self.sid_valid = bind(advapi, "IsValidSid", _BOOL, ptr)
        self.sd_control = bind(advapi, "GetSecurityDescriptorControl", _BOOL, ptr, ptr, ptr)
        self.ace = bind(advapi, "GetAce", _BOOL, ptr, number, ptr)
        self.create_relative = bind(nt, "NtCreateFile", ct.c_int32, ptr, number, ptr, ptr, ptr, number, number, number, number, ptr, number)
        self.native_error = bind(nt, "RtlNtStatusToDosError", number, ct.c_int32)
        self._pins: list[tuple[Path, int, bool]] = []
        self._job_pin: tuple[Path, int] | None = None
        self._job_close_failed = False
        self._trusted = {self._user_sid(), "S-1-5-18", "S-1-5-32-544"}

    def _sid(self, value: int | None) -> str:
        if not value or not self.sid_valid(value):
            self._unsafe("invalid security identifier")
        result = ct.c_wchar_p()
        if not self.sid_text(value, ct.byref(result)):
            raise ct.WinError(ct.get_last_error())
        try:
            return str(result.value)
        finally:
            self.free(ct.cast(result, _POINTER))

    def _user_sid(self) -> str:
        token = _HANDLE()
        if not self.open_thread_token(self.thread(), 8, False, ct.byref(token)):
            error = ct.get_last_error()
            if error != 1008:  # ERROR_NO_TOKEN
                raise ct.WinError(error)
            if not self.open_token(self.process(), 8, ct.byref(token)):
                raise ct.WinError(ct.get_last_error())
        token_handle = token.value
        if not token_handle:
            raise OSError("Windows returned a null token handle")
        try:
            size = _DWORD()
            self.token_info(token_handle, 1, None, 0, ct.byref(size))
            if ct.get_last_error() != 122 or not size.value:
                raise ct.WinError(ct.get_last_error())
            buffer = ct.create_string_buffer(size.value)
            if not self.token_info(token_handle, 1, buffer, size, ct.byref(size)):
                raise ct.WinError(ct.get_last_error())
            return self._sid(_POINTER.from_buffer(buffer).value)
        finally:
            self.close_root(token_handle)

    @staticmethod
    def _unsafe(message: str) -> NoReturn:
        raise MediaToolError(Category.INVALID_ARGUMENT, message)

    def _open(self, path: Path, access: int, share: int, disposition: int) -> int:
        handle = self.create(str(path), access, share, None, disposition, _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT, None)
        if handle == _INVALID_HANDLE:
            raise ct.WinError(ct.get_last_error())
        return handle

    def _info(self, handle: int) -> tuple[int, tuple[int, int]]:
        info = (_DWORD * 13)()
        if not self.file_info(handle, info):
            raise ct.WinError(ct.get_last_error())
        identity = (info[7], (info[11] << 32) | info[12])
        if not identity[1]:
            raise OSError("NTFS did not report an object identifier")
        return info[0], identity

    def _directory_handle(self, folder: Path) -> int:
        return self._open(folder, _READ_CONTROL | _READ_ATTRIBUTES, _SHARE_READ | _SHARE_WRITE, _OPEN_EXISTING)

    def same_volume(self, job: Path, destination_parent: Path) -> bool:
        def volume_guid(handle: int) -> str:
            buffer = ct.create_unicode_buffer(32768)
            length = self.final_path(handle, buffer, len(buffer), 1)  # VOLUME_NAME_GUID
            if not 0 < length < len(buffer):
                raise OSError("Could not read the owned volume GUID")
            prefix = buffer.value.split("}\\", 1)[0]
            if not prefix.casefold().startswith("\\\\?\\volume{"):
                raise OSError("Windows did not report a local volume GUID")
            return prefix.casefold()

        parent_handle = self._directory_handle(destination_parent)
        job_handle = None
        primary: BaseException | None = None
        try:
            attributes, _ = self._info(parent_handle)
            if not attributes & _DIRECTORY or attributes & _REPARSE:
                return False
            self._actual_path(parent_handle, destination_parent)
            job_handle = self._directory_handle(job)
            return volume_guid(job_handle) == volume_guid(parent_handle)
        except BaseException as error:
            primary = error
            raise
        finally:
            close_failure: OSError | None = None
            for handle in (job_handle, parent_handle):
                if handle is None:
                    continue
                try:
                    self.close_root(handle)
                except OSError as error:
                    if close_failure is None:
                        close_failure = error
                    target = primary if primary is not None else close_failure
                    target.add_note(f"Render volume handle release uncertain: {type(error).__name__}")
            if primary is None and close_failure is not None:
                raise close_failure

    def size(self, file: _WindowsFile) -> int:
        info = (_DWORD * 13)()
        if not self.file_info(file.handle, info):
            raise ct.WinError(ct.get_last_error())
        return (info[8] << 32) | info[9]

    def _actual_path(self, handle: int, path: Path) -> None:
        result = ct.create_unicode_buffer(32768)
        length = self.final_path(handle, result, len(result), 0)
        if not length:
            raise ct.WinError(ct.get_last_error())
        if length >= len(result) or not result.value.startswith("\\\\?\\"):
            self._unsafe("unverifiable staging directory path")
        if os.path.normcase(result.value[4:]) != os.path.normcase(str(path)):
            self._unsafe("staging directory path was redirected")

    def _verify_acl(self, handle: int, path: Path, *, private: bool) -> None:
        owner, dacl, descriptor = _POINTER(), _POINTER(), _POINTER()
        result = self.security(handle, 1, 5, ct.byref(owner), None, ct.byref(dacl), None, ct.byref(descriptor))
        if result:
            raise ct.WinError(result)
        try:
            control, revision = ct.c_ushort(), _DWORD()
            if not self.sd_control(descriptor, ct.byref(control), ct.byref(revision)):
                raise ct.WinError(ct.get_last_error())
            dacl_address = dacl.value
            if not control.value & 4 or not dacl_address:
                self._unsafe("staging path has a missing or null DACL")
            trusted_owners = self._trusted
            if not private and path == Path(path.anchor):
                trusted_owners = trusted_owners | {_TRUSTED_INSTALLER}
            if self._sid(owner.value) not in trusted_owners:
                self._unsafe("unexpected owner on staging path")
            acl_header = ct.string_at(dacl_address, 8)
            acl_revision, _, size, count, _ = struct.unpack("<BBHHH", acl_header)
            if acl_revision not in (2, 4) or size < 8:
                self._unsafe("unrecognized staging DACL")
            for index in range(count):
                self._verify_ace(dacl_address, size, index, private)
        finally:
            self.free(descriptor)

    def _verify_ace(self, dacl: int, acl_size: int, index: int, private: bool) -> None:
        ace = _POINTER()
        if not self.ace(dacl, index, ct.byref(ace)):
            raise ct.WinError(ct.get_last_error())
        address = ace.value
        if address is None or not dacl + 8 <= address <= dacl + acl_size - 4:
            self._unsafe("invalid staging ACE location")
        ace_type, flags, size = struct.unpack("<BBH", ct.string_at(address, 4))
        if size < 16 or address + size > dacl + acl_size or ace_type not in (0, 1):
            self._unsafe("unsupported staging ACE semantics")
        if flags & ~0x1F:
            self._unsafe("unsupported staging ACE flags")
        count = ct.c_ubyte.from_address(address + 9).value
        if size != 16 + 4 * count:
            self._unsafe("unrecognized staging ACE SID layout")
        mask = _DWORD.from_address(address + 4).value
        if ace_type == 1 or not mask or self._sid(address + 8) in self._trusted:
            return
        if private:
            self._unsafe("untrusted effective or inheritable staging access")
        # This ACE affects an ancestor only when effective there. Effective
        # child ACLs are inspected separately. Creating a sibling is harmless.
        risky = _DELETE | 0x40 | 0x40000 | 0x80000 | 0x100 | 0x10 | 0x10000000 | _GENERIC_WRITE
        if not flags & 8 and mask & risky:
            self._unsafe("untrusted ancestor replacement, deletion or redirection rights")

    def verify_root(self, root: Path, hold: Callable[[int], None]) -> Path:
        if not re.fullmatch(r"[A-Za-z]:\\", root.anchor) or root == Path(root.anchor):
            self._unsafe("staging root must be a local drive directory")
        if self.drive_type(root.anchor) != 3:  # DRIVE_FIXED
            self._unsafe("staging root must be on a fixed local volume")
        for folder in [*reversed(root.parents), root]:
            try:
                handle = self._directory_handle(folder)
            except FileNotFoundError as error:
                raise MediaToolError(Category.INVALID_ARGUMENT, "staging directory is absent") from error
            hold(handle)
            private = folder == root
            self._verify_directory(handle, folder, private)
            self._pins.append((folder, handle, private))
        fs = ct.create_unicode_buffer(128)
        flags = _DWORD()
        if not self.volume_info(handle, None, 0, None, None, ct.byref(flags), fs, len(fs)):
            raise ct.WinError(ct.get_last_error())
        if fs.value.upper() != "NTFS" or not flags.value & 8:
            self._unsafe("staging volume lacks NTFS persistent ACLs")
        return root

    def _verify_directory(self, handle: int, path: Path, private: bool) -> tuple[int, int]:
        attributes, key = self._info(handle)
        if attributes & _REPARSE or not attributes & _DIRECTORY:
            self._unsafe("staging directory is a reparse point or not a directory")
        self._actual_path(handle, path)
        self._verify_acl(handle, path, private=private)
        return key

    def available(self, root: Path) -> int:
        available = ct.c_uint64()
        if not self.free_space(str(root), ct.byref(available), None, None):
            raise ct.WinError(ct.get_last_error())
        return available.value

    def create_job(self, root: Path) -> tuple[Path, tuple[int, int]]:
        for folder, ancestor_handle, private in self._pins:
            self._verify_directory(ancestor_handle, folder, private)
        name = "autocut-" + uuid.uuid4().hex
        job = root / name
        buffer = ct.create_unicode_buffer(name)
        encoded = name.encode("utf-16-le")
        relative = _UnicodeString(len(encoded), len(encoded) + 2, ct.cast(buffer, _POINTER))
        attrs = _ObjectAttributes(ct.sizeof(_ObjectAttributes), self._pins[-1][1], ct.pointer(relative), 0x40, None, None)
        status = _IoStatus()
        handle = _HANDLE()
        result = self.create_relative(
            ct.byref(handle), _READ_CONTROL | _READ_ATTRIBUTES | 0x100000,
            ct.byref(attrs), ct.byref(status), None, _DIRECTORY, _SHARE_READ | _SHARE_WRITE,
            2, 0x01 | 0x20 | _OPEN_REPARSE_POINT, None, 0,  # FILE_CREATE, DIRECTORY_FILE, SYNCHRONOUS_IO_NONALERT
        )
        if result < 0:
            raise ct.WinError(self.native_error(result))
        job_handle = handle.value
        if not job_handle:
            raise OSError(f"Windows returned a null handle for created job {job.name}")
        try:
            _, key = self._info(job_handle)
        except OSError as error:
            try:
                self.close_root(job_handle)
            except OSError as secondary:
                error.add_note(f"uncertain job handle remains: {secondary}")
            error.add_note(f"unidentified job directory may remain: {job.name}")
            raise
        self._job_pin = (job, job_handle)
        return job, key

    def check_directory(self, path: Path, expected: tuple[int, int]) -> None:
        for folder, handle, private in self._pins:
            self._verify_directory(handle, folder, private)
        if self._job_pin is None or self._job_pin[0] != path:
            raise OSError("job identity is unavailable")
        handle = self._job_pin[1]
        if self._verify_directory(handle, path, True) != expected:
            raise OSError("job directory changed")
        current = self._directory_handle(path)
        try:
            if self._verify_directory(current, path, True) != expected:
                raise OSError("job pathname no longer identifies the owned directory")
        finally:
            self.close_root(current)

    def create_file(self, path: Path) -> tuple[_WindowsFile, tuple[int, int]]:
        handle = self._open(path, _GENERIC_WRITE | _READ_CONTROL, 0, _CREATE_NEW)
        try:
            _, key = self._info(handle)
        except OSError as error:
            try:
                self.close_root(handle)
            except OSError as secondary:
                error.add_note(f"unidentified file handle may remain: {secondary}")
            error.add_note(f"unidentified file may remain: {path.name}")
            raise
        return _WindowsFile(self, handle), key

    def verify_file(self, file: _WindowsFile, expected: tuple[int, int]) -> None:
        attributes, actual = self._info(file.handle)
        if actual != expected or attributes & (_DIRECTORY | _REPARSE):
            raise OSError("staged object changed")
        self._verify_acl(file.handle, Path(), private=True)

    def protect(self, path: Path) -> _WindowsFile:
        handle = self._open(path, _GENERIC_READ, _SHARE_READ, _OPEN_EXISTING)
        return _WindowsFile(self, handle)

    def close(self, file: _WindowsFile) -> None:
        self.close_root(file.handle)

    def close_root(self, handle: int) -> None:
        if not self.close_handle(handle):
            raise ct.WinError(ct.get_last_error())

    def pinned_job_count(self) -> int:
        return int(self._job_pin is not None)

    def release_job_pin(self) -> None:
        if self._job_pin is None:
            return
        # CloseHandle failure leaves ownership uncertain. Avoid retrying a
        # handle value that may have been released and recycled.
        if self._job_close_failed:
            raise OSError("job directory handle release remains uncertain")
        try:
            self.close_root(self._job_pin[1])
        except OSError:
            self._job_close_failed = True
            raise
        self._job_pin = None

    def remove(self, path: Path, identity: tuple[int, int], *, directory: bool = False) -> None:
        handle = self._open(path, _DELETE | _READ_CONTROL | _READ_ATTRIBUTES, 0, _OPEN_EXISTING)
        try:
            attributes, actual = self._info(handle)
            if actual != identity or attributes & _REPARSE or bool(attributes & _DIRECTORY) != directory:
                raise OSError("refusing to remove a replacement or redirected staging object")
            self._verify_acl(handle, path, private=True)
            delete = ct.c_ubyte(1)  # FILE_DISPOSITION_INFO.DeleteFile (BOOLEAN)
            if not self.disposition(handle, 4, ct.byref(delete), ct.sizeof(delete)):
                raise ct.WinError(ct.get_last_error())
        except BaseException as primary:
            try:
                self.close_root(handle)
            except OSError as error:
                primary.add_note(f"cleanup handle may remain: {error}"[:400])
            raise
        self.close_root(handle)


def _native_operations() -> _WindowsOperations:
    if not _IS_WINDOWS:
        raise MediaToolError(Category.TOOL_UNAVAILABLE, "native staging requires Windows")
    try:
        return _WindowsOperations()
    except AttributeError as error:
        raise MediaToolError(Category.TOOL_UNAVAILABLE, "mandatory Windows staging API is unavailable") from error
    except OSError as error:
        raise MediaToolError(Category.PROCESS_FAILED, "cannot inspect Windows staging credentials") from error
