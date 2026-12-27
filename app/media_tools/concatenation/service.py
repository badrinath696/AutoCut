"""Internal Task 8 orchestration, including the no-overwrite commit point."""

import errno
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from ..process import MediaToolError, MediaToolErrorCategory
from ..resources import ResourceBudget
from ..resources import ResourceDimension as D
from ..staging import StagingDiskFullError
from .execution import Renderer, RenderingArtifact
from .models import Request
from .preflight import Preflight
from .quality_control import verify_output


@dataclass(frozen=True, slots=True)
class Publication:
    destination: Path
    verified: bool
    warnings: tuple[str, ...] = ()


def _publish_no_replace(temporary: Path, destination: Path) -> None:
    try:
        if os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
    except FileExistsError as error:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            "Publication destination was created concurrently",
        ) from error
    except OSError as error:
        if error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (39, 112):
            raise StagingDiskFullError(
                MediaToolErrorCategory.PROCESS_FAILED,
                "Publication volume is full",
            ) from error
        raise MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            "Atomic no-overwrite publication failed",
        ) from error


def _complete_publication(
    owner: Preflight, renderer: Renderer, artifact: RenderingArtifact
) -> Publication:
    # Authorization is consumed by the enclosing operation. This method is
    # called only after independent QC has returned successfully.
    output_path = renderer.protected_path(artifact)
    owned = renderer._output
    session = owner._session
    assert owned is not None and session is not None and session._ops is not None
    ops = session._ops
    evidence = owner._evidence_job
    assert evidence is not None
    try:
        session._remove_sources_before_publication()
        destination = session._publication_destination()
        if (
            owned.role != "render"
            or owned.handle is None
            or owned not in session._files
        ):
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_OUTPUT, "Render ownership changed"
            )
        ops.verify_file(owned.handle, owned.identity)
        if ops.size(owned.handle) != artifact.bytes_written:
            raise MediaToolError(
                MediaToolErrorCategory.INVALID_OUTPUT, "Protected output size changed"
            )
        evidence.check()
        cleanup_started = owner._cleanup_started()
        session._check_time(D.CLEANUP_DEADLINE_MS, cleanup_started)
        session._release_protection(owned)
        owner._check_live()
        evidence.check()
        session._check_time(D.CLEANUP_DEADLINE_MS, cleanup_started)
        _publish_no_replace(output_path, destination)
    except OSError as error:
        raise MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            "Required pre-publication filesystem operation failed",
        ) from error

    # The rename/link succeeded. Do not remove the destination under any
    # subsequent inspection, cancellation, or auxiliary cleanup failure.
    if os.name == "nt":
        session._files.remove(owned)
    warnings: list[str] = []
    verified = False
    try:
        info = destination.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size != artifact.bytes_written
            or getattr(info, "st_file_attributes", 0) & 0x400
        ):
            raise OSError("Published entry is not the expected file")
        handle = ops.protect(destination)
        try:
            ops.verify_file(handle, owned.identity)
            if ops.size(handle) != artifact.bytes_written:
                raise OSError("Published file size changed")
            verified = True
        finally:
            try:
                ops.close(handle)
            except OSError:
                warnings.append("Published file inspection handle release is uncertain")
    except OSError, MediaToolError:
        warnings.append(
            "Publication committed, but destination identity could not be verified"
        )
    try:
        owner._check_live()
    except MediaToolError as error:
        warnings.append(f"After publication: {error.category.value}")
    try:
        owner.__exit__(None, None, None)
    except (OSError, MediaToolError) as error:
        warnings.append("Publication committed; auxiliary cleanup was incomplete")
        warnings.extend(
            note
            for note in getattr(error, "__notes__", ())
            if note.startswith("staging remains:")
        )
    return Publication(destination, verified, tuple(warnings))


def concatenate_internal(
    request: Request,
    *,
    root: Path,
    budget: ResourceBudget,
    ffmpeg: str,
    ffprobe: str,
    cancel: Event | None = None,
) -> Publication:
    """Run the internal engineering profile through independent QC and commit."""
    owner = Preflight(request, root=root, budget=budget, ffprobe=ffprobe, cancel=cancel)
    with owner as plan:
        renderer = Renderer(owner, ffmpeg)
        artifact = renderer.render(plan)
        try:
            verify_output(owner, renderer, artifact, ffprobe=ffprobe, ffmpeg=ffmpeg)
        except OSError as error:
            raise MediaToolError(
                MediaToolErrorCategory.PROCESS_FAILED,
                "Output QC filesystem inspection failed",
            ) from error
        return _complete_publication(owner, renderer, artifact)
