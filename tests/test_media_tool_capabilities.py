from __future__ import annotations

from pathlib import Path

import pytest

import media_tool_capabilities as capabilities
from app.media_tools.models import ToolInfo
from app.media_tools.process import MediaToolError, MediaToolErrorCategory


def _tool(name: str, *, available: bool = True, error: str | None = None) -> ToolInfo:
    return ToolInfo(
        name=name,
        executable_path=f"C:/tools/{name}.exe" if available else None,
        available=available,
        version=f"{name} version test" if available else None,
        error=error,
    )


@pytest.mark.parametrize("name", ["ffmpeg", "ffprobe"])
def test_available_media_tools_are_returned_with_bounded_discovery(monkeypatch, name: str) -> None:
    calls = []
    monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    monkeypatch.setattr(
        capabilities,
        "discover_tool",
        lambda requested, *, timeout_seconds: calls.append((requested, timeout_seconds)) or _tool(requested),
    )

    result = capabilities.discover_required_tool(name)

    assert result.available and result.executable_path
    assert calls == [(name, 10.0)]


@pytest.mark.parametrize("name", ["ffmpeg", "ffprobe"])
def test_strict_mode_fails_when_required_tool_is_missing(monkeypatch, name: str) -> None:
    monkeypatch.setenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", "1")
    monkeypatch.setattr(
        capabilities,
        "discover_tool",
        lambda requested, **_kwargs: _tool(requested, available=False, error=f"{requested} was not found"),
    )

    with pytest.raises(capabilities.CapabilityVerificationError, match=f"{name} capability unavailable"):
        capabilities.discover_required_tool(name)


@pytest.mark.parametrize("name", ["ffmpeg", "ffprobe"])
@pytest.mark.parametrize("mode", [None, "0"])
def test_ordinary_mode_skips_only_when_executable_is_absent(monkeypatch, name: str, mode: str | None) -> None:
    if mode is None:
        monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    else:
        monkeypatch.setenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", mode)
    monkeypatch.setattr(
        capabilities,
        "discover_tool",
        lambda requested, **_kwargs: _tool(requested, available=False, error=f"{requested} was not found"),
    )

    with pytest.raises(pytest.skip.Exception, match=f"{name} capability unavailable"):
        capabilities.media_tool_or_skip(name)


def test_missing_required_encoder_fails_in_strict_mode(monkeypatch) -> None:
    monkeypatch.setenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", "1")
    monkeypatch.setattr(
        capabilities,
        "run_process",
        lambda argv, *, timeout_seconds: capabilities.encoder_probe_result(
            " V..... mpeg4 MPEG-4 part 2\n", stderr=""
        ),
    )

    with pytest.raises(capabilities.CapabilityVerificationError, match="aac"):
        capabilities.require_encoders("C:/tools/ffmpeg.exe", {"aac"})


@pytest.mark.parametrize("mode", [None, "0"])
def test_ordinary_mode_skips_missing_encoder(monkeypatch, mode: str | None) -> None:
    if mode is None:
        monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    else:
        monkeypatch.setenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", mode)
    monkeypatch.setattr(
        capabilities,
        "run_process",
        lambda *_args, **_kwargs: capabilities.encoder_probe_result(" V..... mpeg4 MPEG-4 part 2\n"),
    )

    with pytest.raises(pytest.skip.Exception, match="aac"):
        capabilities.encoders_or_skip("C:/tools/ffmpeg.exe", {"aac"})


def test_encoder_probe_uses_fixed_argv_and_timeout(monkeypatch) -> None:
    calls = []
    monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    monkeypatch.setattr(
        capabilities,
        "run_process",
        lambda argv, *, timeout_seconds: calls.append((argv, timeout_seconds))
        or capabilities.encoder_probe_result(
            " V..... libx264 H.264\n A..... aac AAC\n A..... pcm_s16le PCM signed 16-bit\n"
        ),
    )

    capabilities.require_encoders("C:/tools/ffmpeg.exe", {"libx264", "aac", "pcm_s16le"})

    assert calls == [(["C:/tools/ffmpeg.exe", "-hide_banner", "-encoders"], 10.0)]


def test_encoder_parser_keeps_complete_hyphenated_names() -> None:
    output = (
        "Encoders:\n"
        " V....D libvpx-vp9 libvpx VP9 encoder (codec vp9)\n"
        " V....D libaom-av1 libaom AV1 encoder (codec av1)\n"
    )

    assert capabilities.parse_encoder_listing(output) == {"libvpx-vp9", "libaom-av1"}


def test_encoder_parser_keeps_prefix_collisions_distinct() -> None:
    output = (
        " V....D libaom libaom encoder\n"
        " V....D libaom-av1 libaom AV1 encoder\n"
        " V....D libx264 H.264 encoder\n"
        " V....D libx264rgb H.264 RGB encoder\n"
    )

    assert capabilities.parse_encoder_listing(output) == {
        "libaom",
        "libaom-av1",
        "libx264",
        "libx264rgb",
    }


def test_encoder_parser_accepts_identifier_punctuation_and_ignores_headers() -> None:
    output = (
        "Encoders:\n"
        " V..... = Video\n"
        " A..... = Audio\n"
        " S..... = Subtitle\n"
        " .F.... = Frame-level multithreading\n"
        " ------\n"
        " V....D encoder.v1+fast Example encoder\n"
    )

    assert capabilities.parse_encoder_listing(output) == {"encoder.v1+fast"}


def test_encoder_description_is_not_scanned_for_additional_entries() -> None:
    output = (
        " V....D actual_encoder Description text includes "
        "A..... fake_encoder pretending to be another entry\n"
    )

    assert capabilities.parse_encoder_listing(output) == {"actual_encoder"}


