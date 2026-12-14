"""Strict/optional capability checks for real media integration tests."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from app.media_tools.discovery import discover_tool
from app.media_tools.models import ProcessResult, ToolInfo
from app.media_tools.process import run_process


_ENCODER_ENTRY = re.compile(
    r"^[ \t]*(?:V|A|S)[A-Z.]{5}[ \t]+"
    r"([A-Za-z0-9][A-Za-z0-9_.+-]*)[ \t]+"
    r"\S(?:.*\S)?[ \t]*$"
)
_ENCODER_LEGEND = re.compile(r"^[ \t]*[VAS.][A-Z.]{5}[ \t]*=[ \t]*\S.*$")
_ENCODER_SEPARATOR = re.compile(r"^[ \t]*-{3,}[ \t]*$")


class CapabilityConfigurationError(RuntimeError):
    """A verification-mode environment variable has an invalid value."""


class CapabilityUnavailable(RuntimeError):
    """A required capability may be skipped in ordinary developer mode."""


class CapabilityVerificationError(RuntimeError):
    """A required capability is missing or its verification failed."""


def _required_mode(name: str) -> bool:
    value = os.environ.get(name)
    if value is None or value == "0":
        return False
    if value == "1":
        return True
    raise CapabilityConfigurationError(
        f"{name} must be unset, '0', or '1'; got {value!r}"
    )


def media_tools_required() -> bool:
    return _required_mode("AUTOCUT_REQUIRE_MEDIA_TOOLS")


def symlinks_required() -> bool:
    return _required_mode("AUTOCUT_REQUIRE_SYMLINKS")


def discover_required_tool(name: str) -> ToolInfo:
    """Discover one tool; classify only a genuinely absent executable as optional."""
    required = media_tools_required()
    tool = discover_tool(name, timeout_seconds=10.0)
    if tool.available and tool.executable_path and tool.version:
        return tool

    detail = tool.error or "discovery returned incomplete tool information"
    message = f"Required {name} capability unavailable: {detail}"
    if detail == f"{name} was not found":
        if required:
            raise CapabilityVerificationError(message)
        raise CapabilityUnavailable(message)
    raise CapabilityVerificationError(f"Could not verify {name}: {detail}")


def media_tool_or_skip(name: str) -> ToolInfo:
    try:
        return discover_required_tool(name)
    except CapabilityUnavailable as exc:
        pytest.skip(str(exc))


def available_encoders(ffmpeg_executable: str) -> frozenset[str]:
    """Probe FFmpeg's encoder table with a fixed argv and bounded runtime."""
    if not ffmpeg_executable.strip():
        raise CapabilityVerificationError("FFmpeg has no verified executable path")
    result = run_process(
        [ffmpeg_executable, "-hide_banner", "-encoders"],
        timeout_seconds=10.0,
    )
    if result.exit_code != 0:
        raise CapabilityVerificationError(
            f"FFmpeg encoder probe exited with {result.exit_code}: {result.stderr.strip()}"
        )
    return parse_encoder_listing(result.stdout)


def parse_encoder_listing(stdout: str) -> frozenset[str]:
    """Parse complete encoder names from FFmpeg's structured encoder listing."""
    encoders: set[str] = set()
    for line_number, line in enumerate(stdout.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped == "Encoders:" or _ENCODER_SEPARATOR.fullmatch(line):
            continue
        if _ENCODER_LEGEND.fullmatch(line):
            continue

        match = _ENCODER_ENTRY.fullmatch(line)
        if match is None:
            raise CapabilityVerificationError(
                f"Unrecognized FFmpeg encoder-listing line {line_number}: {line!r}"
            )
        encoders.add(match.group(1))

    if not encoders:
        raise CapabilityVerificationError("FFmpeg encoder listing contained no recognizable entries")
    return frozenset(encoders)


def require_encoders(ffmpeg_executable: str, names: set[str] | frozenset[str]) -> None:
    required_mode = media_tools_required()
    found = available_encoders(ffmpeg_executable)
    missing = sorted(set(names) - found)
    if not missing:
        return
    message = "FFmpeg lacks required test encoder(s): " + ", ".join(missing)
    if required_mode:
        raise CapabilityVerificationError(message)
    raise CapabilityUnavailable(message)


def encoders_or_skip(ffmpeg_executable: str, names: set[str] | frozenset[str]) -> None:
    try:
        require_encoders(ffmpeg_executable, names)
    except CapabilityUnavailable as exc:
        pytest.skip(str(exc))


def local_fixture_or_skip(path: Path, description: str) -> Path:
    """Keep locally supplied media-fixture absence separate from tool gates."""
    if not path.is_file():
        pytest.skip(f"Local-only media fixture unavailable: {description} ({path})")
    return path


def handle_symlink_creation_error(exc: OSError | NotImplementedError, description: str) -> None:
    """Skip only the known Windows privilege failure in ordinary local mode."""
    required_mode = symlinks_required()
    message = f"Required symlink capability unavailable for {description}: {exc}"
    if required_mode:
        raise CapabilityVerificationError(message) from exc
    if isinstance(exc, OSError) and getattr(exc, "winerror", None) == 1314:
        raise CapabilityUnavailable(message) from exc
    raise exc


def symlink_or_skip(exc: OSError | NotImplementedError, description: str) -> None:
    try:
        handle_symlink_creation_error(exc, description)
    except CapabilityUnavailable as unavailable:
        pytest.skip(str(unavailable))


def encoder_probe_result(stdout: str, *, exit_code: int = 0, stderr: str = "") -> ProcessResult:
    """Small result factory shared by deterministic helper tests."""
    return ProcessResult(
        command=("ffmpeg", "-hide_banner", "-encoders"),
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        duration_seconds=0.0,
    )
