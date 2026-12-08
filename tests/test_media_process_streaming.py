from __future__ import annotations

import sys
import socket
import threading

import pytest

from app.media_tools.process import (
    MediaToolError,
    MediaToolErrorCategory,
    run_process,
    run_process_incremental,
)
from app.media_tools.resources import ResourceBudget, ResourceBudgetTracker, ResourceDimension, ResourceLimit


def _tracker(*, evidence: int = 2_000_000, process_ms: int = 10_000) -> ResourceBudgetTracker:
    return ResourceBudgetTracker(ResourceBudget(limits=(
        ResourceLimit(dimension=ResourceDimension.EVIDENCE_BYTES, maximum=evidence),
        ResourceLimit(dimension=ResourceDimension.FFPROBE_PROCESS_MS, maximum=process_ms),
        ResourceLimit(dimension=ResourceDimension.TERMINATION_GRACE_MS, maximum=100),
        ResourceLimit(dimension=ResourceDimension.CLEANUP_DEADLINE_MS, maximum=1_000),
    )))


def test_incremental_delivery_is_bounded_and_accounts_once() -> None:
    data = b"x" * 1_000_000
    chunks: list[bytes] = []
    tracker = _tracker()
    result = run_process_incremental(
        [sys.executable, "-c", f"import os; os.write(1, b'x'*{len(data)})"],
        chunks.append, resource_tracker=tracker,
    )
    assert b"".join(chunks) == data
    assert max(map(len, chunks)) <= 64 * 1024
    assert tracker.snapshot().counters[0].used == len(data) or any(
        c.dimension == ResourceDimension.EVIDENCE_BYTES and c.used == len(data)
        for c in tracker.snapshot().counters
    )
    assert result.stdout_eof and result.consumer_finalized and result.stdout_bytes == len(data)


def test_stdout_byte_result_is_per_process_with_shared_cumulative_tracker() -> None:
    tracker = _tracker()
    first_size = 137
    second_size = 263

    first = run_process_incremental(
        [sys.executable, "-c", f"import os; os.write(1, b'a'*{first_size})"],
        lambda _: None,
        resource_tracker=tracker,
    )
    second = run_process_incremental(
        [sys.executable, "-c", f"import os; os.write(1, b'b'*{second_size})"],
        lambda _: None,
        resource_tracker=tracker,
    )

    assert first.stdout_bytes == first_size
    assert second.stdout_bytes == second_size
    evidence_usage = next(
        counter.used for counter in tracker.snapshot().counters
        if counter.dimension == ResourceDimension.EVIDENCE_BYTES
    )
    assert evidence_usage == first_size + second_size


def test_small_flushed_write_is_delivered_before_child_is_released() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()
    release_child = threading.Event()
    server_errors: list[BaseException] = []

    def release_peer() -> None:
        try:
            connection, _ = listener.accept()
            with connection:
                if not release_child.wait(timeout=5):
                    raise AssertionError("consumer did not release child")
                connection.sendall(b"continue")
        except BaseException as exc:
            server_errors.append(exc)

    server = threading.Thread(target=release_peer, name="stream-test-release")
    server.start()
    code = (
        "import socket,sys; sys.stdout.write('ready'); sys.stdout.flush(); "
        f"s=socket.create_connection(({host!r},{port})); s.recv(8); s.close()"
    )
    delivered = bytearray()

    def consume(chunk: bytes) -> None:
        delivered.extend(chunk)
        release_child.set()

    try:
        result = run_process_incremental([sys.executable, "-c", code], consume,
                                         resource_tracker=_tracker())
    finally:
        release_child.set()
        server.join(timeout=5)
        listener.close()
    assert not server.is_alive()
    assert not server_errors
    assert bytes(delivered) == b"ready"
    assert result.exit_code == 0 and result.stdout_eof


def test_concurrent_stdout_and_stderr_do_not_deadlock() -> None:
    code = "import os, threading\ndef w(fd):\n for _ in range(64): os.write(fd, b'x'*8192)\na=threading.Thread(target=w,args=(1,)); b=threading.Thread(target=w,args=(2,)); a.start(); b.start(); a.join(); b.join()"
    out = bytearray()
    result = run_process_incremental([sys.executable, "-c", code], out.extend, resource_tracker=_tracker())
    assert len(out) == 64 * 8192
    assert result.stdout_eof


def test_over_limit_is_rejected_without_delivering_excess_chunk() -> None:
    delivered = bytearray()
    with pytest.raises(MediaToolError) as error:
        run_process_incremental([sys.executable, "-c", "import os; os.write(1,b'x'*1000)"],
                                delivered.extend, resource_tracker=_tracker(evidence=100))
    assert error.value.category == MediaToolErrorCategory.OUTPUT_LIMIT
    assert len(delivered) <= 100


def test_nonzero_exit_startup_failure_and_incomplete_consumer() -> None:
    with pytest.raises(MediaToolError) as failed:
        run_process_incremental([sys.executable, "-c", "raise SystemExit(7)"], lambda _: None,
                                resource_tracker=_tracker())
    assert failed.value.category == MediaToolErrorCategory.PROCESS_FAILED
    assert failed.value.exit_code == 7
    with pytest.raises(MediaToolError) as startup:
        run_process_incremental(["no-such-autocut-executable"], lambda _: None, resource_tracker=_tracker())
    assert startup.value.category == MediaToolErrorCategory.TOOL_UNAVAILABLE
    with pytest.raises(ValueError, match="truncated"):
        run_process_incremental([sys.executable, "-c", "print('partial')"], lambda _: None,
                                resource_tracker=_tracker(), finalize_consumer=lambda: (_ for _ in ()).throw(ValueError("truncated")))


def test_timeout_cancellation_and_interruption_reap_children() -> None:
    with pytest.raises(MediaToolError) as timeout:
        run_process_incremental([sys.executable, "-c", "import time; time.sleep(5)"], lambda _: None,
                                resource_tracker=_tracker(process_ms=100))
    assert timeout.value.category == MediaToolErrorCategory.TIMEOUT

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(MediaToolError) as cancelled:
        run_process_incremental([sys.executable, "-c", "import time; time.sleep(5)"], lambda _: None,
                                resource_tracker=_tracker(), cancel_event=cancel)
    assert cancelled.value.category == MediaToolErrorCategory.CANCELLED

    with pytest.raises(KeyboardInterrupt, match="test interruption"):
        run_process_incremental([sys.executable, "-c", "print('data'); import time; time.sleep(5)"],
                                lambda _: (_ for _ in ()).throw(KeyboardInterrupt("test interruption")),
                                resource_tracker=_tracker())


def test_existing_buffered_runner_contract_remains_available() -> None:
    result = run_process([sys.executable, "-c", "print('legacy')"])
    assert result.stdout.strip() == "legacy"
    assert result.exit_code == 0
