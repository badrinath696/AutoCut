"""Task 3 contract oracles. The fake only supplies native operations for fault tests."""

import errno
import hashlib
import os
import stat
import subprocess
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from media_tool_capabilities import symlink_or_skip

from app.media_tools import staging
from app.media_tools.process import MediaToolError, run_process
from app.media_tools.process import MediaToolErrorCategory as C
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceLimit,
    ResourceLimitExceededError,
    ResourceNotBudgetedError,
)
from app.media_tools.resources import ResourceDimension as D

LIMITS = {
    D.SOURCE_CLIP_COUNT: 5,
    D.STAGED_SOURCE_BYTES: 128,
    D.AGGREGATE_STAGED_SOURCE_BYTES: 512,
    D.TEMPORARY_DISK_BYTES: 512,
    D.JOB_WALL_MS: 10000,
    D.CLEANUP_DEADLINE_MS: 10000,
}


def tracker(changes=(), *, omit=None):
    limits = LIMITS | dict(changes)
    return ResourceBudgetTracker(ResourceBudget(limits=tuple(
        ResourceLimit(dimension=dimension, maximum=maximum)
        for dimension, maximum in limits.items() if dimension != omit
    )))


def usage(budget, key):
    return {item.dimension: item.used for item in budget.snapshot().counters}[key]


def identity(path):
    info = path.stat()
    return info.st_dev, info.st_ino


class LocalOperations:
    """A test double for the native adapter, never used as evidence of Windows behavior."""

    def __init__(self):
        self.capacity = 10000
        self.created = []
        self.protected = []
        self.events = []

    def verify_root(self, path, hold):
        return path

    def check_directory(self, path, expected):
        if identity(path) != expected:
            raise OSError('directory changed')

    def create_job(self, path):
        job = path / 'job'
        job.mkdir()
        self.created.append(job)
        return job, identity(job)

    def create_file(self, path):
        stream = path.open('xb', buffering=0)
        self.created.append(path)
        return stream, identity(path)

    def verify_file(self, handle, key):
        info = os.fstat(handle.fileno())
        if (info.st_dev, info.st_ino) != key:
            raise OSError('file changed')

    def protect(self, path):
        result = path.open('rb', buffering=0)
        self.protected.append(result)
        return result

    def available(self, path):
        return self.capacity

    def close(self, stream):
        self.events.append('close')
        stream.close()

    def release_job_pin(self):
        pass

    def pinned_job_count(self):
        return 0

    def remove(self, path, key, *, directory=False):
        self.events.append('delete')
        if identity(path) != key:
            raise OSError('replacement')
        path.rmdir() if directory else path.unlink()


@pytest.fixture
def job(tmp_path, monkeypatch):
    a = tmp_path / 'a.bin'
    b = tmp_path / 'b.bin'
    a.write_bytes(b'one' * 3)
    b.write_bytes(b'two' * 5)
    root = tmp_path / 'private'
    root.mkdir()
    ops = LocalOperations()
    monkeypatch.setattr(staging, '_native_operations', lambda: ops)
    return SimpleNamespace(a=a, b=b, root=root, dest=tmp_path / 'unused', ops=ops)


def session(job, budget=None, paths=None, **options):
    return staging.StagingSession(
        [job.a, job.b] if paths is None else paths, job.dest,
        root=job.root, tracker=budget if budget is not None else tracker(), **options,
    )


def assert_clean(job):
    assert list(job.root.iterdir()) == []
    assert job.a.read_bytes() == b'one' * 3
    assert job.b.read_bytes() == b'two' * 5
    assert not job.dest.exists()


def test_order_digests_and_protection_scope(job):
    """T3-VAL-01, T3-STG-01/02, T3-WIN-03 (ordering only), S03/S06/S10."""
    budget = tracker()
    with session(job, budget, [job.a, job.b, job.a], chunk_bytes=2) as copies:
        assert [p.path.read_bytes() for p in copies] == [b'one'*3, b'two'*5, b'one'*3]
        assert [p.sha256 for p in copies] == [
            hashlib.sha256(data).hexdigest() for data in (b'one'*3, b'two'*5, b'one'*3)
        ]
        assert len({identity(p.path) for p in copies}) == 3
        assert all(not stream.closed for stream in job.ops.protected)
        assert usage(budget, D.SOURCE_CLIP_COUNT) == 3
        assert usage(budget, D.STAGED_SOURCE_BYTES) == 15
        assert usage(budget, D.AGGREGATE_STAGED_SOURCE_BYTES) == 33
        assert usage(budget, D.TEMPORARY_DISK_BYTES) == 33
    assert all(stream.closed for stream in job.ops.protected)
    assert_clean(job)


