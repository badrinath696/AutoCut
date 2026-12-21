"""T3-FFM-01 and S08. Native protection during real synthetic media reads."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from media_tool_capabilities import media_tool_or_skip
from test_media_staging import native_private_root as staging_root_fixture
from test_media_staging import tracker

from app.media_tools.ffprobe import inspect_media
from app.media_tools.process import run_process
from app.media_tools.resources import ResourceDimension as D
from app.media_tools.staging import StagingSession

private_root = staging_root_fixture


def test_real_media_reads_under_native_protection(private_root, tmp_path):
    ffmpeg = media_tool_or_skip('ffmpeg')
    ffprobe = media_tool_or_skip('ffprobe')
    sizes = [(32, 24), (48, 32)]
    files = []
    for index, (width, height) in enumerate(sizes):
        path = tmp_path / f'source-{index}.mkv'
        result = run_process([
            ffmpeg.executable_path, '-nostdin', '-v', 'error', '-n', '-f', 'lavfi',
            '-i', f'testsrc2=s={width}x{height}:r=5:d=0.4',
            '-an', '-c:v', 'ffv1', '-threads', '1', '-fflags', '+bitexact',
            '-flags:v', '+bitexact', path,
        ], timeout_seconds=10)
        assert result.exit_code == 0, result.stderr
        files.append(path)
    expected = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    budget = tracker({
        D.STAGED_SOURCE_BYTES: 1 << 20,
        D.AGGREGATE_STAGED_SOURCE_BYTES: 2 << 20,
        D.TEMPORARY_DISK_BYTES: 2 << 20,
    })
    destination = tmp_path / 'unused'
    with StagingSession(files, destination, root=private_root, tracker=budget) as copies:
        for copy, digest, (width, height) in zip(copies, expected, sizes, strict=True):
            assert copy.sha256 == digest == hashlib.sha256(copy.path.read_bytes()).hexdigest()
            metadata = inspect_media(copy.path, tool_info=ffprobe, timeout_seconds=10)
            assert len(metadata.video_streams) == 1
            assert not metadata.audio_streams
            video = metadata.video_streams[0]
            assert (video.width, video.height, video.codec_name) == (width, height, 'ffv1')
            with ThreadPoolExecutor(max_workers=1) as pool:
                decoding = pool.submit(run_process, [
                    ffmpeg.executable_path, '-nostdin', '-v', 'error', '-i', copy.path,
                    '-map', '0:v:0', '-progress', 'pipe:1', '-f', 'null', os.devnull,
                ], timeout_seconds=10)
                with pytest.raises(OSError) as write:
                    copy.path.open('r+b')
                with pytest.raises(OSError) as delete:
                    copy.path.unlink()
                result = decoding.result(timeout=15)
            assert result.exit_code == 0, result.stderr
            assert 'progress=end' in result.stdout.splitlines()
            assert [line for line in result.stdout.splitlines() if line.startswith('frame=')][-1] == 'frame=2'
            assert hashlib.sha256(copy.path.read_bytes()).hexdigest() == digest
            print(f'ffv1 {width}x{height}, 2 decoded frames, SHA-256 {digest}, '
                  f'write errno {write.value.errno}, delete WinError {delete.value.winerror}')
    assert list(private_root.iterdir()) == []
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in files] == expected
    assert not destination.exists()
