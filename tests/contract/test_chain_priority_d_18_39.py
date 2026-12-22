"""SPEC-018 D-18.39: MATD3's chain sets the end of factura_v31; the pool orders the chains by pending work.

Owner, 22 December 2026: «porque esat lento el MATD3 ... no se peude mejoarra sin perder nada que reaunude de dodne se
quedo» and «la resevra es mucho de 25». Only the order of entry and the disk reserve change: the files are in the
amendable list of D-18.29 and outside the exact-resume code fingerprint, so every cut attempt resumes from its episode.
"""
from __future__ import annotations

import fnmatch
import json
import sys
import threading
import time
from pathlib import Path

from uc3m.application.training import phases
from uc3m.application.training.fresh_campaign import measured_episode_seconds
from uc3m.application.training.integrity import AMENDABLE_SOURCE_FILES
from uc3m.application.training.phases import CHAIN_MIN_RUNNING, SharedPool

ROOT = Path(__file__).resolve().parents[2]
CAPACITY = {'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 64}


def _launch(shared, chain, count, guarded, *, pace, stage='hpo', episodes=20):
    treatments = [{'algorithm': chain, 'treatment_id': f'{stage}/{chain.lower()}/E1/c{k}/seed_0', 'episodes': episodes}
                  for k in range(count)]
    pool = {'chain': chain, 'stage': stage, 'priority': {}, 'pace': pace,
            'reservations': {chain: {'ram_gib': 1.0}}}
    report = {'phases': [], 'stopped_at_phase': None, 'status': 'training_complete'}
    thread = threading.Thread(target=shared.run, daemon=True,
                              args=([{'algorithms': [chain], 'treatments': treatments}], guarded, pool, report))
    thread.start()
    return thread


def _wait(predicate, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _held():
    events = {}

    def guarded(treatment):
        events.setdefault(treatment['treatment_id'], threading.Event()).wait(10)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}
    return events, guarded


def _hold_admissions(shared):
    """Both chains submit before the first admission (an evaluation waiting holds admissions the same way)."""
    with shared._cond:
        shared._holders_waiting += 1


def _open_admissions(shared, pending):
    assert _wait(lambda: len(shared._pending) == pending)
    with shared._cond:
        shared._holders_waiting -= 1
        shared._cond.notify_all()


def _release_all(events):
    for event in list(events.values()):
        event.set()


def test_above_the_minimum_the_chain_with_the_most_pending_work_enters_first():
    """factura_v31: MATD3 ~3700 s per episode, MAAC ~660; MAAC has more attempts waiting but less work."""
    limit = 2*CHAIN_MIN_RUNNING + 2
    shared = SharedPool(CAPACITY, limit=limit)
    events, guarded = _held()
    _hold_admissions(shared)
    _launch(shared, 'MAAC', 12, guarded, pace=660.0)
    _launch(shared, 'MATD3', 6, guarded, pace=3700.0)
    _open_admissions(shared, 18)
    assert _wait(lambda: len(shared.admissions) == limit)
    chains = [a['chain'] for a in shared.admissions]
    # Both reach the minimum; the free slots above it go to MATD3 (6x20x3700 s > 12x20x660 s pending).
    assert chains.count('MAAC') == CHAIN_MIN_RUNNING and chains.count('MATD3') == limit - CHAIN_MIN_RUNNING
    _release_all(events)
    shared.close()


def test_a_chain_below_the_minimum_enters_before_the_one_with_more_work():
    """No chain waits (D-18.27): HAPPO, with little work, still gets its first attempts beside MATD3."""
    shared = SharedPool(CAPACITY, limit=CHAIN_MIN_RUNNING + 1)
    events, guarded = _held()
    _launch(shared, 'MATD3', 8, guarded, pace=3700.0)
    assert _wait(lambda: len(shared.admissions) == CHAIN_MIN_RUNNING + 1)
    _launch(shared, 'HAPPO', 2, guarded, pace=2000.0)
    time.sleep(0.2)
    events['hpo/matd3/E1/c0/seed_0'].set()
    assert _wait(lambda: len(shared.admissions) == CHAIN_MIN_RUNNING + 2)
    assert shared.admissions[-1]['chain'] == 'HAPPO'
    _release_all(events)
    shared.close()


def test_without_a_measured_pace_the_fair_turn_stays():
    shared = SharedPool(CAPACITY, limit=8)
    events, guarded = _held()
    _hold_admissions(shared)
    _launch(shared, 'MAAC', 12, guarded, pace=None)
    _launch(shared, 'MATD3', 6, guarded, pace=3700.0)
    _open_admissions(shared, 18)
    assert _wait(lambda: len(shared.admissions) == 8)
    chains = [a['chain'] for a in shared.admissions]
    assert chains.count('MAAC') == 4 and chains.count('MATD3') == 4
    _release_all(events)
    shared.close()


def test_the_pool_says_why_the_next_attempt_waits(capsys):
    shared = SharedPool({'ram_gib': 2.5, 'vram_gib': None, 'cpu_count': 8}, limit=8)
    events, guarded = _held()
    _launch(shared, 'MATD3', 4, guarded, pace=3700.0)
    assert _wait(lambda: len(shared.admissions) >= 1)
    time.sleep(0.5)
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.startswith('[espera]')]
    assert len(lines) == 1, out     # said once, not at every pass of the dispatcher
    assert lines[0].startswith('[espera] hpo:MATD3 espera RAM (necesita 1.0, quedan ')
    assert lines[0].endswith(f'; {len(shared.admissions)} entrenando')
    _release_all(events)
    shared.close()