@pytest.mark.parametrize('count', [0, 1])
def test_minimum_count(job, count):
    """T3-VAL-02."""
    budget = tracker()
    with pytest.raises(MediaToolError) as error, session(job, budget, [job.a] * count):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert usage(budget, D.SOURCE_CLIP_COUNT) == 0
    assert job.ops.created == []


@pytest.mark.parametrize('prior,requested,expected', [(2, 3, 5), (2, 4, 2), (0, 5, 5), (0, 6, 0)])
def test_atomic_count(job, prior, requested, expected):
    """T3-RES-02 and S01/S02."""
    budget = tracker()
    budget.consume(D.SOURCE_CLIP_COUNT, prior)
    if prior + requested <= 5:
        with session(job, budget, [job.a] * requested) as copies:
            assert len(copies) == requested
    else:
        with pytest.raises(MediaToolError) as error, session(job, budget, [job.a] * requested):
            pytest.fail('consumer reached')
        assert error.value.category == C.INVALID_ARGUMENT
        cause = error.value.__cause__
        assert isinstance(cause, ResourceLimitExceededError)
        assert (cause.dimension, cause.maximum, cause.current, cause.requested, cause.observed_value) == (
            D.SOURCE_CLIP_COUNT, 5, prior, requested, prior + requested,
        )
        assert job.ops.created == []
    assert usage(budget, D.SOURCE_CLIP_COUNT) == expected
    assert_clean(job)


@pytest.mark.parametrize('dimension', tuple(LIMITS))
def test_missing_budget(job, dimension):
    """T3-RES-01 and S02."""
    with pytest.raises(MediaToolError) as error, session(job, tracker(omit=dimension)):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    cause = error.value.__cause__
    assert isinstance(cause, ResourceNotBudgetedError)
    assert cause.dimension == dimension
    assert job.ops.created == []


@pytest.mark.parametrize('kind, category', [
    ('missing', C.MEDIA_NOT_FOUND), ('empty', C.INVALID_ARGUMENT),
    ('directory', C.INVALID_ARGUMENT), ('special', C.INVALID_ARGUMENT),
    ('existing', C.INVALID_ARGUMENT),
    ('parent-missing', C.INVALID_ARGUMENT), ('denied', C.INVALID_ARGUMENT),
    ('not-a-directory', C.INVALID_ARGUMENT),
])
def test_invalid_paths(job, monkeypatch, kind, category):
    """T3-VAL-03/04/05/07."""
    paths = None
    if kind == 'missing':
        paths = [job.a, job.dest]
    elif kind == 'empty':
        job.dest.touch()
        paths = [job.a, job.dest]
        job.dest = job.root / 'absent'
    elif kind == 'directory':
        paths = [job.a, job.root]
    elif kind == 'special':
        original_stat = Path.stat
        def special_stat(path, *args, **kwargs):
            if path == job.a and kwargs.get('follow_symlinks', True):
                return SimpleNamespace(st_mode=stat.S_IFIFO, st_size=9)
            return original_stat(path, *args, **kwargs)
        monkeypatch.setattr(Path, 'stat', special_stat)
    elif kind == 'existing':
        job.dest = job.a
    elif kind == 'parent-missing':
        job.dest = job.dest / 'child'
    elif kind in {'denied', 'not-a-directory'}:
        original = Path.stat
        denied = (PermissionError(errno.EACCES, 'injected') if kind == 'denied'
                  else NotADirectoryError(errno.ENOTDIR, 'injected'))
        def denied_stat(path, *args, **kwargs):
            if path == job.a:
                raise denied
            return original(path, *args, **kwargs)
        monkeypatch.setattr(Path, 'stat', denied_stat)
    with pytest.raises(MediaToolError) as error, session(job, paths=paths):
        pytest.fail('consumer reached')
    assert error.value.category == category
    if kind in {'denied', 'not-a-directory'}:
        assert error.value.__cause__ is denied
    assert job.ops.created == []


def test_aliases_and_dangling_destination(job):
    """T3-VAL-05/06 and S06."""
    alias = job.a.with_name('media \u00e9 hardlink')
    os.link(job.a, alias)
    symlink = alias.with_name('softlink')
    try:
        symlink.symlink_to(alias)
    except OSError as exc:
        symlink_or_skip(exc, 'staging source symlink')
    with session(job, paths=[alias, job.b, symlink]) as copies:
        assert [item.path.read_bytes() for item in copies] == [b'one'*3, b'two'*5, b'one'*3]
        assert len({identity(item.path) for item in copies}) == 3
    job.dest.symlink_to(job.root / 'missing')
    with pytest.raises(MediaToolError) as error, session(job):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert job.dest.is_symlink()


