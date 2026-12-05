# Decisions implemented here (governance/decision_traceability.yaml):
#   FR-015.4: NativeBackend conformance and child-process cancellation
"""Training children that never outlive their launcher (SPEC-003 FR-003.5).

A training attempt is a child process (``native_entrypoint``) that may start its own children
(vectorized environments). Before this module a parent that died, was interrupted or was killed
left those processes training on the GPU, and an interrupted CLI waited forever on worker threads
blocked on a child that could run for hours.

Two independent mechanisms, standard library only:

* **Parent side.** ``run_child`` starts each child as the leader of its own process group (a new
  session on POSIX, a new process group on Windows) and registers it. ``cancel_all`` terminates
  every registered tree, grandchildren included, and refuses later launches, so an interrupted
  stage never starts a replacement attempt. ``cancellation_scope`` binds SIGINT/SIGTERM (and
  SIGBREAK on Windows) of the main thread to ``cancel_all``.
* **Child side.** ``exit_with_parent`` waits on a daemon thread for the parent to disappear,
  however it died (including SIGKILL or a closed Colab cell), and the child then ends its own
  tree. On POSIX the child holds the read end of a dedicated pipe (``pass_fds``) whose write end
  only the parent holds: end of file means the parent is gone. On Windows the child opens the
  parent process and waits on it; the parent PID is passed explicitly because a venv
  ``python.exe`` is a redirector that sits between them.

The watch never uses stdin, whose handle the child keeps as ``DEVNULL``: on Windows a thread
blocked reading a pipe freezes every other use of that handle, including starting a process
that inherits it, which froze HAPPO at start-up (reproduced in
``tests/integration/test_training_interruption.py``).
"""
from __future__ import annotations

import contextlib
import os
import re
import signal
import subprocess
import threading
import time
from typing import Any, Dict, Iterator, Mapping, Optional, Sequence

PARENT_WATCH_ENV = 'UC3M_PARENT_WATCH'
PARENT_GONE_EXIT_CODE = 70
GRACE_SECONDS = 10.0
WINDOWS = os.name == 'nt'

# WP-BACK hallazgo 10: the signal handler runs cancel_all in the main thread, which may already hold this lock
# (a launch or live_children in the main thread); a plain Lock deadlocked there.
_lock = threading.RLock()
_live: Dict[int, subprocess.Popen] = {}
_cancelled = threading.Event()


class ChildCancelled(RuntimeError):
    """The launcher was cancelled: the child was ended or never started."""


# SPEC-015 D-M3-21: the launcher matches the PIDs of an attempt's tree against the kernel log.
# Both the global and the cgroup OOM killer write 'out of memory: Killed process <pid> (<name>)'.
_OOM_KILL = re.compile(r'[Oo]ut of memory: Killed process (\d+)')


def kernel_oom_kills(pids, *, dmesg=None) -> list:
    """Kernel log lines that report an OOM kill of one of ``pids``; [] when the log cannot be read.

    ``dmesg`` returns the kernel log text (tests pass a stub); by default ``dmesg`` is run, which Colab allows.
    """
    return kernel_oom_report(pids, dmesg=dmesg)['lines']


class _Unreadable(Exception):
    """dmesg ran but did not return the kernel log (restricted kernel buffer)."""


def kernel_oom_report(pids, *, dmesg=None) -> Dict[str, Any]:
    """``{'lines': [...], 'dmesg_readable': bool}``: the OOM-kill lines of ``pids`` and whether the log was read.

    WP-BACK hallazgo 5: an unreadable kernel log (``kernel.dmesg_restrict``) silently looked like "no OOM kill";
    the caller now records it and also checks the cgroup counter (``cgroup_oom_kill_count``).
    """
    wanted = {int(p) for p in pids or ()}
    if dmesg is None:
        def dmesg():
            done = subprocess.run(['dmesg'], capture_output=True, text=True, timeout=15, check=False)
            if done.returncode != 0:
                raise _Unreadable(done.stderr[-200:])
            return done.stdout
    try:
        text = dmesg() or ''
    except (OSError, subprocess.SubprocessError, _Unreadable):
        return {'lines': [], 'dmesg_readable': False}
    lines = []
    for line in text.splitlines():
        match = _OOM_KILL.search(line)
        if match and int(match.group(1)) in wanted:
            lines.append(line.strip())
    return {'lines': lines, 'dmesg_readable': True}


# cgroup v2 (memory.events, 'oom_kill N') and v1 (memory.oom_control, 'oom_kill N') of this container.
CGROUP_OOM_FILES = ('/sys/fs/cgroup/memory.events', '/sys/fs/cgroup/memory/memory.oom_control')


