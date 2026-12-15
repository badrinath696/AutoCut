"""End-to-end standalone trim orchestration and safe output publication."""

from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..discovery import discover_tool
from ..models import ToolInfo
from ..process import MediaToolError, MediaToolErrorCategory
from .command import TrimCommand, TrimEncodingConfig, build_trim_command
from .execution import TrimExecutionResult, execute_trim_command
from .models import TrimQualityReport, TrimRequest, TrimStrategy
from .preflight import TrimExecutionPlan, _validate_trim_paths, preflight_trim
from .quality_control import inspect_trim_output


class TrimOutputMetadata(BaseModel):
    """Basic filesystem metadata checked before output publication."""

    path: Path
    size_bytes: int = Field(gt=0, strict=True)

    model_config = ConfigDict(frozen=True, extra="forbid")


class TrimWorkflowResult(BaseModel):
    """Successful trim workflow result including its output QC report."""

    source_path: Path
    output_metadata: TrimOutputMetadata
    start_time_us: int = Field(strict=True, ge=0)
    end_time_us: int = Field(strict=True)
    actual_strategy: Literal[TrimStrategy.REENCODE]
    video_stream_index: int = Field(ge=0)
    audio_stream_index: int | None = Field(default=None, ge=0)
    execution: TrimExecutionResult
    quality_report: TrimQualityReport
    cleanup_warnings: tuple[str, ...] = ()

    model_config = ConfigDict(frozen=True, extra="forbid")

    @property
    def output_path(self) -> Path:
        return self.output_metadata.path


class TrimQualityControlError(MediaToolError):
    """A rendered trim failed mandatory metadata QC and was not published."""

    quality_report: TrimQualityReport

    def __init__(self, report: TrimQualityReport, *, path: Path) -> None:
        failed_checks = ", ".join(report.failed_checks)
        super().__init__(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"Trim output failed mandatory QC checks: {failed_checks}",
            path=os.fspath(path),
        )
        self.quality_report = report


def trim_media(
    request: TrimRequest,
    encoding: TrimEncodingConfig,
    *,
    ffmpeg_path: str | os.PathLike[str] | None = None,
    ffprobe_path: str | os.PathLike[str] | None = None,
    timeout_seconds: float | None = 30.0,
) -> TrimWorkflowResult:
    """Validate, render to a private temporary path, and publish without overwrite."""
    validated_request = _validate_request(request)
    validated_encoding = _validate_encoding(encoding)
    source_path, destination_path = _validate_trim_paths(
        validated_request.source_path, validated_request.output_path
    )

    ffmpeg_tool = _require_tool(
        discover_tool("ffmpeg", ffmpeg_path, timeout_seconds=timeout_seconds),
        "ffmpeg",
        destination_path,
    )
    ffprobe_tool = _require_tool(
        discover_tool("ffprobe", ffprobe_path, timeout_seconds=timeout_seconds),
        "ffprobe",
        source_path,
    )
    plan = preflight_trim(
        validated_request,
        tool_info=ffprobe_tool,
        timeout_seconds=timeout_seconds,
    )
    temporary_directory, temporary_output = _create_temporary_output(destination_path)

    published = False
    try:
        temporary_plan = TrimExecutionPlan.model_validate(
            {**plan.model_dump(), "output_path": os.fspath(temporary_output)}
        )
        command = build_trim_command(
            temporary_plan,
            validated_encoding,
            ffmpeg_executable=ffmpeg_tool.executable_path or "",
        )
        execution = execute_trim_command(
            command,
            ffmpeg_tool,
            timeout_seconds=timeout_seconds,
        )
        output_stat = _validate_temporary_output(temporary_output)
        output_identity = (output_stat.st_dev, output_stat.st_ino)
        quality_report = inspect_trim_output(
            temporary_output,
            temporary_plan,
            validated_encoding,
            tool_info=ffprobe_tool,
            timeout_seconds=timeout_seconds,
        )
        if not quality_report.passed:
            raise TrimQualityControlError(
                quality_report,
                path=temporary_output,
            )
        _publish_no_replace(temporary_output, destination_path)
        published = True
        try:
            owned = _is_published_file(temporary_output, destination_path, output_identity)
        except OSError as exc:
            raise MediaToolError(
                MediaToolErrorCategory.PROCESS_FAILED,
                f"Cannot verify published trim output identity: {exc}",
                path=os.fspath(destination_path),
            ) from exc
        if not owned:
            raise MediaToolError(
                MediaToolErrorCategory.PROCESS_FAILED,
                "Published trim output no longer identifies the rendered temporary file",
                path=os.fspath(destination_path),
            )
        result = TrimWorkflowResult(
            source_path=source_path,
            output_metadata=TrimOutputMetadata(
                path=destination_path,
                size_bytes=output_stat.st_size,
            ),
            start_time_us=plan.start_time_us,
            end_time_us=plan.end_time_us,
            actual_strategy=TrimStrategy.REENCODE,
            video_stream_index=plan.video_stream_index,
            audio_stream_index=plan.audio_stream_index,
            execution=execution,
            quality_report=quality_report,
        )
    except BaseException as original_error:
        cleanup_errors: list[BaseException] = []
        if published:
            try:
                rollback_error = _rollback_published_output(
                    temporary_output, destination_path, output_identity
                )
                if rollback_error is not None:
                    cleanup_errors.append(rollback_error)
            except BaseException as exc:
                # Rollback must not replace the original workflow failure.
                cleanup_errors.append(exc)
        try:
            cleanup_errors.extend(_cleanup_temporary_paths(temporary_output, temporary_directory))
        except BaseException as exc:
            # Keep the primary failure even if temporary cleanup itself fails.
            cleanup_errors.append(exc)
        _attach_cleanup_errors(original_error, cleanup_errors)
        raise

    final_cleanup_errors = _cleanup_temporary_paths(temporary_output, temporary_directory)
    if final_cleanup_errors:
        result = result.model_copy(
            update={"cleanup_warnings": tuple(str(error) for error in final_cleanup_errors)}
        )
    return result