@pytest.mark.parametrize('dimension, exact, prior, live', [
    (D.STAGED_SOURCE_BYTES, 15, 0, 0),
    (D.AGGREGATE_STAGED_SOURCE_BYTES, 26, 2, 0),
    (D.TEMPORARY_DISK_BYTES, 31, 0, 7),
])
@pytest.mark.parametrize('excess', [0, 1])
def test_byte_limits(job, dimension, exact, prior, live, excess):
    """T3-RES-02 and S02/S03/S05. Exact values calculated from fixture lengths."""
    budget = tracker({dimension: exact - excess})
    budget.consume(D.AGGREGATE_STAGED_SOURCE_BYTES, prior)
    if live:
        budget.observe_peak(D.TEMPORARY_DISK_BYTES, live + 1)
    if not excess:
        with session(job, budget, live_temporary_bytes=live) as copies:
            assert [item.path.stat().st_size for item in copies] == [9, 15]
        assert usage(budget, dimension) == exact
    else:
        with pytest.raises(MediaToolError) as error, session(job, budget, live_temporary_bytes=live):
            pytest.fail('consumer reached')
        assert error.value.category == C.OUTPUT_LIMIT
        cause = error.value.__cause__
        assert isinstance(cause, ResourceLimitExceededError)
        assert (cause.dimension, cause.maximum, cause.observed_value) == (dimension, exact - 1, exact)
        assert usage(budget, dimension) <= exact - 1
    assert_clean(job)


@pytest.mark.parametrize('mode', ['capacity', 'query-error', 'short', 'full', 'interrupted'])
def test_capacity_and_uncertain_writes(job, monkeypatch, mode):
    """T3-STG-05 and S03/S05."""
    budget = tracker()
    injected = OSError(errno.ENOSPC if mode == 'full' else errno.EINTR, 'injected')
    if mode == 'capacity':
        job.ops.capacity = 23
    elif mode == 'query-error':
        def fail(path):
            raise injected
        monkeypatch.setattr(job.ops, 'available', fail)
    else:
        creator = job.ops.create_file
        def create(path):
            stream, key = creator(path)
            if len(job.ops.created) < 3:
                return stream, key
            def write(data):
                stream.write(data[:1])
                if mode == 'short':
                    return 1
                raise injected
            return SimpleNamespace(write=write, close=stream.close, fileno=stream.fileno), key
        monkeypatch.setattr(job.ops, 'create_file', create)
    with pytest.raises(MediaToolError) as error, session(job, budget):
        pytest.fail('consumer reached')
    assert error.value.category == C.PROCESS_FAILED
    if mode in {'capacity', 'query-error'}:
        assert job.ops.created == []
        assert usage(budget, D.AGGREGATE_STAGED_SOURCE_BYTES) == 0
    else:
        assert usage(budget, D.AGGREGATE_STAGED_SOURCE_BYTES) == 24
    if mode in {'query-error', 'full', 'interrupted'}:
        assert error.value.__cause__ is injected
    assert_clean(job)


@pytest.mark.parametrize('mode,category', [
    ('digest', C.INVALID_OUTPUT), ('lock', C.PROCESS_FAILED), ('read', C.PROCESS_FAILED),
    ('swap', C.PROCESS_FAILED),
])
def test_verify_before_exposure(job, monkeypatch, mode, category):
    """T3-STG-03/04, T3-WIN-02 (injected), S08/S10."""
    protect = job.ops.protect
    injected = PermissionError('injected')
    def second(path):
        if job.ops.protected:
            if mode == 'lock':
                raise injected
            if mode == 'digest':
                path.write_bytes(b'bad')
            if mode == 'swap':
                path.rename(path.with_suffix('.foreign'))
                path.write_bytes(b'foreign')
            if mode == 'read':
                handle = protect(path)
                def failed_read(size):
                    raise injected
                return SimpleNamespace(read=failed_read, close=handle.close, fileno=handle.fileno)
        return protect(path)
    monkeypatch.setattr(job.ops, 'protect', second)
    with pytest.raises(MediaToolError) as error, session(job):
        pytest.fail('partial batch exposed')
    assert error.value.category == category
    if mode in {'lock', 'read'}:
        assert error.value.__cause__ is injected
    if mode == 'swap':
        assert sorted(p.read_bytes() for p in (job.root / 'job').iterdir()) == [b'foreign', b'two'*5]
        assert error.value.__notes__
    else:
        assert_clean(job)