def cgroup_oom_kill_count(paths=None) -> Optional[int]:
    """The cgroup's cumulative ``oom_kill`` counter (first readable file of ``paths``); None when unavailable.

    The counter covers every process of the container: a rise during an attempt may be another attempt's kill, so
    the caller only uses it to treat an attempt that also failed as an interruption (resumed, never a result).
    """
    from pathlib import Path
    for path in (CGROUP_OOM_FILES if paths is None else paths):
        try:
            text = Path(path).read_text(encoding='utf-8')
        except (OSError, ValueError):
            continue
        for line in text.splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[0] == 'oom_kill' and fields[1].isdigit():
                return int(fields[1])
    return None


def _group_options() -> Dict[str, Any]:
    if WINDOWS:
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def run_child(command: Sequence[str], *, cwd: Any, env: Optional[Mapping[str, str]], stdout: Any,
              stderr: Any = subprocess.STDOUT) -> int:
    """Run ``command`` to completion as a cancellable process tree; return its exit code.

    Raises ``ChildCancelled`` when the launcher is cancelled before or while the child runs, so
    the caller never records a cancelled attempt as an ordinary exit.
    """
    child_env = dict(os.environ if env is None else env)
    options = _group_options()
    keep = None
    with _lock:
        if _cancelled.is_set():
            raise ChildCancelled('launches are cancelled')
        if WINDOWS:
            child_env[PARENT_WATCH_ENV] = f'pid:{os.getpid()}'
        else:
            # Both ends are created non-inheritable; only this child receives the read end.
            read_end, keep = os.pipe()
            child_env[PARENT_WATCH_ENV] = f'fd:{read_end}'
            options['pass_fds'] = (read_end,)
        try:
            process = subprocess.Popen(list(command), cwd=cwd, env=child_env, stdin=subprocess.DEVNULL,
                                       stdout=stdout, stderr=stderr, **options)
        except BaseException:
            if keep is not None:
                os.close(keep)
            raise
        finally:
            if not WINDOWS:
                os.close(read_end)
        if WINDOWS:
            # Audit M8: the identity checked before any taskkill of this PID.
            process._uc3m_identity = _process_identity(process.pid)
        _live[process.pid] = process
    try:
        if not WINDOWS:
            # SPEC-015 D-M3-23: the group can outlive its leader (vectorized-environment workers of a trainer
            # that crashed); they would keep RAM the pool already handed to the next attempt, so they end here.
            # WP-BACK hallazgo 7: the leader is waited for without being reaped (WNOWAIT), so its PID, which is
            # the group id, cannot be reused by an unrelated process before the group is signalled.
            if _wait_unreaped(process):
                _signal_tree(process, force=True)
        code = _reap(process)
    except BaseException:
        _end_trees([process])
        raise
    finally:
        with _lock:
            _live.pop(process.pid, None)
        if keep is not None:
            with contextlib.suppress(OSError):
                os.close(keep)
    # WP-BACK hallazgo 1: a child that ended on its own with 0 finished its work (its evidence is final) even if a
    # cancellation arrived since; its attempt must still be recorded. Any other end under cancellation is a cut.
    if _cancelled.is_set() and int(code) != 0:
        raise ChildCancelled(f'child {process.pid} was cancelled (exit code {code})')
    return int(code)


def _wait_unreaped(process: subprocess.Popen) -> bool:
    """Block until ``process`` exits, leaving it a zombie; False when it was already reaped (cancel_all)."""
    try:
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
    except ChildProcessError:
        return False
    return True


def _reap(process: subprocess.Popen) -> int:
    """Wait for (and reap) ``process`` under the lock ``_signal_tree`` takes, so a signal never reaches its PID after
    the reap (audit M8). Blocking only while the child runs; the lock is taken once it has exited."""
    if WINDOWS:
        # The Popen handle keeps the PID from being reused, and _signal_tree checks the creation time.
        return process.wait()
    _wait_unreaped(process)
    with _lock:
        return process.wait()


# SPEC-015 D-M3-40 (POSIX): probe with WNOWAIT so the group is forced before its leader is reaped.
def _exited_unreaped(process, timeout_seconds: float) -> bool:
    """POSIX: poll until ``process`` exits without reaping it; False on timeout or when already reaped."""
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    while True:
        try:
            if os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None:
                return True
        except ChildProcessError:
            return False
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


# SPEC-015 D-M3-40 (Windows): creation time recorded at launch, compared before taskkill.
def _process_identity(pid: int) -> Optional[int]:
    """Windows: creation time (FILETIME ticks) of the process holding ``pid``; None if none or not readable."""
    if not WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x1000, False, int(pid))         # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def is_cancelled() -> bool:
    """Whether launches are cancelled (an interrupt or termination reached cancellation_scope)."""
    return _cancelled.is_set()


def wait_cancelled(timeout_seconds: float) -> bool:
    """Sleep up to ``timeout_seconds``, returning True at once if the launches are cancelled (hallazgo 8)."""
    return _cancelled.wait(max(0.0, float(timeout_seconds)))


