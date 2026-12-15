from __future__ import annotations

import io
import queue
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.media_tools import process
from app.media_tools.process import MediaToolError, MediaToolErrorCategory, run_process
from app.media_tools.resources import (
    ResourceBudget,
    ResourceBudgetTracker,
    ResourceDimension,
    ResourceLimit,
)


def tracker():
    return ResourceBudgetTracker(ResourceBudget(limits=(
        ResourceLimit(dimension=ResourceDimension.EVIDENCE_BYTES, maximum=10000),
        ResourceLimit(dimension=ResourceDimension.FFPROBE_PROCESS_MS, maximum=5000),
        ResourceLimit(dimension=ResourceDimension.TERMINATION_GRACE_MS, maximum=100),
        ResourceLimit(dimension=ResourceDimension.CLEANUP_DEADLINE_MS, maximum=500),
    )))


def tracker_with_cleanup(cleanup_ms):
    return ResourceBudgetTracker(ResourceBudget(limits=(
        ResourceLimit(dimension=ResourceDimension.EVIDENCE_BYTES, maximum=10000),
        ResourceLimit(dimension=ResourceDimension.FFPROBE_PROCESS_MS, maximum=5000),
        ResourceLimit(dimension=ResourceDimension.TERMINATION_GRACE_MS, maximum=100),
        ResourceLimit(dimension=ResourceDimension.CLEANUP_DEADLINE_MS, maximum=cleanup_ms),
    )))


def _reap_test_child(child):
    if child.poll() is None:
        child.kill()
    try:
        child.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=2.0)


def test_inherited_pipe_handle_is_bounded_and_never_reports_success():
    code="import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time; time.sleep(2.5)']); print('parent-done')"
    started=time.monotonic()
    error, _ = _run_with_watchdog([sys.executable,'-c',code], timeout_seconds=3)
    # One 1.0-second drain deadline plus process startup fits; a reset deadline
    # in the exception handler would push this above this tolerance.
    assert time.monotonic()-started < 1.7
    assert isinstance(error,MediaToolError)
    assert error.category == MediaToolErrorCategory.PROCESS_FAILED


class FakeChild:
    def __init__(self): self.returncode=None; self.calls=[]; self.stdout=self.stderr=None
    def poll(self): return self.returncode
    def terminate(self): self.calls.append('terminate')
    def kill(self): self.calls.append('kill'); self.returncode=-9
    def wait(self,timeout=None):
        self.calls.append(('wait',timeout))
        assert timeout is not None, "cleanup must never call wait(timeout=None)"
        if self.returncode is None: raise subprocess.TimeoutExpired('fake',timeout)
        return self.returncode

class FakeReader:
    name='reader'; ident=1
    def __init__(self,clock): self.timeouts=[]; self.alive=True; self.clock=clock
    def join(self,timeout=None): self.timeouts.append(timeout); self.clock[0]+=0.1; self.alive=False
    def is_alive(self): return self.alive


def test_cleanup_escalates_and_shares_deadline_across_readers(monkeypatch):
    clock=[100.0]
    monkeypatch.setattr(process.time,'monotonic',lambda:clock[0])
    child=FakeChild(); a=FakeReader(clock); b=FakeReader(clock)
    assert process._cleanup_interrupted_child(child,[a,b]) == []
    assert child.calls[0]=='terminate' and 'kill' in child.calls
    assert len(a.timeouts)==len(b.timeouts)==1
    assert b.timeouts[0] < a.timeouts[0]


def test_buffered_cleanup_uses_expired_deadline_without_resetting_budget(monkeypatch):
    clock=[100.0]
    monkeypatch.setattr(process.time,'monotonic',lambda:clock[0])
    child=FakeChild(); reader=FakeReader(clock)
    process._cleanup_interrupted_child(child,[reader],deadline=99.0)
    waits=[call[1] for call in child.calls if isinstance(call,tuple) and call[0]=='wait']
    assert waits and all(timeout == 0 for timeout in waits)
    assert reader.timeouts == [0]