def _validate_request(request: TrimRequest) -> TrimRequest:
    if not isinstance(request, TrimRequest):
        raise _invalid("request must be a TrimRequest")
    try:
        return TrimRequest.model_validate(request.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"trim request is invalid: {exc}") from exc


def _validate_encoding(encoding: TrimEncodingConfig) -> TrimEncodingConfig:
    if not isinstance(encoding, TrimEncodingConfig):
        raise _invalid("encoding must be a TrimEncodingConfig")
    try:
        return TrimEncodingConfig.model_validate(encoding.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"trim encoding configuration is invalid: {exc}") from exc


def _reject_existing_destination(destination: Path) -> None:
    """Reject the requested directory entry before normalization follows links."""
    try:
        destination.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise _invalid(f"Cannot inspect output destination: {exc}", path=destination) from exc
    raise _invalid("Output destination already exists", path=destination)


def _require_tool(tool: ToolInfo, name: str, path: Path) -> ToolInfo:
    if (
        tool.name != name
        or not tool.available
        or not tool.executable_path
        or not tool.version
    ):
        raise MediaToolError(
            MediaToolErrorCategory.TOOL_UNAVAILABLE,
            tool.error or f"A discovered {name} executable is required",
            path=os.fspath(path),
        )
    return tool


def _create_temporary_output(destination: Path) -> tuple[Path, Path]:
    try:
        temporary_directory = Path(
            tempfile.mkdtemp(prefix="autocut-trim-", dir=destination.parent)
        )
    except OSError as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"Could not create temporary output directory: {exc}",
            path=os.fspath(destination.parent),
        ) from exc
    # Keep the requested suffix exactly. The private directory is unique, and
    # the output path itself remains absent so FFmpeg will not prompt to overwrite.
    temporary_output = temporary_directory / f"render{destination.suffix}"
    try:
        _verify_atomic_publication(temporary_directory)
    except BaseException as exc:
        error = (
            MediaToolError(
                MediaToolErrorCategory.INVALID_OUTPUT,
                f"Output filesystem cannot safely publish without overwrite: {exc}",
                path=os.fspath(destination.parent),
            )
            if isinstance(exc, OSError) else exc
        )
        try:
            cleanup_errors: list[BaseException] = list(
                _cleanup_temporary_paths(temporary_output, temporary_directory)
            )
        except BaseException as cleanup_error:
            # Report cleanup as secondary to the publication probe failure.
            cleanup_errors = [cleanup_error]
        _attach_cleanup_errors(error, cleanup_errors)
        if error is exc:
            raise
        raise error from exc
    return temporary_directory, temporary_output


