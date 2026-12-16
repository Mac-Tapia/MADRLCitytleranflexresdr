"""SPEC-018 D-18.29: each MADRL runs the whole campaign on its own chain, sharing the device fairly.

Owner, 13 December 2026: «el entrenamiento de toda la campaña de cada MADRL ... no debe esperar ninguno» and «prepara
la v29 sin perder lo de la v28». These tests pin the parts that make that safe: the verified source amendment that
keeps factura_v28's identity, the fair shared pool, the per-algorithm publications and the independent chains.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

import pytest

from uc3m.application.training import chains
from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.integrity import (AMENDABLE_SOURCE_FILES, AMENDMENT_FILE, amended_source_reasons,
                                                 amendment_folder)
from uc3m.application.training.phases import SharedPool
from uc3m.application.training.preflight import source_snapshot

CID = 'fresh_test_campaign'
ORCHESTRATOR = 'uc3m/application/training/cli.py'


# -- the source amendment ------------------------------------------------------------------------------------------
def _project(tmp_path: Path) -> Path:
    root = tmp_path/'project'
    for name, text in {ORCHESTRATOR: 'STAGE = 1\n', 'uc3m/domain/rules.py': 'RULE = 1\n',
                       'configs/run.yaml': 'a: 1\n'}.items():
        path = root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return root


def _amend(root: Path, recorded: str, files: dict, originals: dict) -> None:
    folder = amendment_folder(root, CID)
    for name, payload in originals.items():
        target = folder/'original'/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    entries = {name: {'original': name in originals,
                      'current_sha256': hashlib.sha256((root/name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()}
               for name in files}
    folder.mkdir(parents=True, exist_ok=True)
    (folder/AMENDMENT_FILE).write_text(json.dumps({'schema_version': 1, 'campaign_id': CID,
                                                   'from_source_sha256': recorded, 'files': entries}),
                                       encoding='utf-8')


def test_an_amended_orchestrator_rebuilds_the_recorded_source(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    original = (root/ORCHESTRATOR).read_bytes()
    (root/ORCHESTRATOR).write_text('STAGE = 2\n', encoding='utf-8')
    added = 'uc3m/application/training/chains.py'
    (root/added).write_text('CHAINS = 3\n', encoding='utf-8')
    assert source_snapshot(root, scope='fresh') != recorded
    _amend(root, recorded, [ORCHESTRATOR, added], {ORCHESTRATOR: original})
    assert amended_source_reasons(root, CID, recorded) == []


def test_without_an_amendment_a_changed_source_stays_refused(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    (root/ORCHESTRATOR).write_text('STAGE = 2\n', encoding='utf-8')
    assert amended_source_reasons(root, CID, recorded) == ['source_changed']


def test_a_file_outside_the_orchestrator_list_is_refused(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    original = (root/'uc3m/domain/rules.py').read_bytes()
    (root/'uc3m/domain/rules.py').write_text('RULE = 2\n', encoding='utf-8')
    assert 'uc3m/domain/rules.py' not in AMENDABLE_SOURCE_FILES
    _amend(root, recorded, ['uc3m/domain/rules.py'], {'uc3m/domain/rules.py': original})
    assert amended_source_reasons(root, CID, recorded) == [
        'source_amendment_outside_orchestrator:uc3m/domain/rules.py']


def test_an_unlisted_change_beside_the_amendment_is_refused(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    original = (root/ORCHESTRATOR).read_bytes()
    (root/ORCHESTRATOR).write_text('STAGE = 2\n', encoding='utf-8')
    _amend(root, recorded, [ORCHESTRATOR], {ORCHESTRATOR: original})
    (root/'configs/run.yaml').write_text('a: 2\n', encoding='utf-8')   # the campaign's own input changed too
    assert amended_source_reasons(root, CID, recorded) == ['source_amendment_does_not_rebuild_recorded_source']


def test_an_orchestrator_edited_after_its_amendment_is_refused(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    original = (root/ORCHESTRATOR).read_bytes()
    (root/ORCHESTRATOR).write_text('STAGE = 2\n', encoding='utf-8')
    _amend(root, recorded, [ORCHESTRATOR], {ORCHESTRATOR: original})
    (root/ORCHESTRATOR).write_text('STAGE = 3\n', encoding='utf-8')
    assert amended_source_reasons(root, CID, recorded) == [f'source_amendment_file_changed:{ORCHESTRATOR}']


def test_an_amendment_of_another_source_is_refused(tmp_path):
    root = _project(tmp_path)
    recorded = source_snapshot(root, scope='fresh')
    _amend(root, '0'*64, [], {})
    assert amended_source_reasons(root, CID, recorded) == ['source_amendment_of_another_source']


# -- the shared pool -----------------------------------------------------------------------------------------------
CAPACITY = {'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 8}


def _treatments(algorithm, count, stage='hpo_screen'):
    return [{'algorithm': algorithm, 'treatment_id': f'{stage}/{algorithm.lower()}/E1/c{k}/seed_0'}
            for k in range(count)]


def _launch(shared, chain, treatments, guarded, *, priority=None):
    pool = {'chain': chain, 'stage': 'hpo_screen', 'priority': priority or {},
            'reservations': {treatments[0]['algorithm']: {'ram_gib': 1.0}}}
    report = {'phases': [], 'stopped_at_phase': None, 'status': 'training_complete'}
    phases = [{'algorithms': [treatments[0]['algorithm']], 'treatments': treatments}]
    thread = threading.Thread(target=shared.run, args=(phases, guarded, pool, report), daemon=True)
    thread.start()
    return thread, report


def _wait(predicate, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_a_chain_with_fewer_attempts_running_enters_first():
    """factura_v28 gave every slot to MATD3 (largest VRAM first) and HAPPO never entered (D-18.27)."""
    shared = SharedPool(CAPACITY, limit=2)
    release = {}

    def guarded(treatment):
        event = release.setdefault(treatment['treatment_id'], threading.Event())
        event.wait(10)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}

    for k in range(4):
        release[f'hpo_screen/matd3/E1/c{k}/seed_0'] = threading.Event()
    first, _ = _launch(shared, 'MATD3', _treatments('MATD3', 4), guarded)
    assert _wait(lambda: len(shared.admissions) == 2)
    second, report = _launch(shared, 'HAPPO', _treatments('HAPPO', 2), guarded)
    time.sleep(0.2)
    release['hpo_screen/matd3/E1/c0/seed_0'].set()
    assert _wait(lambda: len(shared.admissions) == 3)
    assert shared.admissions[2]['chain'] == 'HAPPO'
    for event in list(release.values()):
        event.set()
    for name in [f'hpo_screen/happo/E1/c{k}/seed_0' for k in range(2)]:
        release.setdefault(name, threading.Event()).set()
    first.join(10)
    second.join(10)
    assert report['status'] == 'training_complete'
    assert sorted(a['chain'] for a in shared.admissions) == ['HAPPO']*2 + ['MATD3']*4
    shared.close()


def test_an_attempt_cut_by_a_disconnect_resumes_before_a_new_one():
    shared = SharedPool(CAPACITY, limit=1)
    treatments = _treatments('MAAC', 3)
    resumed = treatments[2]['treatment_id']
    thread, report = _launch(shared, 'MAAC', treatments,
                             lambda t: {'treatment_id': t['treatment_id'], 'training_complete': True},
                             priority={resumed: True})
    thread.join(10)
    assert shared.admissions[0]['treatment_id'] == resumed
    assert report['status'] == 'training_complete'
    shared.close()


def test_an_evaluation_holds_ram_of_the_same_ledger():
    shared = SharedPool({'ram_gib': 10.0, 'vram_gib': None, 'cpu_count': 8}, limit=4)
    with shared.held('MAAC', slots=4, ram_gib_each=4.0) as workers:
        assert workers == 2
        assert shared.free['ram_gib'] == pytest.approx(2.0)
    assert shared.free['ram_gib'] == pytest.approx(10.0)
    shared.close()


def test_an_evaluation_without_a_ram_measurement_keeps_its_workers():
    shared = SharedPool({'ram_gib': None, 'vram_gib': None, 'cpu_count': 8}, limit=4)
    with shared.held('MAAC', slots=3, ram_gib_each=4.0) as workers:
        assert workers == 3
    assert shared.free['ram_gib'] == float('inf')
    shared.close()


H100 = {'ram_gib': 160.0, 'vram_gib': 95.0, 'cpu_count': 12}
PILOT_RESERVATIONS = {'HAPPO': {'ram_gib': 6.0, 'vram_gib': 3.0}, 'MATD3': {'ram_gib': 8.0, 'vram_gib': 3.0},
                      'MAAC': {'ram_gib': 7.0, 'vram_gib': 3.0}}


def _launch_pilot(shared, algorithm, guarded):
    treatments = [{'algorithm': algorithm, 'treatment_id': f'pilot/{algorithm.lower()}/E1/seed_{s}'}
                  for s in (901, 902, 903)]
    pool = {'chain': algorithm, 'stage': 'pilot', 'priority': {}, 'reservations': PILOT_RESERVATIONS}
    report = {'phases': [], 'stopped_at_phase': None, 'status': 'training_complete'}
    phases = [{'algorithms': [algorithm], 'treatments': treatments}]
    thread = threading.Thread(target=shared.run, args=(phases, guarded, pool, report), daemon=True)
    thread.start()
    return thread, report


def test_a_chain_that_asks_later_still_trains_beside_the_first(monkeypatch):
    """SPEC-018 D-18.32. factura_v30 on the H100 (2026-12-16): HAPPO's chain asked a moment before MATD3's and MAAC's; its first
    attempt was granted every free GiB and the three HAPPO attempts every CPU, so MATD3 and MAAC waited for HAPPO
    to end although the device was almost idle (owner: «no voy a gastar recursos para entrenar uno solo»).
    An attempt keeps its reservation plus a share of the slack, never the slack of the slots nobody claimed yet."""
    shared = SharedPool(H100, limit=12)
    release = threading.Event()
    granted = {}

    def guarded(treatment):
        granted[treatment['treatment_id']] = dict(treatment['execution'])
        release.wait(60)   # nobody ends during the check: the nine must run at the same time
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}

    first, _ = _launch_pilot(shared, 'HAPPO', guarded)
    assert _wait(lambda: len(shared._running) == 3)
    later = [_launch_pilot(shared, name, guarded) for name in ('MATD3', 'MAAC')]
    assert _wait(lambda: len(shared._running) == 9, seconds=8), [a['treatment_id'] for a in shared.admissions]
    assert {a['chain'] for a in shared.admissions} == {'HAPPO', 'MATD3', 'MAAC'}
    held = [entry['held'] for entry in shared._running.values()]
    for key in ('ram_gib', 'vram_gib', 'cpu_count'):
        assert sum(h[key] for h in held) <= H100[key] + 1e-6
    for entry in shared._running.values():   # every attempt keeps at least its reservation
        assert entry['held']['ram_gib'] >= entry['needs']['ram_gib'] - 1e-9
        assert entry['held']['vram_gib'] >= entry['needs']['vram_gib'] - 1e-9
    assert all(e['worker_ram_gib'] < H100['ram_gib']/2 for e in granted.values())
    release.set()
    for thread, report in [(first, None)] + later:
        thread.join(10)
    shared.close()


def test_a_sole_slot_still_gets_the_whole_free_device():
    """With one slot nothing else can enter beside it: the attempt keeps every free GiB, as before."""
    shared = SharedPool(H100, limit=1)
    seen = {}

    def guarded(treatment):
        seen.update(treatment['execution'])
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}

    thread, report = _launch_pilot(shared, 'MAAC', guarded)
    thread.join(10)
    assert report['status'] == 'training_complete'
    assert seen['worker_ram_gib'] == pytest.approx(H100['ram_gib'])
    shared.close()


def test_a_reservation_larger_than_the_device_fails_alone():
    shared = SharedPool({'ram_gib': 0.5, 'vram_gib': None, 'cpu_count': 8}, limit=2)
    thread, report = _launch(shared, 'MATD3', _treatments('MATD3', 1),
                             lambda t: {'treatment_id': t['treatment_id'], 'training_complete': True})
    thread.join(10)
    assert report['status'] == 'incomplete'
    assert 'insufficient_resources' in report['phases'][0]['results'][0]['error']
    shared.close()


# -- per-algorithm publications ------------------------------------------------------------------------------------
def _promotion_manifest(tmp_path: Path) -> Path:
    path = tmp_path/'campaign_manifest.json'
    path.write_text(json.dumps({'campaign_id': CID, 'promotion': {'stage': 'hpo', 'from': 'hpo_screen', 'eta': 3},
                                'optimizer_owners': {'HAPPO': {}, 'MAAC': {}, 'MATD3': {}}}), encoding='utf-8')
    return path


def _entry(algorithm, promoted=('c1',)):
    return {'algorithm': algorithm, 'eta': 3, 'planned_candidates': ['c0', 'c1', 'c2'], 'promoted': list(promoted),
            'ranking': [], 'infeasible': [], 'evaluation_manifest_sha256': 'x'}


def test_each_algorithm_publishes_its_own_promotion_and_none_is_rewritten(tmp_path):
    manifest_path = _promotion_manifest(tmp_path)
    fc.write_hpo_promotion(manifest_path, [_entry('MAAC')])
    fc.write_hpo_promotion(manifest_path, [_entry('HAPPO', ('c2',))])
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assert fc.load_hpo_promotion(tmp_path, manifest) == {'HAPPO': ['c2'], 'MAAC': ['c1']}
    with pytest.raises(FileExistsError):
        fc.write_hpo_promotion(manifest_path, [_entry('MAAC', ('c0',))])
    fc.write_hpo_promotion(manifest_path, [_entry('MAAC')])   # the same entry again changes nothing


def test_a_promotion_edited_after_its_registration_is_refused(tmp_path):
    manifest_path = _promotion_manifest(tmp_path)
    fc.write_hpo_promotion(manifest_path, [_entry('MAAC')])
    (tmp_path/fc.PROMOTION_FILE).write_text('{}', encoding='utf-8')
    with pytest.raises(PermissionError):
        fc.write_hpo_promotion(manifest_path, [_entry('HAPPO')])


def _result(treatments, status):
    return {'stage': 'hpo_screen', 'treatments': treatments, 'planned_treatments': len(treatments),
            'completed_treatments': sum(1 for t in treatments if t['training_complete']), 'settled_treatments': 0,
            'failed_attempts': 0, 'status': status, 'finished_at': 'now', 'budget_sha256': 'b'}


def test_a_chain_records_its_treatments_and_keeps_the_others():
    rows = [{'algorithm': 'MAAC'}, {'algorithm': 'HAPPO'}]
    maac = [{'treatment_id': 'hpo_screen/maac/E1/c0/seed_0', 'training_complete': True}]
    happo = [{'treatment_id': 'hpo_screen/happo/E1/c0/seed_0', 'training_complete': False}]
    first = fc.merged_stage_result({}, _result(maac, 'training_complete'), rows, ['MAAC'])
    assert first['status'] == 'incomplete'   # HAPPO has not finished its own screening
    both = fc.merged_stage_result(first, _result(happo, 'incomplete'), rows, ['HAPPO'])
    assert {t['treatment_id'] for t in both['treatments']} == {maac[0]['treatment_id'], happo[0]['treatment_id']}
    assert both['by_algorithm']['MAAC']['status'] == 'training_complete'
    done = [dict(happo[0], training_complete=True)]
    final = fc.merged_stage_result(both, _result(done, 'training_complete'), rows, ['HAPPO'])
    assert final['status'] == 'training_complete'
    assert final['completed_treatments'] == 2


# -- the chains ----------------------------------------------------------------------------------------------------
def test_owner_decisions_by_stage_or_one_for_all():
    assert chains.owner_decisions('') == {}
    assert chains.owner_decisions('chat 13-12') == {stage: 'chat 13-12' for stage in chains.CHAIN_STAGES}
    assert chains.owner_decisions(json.dumps({'hpo': 'x'})) == {'hpo': 'x'}
    with pytest.raises(ValueError):
        chains.owner_decisions(json.dumps({'test': 'x'}))


def _context(tmp_path):
    return {'root': tmp_path, 'config': {'algorithms': ['HAPPO', 'MATD3', 'MAAC']}, 'config_path': None,
            'artifacts': tmp_path, 'manifest_path': tmp_path/'campaign_manifest.json',
            'measured': {'ram_gib': 100.0, 'cpu_count': 8}}


def test_one_chain_stopping_never_stops_the_others(tmp_path, monkeypatch):
    calls, frozen, evaluated = [], [], []
    monkeypatch.setattr(chains, 'ensure_frozen', lambda context, name, shared: frozen.append(name))
    monkeypatch.setattr(chains, '_evaluate',
                        lambda context, stage, name, shared, measured: evaluated.append((name, stage)) or {})

    def execute(context, stage, decision, *, algorithms, shared, in_scope):
        assert in_scope is False and decision == 'owner'
        calls.append((algorithms[0], stage))
        return 1 if (algorithms[0], stage) == ('HAPPO', 'hpo_screen') else 0

    shared = SharedPool(CAPACITY, limit=2)
    code = chains.run_campaign(_context(tmp_path), 'owner', execute=execute, pool=shared)
    shared.close()
    assert code == 1
    for name in ('MAAC', 'MATD3'):
        assert [stage for alg, stage in calls if alg == name] == list(chains.CHAIN_STAGES)
        assert [stage for alg, stage in evaluated if alg == name] == list(chains.FROZEN_STAGES)
    assert [stage for alg, stage in calls if alg == 'HAPPO'] == ['pilot', 'hpo_screen']
    board = json.loads((tmp_path/'stages'/chains.CHAINS_FILE).read_text(encoding='utf-8'))['chains']
    assert board['MAAC']['state'] == board['MATD3']['state'] == 'complete'
    assert board['HAPPO']['state'] == 'stopped' and board['HAPPO']['code'] == 1
    assert sorted(frozen) == ['MAAC', 'MAAC', 'MATD3', 'MATD3']   # before confirm and before sensitivity


def test_a_chain_does_not_wait_for_a_slower_one(tmp_path, monkeypatch):
    """MAAC reaches confirm while MATD3 is still in its screening (the factura_v28 wait, D-18.29)."""
    monkeypatch.setattr(chains, 'ensure_frozen', lambda context, name, shared: None)
    monkeypatch.setattr(chains, '_evaluate', lambda *args: {})
    slow = threading.Event()
    reached = threading.Event()

    def execute(context, stage, decision, *, algorithms, shared, in_scope):
        if (algorithms[0], stage) == ('MATD3', 'hpo_screen'):
            assert slow.wait(10)
        if (algorithms[0], stage) == ('MAAC', 'confirm'):
            reached.set()
        return 0

    shared = SharedPool(CAPACITY, limit=2)
    runner = threading.Thread(target=lambda: chains.run_campaign(_context(tmp_path), 'owner', execute=execute,
                                                                 algorithms=['maac', 'MATD3'], pool=shared))
    runner.start()
    assert reached.wait(10)
    slow.set()
    runner.join(10)
    shared.close()


def test_an_unknown_algorithm_is_refused(tmp_path, capsys):
    assert chains.run_campaign(_context(tmp_path), 'owner', algorithms=['MASAC'], pool=object()) == 2
    assert 'unknown_algorithm' in capsys.readouterr().out


# -- corrections of the independent audit of ddf73b26 (2026-12-13) ------------------------------------------------
def test_the_stage_guard_checks_one_algorithms_pilot_gate(monkeypatch):
    """Audit finding 1: run_stage called the local two-argument wrapper with the algorithm (TypeError in every chain)."""
    from uc3m.application.training import pilot_gate
    seen = []
    monkeypatch.setattr(pilot_gate, 'verify_pilot_gate', lambda *args: seen.append(args) or (True, None))
    assert fc.verify_pilot_gate('a', {'m': 1}, 'MAAC') == (True, None)
    assert fc.verify_pilot_gate('a', {'m': 1}) == (True, None)
    assert seen == [('a', {'m': 1}, 'MAAC'), ('a', {'m': 1})]


def test_a_reader_with_an_older_manifest_sees_the_latest_promotion(tmp_path):
    """Audit finding 3: a chain holding the manifest read before another chain published was refused."""
    manifest_path = _promotion_manifest(tmp_path)
    fc.write_hpo_promotion(manifest_path, [_entry('MAAC')])
    stale = json.loads(manifest_path.read_text(encoding='utf-8'))
    fc.write_hpo_promotion(manifest_path, [_entry('HAPPO', ('c2',))])
    assert fc.load_hpo_promotion(tmp_path, stale) == {'HAPPO': ['c2'], 'MAAC': ['c1']}
    (tmp_path/fc.PROMOTION_FILE).write_text('{}', encoding='utf-8')   # an edited file is still refused
    with pytest.raises(PermissionError):
        fc.load_hpo_promotion(tmp_path, stale)


def test_freezing_one_algorithm_keeps_the_test_year_locked_and_writes_its_rule(tmp_path, monkeypatch):
    """Audit finding 2: one chain's freeze tried to open test_2025 with the others unpromoted and lost its rule."""
    from types import SimpleNamespace
    from uc3m.application import pipeline
    from uc3m.application.evaluation import test_access
    from uc3m.application.training import fresh_tuning
    manifest_path = tmp_path/'campaign_manifest.json'
    manifest_path.write_text(json.dumps({'campaign_id': CID, 'optimizer_owners': {'HAPPO': {}, 'MATD3': {}, 'MAAC': {}},
                                         'promotion': {'stage': 'hpo', 'from': 'hpo_screen', 'eta': 3},
                                         'hpo_promotion': {'path': 'p', 'sha256': 's'}}), encoding='utf-8')
    freeze = SimpleNamespace(algorithm='MAAC', freeze_hash=lambda: 'h')
    calls = []
    monkeypatch.setattr(fc, 'load_campaign_config', lambda *a: {'campaign_id': CID})
    monkeypatch.setattr(fc, 'build_dag', lambda *a: None)
    monkeypatch.setattr(fc, 'load_hpo_promotion', lambda *a: {'MAAC': ['c1']})
    monkeypatch.setattr(fresh_tuning, 'protocol_from_dag', lambda *a, **k: SimpleNamespace(expected={'MAAC'}))
    monkeypatch.setattr(fresh_tuning, 'select_hyperparameters', lambda rows, protocol: freeze)
    monkeypatch.setattr(pipeline, '_validation_rows', lambda *a: {'MAAC': []})
    monkeypatch.setattr(fc, 'write_configuration_freezes', lambda path, freezes: {'freeze_hashes': {'MAAC': 'h'}})
    monkeypatch.setattr(pipeline, 'stop_rule_before_confirm', lambda path, freezes: calls.append('rule') or {})
    monkeypatch.setattr(test_access, 'write_test_unlock', lambda path: calls.append('unlock'))
    result = pipeline.freeze_hpo(manifest_path, tmp_path/'c.yaml', tmp_path, algorithms=['MAAC'])
    assert result['status'] == 'ok'
    assert calls == ['rule']   # the rule of MAAC is written and test_2025 stays locked until the three are frozen


