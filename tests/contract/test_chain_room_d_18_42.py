"""SPEC-018 D-18.42: the pool keeps room for a chain that asks late (factura_v31, 26 December 2026).

That day MAAC, the fastest, waited for hours with five cut attempts: HAPPO and MATD3 had reserved the RAM while its
chain was still checking its finished ``confirm`` attempts, and one ending HAPPO attempt left 4.3-4.6 of the 5 GiB
it needs. Only the order of entry changes: the files are amendable and outside the exact-resume code fingerprint.
"""
from __future__ import annotations

import fnmatch
import json
import sys
import threading
import time
from pathlib import Path

import pytest

from uc3m.application.training import chains
from uc3m.application.training.integrity import AMENDABLE_SOURCE_FILES
from uc3m.application.training.phases import CHAIN_MIN_RUNNING, SharedPool

ROOT = Path(__file__).resolve().parents[2]
NEEDS = {'HAPPO': {'ram_gib': 4.0, 'vram_gib': 1.0}, 'MATD3': {'ram_gib': 10.0, 'vram_gib': 1.0},
         'MAAC': {'ram_gib': 5.0, 'vram_gib': 4.0}}
PACE = {'HAPPO': 1994.0, 'MATD3': 3708.0, 'MAAC': 658.0}


def _wait(predicate, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _settled(shared):
    """Admissions stop growing for a while: what the pool lets in with what it has."""
    seen = -1
    while seen != len(shared.admissions):
        seen = len(shared.admissions)
        time.sleep(0.25)


class _Launches:
    def __init__(self, shared):
        self.shared, self.go, self.threads = shared, {}, []

    def guarded(self, treatment):
        self.go.setdefault(treatment['treatment_id'], threading.Event()).wait(20)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}

    def submit(self, chain, count, *, stage='confirm', resumed=0):
        ids = [f'{stage}/{chain.lower()}/{k}' for k in range(count)]
        pool = {'chain': chain, 'stage': stage, 'priority': {name: True for name in ids[:resumed]},
                'pace': PACE[chain], 'reservations': {chain: dict(NEEDS[chain])}}
        phases = [{'algorithms': [chain],
                   'treatments': [{'algorithm': chain, 'treatment_id': name, 'episodes': 20} for name in ids]}]
        thread = threading.Thread(target=self.shared.run, daemon=True,
                                  args=(phases, self.guarded, pool, {'phases': [], 'status': ''}))
        thread.start()
        self.threads.append(thread)

    def end(self, name):
        self.go.setdefault(name, threading.Event()).set()

    def close(self):
        self.shared.close()
        for event in list(self.go.values()):
            event.set()


def _running(shared):
    with shared._cond:
        counts = shared._running_by_chain()
    return {name: counts.get(name, 0) for name in NEEDS}


def _g4(limit=48, ram=160.5):
    """The Colab machine of that session: 48 CPU, 95.6 GiB of GPU, about 160 GiB of RAM net of the reserve."""
    return SharedPool({'ram_gib': ram, 'vram_gib': 94.0, 'cpu_count': limit, 'vram_total_gib': 95.6}, limit=limit)


@pytest.mark.parametrize('limit', (48, 12))
def test_a_chain_that_asks_late_finds_its_room(limit):
    """HAPPO and MATD3 fill the machine first; MAAC, submitted after, enters at once with its minimum."""
    shared = _g4(limit)
    launches = _Launches(shared)
    for chain in NEEDS:
        shared.expect(chain, NEEDS[chain], last_stage='sensitivity')
    launches.submit('HAPPO', 5, resumed=5)
    launches.submit('MATD3', 36, resumed=11)
    _settled(shared)
    before = _running(shared)
    assert before['MAAC'] == 0 and before['HAPPO'] >= CHAIN_MIN_RUNNING and before['MATD3'] >= CHAIN_MIN_RUNNING
    launches.submit('MAAC', 18, stage='sensitivity', resumed=5)
    assert _wait(lambda: _running(shared)['MAAC'] >= CHAIN_MIN_RUNNING), _running(shared)
    launches.close()


