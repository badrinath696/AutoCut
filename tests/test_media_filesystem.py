"""Real, disposable filesystem identity checks for standalone trim."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from media_tool_capabilities import symlink_or_skip

from app.media_tools.process import MediaToolError, MediaToolErrorCategory
from app.media_tools.trim.models import (
    TrimRequest,
    normalize_path,
    paths_identify_same_file,
)
from app.media_tools.trim.service import (
    _publish_no_replace,
    _reject_existing_destination,
)


def _reject_alias(source: Path, alias: Path) -> None:
    assert os.path.samefile(source, alias)
    assert paths_identify_same_file(source, alias)
    with pytest.raises(ValueError, match="different files"):
        TrimRequest(source_path=source, output_path=alias, start_time_us=0, end_time_us=1)


def test_real_relative_absolute_and_case_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "Source ü space.mp4"
    source.write_bytes(b"source contents")
    _reject_alias(source, Path("Source ü space.mp4"))
    _reject_alias(source, tmp_path / "." / source.name)
    alternate = tmp_path / "source ü space.mp4"
    if alternate.exists():
        _reject_alias(source, alternate)
    else:
        assert not paths_identify_same_file(source, alternate)
    assert source.read_bytes() == b"source contents"
    assert len(list(tmp_path.iterdir())) == 1


def test_real_hard_link_alias(tmp_path: Path) -> None:
    source, alias = tmp_path / "source", tmp_path / "hard"
    source.write_bytes(b"unchanged")
    os.link(source, alias)
    _reject_alias(source, alias)
    assert source.read_bytes() == alias.read_bytes() == b"unchanged"


def test_real_symlink_and_dangling_destination(tmp_path: Path) -> None:
    source, alias, dangling = (tmp_path / n for n in ("source", "alias", "dangling"))
    source.write_bytes(b"unchanged")
    try:
        alias.symlink_to(source)
    except (OSError, NotImplementedError) as exc:
        symlink_or_skip(exc, "filesystem identity file symlink")
    try:
        dangling.symlink_to(tmp_path / "missing")
    except (OSError, NotImplementedError) as exc:
        symlink_or_skip(exc, "filesystem identity dangling symlink")
    try:
        _reject_alias(source, alias)
        assert os.path.lexists(dangling) and not dangling.exists()
        with pytest.raises(MediaToolError, match="destination already exists"):
            _reject_existing_destination(dangling)
        rendered = tmp_path / "rendered"
        rendered.write_bytes(b"rendered")
        for destination in (alias, dangling):
            with pytest.raises(MediaToolError) as raised:
                _publish_no_replace(rendered, destination)
            assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
            assert destination.is_symlink()
        assert rendered.read_bytes() == b"rendered"
        assert source.read_bytes() == b"unchanged"
        assert not (tmp_path / "missing").exists()
    finally:
        dangling.unlink()
        alias.unlink()


def test_real_directory_symlink_normalizes_missing_output(tmp_path: Path) -> None:
    target, alias = tmp_path / "actual", tmp_path / "alias"
    target.mkdir()
    try:
        alias.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        symlink_or_skip(exc, "filesystem identity directory symlink")
    try:
        assert normalize_path(alias / "new") == normalize_path(target / "new")
        assert os.path.samefile(alias, target)
        assert not (target / "new").exists()
    finally:
        alias.unlink()


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions require Windows")
def test_real_junction_alias_and_missing_destination(tmp_path: Path) -> None:
    target, alias = tmp_path / "actual", tmp_path / "junction"
    target.mkdir()
    source = target / "source"
    source.write_bytes(b"unchanged")
    env = os.environ.copy()
    env.update(AUTOCUT_TEST_JUNCTION=str(alias), AUTOCUT_TEST_TARGET=str(target))
    # Fixed PowerShell program. Paths are passed as environment data.
    command = ("$ErrorActionPreference='Stop'; "
               "New-Item -ItemType Junction -Path $env:AUTOCUT_TEST_JUNCTION "
               "-Target $env:AUTOCUT_TEST_TARGET | Out-Null")
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env=env, check=True, capture_output=True, timeout=15)
        assert alias.is_junction()
        _reject_alias(source, alias / "source")
        assert normalize_path(alias / "new") == normalize_path(target / "new")
        assert not (target / "new").exists()
        rendered = tmp_path / "rendered"
        rendered.write_bytes(b"rendered")
        for destination in (alias, alias / "source"):
            with pytest.raises(MediaToolError) as raised:
                _publish_no_replace(rendered, destination)
            assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
        assert rendered.read_bytes() == b"rendered"
        assert source.read_bytes() == b"unchanged"
    finally:
        if alias.is_junction():
            os.rmdir(alias)  # Remove the junction entry only.


@pytest.mark.parametrize("kind", ["file", "directory", "hardlink"])
def test_real_publication_conflicts_preserve_entries(tmp_path: Path, kind: str) -> None:
    rendered, destination = tmp_path / "rendered", tmp_path / "destination"
    rendered.write_bytes(b"rendered")
    if kind == "directory":
        destination.mkdir()
        (destination / "child").write_bytes(b"competitor")
    elif kind == "hardlink":
        source = tmp_path / "source"
        source.write_bytes(b"competitor")
        os.link(source, destination)
        assert os.path.samefile(source, destination)
    else:
        destination.write_bytes(b"competitor")
    with pytest.raises(MediaToolError) as raised:
        _publish_no_replace(rendered, destination)
    assert raised.value.category == MediaToolErrorCategory.INVALID_ARGUMENT
    assert rendered.read_bytes() == b"rendered"
    if kind == "directory":
        assert (destination / "child").read_bytes() == b"competitor"
    else:
        assert destination.read_bytes() == b"competitor"


def test_real_publication_and_hardlink_lifetime(tmp_path: Path) -> None:
    rendered, destination = tmp_path / "rendered", tmp_path / "destination"
    rendered.write_bytes(b"rendered")
    _publish_no_replace(rendered, destination)
    if os.name == "nt":
        assert not rendered.exists()
    else:
        assert os.path.samefile(rendered, destination)
        rendered.unlink()
    assert destination.read_bytes() == b"rendered"

    # Exercise the real link primitive on Windows too, without claiming POSIX execution.
    temporary = tmp_path / "temporary"
    linked = tmp_path / "linked"
    temporary.write_bytes(b"linked content")
    os.link(temporary, linked)
    assert os.path.samefile(temporary, linked)
    with pytest.raises(FileExistsError):
        os.link(temporary, linked)
    temporary.unlink()
    assert linked.read_bytes() == b"linked content"