def test_buffered_runner_does_not_retry_cleanup_after_cleanup_failure(monkeypatch):
    class ClosingFailureStream(io.BufferedReader):
        def __init__(self):
            super().__init__(io.BytesIO(b""))
        def close(self):
            super().close()
            raise RuntimeError("injected close failure")

    child=FakeChild(); child.returncode=0
    child.stdout=ClosingFailureStream(); child.stderr=ClosingFailureStream()
    monkeypatch.setattr(process.subprocess,"Popen",lambda *a,**k:child)
    cleanup_calls=[]
    monkeypatch.setattr(process,"_cleanup_interrupted_child",
                        lambda *a,**k: cleanup_calls.append((a,k)) or [])
    with pytest.raises(RuntimeError,match="injected close failure"):
        run_process([sys.executable,"-c","pass"])
    assert cleanup_calls == []


def test_incremental_cleanup_uses_one_deadline_across_readers_and_escalation(monkeypatch):
    clock=[50.0]
    monkeypatch.setattr(process.time,'monotonic',lambda:clock[0])
    child=FakeChild(); a=FakeReader(clock); b=FakeReader(clock)
    stop=threading.Event()
    errors=process._cleanup_incremental(
        child,[a,b],queue.Queue(maxsize=1),stop,
        grace_ms=500,cleanup_ms=250,deadline=50.15,
    )
    assert 'terminate' in child.calls and 'kill' in child.calls
    waits=[call[1] for call in child.calls if isinstance(call,tuple) and call[0]=='wait']
    assert waits[0] == pytest.approx(0.15)
    assert waits[-1] == pytest.approx(0.15)
    assert a.timeouts == [pytest.approx(0.15)]
    assert b.timeouts == [pytest.approx(0.05)]
    assert errors == []


def test_incremental_cleanup_with_expired_deadline_does_not_allocate_another(monkeypatch):
    clock=[8.0]
    monkeypatch.setattr(process.time,'monotonic',lambda:clock[0])
    child=FakeChild(); reader=FakeReader(clock)
    errors=process._cleanup_incremental(
        child,[reader],queue.Queue(maxsize=1),threading.Event(),
        grace_ms=100,cleanup_ms=500,deadline=7.0,
    )
    assert [call[1] for call in child.calls if isinstance(call,tuple) and call[0]=='wait'] == [0, 0]
    assert reader.timeouts == [0.0]
    assert errors == []


def test_incremental_finalizer_failure_does_not_retry_completed_cleanup(monkeypatch):
    cleanup_calls=[]
    monkeypatch.setattr(process,"_cleanup_incremental",
                        lambda *a,**k: cleanup_calls.append((a,k)) or [])
    def fail_finalization():
        raise ValueError("primary finalizer failure")
    with pytest.raises(ValueError,match="primary finalizer failure"):
        process.run_process_incremental(
            [sys.executable,"-c","print('ready')"],lambda _:None,
            resource_tracker=tracker(),finalize_consumer=fail_finalization,
        )
    assert cleanup_calls == []


def test_cleanup_failure_does_not_replace_primary_consumer_exception(monkeypatch):
    monkeypatch.setattr(process,'_cleanup_incremental',lambda *a,**k:[RuntimeError('cleanup secondary')])
    with pytest.raises(ValueError,match='primary consumer') as caught:
        process.run_process_incremental([sys.executable,'-c','print(1)'],
            lambda _: (_ for _ in ()).throw(ValueError('primary consumer')),resource_tracker=tracker())
    assert any('cleanup secondary' in note for note in getattr(caught.value,'__notes__',[]))




class CloseProbe:
    def __init__(self): self.close_called = False
    def close(self): self.close_called = True


def test_cleanup_never_closes_pipe_while_reader_is_alive(monkeypatch):
    child = FakeChild()
    child.returncode = 0
    child.stdout = CloseProbe()
    child.stderr = CloseProbe()
    class BlockedReader(FakeReader):
        def join(self, timeout=None): self.timeouts.append(timeout)
    readers = [BlockedReader([0.0]), BlockedReader([0.0])]
    monkeypatch.setattr(process.time, "monotonic", lambda: 0.0)
    errors = process._cleanup_interrupted_child(child, readers)
    assert any("exceeded cleanup deadline" in str(error) for error in errors)
    assert not child.stdout.close_called and not child.stderr.close_called