def live_children() -> Sequence[int]:
    with _lock:
        return tuple(_live)


def cancel_all(grace_seconds: float = GRACE_SECONDS) -> int:
    """Refuse new launches and end every live tree; return how many trees were ended."""
    _cancelled.set()
    with _lock:
        processes = list(_live.values())
    _end_trees(processes, grace_seconds)
    return len(processes)


def reset_cancellation() -> None:
    """Allow launches again (a new stage in the same interpreter)."""
    _cancelled.clear()


# SPEC-015 D-M3-40: a reaped child (returncode set) or a reused PID is never signalled.
def _signal_tree(process: subprocess.Popen, *, force: bool) -> None:
    """Signal the tree of ``process`` unless its PID may now belong to another process (audit M8).

    A reaped child (``returncode`` set, under the lock ``_reap`` holds) is never signalled. On Windows the process
    holding the PID must still have the creation time recorded at launch.
    """
    with _lock:
        if process.returncode is not None:
            return
        if WINDOWS:
            recorded = getattr(process, '_uc3m_identity', None)
            if recorded is not None and _process_identity(process.pid) != recorded:
                return
            # taskkill /T walks the tree by parent PID; it ends every descendant, then the child.
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T'] + (['/F'] if force else []),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)


def _end_trees(processes: Sequence[subprocess.Popen], grace_seconds: float = GRACE_SECONDS) -> None:
    """Ask every tree to stop, wait ``grace_seconds`` in total, then force the rest."""
    for process in processes:
        _signal_tree(process, force=WINDOWS)  # Windows has no graceful signal for a console-less tree
    deadline = time.monotonic() + max(0.0, grace_seconds)
    for process in processes:
        remaining = max(0.0, deadline - time.monotonic())
        if WINDOWS:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=remaining)
        else:
            # Audit M8: waited for without reaping, so its PID (the group id) cannot be reused before the group is
            # forced below.
            _exited_unreaped(process, remaining)
    for process in processes:
        # The group can outlive its leader on POSIX, so it is forced while the leader is still an unreaped zombie.
        _signal_tree(process, force=True)
        with contextlib.suppress(subprocess.TimeoutExpired):
            with _lock:
                if process.returncode is None:
                    process.wait(timeout=GRACE_SECONDS)


@contextlib.contextmanager
def cancellation_scope() -> Iterator[None]:
    """Bind the main thread's interrupt and termination signals to ``cancel_all``.

    The handler ends the children first, so the worker threads blocked on them return and the
    interrupt reaches the caller instead of waiting for the trees to finish. Any exception leaving
    the scope also ends what is still alive.
    """
    reset_cancellation()
    installed = {}

    def handler(signum, frame):
        cancel_all()
        raise KeyboardInterrupt(f'signal {signum}: training children cancelled')

    if threading.current_thread() is threading.main_thread():
        names = ('SIGINT', 'SIGTERM', 'SIGBREAK')
        for number in [getattr(signal, name) for name in names if hasattr(signal, name)]:
            with contextlib.suppress(OSError, ValueError):
                installed[number] = signal.signal(number, handler)
    try:
        yield
    except BaseException:
        cancel_all()
        raise
    finally:
        for number, previous in installed.items():
            with contextlib.suppress(OSError, ValueError, TypeError):
                signal.signal(number, previous)


def _end_own_tree() -> None:
    if WINDOWS:
        subprocess.run(['taskkill', '/PID', str(os.getpid()), '/T', '/F'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        # run_child made this process a session leader: its group holds it and its descendants.
        with contextlib.suppress(OSError):
            os.killpg(os.getpgid(0), signal.SIGKILL)
    os._exit(PARENT_GONE_EXIT_CODE)


def exit_with_parent() -> bool:
    """In a child started by ``run_child``, end this process tree when the parent disappears.

    Returns whether the watch was installed (only under ``run_child``, never on a manual run).
    The variable is removed so that descendants started by this process do not watch it again.
    """
    kind, _, value = os.environ.pop(PARENT_WATCH_ENV, '').partition(':')
    if not value.isdigit() or kind not in ('fd', 'pid'):
        return False
    number = int(value)

    def watch_pipe():
        with contextlib.suppress(OSError):
            while os.read(number, 65536):
                pass
        _end_own_tree()

    def watch_process():
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        handle = kernel.OpenProcess(0x00100000, False, number)  # SYNCHRONIZE
        if handle:
            kernel.WaitForSingleObject(handle, 0xFFFFFFFF)       # INFINITE
        # No handle: the parent was already gone when the watch started.
        _end_own_tree()

    if kind == 'fd' and not WINDOWS:
        target = watch_pipe
    elif kind == 'pid' and WINDOWS:
        target = watch_process
    else:
        return False
    threading.Thread(target=target, name='uc3m-parent-watch', daemon=True).start()
    return True
