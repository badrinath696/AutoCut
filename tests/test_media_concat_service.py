import errno
from types import SimpleNamespace

import pytest

from app.media_tools.concatenation import service
from app.media_tools.concatenation.service import _publish_no_replace
from app.media_tools.process import MediaToolError
from app.media_tools.staging import StagingDiskFullError


def test_t8_42_competing_destination_survives(tmp_path):
    output = tmp_path / "temporary.nut"
    destination = tmp_path / "destination.nut"
    output.write_bytes(b"render fixture")
    destination.write_bytes(b"competing file")
    with pytest.raises(MediaToolError) as failure:
        _publish_no_replace(output, destination)
    assert isinstance(failure.value.__cause__, FileExistsError)
    assert output.read_bytes() == b"render fixture"
    assert destination.read_bytes() == b"competing file"


@pytest.mark.parametrize("platform", ["nt", "posix"])
@pytest.mark.parametrize("error_number", [errno.EXDEV, errno.EACCES, errno.ENOSPC])
def test_t8_38_43_atomic_failure_preserves_cause_and_has_no_fallback(
    monkeypatch,
    tmp_path,
    platform,
    error_number,
):
    source, target = tmp_path / "render.nut", tmp_path / "destination.nut"
    source.write_bytes(b"fixture")
    calls = []
    original = OSError(error_number, "private filesystem detail")

    def fail(old, new):
        calls.append((old, new))
        raise original

    operations = {"rename" if platform == "nt" else "link": fail}
    monkeypatch.setattr(service, "os", SimpleNamespace(name=platform, **operations))
    with pytest.raises(MediaToolError) as failure:
        _publish_no_replace(source, target)
    assert failure.value.category.value == "process_failed"
    assert isinstance(failure.value, StagingDiskFullError) == (
        error_number == errno.ENOSPC
    )
    assert failure.value.__cause__ is original
    assert "private filesystem detail" not in str(failure.value)
    assert calls == [(source, target)]
    assert source.read_bytes() == b"fixture" and not target.exists()
