"""Execution adapter for preconstructed FFmpeg trim commands."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from ..models import ToolInfo
from ..process import MediaToolError, MediaToolErrorCategory, run_process, validate_timeout
from .command import TrimCommand


class TrimExecutionResult(BaseModel):
    """Successful execution details, including bounded process diagnostics."""

    success: bool
    command: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float

    model_config = ConfigDict(frozen=True, extra="forbid")


def execute_trim_command(
    command: TrimCommand,
    ffmpeg_tool: ToolInfo,
    *,
    timeout_seconds: float | None,
) -> TrimExecutionResult:
    """Execute the exact built argv with the shared bounded process runner.

    ``ffmpeg_tool`` must be a previously discovered FFmpeg ToolInfo. This
    adapter does not discover tools, alter arguments, or manage output files.
    """
    argv = _validate_command(command)
    tool = _validate_tool(ffmpeg_tool, argv[0])
    validate_timeout(timeout_seconds)

    process_result = run_process(argv, timeout_seconds=timeout_seconds)
    if process_result.command != argv:
        raise MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            "Process runner returned a result for a different command",
            command=argv,
            exit_code=process_result.exit_code,
            stdout=process_result.stdout,
            stderr=process_result.stderr,
        )
    if process_result.exit_code != 0:
        detail = process_result.stderr.strip() or process_result.stdout.strip()
        message = f"FFmpeg trim command exited with code {process_result.exit_code}"
        if detail:
            message = f"{message}: {detail}"
        raise MediaToolError(
            MediaToolErrorCategory.PROCESS_FAILED,
            message,
            command=argv,
            exit_code=process_result.exit_code,
            stdout=process_result.stdout,
            stderr=process_result.stderr,
        )
    return TrimExecutionResult(
        success=True,
        command=argv,
        exit_code=process_result.exit_code,
        stdout=process_result.stdout,
        stderr=process_result.stderr,
        duration_seconds=process_result.duration_seconds,
    )


def _validate_command(command: TrimCommand) -> tuple[str, ...]:
    if not isinstance(command, TrimCommand):
        raise _invalid("command must be a constructed TrimCommand")
    if not isinstance(command.argv, tuple) or any(type(arg) is not str for arg in command.argv):
        raise _invalid("trim command argv must be a tuple of strings")
    if not isinstance(command.filter_complex, str):
        raise _invalid("trim command filter graph must be a string")
    try:
        validated = TrimCommand.model_validate(command.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"trim command is invalid: {exc}") from exc
    argv = validated.argv
    if not isinstance(argv, tuple) or not argv:
        raise _invalid("trim command argv must be a non-empty tuple")
    if any(not isinstance(arg, str) or not arg or "\x00" in arg for arg in argv):
        raise _invalid("trim command arguments must be non-empty NUL-free strings")
    if not argv[0].strip():
        raise _invalid("trim command executable must not be blank")
    if not Path(argv[0]).is_absolute():
        raise _invalid("trim command executable must be a resolved absolute path")
    if not validated.filter_complex or "\x00" in validated.filter_complex:
        raise _invalid("trim command filter graph must be a non-empty NUL-free string")
    filter_option_positions = [index for index, arg in enumerate(argv) if arg == "-filter_complex"]
    if len(filter_option_positions) != 1:
        raise _invalid("trim command must contain exactly one -filter_complex argument")
    filter_position = filter_option_positions[0]
    if filter_position + 1 >= len(argv) or argv[filter_position + 1] != validated.filter_complex:
        raise _invalid("trim command argv must preserve its declared filter graph")
    return argv


def _validate_tool(tool: ToolInfo, command_executable: str) -> ToolInfo:
    if not isinstance(tool, ToolInfo):
        raise _invalid("ffmpeg_tool must be a discovered ToolInfo")
    if (
        not isinstance(tool.name, str)
        or not isinstance(tool.available, bool)
        or (tool.executable_path is not None and not isinstance(tool.executable_path, str))
        or (tool.version is not None and not isinstance(tool.version, str))
    ):
        raise _invalid("FFmpeg tool information has invalid field types")
    try:
        validated = ToolInfo.model_validate(tool.model_dump(), strict=True)
    except ValidationError as exc:
        raise _invalid(f"FFmpeg tool information is invalid: {exc}") from exc
    executable = validated.executable_path
    if (
        validated.name != "ffmpeg"
        or not validated.available
        or not executable
        or not executable.strip()
        or not validated.version
        or not Path(executable).is_absolute()
    ):
        raise MediaToolError(
            MediaToolErrorCategory.TOOL_UNAVAILABLE,
            "A discovered FFmpeg ToolInfo with an absolute executable path is required",
            command=(command_executable,),
        )
    if os.path.normcase(os.path.abspath(executable)) != os.path.normcase(
        os.path.abspath(command_executable)
    ):
        raise _invalid("TrimCommand executable does not match discovered FFmpeg executable")
    return validated


def _invalid(message: str) -> MediaToolError:
    return MediaToolError(MediaToolErrorCategory.INVALID_ARGUMENT, message)
