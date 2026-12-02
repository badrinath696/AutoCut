"""Discovery and identity checks for FFmpeg and FFprobe."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .models import ToolInfo
from .process import MediaToolError, MediaToolErrorCategory, run_process, validate_timeout


def discover_tool(
    name: str,
    executable_path: str | os.PathLike[str] | None = None,
    *,
    timeout_seconds: float | None = 10.0,
) -> ToolInfo:
    """Find a tool on PATH or resolve an explicitly configured executable."""
    if name not in {"ffmpeg", "ffprobe"}:
        raise MediaToolError(
            MediaToolErrorCategory.INVALID_ARGUMENT,
            f"Unsupported media tool {name!r}; expected 'ffmpeg' or 'ffprobe'",
        )
    validate_timeout(timeout_seconds)
    if executable_path is not None and not os.fspath(executable_path).strip():
        return ToolInfo(
            name=name,
            available=False,
            error="Configured executable path must not be blank",
        )

    path = (
        _resolve_configured_path(os.fspath(executable_path))
        if executable_path is not None
        else _find_on_path(name)
    )
    if path is None:
        return ToolInfo(name=name, available=False, error=f"{name} was not found")

    try:
        result = run_process([str(path), "-version"], timeout_seconds=timeout_seconds)
    except MediaToolError as exc:
        if exc.category == MediaToolErrorCategory.TIMEOUT:
            raise
        return ToolInfo(
            name=name,
            executable_path=str(path),
            available=False,
            error=str(exc),
        )

    expected_prefix = f"{name} version "
    first_line = next((line.strip() for line in result.stdout.splitlines() if line.strip()), "")
    if result.exit_code != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        error = f"{name} version check exited with {result.exit_code}: {detail}".rstrip()
        return ToolInfo(name=name, executable_path=str(path), available=False, error=error)
    if not first_line.casefold().startswith(expected_prefix.casefold()):
        return ToolInfo(
            name=name,
            executable_path=str(path),
            available=False,
            error=f"Executable identity mismatch: expected {name}, received {first_line!r}",
        )
    return ToolInfo(
        name=name,
        executable_path=str(path),
        available=True,
        version=first_line,
    )


def discover_tools(
    *,
    ffmpeg_path: str | os.PathLike[str] | None = None,
    ffprobe_path: str | os.PathLike[str] | None = None,
    timeout_seconds: float | None = 10.0,
) -> tuple[ToolInfo, ToolInfo]:
    """Return FFmpeg and FFprobe information in that order."""
    return (
        discover_tool("ffmpeg", ffmpeg_path, timeout_seconds=timeout_seconds),
        discover_tool("ffprobe", ffprobe_path, timeout_seconds=timeout_seconds),
    )


def _resolve_configured_path(configured: str) -> Path | None:
    path = Path(configured).expanduser()
    candidates = [path]
    if sys.platform == "win32" and not path.suffix:
        candidates.append(path.with_suffix(".exe"))
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            continue
        if resolved.is_file():
            return resolved
    return None


def _find_on_path(name: str) -> Path | None:
    """Search PATH entries while explicitly excluding the current directory."""
    cwd = Path.cwd().resolve()
    executable_name = f"{name}.exe" if sys.platform == "win32" else name
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry.strip():
            continue
        directory = Path(entry).expanduser()
        try:
            directory = directory.resolve()
        except OSError:
            continue
        if directory == cwd:
            continue
        candidate = directory / executable_name
        if candidate.is_file():
            return candidate.resolve()
    return None