def test_source_replacement_between_preflight_and_open(job, monkeypatch):
    """T3-STG-04."""
    create = job.ops.create_job
    def replace(path):
        job.a.rename(path.parent / 'old-original')
        job.a.write_bytes(b'replacement')
        return create(path)
    monkeypatch.setattr(job.ops, 'create_job', replace)
    with pytest.raises(MediaToolError) as error, session(job):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert (job.root.parent / 'old-original').read_bytes() == b'one'*3
    assert job.a.read_bytes() == b'replacement'


def test_observed_stream_not_original_lock(job, monkeypatch):
    """T3-STG-06."""
    protect = job.ops.protect
    def mutate(path):
        job.a.write_bytes(b'caller update')
        return protect(path)
    monkeypatch.setattr(job.ops, 'protect', mutate)
    with session(job) as copies:
        assert copies[0].path.read_bytes() == b'one'*3
        assert copies[0].sha256 == hashlib.sha256(b'one'*3).hexdigest()
    assert job.a.read_bytes() == b'caller update'


@pytest.mark.parametrize('when', ['before', 'rehash', 'last', 'timeout'])
def test_cancellation_and_deadline(job, monkeypatch, when):
    """T3-RES-03 and S04."""
    cancel = threading.Event()
    tick = 3_000_000
    def now():
        return tick
    verify = job.ops.verify_file
    def check(handle, key):
        nonlocal tick
        verify(handle, key)
        if when == 'rehash' and job.ops.protected:
            cancel.set()
        if when == 'last' and len(job.ops.protected) == 2 and handle is job.ops.protected[0]:
            cancel.set()
        if when == 'timeout' and job.ops.protected:
            tick = 10_000_000
    monkeypatch.setattr(job.ops, 'verify_file', check)
    if when == 'before':
        cancel.set()
    budget = tracker({D.JOB_WALL_MS: 10})
    with pytest.raises(MediaToolError) as error, session(
        job, budget, cancellation=cancel, clock_ns=now, started_ns=0,
    ):
        pytest.fail('consumer reached')
    assert error.value.category == (C.TIMEOUT if when == 'timeout' else C.CANCELLED)
    assert_clean(job)


@pytest.mark.parametrize('mode', ['consumer', 'cleanup', 'timeout', 'replace-directory'])
def test_cleanup_precedence(job, monkeypatch, mode):
    """T3-CLN-01 and S06/S09/S10."""
    tick = 0
    real_close = job.ops.close
    primary = LookupError('consumer failure')
    secondary = OSError('injected close')
    in_cleanup = False
    def close(handle):
        nonlocal tick
        real_close(handle)
        if in_cleanup and mode == 'timeout':
            tick = 10_000_000_000
        if in_cleanup and mode in {'consumer', 'cleanup'} and handle is job.ops.protected[0]:
            raise secondary
    monkeypatch.setattr(job.ops, 'close', close)
    original_check = job.ops.check_directory
    def replace_before_check(path, key):
        if in_cleanup and mode == 'replace-directory':
            path.rename(path.with_suffix('.saved'))
            path.mkdir()
            (path / 'foreign').write_bytes(b'foreign')
        original_check(path, key)
    monkeypatch.setattr(job.ops, 'check_directory', replace_before_check)
    with pytest.raises((MediaToolError, LookupError)) as error, session(job, clock_ns=lambda: tick):
        in_cleanup = True
        if mode == 'consumer':
            raise primary
    if mode == 'consumer':
        assert error.value is primary
    elif mode == 'timeout':
        assert error.value.category == C.TIMEOUT
    else:
        assert error.value.category == C.PROCESS_FAILED
    assert any('remain' in note.lower() for note in error.value.__notes__)
    if mode == 'replace-directory':
        assert (job.root / 'job' / 'foreign').read_bytes() == b'foreign'
        assert len(list((job.root / 'job.saved').iterdir())) == 2


def test_platform_gate(monkeypatch):
    """T3-XPL-01."""
    monkeypatch.setattr(staging, '_IS_WINDOWS', False)
    with pytest.raises(MediaToolError) as error:
        staging._native_operations()
    assert error.value.category == C.TOOL_UNAVAILABLE


@pytest.fixture
def native_private_root(tmp_path):
    if os.name != 'nt':
        pytest.skip('native staging requires Windows NTFS')
    # The host's ordinary Temp directory can have unrelated access grants.
    # Create a fresh test-owned directory below the profile's LocalAppData.
    with tempfile.TemporaryDirectory(prefix='autocut-staging-test-', dir=os.environ['LOCALAPPDATA']) as directory:
        yield _private_fixture_root(Path(directory))