@pytest.mark.parametrize(
    "output",
    [
        "",
        " \n\t\n",
        "random unrecognizable output\n",
        "Encoders:\n V.... = malformed flags\n",
        "Encoders:\n V..... = Video\n ------\n",
    ],
)
def test_encoder_parser_rejects_empty_malformed_or_unrecognizable_output(output: str) -> None:
    with pytest.raises(capabilities.CapabilityVerificationError):
        capabilities.parse_encoder_listing(output)


@pytest.mark.parametrize("output", ["", "not an encoder listing\n"])
def test_broken_encoder_listing_is_not_downgraded_to_an_ordinary_skip(monkeypatch, output: str) -> None:
    monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    monkeypatch.setattr(
        capabilities,
        "run_process",
        lambda *_args, **_kwargs: capabilities.encoder_probe_result(output),
    )

    with pytest.raises(capabilities.CapabilityVerificationError):
        capabilities.encoders_or_skip("C:/tools/ffmpeg.exe", {"aac"})


@pytest.mark.parametrize("executable", ["", "   ", "\t"])
def test_encoder_probe_rejects_empty_executable_path(executable: str) -> None:
    with pytest.raises(capabilities.CapabilityVerificationError, match="no verified executable path"):
        capabilities.available_encoders(executable)


def test_unexpected_discovery_and_encoder_execution_errors_remain_failures(monkeypatch) -> None:
    monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    monkeypatch.setattr(
        capabilities,
        "discover_tool",
        lambda requested, **_kwargs: _tool(requested, available=False, error="version probe exited unexpectedly"),
    )
    with pytest.raises(capabilities.CapabilityVerificationError, match="Could not verify"):
        capabilities.media_tool_or_skip("ffmpeg")

    error = MediaToolError(MediaToolErrorCategory.TIMEOUT, "encoder probe timed out")
    monkeypatch.setattr(capabilities, "run_process", lambda *_args, **_kwargs: (_ for _ in ()).throw(error))
    with pytest.raises(MediaToolError) as observed:
        capabilities.require_encoders("C:/tools/ffmpeg.exe", {"aac"})
    assert observed.value is error


def test_nonzero_encoder_probe_is_a_failure_not_a_skip(monkeypatch) -> None:
    monkeypatch.delenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", raising=False)
    monkeypatch.setattr(
        capabilities,
        "run_process",
        lambda *_args, **_kwargs: capabilities.encoder_probe_result("", exit_code=2, stderr="bad probe"),
    )
    with pytest.raises(capabilities.CapabilityVerificationError, match="exited with 2"):
        capabilities.encoders_or_skip("C:/tools/ffmpeg.exe", {"aac"})


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        (variable, value)
        for variable in ("AUTOCUT_REQUIRE_MEDIA_TOOLS", "AUTOCUT_REQUIRE_SYMLINKS")
        for value in ("", " ", "true", " 1", "1 ", "0 ")
    ],
)
def test_invalid_strict_mode_configuration_fails(monkeypatch, variable: str, value: str) -> None:
    monkeypatch.setenv(variable, value)
    with pytest.raises(capabilities.CapabilityConfigurationError, match=variable):
        (capabilities.media_tools_required if variable.endswith("MEDIA_TOOLS") else capabilities.symlinks_required)()


def test_strict_symlink_mode_fails_when_capability_is_unavailable(monkeypatch) -> None:
    monkeypatch.setenv("AUTOCUT_REQUIRE_SYMLINKS", "1")

    class WinPrivilegeError(OSError):
        winerror = 1314

    with pytest.raises(capabilities.CapabilityVerificationError, match="symlink capability unavailable"):
        capabilities.handle_symlink_creation_error(WinPrivilegeError("privilege missing"), "file symlink")


def test_ordinary_mode_skips_only_confirmed_windows_symlink_privilege_error(monkeypatch) -> None:
    monkeypatch.delenv("AUTOCUT_REQUIRE_SYMLINKS", raising=False)

    class WinPrivilegeError(OSError):
        winerror = 1314

    with pytest.raises(pytest.skip.Exception, match="symlink capability unavailable"):
        capabilities.symlink_or_skip(WinPrivilegeError("privilege missing"), "file symlink")


def test_unrelated_symlink_filesystem_error_is_not_skipped(monkeypatch) -> None:
    monkeypatch.delenv("AUTOCUT_REQUIRE_SYMLINKS", raising=False)
    error = PermissionError("different filesystem failure")
    with pytest.raises(PermissionError) as observed:
        capabilities.symlink_or_skip(error, "file symlink")
    assert observed.value is error


@pytest.mark.parametrize("mode", [None, "1"])
def test_not_implemented_symlink_error_is_not_skipped(monkeypatch, mode: str | None) -> None:
    if mode is None:
        monkeypatch.delenv("AUTOCUT_REQUIRE_SYMLINKS", raising=False)
    else:
        monkeypatch.setenv("AUTOCUT_REQUIRE_SYMLINKS", mode)
    error = NotImplementedError("symlink operation is not implemented")

    if mode is None:
        with pytest.raises(NotImplementedError) as observed:
            capabilities.symlink_or_skip(error, "file symlink")
        assert observed.value is error
    else:
        with pytest.raises(capabilities.CapabilityVerificationError) as observed:
            capabilities.symlink_or_skip(error, "file symlink")
        assert observed.value.__cause__ is error


def test_local_fixture_absence_is_explicit_and_separate_from_tool_mode(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AUTOCUT_REQUIRE_MEDIA_TOOLS", "1")
    missing = tmp_path / "normal_video.mp4"
    with pytest.raises(pytest.skip.Exception, match="Local-only media fixture unavailable: normal_video.mp4"):
        capabilities.local_fixture_or_skip(missing, "normal_video.mp4")
