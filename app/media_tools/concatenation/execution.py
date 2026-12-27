"""Internal bounded rendering. The preflight owner retains every file handle."""

import errno
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..process import (
    _READ_CHUNK_BYTES,
    MAX_STDERR_BYTES,
    MediaToolError,
    MediaToolErrorCategory,
    run_process_incremental,
)
from ..resources import ResourceBudgetTracker, ResourceNotBudgetedError
from ..resources import ResourceDimension as D
from ..staging import StagingDiskFullError, _OwnedFile
from .command import build_command
from .models import Plan
from .preflight import Preflight


class BoundedOutput:
    """Check the complete chunk before writing any of it."""

    def __init__(
        self,
        write: Callable[[bytes], int],
        tracker: ResourceBudgetTracker,
        live_bytes: int,
        check: Callable[[], None],
    ):
        self._write = write
        self._tracker = tracker
        self._live_bytes = live_bytes
        self._check = check
        self.written = 0
        self.attempted = 0

    def write(self, data: bytes) -> None:
        self._check()
        prospective = self.written + len(data)
        self._tracker.check_value(D.OUTPUT_BYTES, prospective)
        self._tracker.observe_peak(
            D.TEMPORARY_DISK_BYTES, self._live_bytes + prospective
        )
        self.attempted = prospective
        try:
            confirmed = self._write(data)
        except OSError as error:
            if error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (
                39,
                112,
            ):
                raise StagingDiskFullError(
                    MediaToolErrorCategory.PROCESS_FAILED,
                    "Render output volume is full",
                ) from error
            raise MediaToolError(
                MediaToolErrorCategory.PROCESS_FAILED, "Render output write failed"
            ) from error
        if type(confirmed) is int and 0 < confirmed <= len(data):
            self.written += confirmed
        if type(confirmed) is not int or confirmed != len(data):
            raise MediaToolError(
                MediaToolErrorCategory.PROCESS_FAILED, "Render output short write"
            )
        self._check()


@dataclass(frozen=True, slots=True)
class RenderingArtifact:
    plan: Plan
    bytes_written: int
    duration_seconds: float
    diagnostic: str | None


class Renderer:
    """One execution, with artifact access restricted to the owning preflight."""

    def __init__(self, owner: Preflight, executable: str):
        self._owner = owner
        self._executable = executable
        self._artifact: RenderingArtifact | None = None
        self._output: _OwnedFile | None = None

    def render(self, plan: Plan) -> RenderingArtifact:
        owner = self._owner
        paths = owner.protected_paths(plan)
        session = owner._session
        assert session is not None
        if len(session._files) != len(paths):
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT,
                "Preflight already owns a render output",
            )
        tracker = owner._tracker
        for dimension in (
            D.OUTPUT_BYTES,
            D.TEMPORARY_DISK_BYTES,
            D.FFMPEG_PROCESS_MS,
            D.MEMORY_BYTES,
            D.TERMINATION_GRACE_MS,
            D.CLEANUP_DEADLINE_MS,
        ):
            if tracker.budget.maximum_for(dimension) is None:
                raise ResourceNotBudgetedError(dimension)
        command = build_command(self._executable, plan, paths)
        tracker.observe_peak(
            D.MEMORY_BYTES, 3 * _READ_CHUNK_BYTES + 2 * MAX_STDERR_BYTES
        )
        owner._check_live()
        try:
            output = session._create_render_output()
            assert output.handle is not None
            writer = BoundedOutput(
                output.handle.write, tracker, session._live, session._check
            )
            try:
                result = run_process_incremental(
                    command,
                    writer.write,
                    resource_tracker=tracker,
                    rendering=True,
                    cancel_event=owner._cancel,
                    deadline_monotonic=owner._wall_deadline / 1_000_000_000,
                    deadline_check=session._check,
                    failure_cleanup_deadline=owner._cleanup_deadline,
                )
            finally:
                output.attempted = writer.attempted
                output.confirmed = writer.written
            if (
                result.exit_code != 0
                or not result.stdout_eof
                or not result.consumer_finalized
                or not writer.written
                or writer.written != result.stdout_bytes
            ):
                raise MediaToolError(
                    MediaToolErrorCategory.INVALID_OUTPUT, "Incomplete render output"
                )
            session._seal_render_output(output, writer.written)
            owner.protected_paths(plan)
            self._output = output
            self._artifact = RenderingArtifact(
                plan,
                writer.written,
                result.duration_seconds,
                "FFmpeg reported diagnostics" if result.stderr else None,
            )
            return self._artifact
        except BaseException as error:
            owner.__exit__(type(error), error, error.__traceback__)
            raise

    def protected_path(self, artifact: RenderingArtifact) -> Path:
        if artifact is not self._artifact or self._output is None:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_ARGUMENT, "Unknown rendering artifact"
            )
        self._owner.protected_paths(artifact.plan)
        session = self._owner._session
        assert (
            session is not None
            and session._ops is not None
            and self._output.handle is not None
        )
        session._ops.verify_file(self._output.handle, self._output.identity)
        if session._ops.size(self._output.handle) != artifact.bytes_written:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_OUTPUT, "Render output changed"
            )
        return self._output.path