def test_a_freeze_left_without_its_rule_gets_it_on_the_next_launch(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from uc3m.application import pipeline
    (tmp_path/'campaign_manifest.json').write_text('{}', encoding='utf-8')
    freeze = SimpleNamespace(algorithm='MAAC')
    written = []
    monkeypatch.setattr(chains, '_frozen_algorithms', lambda *a: {'maac'})
    monkeypatch.setattr(fc, 'load_configuration_freezes', lambda *a: {'MAAC': freeze, 'HAPPO': object()})
    monkeypatch.setattr(pipeline, 'stop_rule_before_confirm', lambda path, freezes: written.append(freezes))
    assert chains.ensure_frozen(_context(tmp_path), 'MAAC', None) is None
    assert written == [[freeze]]
    (tmp_path/'stages').mkdir()
    (tmp_path/'stages'/pipeline.STOP_RULE_FILE).write_text(json.dumps({'algorithms': {'MAAC': {}}}), encoding='utf-8')
    assert chains.ensure_frozen(_context(tmp_path), 'MAAC', None) is None
    assert len(written) == 1   # decided: not rewritten


def test_a_closed_pool_admits_nothing_and_releases_its_launches():
    """Audit finding 4: after an interrupt nothing pending starts and no evaluation takes RAM."""
    shared = SharedPool(CAPACITY, limit=1)
    gate = threading.Event()

    def guarded(treatment):
        gate.wait(10)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}

    thread, report = _launch(shared, 'HAPPO', _treatments('HAPPO', 3), guarded)
    assert _wait(lambda: len(shared.admissions) == 1)
    shared.close()
    gate.set()
    thread.join(10)
    assert not thread.is_alive()
    errors = [r.get('error') for r in report['phases'][0]['results']]
    assert errors.count('not_admitted:pool_closed') == 2 and len(shared.admissions) == 1
    with pytest.raises(RuntimeError):
        with shared.held('MAAC', slots=1, ram_gib_each=1.0):
            pass
    late, late_report = _launch(shared, 'MAAC', _treatments('MAAC', 1), guarded)
    late.join(10)
    assert late_report['phases'][0]['results'][0]['error'] == 'not_admitted:pool_closed'