def _private_fixture_root(root):
    user = run_process(('whoami.exe', '/user', '/fo', 'csv', '/nh'), timeout_seconds=5).stdout
    import csv
    sid = next(csv.reader(user.strip().splitlines()))[1]
    for options in (
        ('/grant:r', f'*{sid}:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F'),
        ('/inheritance:r',),
        ('/remove:g', '*S-1-3-4'),
    ):
        result = run_process(('icacls.exe', root, *options), timeout_seconds=5)
        assert result.exit_code == 0, result.stderr
    return root


def test_native_lock_and_cleanup(native_private_root, tmp_path):
    """T3-WIN-01/03 and S07/S08, real Write/Read/Delete sharing and its control."""
    a, b = tmp_path / 'α.bin', tmp_path / 'b.bin'
    a.write_bytes(b'first')
    b.write_bytes(b'second')
    dest = tmp_path / 'unused'
    root = native_private_root
    control = root / 'unprotected-control'
    control.write_bytes(b'control')
    with control.open('r+b') as writable:
        assert writable.write(b'control') == 7
    control.unlink()
    with staging.StagingSession([a,b,a], dest, root=root, tracker=tracker()) as copies:
        path = copies[0].path
        sibling = path.parent / 'hard-link'
        os.link(path, sibling)
        try:
            with path.open('rb') as one, sibling.open('rb') as two:
                assert one.read() == two.read() == b'first'
            native = staging._native_operations()
            def attempt_generic_write():
                handle = native._open(path, 0x40000000, 3, 3)
                native.close_root(handle)
            for mutate in (
                lambda: path.open('r+b').close(), lambda: path.open('wb').close(), path.unlink,
                attempt_generic_write,
                lambda: path.rename(path.with_suffix('.moved')),
                lambda: os.replace(a, path), lambda: sibling.open('r+b'),
            ):
                with pytest.raises(OSError) as error:
                    mutate()
                assert error.value.winerror in {5, 32} or error.value.errno == errno.EACCES
                print(f'protected mutation denied: WinError {getattr(error.value, "winerror", None)}, errno {error.value.errno}')
            assert path.read_bytes() == b'first'
        finally:
            sibling.unlink()
    assert list(root.iterdir()) == []
    assert a.read_bytes() == b'first' and b.read_bytes() == b'second' and not dest.exists()


def test_native_unsafe_root_and_junction(native_private_root, tmp_path):
    """S07: native reparse rejection and untrusted allow ACE rejection."""
    a = tmp_path / 'a'
    a.write_bytes(b'x')
    root = native_private_root
    link = tmp_path / 'junction'
    environment = os.environ | {'AUTOCUT_TEST_JUNCTION': str(link), 'AUTOCUT_TEST_TARGET': str(root)}
    subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
         ("$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path "
          "$env:AUTOCUT_TEST_JUNCTION -Target $env:AUTOCUT_TEST_TARGET | Out-Null")],
        env=environment, check=True, capture_output=True, timeout=5,
    )
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], tmp_path / 'new', root=link, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    link.rmdir()
    result = run_process(('icacls.exe', root, '/grant', '*S-1-1-0:(OI)(CI)RX'), timeout_seconds=5)
    assert result.exit_code == 0
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], tmp_path / 'new', root=root, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert list(root.iterdir()) == []