def test_the_reserve_is_12_gib_and_the_running_writes_are_still_counted():
    assert phases.DISK_RESERVE_GIB == 12.0
    assert phases.DISK_GIB_PER_EPISODE == 0.25 and phases.DISK_GIB_BASE == 0.75


def _attempt(root, relative, episodes, walls, complete=True):
    attempt = root/relative
    attempt.mkdir(parents=True)
    (attempt/'completion.json').write_text(json.dumps({'training_complete': complete}), encoding='utf-8')
    (attempt/'resolved_treatment.json').write_text(json.dumps({'episodes': episodes}), encoding='utf-8')
    (attempt/'segment_durations.jsonl').write_text(
        ''.join(json.dumps({'wall_clock_s': w, 'exit_code': 0}) + '\n' for w in walls), encoding='utf-8')


def test_the_pace_is_read_from_the_finished_attempts_of_the_campaign(tmp_path):
    _attempt(tmp_path, 'pilot/matd3/e1/seed_901/try_01', 3, [9000.0])
    _attempt(tmp_path, 'hpo_screen/matd3/e1/config_01/seed_901/try_01', 7, [20000.0, 7000.0])   # resumed once
    _attempt(tmp_path, 'hpo/matd3/e1/config_01/seed_901/try_01', 20, [1.0], complete=False)     # not counted
    _attempt(tmp_path, 'hpo_screen/maac/e1/config_01/seed_901/try_01', 7, [4600.0])
    assert measured_episode_seconds(tmp_path, 'MATD3') == (9000.0 + 27000.0)/10
    assert measured_episode_seconds(tmp_path, 'MAAC') == 4600.0/7
    assert measured_episode_seconds(tmp_path, 'HAPPO') is None


def _code_fingerprint_patterns():
    sys.path.insert(0, str(ROOT/'CityLearn/scripts'))
    try:
        from episode_resume import CODE_GROUPS
    finally:
        sys.path.pop(0)
    return [pattern for groups in CODE_GROUPS.values() for patterns in groups.values() for pattern in patterns]


def test_the_change_touches_only_amendable_files_outside_the_resume_fingerprint():
    """Nothing the exact resume fingerprints changes: every cut attempt continues from its last episode."""
    changed = ('uc3m/application/training/phases.py', 'uc3m/application/training/fresh_campaign.py')
    patterns = _code_fingerprint_patterns()
    for path in changed:
        assert path in AMENDABLE_SOURCE_FILES
        assert not any(fnmatch.fnmatch(path, pattern) for pattern in patterns), path


def test_closing_with_many_attempts_waiting_in_one_launch_ends_them_all():
    """Before D-18.39 the third not-admitted attempt halted its launch and close() removed the rest twice."""
    shared = SharedPool(CAPACITY, limit=1)
    events, guarded = _held()
    thread = _launch(shared, 'MATD3', 6, guarded, pace=3700.0)
    assert _wait(lambda: len(shared.admissions) == 1 and len(shared._pending) == 5)
    shared.close()
    assert not shared._pending
    _release_all(events)
    thread.join(10)
    assert not thread.is_alive()


def test_a_notice_that_cannot_be_printed_never_stops_the_admissions(monkeypatch):
    """The dispatcher thread prints [espera]; an output that refuses it (no UTF-8, closed) must not stop the pool."""
    import builtins
    real_print = builtins.print

    def refusing(*args, **kwargs):
        if args and str(args[0]).startswith('[espera]'):
            raise UnicodeEncodeError('ascii', 'evaluación', 7, 8, 'ordinal not in range(128)')
        return real_print(*args, **kwargs)
    monkeypatch.setattr(builtins, 'print', refusing)
    shared = SharedPool({'ram_gib': 2.5, 'vram_gib': None, 'cpu_count': 8}, limit=8)
    go = threading.Event()

    def guarded(treatment):
        go.wait(10)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}
    thread = _launch(shared, 'MATD3', 4, guarded, pace=3700.0)
    assert _wait(lambda: len(shared.admissions) >= 1)
    time.sleep(0.3)               # the [espera] notice was tried, and refused, while RAM was short
    first = len(shared.admissions)
    go.set()                      # RAM frees: the dispatcher must still be alive to admit the rest
    thread.join(10)
    assert not thread.is_alive() and len(shared.admissions) == 4 and first < 4
    shared.close()