def test_terminate_and_kill_failures_are_reported_without_unbounded_wait(monkeypatch):
    class FailingChild(FakeChild):
        def terminate(self): self.calls.append("terminate"); raise OSError("terminate denied")
        def kill(self): self.calls.append("kill"); raise OSError("kill denied")
    child = FailingChild()
    monkeypatch.setattr(process.time, "monotonic", lambda: 10.0)
    errors = process._cleanup_interrupted_child(child, [])
    assert any("terminate denied" in str(error) for error in errors)
    assert any("kill denied" in str(error) for error in errors)
    waits=[call[1] for call in child.calls if isinstance(call,tuple) and call[0]=='wait']
    assert waits and all(timeout is not None for timeout in waits)


def test_partial_reader_startup_failure_cleans_up_child(monkeypatch):
    real_popen = subprocess.Popen
    children = []
    def capture_popen(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(process.subprocess, "Popen", capture_popen)
    real_start = threading.Thread.start
    count = 0
    threads = []
    def start(thread):
        nonlocal count
        count += 1
        threads.append(thread)
        if count == 2:
            raise RuntimeError("second reader startup failed")
        return real_start(thread)
    monkeypatch.setattr(threading.Thread, "start", start)
    try:
        with pytest.raises(RuntimeError, match="second reader startup failed"):
            run_process([sys.executable, "-c", "import time; time.sleep(5)"], timeout_seconds=2)
        assert threads[0].ident is not None
        assert not threads[0].is_alive()
        assert children[0].returncode is not None
        assert children[0].stdout.closed and children[0].stderr.closed
    finally:
        if children:
            _reap_test_child(children[0])
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=2.0)