def test_native_conflicting_writer(native_private_root, tmp_path, monkeypatch):
    """T3-WIN-02 and S08: real conflicting handle, no partial exposure."""
    a = tmp_path / 'source'
    a.write_bytes(b'source data')
    ops = staging._native_operations()
    protect = ops.protect
    seen = []
    def prevent_lock(path):
        with path.open('r+b'):
            try:
                return protect(path)
            except OSError as cause:
                seen.append(cause)
                raise
    monkeypatch.setattr(ops, 'protect', prevent_lock)
    monkeypatch.setattr(staging, '_native_operations', lambda: ops)
    with pytest.raises(MediaToolError) as failure, staging.StagingSession(
        [a,a], tmp_path/'unused', root=native_private_root, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert failure.value.category == C.PROCESS_FAILED
    assert failure.value.__cause__ is seen[0]
    assert seen[0].winerror == 32
    assert list(native_private_root.iterdir()) == []
    print(f'native conflicting writer: WinError {seen[0].winerror}')


def test_missing_native_capability(monkeypatch):
    """T3-WIN-02, S07/S08: absence is distinct from failed acquisition."""
    monkeypatch.setattr(staging, '_IS_WINDOWS', True)
    error = AttributeError('injected missing CreateFileW')
    def missing():
        raise error
    monkeypatch.setattr(staging, '_WindowsOperations', missing)
    with pytest.raises(MediaToolError) as failure:
        staging._native_operations()
    assert failure.value.category == C.TOOL_UNAVAILABLE
    assert failure.value.__cause__ is error


@pytest.mark.parametrize('directory', [False, True])
def test_native_isolation_rechecked_before_sensitive_write(native_private_root, tmp_path, monkeypatch, directory):
    """S07: an untrusted inheritable/effective grant on an actual owned object."""
    a = tmp_path / 'source'
    a.write_bytes(b'must not be copied')
    dest = tmp_path / 'unused'
    ops = staging._native_operations()
    original_security = ops._verify_acl
    original_write = ops.write_file
    writes = []
    def record_write(*args):
        writes.append(args[2])
        return original_write(*args)
    monkeypatch.setattr(ops, 'write_file', record_write)
    handles = []
    def unsafe_security(handle, path, *, private):
        # Inspect the native objects first. Inject the owner check's policy
        # failure at the job or empty-file boundary on this controlled host.
        original_security(handle, path, private=private)
        if directory and path.name.startswith('autocut-') and path.parent == native_private_root:
            handles.append(handle)
            raise MediaToolError(C.INVALID_ARGUMENT, 'injected job isolation failure')
        if not directory and private and path == Path():
            handles.append(handle)
            raise MediaToolError(C.INVALID_ARGUMENT, 'injected empty-file isolation failure')
    monkeypatch.setattr(ops, '_verify_acl', unsafe_security)
    monkeypatch.setattr(staging, '_native_operations', lambda: ops)
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], dest, root=native_private_root, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert handles
    assert writes == []
    assert a.read_bytes() == b'must not be copied' and not dest.exists()
    if directory:
        # The injected job isolation failure also prevents authorized removal.
        assert any('staging remains' in note for note in error.value.__notes__)
    assert all(path.stat().st_size == 0 for path in native_private_root.rglob('*.media'))


@pytest.mark.parametrize('elapsed, cause', [(1, False), (2, True)])
@pytest.mark.parametrize('phase', [D.JOB_WALL_MS, D.CLEANUP_DEADLINE_MS])
def test_clock_boundary(job, monkeypatch, elapsed, cause, phase):
    """S04/S09: exact deadline is timeout with no fabricated exception."""
    tick = 0
    budget = tracker({phase: 1})
    verify = job.ops.verify_file
    close = job.ops.close
    def tick_at_verification(handle, key):
        nonlocal tick
        verify(handle, key)
        if phase == D.JOB_WALL_MS and job.ops.protected:
            tick = elapsed * 1_000_000
    in_cleanup = False
    def tick_at_cleanup(handle):
        nonlocal tick
        close(handle)
        if phase == D.CLEANUP_DEADLINE_MS and in_cleanup:
            tick = elapsed * 1_000_000
    monkeypatch.setattr(job.ops, 'verify_file', tick_at_verification)
    monkeypatch.setattr(job.ops, 'close', tick_at_cleanup)
    with pytest.raises(MediaToolError) as error, session(job, budget, clock_ns=lambda: tick):
        assert phase == D.CLEANUP_DEADLINE_MS
        in_cleanup = True
    assert error.value.category == C.TIMEOUT
    if cause:
        failure = error.value.__cause__
        assert isinstance(failure, ResourceLimitExceededError)
        assert failure.dimension == phase and failure.maximum == 1 and failure.observed_value == 2
    else:
        assert error.value.__cause__ is None
        assert usage(budget, phase) == 1


def test_native_operational_security_failure(native_private_root, tmp_path, monkeypatch):
    """S07: a query failure preserves its operating-system cause."""
    a = tmp_path / 'a'
    a.write_bytes(b'content')
    ops = staging._native_operations()
    exception = OSError('injected security query failure')
    def query(*args):
        raise exception
    monkeypatch.setattr(ops, 'security', query)
    monkeypatch.setattr(staging, '_native_operations', lambda: ops)
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], tmp_path/'unused', root=native_private_root, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.PROCESS_FAILED
    assert error.value.__cause__ is exception
    assert list(native_private_root.iterdir()) == []