def _verify_atomic_publication(directory: Path) -> None:
    """Check platform no-overwrite publication support before starting FFmpeg."""
    source = directory / ".publication-probe-source"
    destination = directory / ".publication-probe-destination"
    contender = directory / ".publication-probe-contender"
    original_error: BaseException | None = None
    try:
        with source.open("xb") as handle:
            handle.write(b"probe")
        if os.name == "nt":
            os.rename(source, destination)
            contender.write_bytes(b"contender")
            try:
                os.rename(contender, destination)
            except OSError:
                if destination.read_bytes() != b"probe" or not contender.is_file():
                    raise OSError("Windows rename did not preserve an existing destination")
            else:
                raise OSError("Windows rename replaced an existing destination")
        else:
            os.link(source, destination)
    except BaseException as exc:
        original_error = exc
    finally:
        cleanup_errors: list[OSError] = []
        for path in (source, destination, contender):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                cleanup_errors.append(exc)
        if original_error is not None:
            _attach_cleanup_errors(original_error, cleanup_errors)
        elif cleanup_errors:
            original_error = cleanup_errors[0]
    if original_error is not None:
        raise original_error


def _validate_temporary_output(path: Path) -> os.stat_result:
    try:
        output_stat = path.lstat()
    except OSError as exc:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            f"FFmpeg reported success but temporary output is unavailable: {exc}",
            path=os.fspath(path),
        ) from exc
    if not stat.S_ISREG(output_stat.st_mode):
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            "FFmpeg temporary output is not a regular file",
            path=os.fspath(path),
        )
    if output_stat.st_size <= 0:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            "FFmpeg temporary output is empty",
            path=os.fspath(path),
        )
    if not output_stat.st_ino:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_OUTPUT,
            "Temporary output filesystem identity is unavailable",
            path=os.fspath(path),
        )
    return output_stat


def _publish_no_replace(temporary_output: Path, destination: Path) -> None:
    """Atomically publish without replacing a path on Windows or POSIX."""
    try:
        if os.name == "nt":
            # Windows rename is same-volume atomic and fails when the target exists.
            os.rename(temporary_output, destination)
        else:
            # POSIX hard-link creation is atomic and fails when the target exists.
            os.link(temporary_output, destination)
    except OSError as exc:
        error = MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            f"Could not safely publish trim output without overwriting: {exc}",
            path=os.fspath(destination),
        )
        try:
            destination.lstat()
        except FileNotFoundError:
            pass
        except OSError as inspection_error:
            error.add_note(f"Destination inspection after publication failure also failed: {inspection_error!r}")
        else:
            raise _invalid("Output destination was created before publication", path=destination) from exc
        raise error from exc


def _is_published_file(
    temporary_output: Path,
    destination: Path,
    expected_identity: tuple[int, int],
) -> bool:
    # Compare the directory entry itself with the identity captured before
    # publication. A symlink to the rendered file does not establish ownership.
    try:
        info = destination.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISREG(info.st_mode) and (info.st_dev, info.st_ino) == expected_identity


def _rollback_published_output(
    temporary_output: Path,
    destination: Path,
    expected_identity: tuple[int, int],
) -> OSError | None:
    try:
        if _is_published_file(temporary_output, destination, expected_identity):
            destination.unlink()
    except FileNotFoundError:
        return None
    except OSError as exc:
        return exc
    return None


def _cleanup_temporary_paths(output: Path, directory: Path) -> list[OSError]:
    errors: list[OSError] = []
    try:
        info = output.lstat()
    except FileNotFoundError:
        info = None
    except OSError as exc:
        errors.append(exc)
        info = None
    if info is not None:
        try:
            if stat.S_ISDIR(info.st_mode):
                output.rmdir()
            else:
                output.unlink()
        except OSError as exc:
            errors.append(exc)
    try:
        directory.rmdir()
    except FileNotFoundError:
        pass
    except OSError as exc:
        errors.append(exc)
    return errors


def _attach_cleanup_errors(original: BaseException, errors: Sequence[BaseException]) -> None:
    for error in errors:
        try:
            original.add_note(f"Temporary output cleanup also failed: {error!r}")
        except BaseException:
            pass


def _invalid(message: str, *, path: Path | None = None) -> MediaToolError:
    return MediaToolError(
        MediaToolErrorCategory.INVALID_ARGUMENT,
        message,
        path=os.fspath(path) if path is not None else None,
    )