def test_without_the_expected_chains_the_late_one_waits_as_in_factura_v31():
    """The defect: nothing kept for MAAC, and one HAPPO attempt ending does not free the 5 GiB it needs."""
    shared = _g4()
    launches = _Launches(shared)
    with shared._cond:
        shared._holders_waiting += 1
    launches.submit('HAPPO', 5, resumed=5)
    launches.submit('MATD3', 36, resumed=11)
    assert _wait(lambda: len(shared._pending) == 41)
    with shared._cond:
        shared._holders_waiting -= 1
        shared._cond.notify_all()
    _settled(shared)
    launches.submit('MAAC', 18, stage='sensitivity', resumed=5)
    _settled(shared)
    assert _running(shared) == {'HAPPO': 5, 'MATD3': 14, 'MAAC': 0}
    launches.close()


def test_a_waiting_chain_below_the_minimum_is_not_overtaken():
    """MAAC waits for 5 GiB; the 4 GiB an ending HAPPO frees are not taken by another HAPPO attempt."""
    shared = SharedPool({'ram_gib': 16.5, 'vram_gib': None, 'cpu_count': 8}, limit=8)
    launches = _Launches(shared)
    launches.submit('HAPPO', 8)
    _settled(shared)
    assert _running(shared)['HAPPO'] == 4
    launches.submit('MAAC', 1, stage='sensitivity')
    time.sleep(0.2)
    launches.end('confirm/happo/0')
    _settled(shared)
    assert _running(shared) == {'HAPPO': 3, 'MATD3': 0, 'MAAC': 0}
    launches.end('confirm/happo/1')
    assert _wait(lambda: _running(shared)['MAAC'] == 1)
    launches.close()


def test_between_stages_the_room_of_a_chain_is_kept_until_it_ends():
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 10}, limit=10)
    launches = _Launches(shared)
    shared.expect('HAPPO', NEEDS['HAPPO'], last_stage='sensitivity')
    launches.submit('HAPPO', 1)
    assert _wait(lambda: _running(shared)['HAPPO'] == 1)
    launches.submit('MAAC', 20)
    _settled(shared)
    # One HAPPO attempt left in confirm: the two others of its minimum are kept for its sensitivity stage.
    assert _running(shared)['MAAC'] == 7
    launches.submit('HAPPO', 1, stage='sensitivity')
    assert _wait(lambda: _running(shared)['HAPPO'] == 2)
    # Its last stage is submitted: nothing more will come, the slot it cannot use goes to the others.
    assert _wait(lambda: _running(shared)['MAAC'] == 8)
    launches.close()


def test_a_chain_that_ends_or_stops_gives_its_room_back():
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 8}, limit=8)
    launches = _Launches(shared)
    shared.expect('MATD3', NEEDS['MATD3'], last_stage='sensitivity')
    launches.submit('MAAC', 20)
    _settled(shared)
    assert _running(shared)['MAAC'] == 8 - CHAIN_MIN_RUNNING
    shared.forget('MATD3')
    assert _wait(lambda: _running(shared)['MAAC'] == 8)
    launches.close()


def test_room_that_does_not_fit_never_stops_a_chain_below_the_minimum():
    """A machine too small for every minimum still trains: only chains at their minimum give way."""
    shared = SharedPool({'ram_gib': 12.0, 'vram_gib': None, 'cpu_count': 4}, limit=4)
    launches = _Launches(shared)
    for chain in NEEDS:
        shared.expect(chain, NEEDS[chain], last_stage='sensitivity')
    launches.submit('HAPPO', 6)
    assert _wait(lambda: _running(shared)['HAPPO'] >= 1)
    launches.submit('MATD3', 1)
    launches.submit('MAAC', 1)
    for _ in range(100):
        if all(not thread.is_alive() for thread in launches.threads):
            break
        for name in [a['treatment_id'] for a in list(shared.admissions)]:
            launches.end(name)
        time.sleep(0.1)
    assert all(not thread.is_alive() for thread in launches.threads)
    launches.close()