def test_native_same_basenames_and_independent_jobs(native_private_root, tmp_path):
    """T3-STG-02: nested overlapping sessions get distinct owned identities."""
    (tmp_path / 'first').mkdir()
    (tmp_path / 'second').mkdir()
    first = tmp_path / 'first' / 'source.bin'
    second = tmp_path / 'second' / 'source.bin'
    first.write_bytes(b'first')
    second.write_bytes(b'second')
    dest = tmp_path / 'unused'
    def new_session():
        return staging.StagingSession(
            [first, second], dest, root=native_private_root, tracker=tracker(),
        )
    with new_session() as one:
        with new_session() as two:
            assert len({identity(copy.path) for copy in (*one, *two)}) == 4
            assert one[0].path.parent != two[0].path.parent
            assert [copy.path.read_bytes() for copy in two] == [b'first', b'second']
        assert all(copy.path.exists() for copy in one)
    assert list(native_private_root.iterdir()) == []
    assert first.read_bytes() == b'first' and second.read_bytes() == b'second'


@pytest.mark.parametrize('acl_variant', ['parent-delete-child', 'unsafe-inherited-read'])
def test_native_ancestor_and_inherited_acl_rejection(native_private_root, tmp_path, acl_variant):
    """S07: actual native parent deletion rights and inherited file access."""
    outer = native_private_root / 'ancestor'
    outer.mkdir()
    child = outer / 'child'
    child.mkdir()
    if acl_variant == 'parent-delete-child':
        _private_fixture_root(child)
        result = run_process(('icacls.exe', outer, '/grant', '*S-1-1-0:(DC)'), timeout_seconds=5)
    else:
        result = run_process(('icacls.exe', outer, '/grant', '*S-1-1-0:(OI)(CI)RX'), timeout_seconds=5)
    assert result.exit_code == 0
    a = tmp_path / 'a'
    a.write_bytes(b'source')
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], tmp_path/'unused', root=child, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert list(child.iterdir()) == []
    assert a.read_bytes() == b'source'


