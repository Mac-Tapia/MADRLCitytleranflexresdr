"""Audit M8 (2026-12-04): ending a tree never signals a PID that may already belong to another process.

* a child already reaped (``returncode`` set) is never signalled: its PID can be reused;
* on POSIX the group is forced while its leader is still an unreaped zombie (``waitid(WNOWAIT)``), then reaped;
* on Windows the process is identified by its creation time before ``taskkill``: a reused PID is left alone.
"""
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from uc3m.adapters import process_tree as pt


class _Fake:
    def __init__(self, pid, returncode=None, events=None):
        self.pid, self.returncode, self.events = pid, returncode, events if events is not None else []

    def wait(self, timeout=None):
        self.events.append('reap')
        self.returncode = -9
        return self.returncode

    def poll(self):
        return self.returncode


def _record_signals(monkeypatch, events):
    monkeypatch.setattr(pt.subprocess, 'run', lambda command, **kw: events.append(('taskkill', command[2])))
    monkeypatch.setattr(os, 'killpg', lambda pid, sig: events.append(('killpg', pid, int(sig))), raising=False)


def test_a_reaped_child_is_never_signalled(monkeypatch):
    events = []
    _record_signals(monkeypatch, events)
    pt._end_trees([_Fake(4242, returncode=0, events=events)], grace_seconds=0)
    assert [e for e in events if isinstance(e, tuple)] == []          # no taskkill, no killpg


def test_posix_forces_the_group_before_reaping_its_leader(monkeypatch):
    events = []
    _record_signals(monkeypatch, events)
    monkeypatch.setattr(pt, 'WINDOWS', False)
    for name, value in (('P_PID', 1), ('WEXITED', 4), ('WNOWAIT', 0x1000000), ('WNOHANG', 1)):
        monkeypatch.setattr(os, name, value, raising=False)
    states = iter([None, SimpleNamespace(si_pid=4242)])               # still running, then an unreaped zombie

    def waitid(idtype, pid, options):
        assert options & os.WNOWAIT                                     # never reaps while probing
        events.append('probe')
        return next(states, SimpleNamespace(si_pid=4242))
    monkeypatch.setattr(os, 'waitid', waitid, raising=False)
    sigterm, sigkill = int(getattr(pt.signal, 'SIGTERM', 15)), int(getattr(pt.signal, 'SIGKILL', 9))
    monkeypatch.setattr(pt.signal, 'SIGKILL', sigkill, raising=False)
    pt._end_trees([_Fake(4242, events=events)], grace_seconds=1)
    signals = [e for e in events if isinstance(e, tuple)]
    assert signals[0] == ('killpg', 4242, sigterm) and ('killpg', 4242, sigkill) in signals
    assert events.index(('killpg', 4242, sigkill)) < events.index('reap')
    assert events.count('reap') == 1 and not [e for e in events[events.index('reap'):] if isinstance(e, tuple)]


@pytest.mark.skipif(os.name != 'nt', reason='process creation times through the Windows API')
def test_windows_never_kills_a_process_that_reused_the_pid():
    other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    try:
        # The tree we started is gone and its PID now belongs to ``other``: recorded identity differs.
        stale = SimpleNamespace(pid=other.pid, returncode=None, _uc3m_identity=-1,
                                wait=lambda timeout=None: None, poll=lambda: None)
        pt._end_trees([stale], grace_seconds=0)
        time.sleep(0.5)
        assert other.poll() is None                                    # the unrelated process is alive
        assert pt._process_identity(other.pid) is not None
        same = SimpleNamespace(pid=other.pid, returncode=None, _uc3m_identity=pt._process_identity(other.pid),
                               wait=lambda timeout=None: None, poll=lambda: None)
        pt._end_trees([same], grace_seconds=0)
        assert other.wait(timeout=20) is not None                      # its own tree is ended
    finally:
        if other.poll() is None:
            other.kill()


@pytest.mark.skipif(os.name != 'nt', reason='Windows identity recorded at launch')
def test_run_child_records_the_identity_of_its_child(monkeypatch, tmp_path):
    pt.reset_cancellation()          # an earlier test of the session may have cancelled the launches
    recorded = []
    real = pt._process_identity
    monkeypatch.setattr(pt, '_process_identity', lambda pid: recorded.append((pid, real(pid))) or recorded[-1][1])
    with open(tmp_path/'out.txt', 'w') as out:
        code = pt.run_child([sys.executable, '-c', 'import time; time.sleep(1)'], cwd=tmp_path, env=None, stdout=out)
    assert code == 0 and recorded and recorded[0][1] is not None      # read right after the launch