@pytest.mark.parametrize("failed_start", [1, 2])
def test_incremental_reader_startup_failure_cleans_up_owned_and_unstarted_streams(
    monkeypatch, failed_start
):
    real_popen = subprocess.Popen
    children = []
    def capture_popen(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(process.subprocess, "Popen", capture_popen)

    real_thread = threading.Thread
    readers = []
    def make_thread(*args, **kwargs):
        thread = real_thread(*args, **kwargs)
        readers.append(thread)
        return thread
    monkeypatch.setattr(process.threading, "Thread", make_thread)

    real_start = real_thread.start
    start_count = 0
    def fail_selected_start(thread):
        nonlocal start_count
        if thread.name.startswith("media-"):
            start_count += 1
            if start_count == failed_start:
                raise RuntimeError(f"reader start {failed_start} failed")
        return real_start(thread)
    monkeypatch.setattr(real_thread, "start", fail_selected_start)

    real_cleanup = process._cleanup_incremental
    def cleanup_then_fail(*args, **kwargs):
        real_cleanup(*args, **kwargs)
        raise RuntimeError("secondary startup cleanup failure")
    monkeypatch.setattr(process, "_cleanup_incremental", cleanup_then_fail)

    try:
        with pytest.raises(RuntimeError, match=f"reader start {failed_start} failed") as caught:
            process.run_process_incremental(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                lambda _chunk: None,
                resource_tracker=tracker(),
            )

        assert any("secondary startup cleanup failure" in note for note in caught.value.__notes__)
        assert children[0].returncode is not None
        assert children[0].stdout.closed and children[0].stderr.closed
        assert len(readers) == 2
        assert (readers[0].ident is None) if failed_start == 1 else (readers[0].ident is not None)
        assert readers[1].ident is None
        assert all(not reader.is_alive() for reader in readers)
    finally:
        if children:
            _reap_test_child(children[0])
        for reader in readers:
            if reader.ident is not None:
                reader.join(timeout=2.0)


def _run_with_watchdog(args, *, timeout_seconds):
    started = time.monotonic()
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(run_process, args, timeout_seconds=timeout_seconds)
    try:
        try:
            outcome = future.result(timeout=4.0)
        except MediaToolError as error:
            outcome = error
        return outcome, time.monotonic() - started
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def test_timeout_with_inherited_handles_keeps_timeout_and_partial_diagnostics():
    code = ("import subprocess,sys,time; "
            "sys.stdout.write('partial-out'); sys.stdout.flush(); "
            "sys.stderr.write('partial-err'); sys.stderr.flush(); "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(2.5)']); time.sleep(5)")
    error, elapsed = _run_with_watchdog([sys.executable, "-c", code], timeout_seconds=0.5)
    assert isinstance(error, MediaToolError)
    assert error.category == MediaToolErrorCategory.TIMEOUT
    assert error.stdout == "partial-out" and "partial-err" in error.stderr
    assert elapsed < 2.0
    assert getattr(error, "__notes__", [])


def test_output_limit_with_inherited_handles_keeps_output_limit_and_partial_diagnostics(monkeypatch):
    monkeypatch.setattr(process, "MAX_STDOUT_BYTES", 64)
    code = ("import subprocess,sys,time; "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(2.5)']); "
            "sys.stderr.write('overflow-stderr'); sys.stderr.flush(); "
            "sys.stdout.write('x'*4096); sys.stdout.flush(); time.sleep(5)")
    error, elapsed = _run_with_watchdog([sys.executable, "-c", code], timeout_seconds=3)
    assert isinstance(error, MediaToolError)
    assert error.category == MediaToolErrorCategory.OUTPUT_LIMIT
    assert len(error.stdout.encode()) == 64 and "overflow-stderr" in error.stderr
    assert elapsed < 1.7
    assert getattr(error, "__notes__", [])


def test_successful_direct_child_with_inherited_handles_fails_with_partial_output():
    code = ("import subprocess,sys; "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(2.5)']); "
            "print('complete-child-output')")
    error, elapsed = _run_with_watchdog([sys.executable, "-c", code], timeout_seconds=3)
    assert isinstance(error, MediaToolError)
    assert error.category == MediaToolErrorCategory.PROCESS_FAILED
    assert error.stdout.strip() == "complete-child-output"
    assert elapsed < 1.7


def test_incremental_runner_does_not_start_second_cleanup_budget():
    # The descendant inherits stderr only, so stdout reaches EOF and the direct
    # child is reaped. The stderr reader then exhausts exactly one injected
    # cleanup budget. A second budget from the exception handler is observable
    # as a materially longer call.
    code = (
        "import subprocess,sys; "
        "subprocess.Popen([sys.executable,'-c','import time; time.sleep(1.2)'], "
        "stdout=subprocess.DEVNULL); "
        "print('parent-output', flush=True)"
    )
    executor = ThreadPoolExecutor(max_workers=1)
    started=time.monotonic()
    future = executor.submit(
        process.run_process_incremental,
        [sys.executable,'-c',code],lambda _:None,
        resource_tracker=tracker_with_cleanup(300),
    )
    try:
        with pytest.raises(MediaToolError) as caught:
            future.result(timeout=2.0)
        outcome = caught.value
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    elapsed=time.monotonic()-started
    assert outcome.category == MediaToolErrorCategory.PROCESS_FAILED
    assert "cleanup deadline" in str(outcome)
    assert elapsed < 0.75


def test_incremental_reader_releases_pipe_after_inherited_handle_closes_with_traceback_retained(
    monkeypatch, tmp_path
):
    release_file = tmp_path / "release-descendant"
    descendant_code = (
        "import os,sys,time\n"
        "while not os.path.exists(sys.argv[1]): time.sleep(0.01)"
    )
    parent_code = (
        "import subprocess,sys; "
        "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]], "
        "stdout=subprocess.DEVNULL); print('ready',flush=True)"
    )
    real_popen = subprocess.Popen
    children = []
    def capture_popen(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(process.subprocess, "Popen", capture_popen)

    real_thread = threading.Thread
    readers = []
    def make_thread(*args, **kwargs):
        reader = real_thread(*args, **kwargs)
        readers.append(reader)
        return reader
    monkeypatch.setattr(process.threading, "Thread", make_thread)

    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(
        process.run_process_incremental,
        [sys.executable, "-c", parent_code, descendant_code, str(release_file)],
        lambda _chunk: None,
        resource_tracker=tracker_with_cleanup(150),
    )
    try:
        with pytest.raises(MediaToolError) as caught:
            future.result(timeout=4.0)
        error = caught.value
        assert error.category == MediaToolErrorCategory.PROCESS_FAILED
        assert error.__traceback__ is not None
        stderr_reader = next(reader for reader in readers if reader.name == "media-stderr")
        assert stderr_reader.is_alive()
        assert not children[0].stderr.closed
    finally:
        release_file.write_text("release", encoding="utf-8")
        if children and children[0].poll() is None:
            children[0].terminate()
            try:
                children[0].wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                children[0].kill()
                children[0].wait(timeout=2.0)
        executor.shutdown(wait=False, cancel_futures=True)
        for reader in readers:
            reader.join(timeout=3.0)

    assert not stderr_reader.is_alive()
    assert children[0].stderr.closed
    assert error.__traceback__ is not None
