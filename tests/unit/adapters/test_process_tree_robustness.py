"""WP-BACK (2026-12-04): process_tree hardening found by the audit of the training chain.

* A child that already ended on its own before ``cancel_all`` keeps its exit code (hallazgo 1): its attempt may hold
  verified evidence that the launcher must still record with a completion.json.
* The signal handler runs in the main thread, which may hold the registry lock: the lock is reentrant (hallazgo 10).
* A cancellation-aware wait for back-offs (hallazgo 8).
* The kernel OOM check reports whether dmesg was readable, and the cgroup ``oom_kill`` counter is read (hallazgo 5).
"""
import subprocess
import sys
import threading
import time

import pytest

from uc3m.adapters import process_tree as pt


@pytest.fixture(autouse=True)
def _fresh_cancellation():
    pt.reset_cancellation()
    yield
    pt.reset_cancellation()


def test_a_child_that_ended_before_the_cancellation_keeps_its_exit_code(tmp_path, monkeypatch):
    # The child ends with 0; the cancellation arrives between its end and run_child's return.
    original_wait = subprocess.Popen.wait

    def wait_then_cancel(self, *args, **kwargs):
        code = original_wait(self, *args, **kwargs)
        pt._cancelled.set()
        return code
    monkeypatch.setattr(subprocess.Popen, 'wait', wait_then_cancel)
    assert pt.run_child([sys.executable, '-c', 'pass'], cwd=tmp_path, env=None, stdout=subprocess.DEVNULL) == 0


def test_a_failed_child_under_cancellation_is_still_reported_as_cancelled(tmp_path, monkeypatch):
    original_wait = subprocess.Popen.wait

    def wait_then_cancel(self, *args, **kwargs):
        code = original_wait(self, *args, **kwargs)
        pt._cancelled.set()
        return code
    monkeypatch.setattr(subprocess.Popen, 'wait', wait_then_cancel)
    with pytest.raises(pt.ChildCancelled):
        pt.run_child([sys.executable, '-c', 'raise SystemExit(3)'], cwd=tmp_path, env=None,
                     stdout=subprocess.DEVNULL)


def test_the_registry_lock_is_reentrant_for_the_signal_handler():
    # A handler that interrupts the main thread while it holds the lock must not deadlock in cancel_all.
    done = threading.Event()

    def nested():
        with pt._lock:
            pt.cancel_all(grace_seconds=0.0)
            done.set()
    worker = threading.Thread(target=nested, daemon=True)
    worker.start()
    worker.join(timeout=5)
    assert done.is_set(), 'cancel_all deadlocked on the registry lock held by the same thread'


def test_the_cancellation_wait_returns_at_once_when_cancelled():
    assert pt.is_cancelled() is False
    started = time.monotonic()
    assert pt.wait_cancelled(0.05) is False
    threading.Timer(0.1, pt._cancelled.set).start()
    assert pt.wait_cancelled(30.0) is True
    assert time.monotonic() - started < 10
    assert pt.is_cancelled() is True


def test_the_oom_report_says_whether_dmesg_was_readable():
    line = '[1.0] Out of memory: Killed process 4101 (python) total-vm:1kB'
    assert pt.kernel_oom_report([4101], dmesg=lambda: line) == {'lines': [line], 'dmesg_readable': True}

    def unreadable():
        raise PermissionError('dmesg: read kernel buffer failed: Operation not permitted')
    assert pt.kernel_oom_report([4101], dmesg=unreadable) == {'lines': [], 'dmesg_readable': False}
    # The old helper keeps its contract.
    assert pt.kernel_oom_kills([4101], dmesg=unreadable) == []


def test_the_cgroup_oom_kill_counter_is_read_from_memory_events(tmp_path):
    v2 = tmp_path/'v2'
    v2.mkdir()
    (v2/'memory.events').write_text('low 0\nhigh 0\nmax 3\noom 2\noom_kill 2\noom_group_kill 0\n', encoding='utf-8')
    assert pt.cgroup_oom_kill_count([v2/'memory.events']) == 2
    v1 = tmp_path/'v1'
    v1.mkdir()
    (v1/'memory.oom_control').write_text('oom_kill_disable 0\nunder_oom 0\noom_kill 5\n', encoding='utf-8')
    assert pt.cgroup_oom_kill_count([tmp_path/'missing', v1/'memory.oom_control']) == 5
    assert pt.cgroup_oom_kill_count([tmp_path/'missing']) is None