@pytest.mark.parametrize('variant', ['owner', 'network', 'no-acls'])
def test_native_policy_faults(native_private_root, tmp_path, monkeypatch, variant):
    """S07: capability faults are distinct from observed native ACL tests."""
    a = tmp_path / 'a'
    a.write_bytes(b'source')
    ops = staging._native_operations()
    if variant == 'owner':
        sid = ops._sid
        calls = 0
        def foreign(value):
            nonlocal calls
            calls += 1
            return 'S-1-5-7' if calls == 1 else sid(value)
        monkeypatch.setattr(ops, '_sid', foreign)
    elif variant == 'network':
        monkeypatch.setattr(ops, 'drive_type', lambda _: 4)
    else:
        volume = ops.volume_info
        def without_acl(handle, name, length, serial, component, flags, fs, fs_length):
            success = volume(handle, name, length, serial, component, flags, fs, fs_length)
            flags._obj.value &= ~8
            return success
        monkeypatch.setattr(ops, 'volume_info', without_acl)
    monkeypatch.setattr(staging, '_native_operations', lambda: ops)
    with pytest.raises(MediaToolError) as error, staging.StagingSession(
        [a,a], tmp_path/'unused', root=native_private_root, tracker=tracker(),
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert list(native_private_root.iterdir()) == []
    assert a.read_bytes() == b'source'


def test_replaced_staged_path_during_cleanup_is_preserved(job, monkeypatch):
    """S06/S09: a foreign staged-file replacement must survive cleanup."""
    original = job.ops.check_directory
    active = False
    displaced = None
    def substitute(path, key):
        nonlocal displaced
        if active and displaced is None:
            old = job.ops.created[1]
            displaced = old.with_name('saved')
            old.rename(displaced)
            old.write_bytes(b'foreign')
        original(path, key)
    monkeypatch.setattr(job.ops, 'check_directory', substitute)
    with pytest.raises(MediaToolError) as error, session(job):
        active = True
    assert error.value.category == C.PROCESS_FAILED
    assert displaced.read_bytes() == b'one'*3
    assert job.ops.created[1].read_bytes() == b'foreign'
    assert not job.ops.created[2].exists()
    assert any('files=1' in note for note in error.value.__notes__)


def test_resource_cause_identity_survives_cleanup_failure(job, monkeypatch):
    """S02/S09: preserve the instance raised by the shared tracker."""
    budget = tracker()
    aggregate = ResourceLimitExceededError(
        D.AGGREGATE_STAGED_SOURCE_BYTES, maximum=10, observed_value=24,
        current=9, requested=15,
    )
    consume = ResourceBudgetTracker.consume
    def fault(self, dimension, amount):
        if dimension == D.AGGREGATE_STAGED_SOURCE_BYTES and amount == 15:
            raise aggregate
        return consume(self, dimension, amount)
    monkeypatch.setattr(ResourceBudgetTracker, 'consume', fault)
    close = job.ops.close
    def fail_close(handle):
        close(handle)
        if handle in job.ops.protected:
            raise OSError('secondary close failure')
    monkeypatch.setattr(job.ops, 'close', fail_close)
    with pytest.raises(MediaToolError) as error, session(job, budget):
        pytest.fail('consumer reached')
    assert error.value.category == C.OUTPUT_LIMIT
    assert error.value.__cause__ is aggregate
    assert usage(budget, D.AGGREGATE_STAGED_SOURCE_BYTES) == 9
    assert any('secondary close failure' in note for note in error.value.__notes__)


def test_copy_cancellation_charges_only_completed_chunk(job, monkeypatch):
    """T3-RES-03 and S03/S04: cancel immediately after first actual write."""
    cancelled = threading.Event()
    create = job.ops.create_file
    budget = tracker()
    writes = []
    def create_and_interrupt(path):
        stream, key = create(path)
        def write(data):
            size = stream.write(data)
            writes.append(bytes(data))
            cancelled.set()
            return size
        return SimpleNamespace(write=write, close=stream.close, fileno=stream.fileno), key
    monkeypatch.setattr(job.ops, 'create_file', create_and_interrupt)
    with pytest.raises(MediaToolError) as error, session(
        job, budget, chunk_bytes=3, cancellation=cancelled,
    ):
        pytest.fail('consumer reached')
    assert error.value.category == C.CANCELLED
    assert writes == [b'one']
    assert usage(budget, D.AGGREGATE_STAGED_SOURCE_BYTES) == 3
    assert usage(budget, D.TEMPORARY_DISK_BYTES) == 3
    assert_clean(job)


@pytest.mark.parametrize('primary_case, expected', [
    ('copy', C.PROCESS_FAILED), ('lock', C.PROCESS_FAILED), ('digest', C.INVALID_OUTPUT),
    ('cancel', C.CANCELLED), ('timeout', C.TIMEOUT),
])
def test_primary_failure_with_secondary_release(job, monkeypatch, primary_case, expected):
    """T3-CLN-01 and S09: failure after one clip cannot be masked by disposal."""
    tick = 0
    event = threading.Event()
    injected = OSError('primary device failure')
    native = job.ops.protect
    create = job.ops.create_file
    close = job.ops.close
    release_attempts = []
    def create_or_fail(path):
        if job.ops.protected and primary_case == 'copy':
            raise injected
        return create(path)
    def protect_or_fail(path):
        nonlocal tick
        if job.ops.protected:
            if primary_case == 'lock':
                raise injected
            if primary_case == 'digest':
                path.write_bytes(b'altered')
            if primary_case == 'cancel':
                event.set()
            if primary_case == 'timeout':
                tick = 10_000_000_000
        return native(path)
    def close_or_fail(handle):
        close(handle)
        if handle in job.ops.protected:
            release_attempts.append(handle)
            if handle is job.ops.protected[0]:
                raise OSError('injected uncertain release')
    monkeypatch.setattr(job.ops, 'create_file', create_or_fail)
    monkeypatch.setattr(job.ops, 'protect', protect_or_fail)
    monkeypatch.setattr(job.ops, 'close', close_or_fail)
    with pytest.raises(MediaToolError) as error, session(job, cancellation=event, clock_ns=lambda: tick):
        pytest.fail('consumer reached')
    assert error.value.category == expected
    if primary_case in {'copy', 'lock'}:
        assert error.value.__cause__ is injected
    else:
        assert error.value.__cause__ is None
    assert release_attempts == job.ops.protected
    assert any('injected uncertain release' in note for note in error.value.__notes__)
    assert any('staging remains' in note for note in error.value.__notes__)
    assert 'delete' not in job.ops.events


def test_invalid_root_and_malformed_budget(job):
    """D07/D09: malformed configuration is distinct from missing budget."""
    malformed = tuple(
        ResourceLimit.model_construct(dimension=key, maximum=0 if key == D.JOB_WALL_MS else value)
        for key, value in LIMITS.items()
    )
    budget = ResourceBudgetTracker(ResourceBudget.model_construct(limits=malformed))
    with pytest.raises(MediaToolError) as error, session(job, budget):
        pytest.fail('consumer reached')
    assert error.value.category == C.INVALID_ARGUMENT
    assert error.value.__cause__ is None
    job.root = ''
    with pytest.raises(MediaToolError) as invalid, session(job):
        pytest.fail('consumer reached')
    assert invalid.value.category == C.INVALID_ARGUMENT
    assert isinstance(invalid.value.__cause__, ValueError)
    assert job.ops.created == []