def test_a_cancelled_chain_starts_no_evaluation(tmp_path, monkeypatch):
    evaluated = []
    monkeypatch.setattr(chains, 'ensure_frozen', lambda *a: None)
    monkeypatch.setattr(chains, '_evaluate', lambda *a: evaluated.append(a) or {})
    cancelled = threading.Event()

    def execute(context, stage, decision, *, algorithms, shared, in_scope):
        if stage == 'sensitivity':
            cancelled.set()
        return 0

    board = chains.ChainBoard(tmp_path, ['MAAC'])
    assert chains.run_chain(_context(tmp_path), 'MAAC', {}, None, board, execute=execute, cancelled=cancelled) == 130
    assert evaluated == [] and board.snapshot()['MAAC']['state'] == 'cancelled'


def test_the_notebook_freeze_fallback_names_the_campaign_algorithms():
    """Audit finding 7: the stage-by-stage fallback froze nothing more once any chain had frozen."""
    import ast
    import yaml
    root = Path(__file__).resolve().parents[2]
    notebook = json.loads((root/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb').read_text(encoding='utf-8'))
    cell = next(''.join(c['source']) for c in notebook['cells']
                if c['cell_type'] == 'code' and 'EXECUTE_STAGE = False' in ''.join(c['source']))
    node = next(n for n in ast.parse(cell).body if isinstance(n, ast.Assign)
                and getattr(n.targets[0], 'id', '') == 'ALGORITHMS_OF_CAMPAIGN')
    config = yaml.safe_load((root/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    assert set(ast.literal_eval(node.value)) == set(config['algorithms'])
    assert "set(record.get('freeze_hashes') or {}) >= set(ALGORITHMS_OF_CAMPAIGN)" in cell


def test_the_v28_amendment_declares_the_source_recorded_on_colab():
    """SPEC-018 D-18.29: the amendment names the source_sha256 of the campaign manifest written on Colab, not this
    checkout's hash of the same revision (the 2026-12-14 ZIP declared the local one and 1.5b retired the campaign).
    """
    import importlib.util
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location('build_source_amendment',
                                                  root/'tools/colab/build_source_amendment.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    defaults = builder.DEFAULTS
    payload = json.loads((root/'data/campaign_amendments'/defaults['campaign_id']/'amendment.json')
                         .read_text(encoding='utf-8'))
    assert payload['from_source_sha256'] == defaults['from_source'] != defaults['local_source']
    assert payload['base_revision'] == defaults['base']


V30_CAMPAIGN = 'fresh_iquitos_20261215_factura_v30'
V30_COLAB_SOURCE = '298830c11ac117a1dcf9c4d4ffb7afd40c146eb47edc7871342f41ec377b7ce2'   # manifest in Drive, 2026-12-16
V30_LOCAL_SOURCE = 'f03a030db6bb539aa60af44d5425eccc83be198160ef971e57934586ba9372fc'   # ZIP 42f43589, this checkout


def test_the_v30_amendment_carries_only_the_fair_share_fix(monkeypatch):
    """SPEC-018 D-18.32: the launched factura_v30 (ZIP 42f43589) runs the fixed SharedPool under its own identity.

    The amendment declares the source recorded on Colab and changes only the pool and the traceability registry; on
    this checkout the recorded tree rebuilds from its originals to the hash the launched ZIP declared.
    """
    root = Path(__file__).resolve().parents[2]
    payload = json.loads((root/'data/campaign_amendments'/V30_CAMPAIGN/AMENDMENT_FILE).read_text(encoding='utf-8'))
    assert payload['campaign_id'] == V30_CAMPAIGN
    assert payload['from_source_sha256'] == V30_COLAB_SOURCE
    assert payload['base_revision'] == '42f43589'
    assert set(payload['files']) == {'uc3m/application/training/phases.py', 'governance/decision_traceability.yaml'}
    # Here the rebuilt tree is the local hash of 42f43589, not Colab's: the declared source is Colab's.
    assert amended_source_reasons(root, V30_CAMPAIGN, V30_COLAB_SOURCE) == [
        'source_amendment_does_not_rebuild_recorded_source']
    from uc3m.application.training import integrity
    monkeypatch.setattr(integrity, 'read_source_amendment',
                        lambda project_root, campaign_id: dict(payload, from_source_sha256=V30_LOCAL_SOURCE))
    assert integrity.amended_source_reasons(root, V30_CAMPAIGN, V30_LOCAL_SOURCE) == []