def test_the_pool_says_for_whom_it_keeps_the_room(capsys):
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 6}, limit=6)
    launches = _Launches(shared)
    shared.expect('MAAC', NEEDS['MAAC'], last_stage='sensitivity')
    launches.submit('MATD3', 10)
    _settled(shared)
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith('[espera]')]
    assert lines == ['[espera] confirm:MATD3 cede el turno: se guarda sitio para MAAC; 3 entrenando']
    launches.close()


def _context(tmp_path, catalog):
    return {'artifacts': tmp_path, 'manifest_path': tmp_path/'campaign_manifest.json', 'root': tmp_path,
            'config_path': tmp_path/'c.yaml', 'measured': {'ram_gib': 160.5, 'vram_gib': 94.0, 'cpu_count': 48},
            'config': {'algorithms': ['HAPPO', 'MATD3', 'MAAC'], '_algorithm_config': {'algorithms': catalog}}}


def test_the_campaign_announces_every_chain_with_what_an_attempt_reserves(tmp_path):
    import yaml
    catalog = yaml.safe_load((ROOT/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']
    (tmp_path/'stages').mkdir()
    (tmp_path/'stages/sensitivity.json').write_text(json.dumps({'treatments': [
        {'algorithm': name, 'episodes': 20} for name in NEEDS]}), encoding='utf-8')
    (tmp_path/'campaign_manifest.json').write_text(json.dumps(
        {'stages': {'sensitivity': {'path': 'stages/sensitivity.json'}}}), encoding='utf-8')
    pilot = tmp_path/'pilot/maac/e1/seed_901/try_01'
    pilot.mkdir(parents=True)
    (pilot/'completion.json').write_text(json.dumps({'training_complete': True}), encoding='utf-8')
    (pilot/'learning_evidence.json').write_text(json.dumps({'ram_peak_gib': 5.0, 'completed_episodes': 3}),
                                                encoding='utf-8')
    needs = chains.chain_needs(_context(tmp_path, catalog), ['HAPPO', 'MATD3', 'MAAC'])
    assert needs['HAPPO'] == NEEDS['HAPPO'] and needs['MATD3'] == NEEDS['MATD3']
    assert needs['MAAC'] == {'ram_gib': 8.0, 'vram_gib': 4.0}     # ceil(1.10 x (5.0 + 17 x 0.083)): its measured pilot


def test_a_plan_that_cannot_be_read_never_stops_the_campaign(tmp_path):
    assert chains.chain_needs({'artifacts': tmp_path, 'config': {'algorithms': ['HAPPO']}}, ['HAPPO']) == {'HAPPO': {}}


def test_run_campaign_expects_every_chain_and_forgets_the_ones_that_end(tmp_path, monkeypatch):
    calls = []

    class Pool:
        admissions = []

        def expect(self, chain, needs, *, last_stage):
            calls.append(('expect', chain, last_stage))

        def forget(self, chain):
            calls.append(('forget', chain))

    def run_chain(context, algorithm, *args, **kwargs):
        assert sum(c[0] == 'expect' for c in calls) == 3     # announced before any chain starts
        if algorithm == 'HAPPO':
            raise RuntimeError('boom')
        return 0
    monkeypatch.setattr(chains, 'run_chain', run_chain)
    assert chains.run_campaign(_context(tmp_path, {}), 'owner', pool=Pool()) == 1
    assert {c[1] for c in calls if c[0] == 'forget'} == {'HAPPO', 'MATD3', 'MAAC'}
    assert {c[2] for c in calls if c[0] == 'expect'} == {'sensitivity'}


def test_the_change_touches_only_amendable_files_outside_the_resume_fingerprint():
    sys.path.insert(0, str(ROOT/'CityLearn/scripts'))
    try:
        from episode_resume import CODE_GROUPS
    finally:
        sys.path.pop(0)
    patterns = [p for groups in CODE_GROUPS.values() for patterns in groups.values() for p in patterns]
    for path in ('uc3m/application/training/phases.py', 'uc3m/application/training/chains.py'):
        assert path in AMENDABLE_SOURCE_FILES
        assert not any(fnmatch.fnmatch(path, pattern) for pattern in patterns), path
