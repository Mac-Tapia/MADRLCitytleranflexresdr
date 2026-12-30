"""SPEC-018 D-18.35: factura_v31 filled the Colab disk on 2026-12-18 and its three chains stopped with ENOSPC.

Every sync copied the growing step trace whole, Drive uploaded hours late and the pending copies took the local disk.
These tests pin the repair: the trace travels once in verified segments, a full disk is an interruption that continues
from its checkpoint, and the pool admits by disk too.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

from uc3m.application.training import drive_sync as ds
from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training import phases
from uc3m.application.training.phases import SharedPool

REPO = Path(__file__).resolve().parents[2]
RELATIVE = 'hpo/maac/e1/config_01/seed_901/try_01'


def _resume():
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import episode_resume
    return episode_resume


def _episode(job: Path, episode: int) -> None:
    """One more episode of trace and its checkpoint, as a launcher leaves them."""
    import torch
    (job/'data').mkdir(parents=True, exist_ok=True)
    with open(job/'data/trace.csv', 'ab') as trace:
        trace.write(b''.join(b'%d,%d,0.25\n' % (episode, step) for step in range(200_000)))
    _resume().save_episode_checkpoint(job, algorithm='MAAC', episode=episode, modules={'net': torch.nn.Linear(2, 2)})


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    attempt = artifacts/RELATIVE
    attempt.mkdir(parents=True)
    (attempt/'attempt.json').write_text('{"attempt_id": "a001"}', encoding='utf-8')
    (artifacts/'campaign_manifest.json').write_text('{"campaign_id": "c", "spec_hash": "h"}', encoding='utf-8')
    _episode(attempt/'native/E1_s901', 1)
    return artifacts, drive, attempt


def _segments(drive):
    return drive/ds.INPROGRESS/RELATIVE/'native/E1_s901/data/trace.csv.segments'


def test_only_the_new_bytes_of_the_trace_travel_and_the_restore_is_identical(campaign, tmp_path):
    artifacts, drive, attempt = campaign
    trace = attempt/'native/E1_s901/data/trace.csv'
    ds.sync_finished_attempts(artifacts, drive)
    first = {p.name: p.stat().st_mtime_ns for p in _segments(drive).glob('*.gz')}
    _episode(attempt/'native/E1_s901', 2)
    checkpointed = trace.read_bytes()
    with open(trace, 'ab') as stream:
        stream.write(b'3,0,half an episode\n')       # rows after the checkpoint never travel
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_copied'] == [RELATIVE]
    second = {p.name: p.stat().st_mtime_ns for p in _segments(drive).glob('*.gz')}
    assert len(first) == 1 and len(second) == 2 and first.items() <= second.items()
    assert not list(drive.rglob('trace.csv'))        # neither the in-progress copy nor the logs hold it whole
    assert sum(p.stat().st_size for p in _segments(drive).iterdir()) < len(checkpointed)/4
    report = ds.restore_finished_attempts(drive, tmp_path/'new', 'c')
    assert report['restored_inprogress'] == [RELATIVE] and not report['rejected']
    job = tmp_path/'new'/RELATIVE/'native/E1_s901'
    assert (job/'data/trace.csv').read_bytes() == checkpointed
    assert not list(job.rglob('*.segments'))
    rewind = _resume().rewind_artifacts_to_checkpoint(job)
    assert rewind['rewritten'] == [] and rewind['truncated'] == []
    _episode(job, 3)                                  # the new session goes on from the copy of the old one
    ds.sync_finished_attempts(tmp_path/'new', drive)
    assert len(list(_segments(drive).glob('*.gz'))) == 3


def test_a_copy_of_the_previous_code_is_restored_and_then_moves_to_segments(campaign, tmp_path):
    """The copies already in Drive hold the whole trace.csv."""
    artifacts, drive, attempt = campaign
    ds.sync_finished_attempts(artifacts, drive)
    data = _segments(drive).parent
    plain = (attempt/'native/E1_s901/data/trace.csv').read_bytes()
    import shutil
    shutil.rmtree(_segments(drive))
    (data/'trace.csv').write_bytes(plain)
    assert ds.restore_finished_attempts(drive, tmp_path/'new', 'c')['restored_inprogress'] == [RELATIVE]
    job = tmp_path/'new'/RELATIVE/'native/E1_s901'
    assert (job/'data/trace.csv').read_bytes() == plain
    _episode(job, 2)
    ds.sync_finished_attempts(tmp_path/'new', drive)
    assert not (data/'trace.csv').exists() and len(list(_segments(drive).glob('*.gz'))) == 1
    ds.restore_finished_attempts(drive, tmp_path/'third', 'c')
    assert ((tmp_path/'third'/RELATIVE/'native/E1_s901/data/trace.csv').read_bytes()
            == (job/'data/trace.csv').read_bytes())


def test_a_damaged_segment_is_never_restored_and_is_written_again(campaign, tmp_path):
    artifacts, drive, attempt = campaign
    ds.sync_finished_attempts(artifacts, drive)
    segment = next(_segments(drive).glob('*.gz'))
    data = bytearray(segment.read_bytes())
    data[len(data)//2] ^= 0xFF
    segment.write_bytes(bytes(data))
    report = ds.restore_finished_attempts(drive, tmp_path/'new', 'c')
    assert RELATIVE in report['rejected'] and not (tmp_path/'new'/RELATIVE/'native').exists()
    segment.write_bytes(b'cut')
    _episode(attempt/'native/E1_s901', 2)
    ds.sync_finished_attempts(artifacts, drive)
    assert ds.restore_finished_attempts(drive, tmp_path/'again', 'c')['restored_inprogress'] == [RELATIVE]


def test_a_large_log_stops_travelling_once_the_attempt_has_a_checkpoint(campaign):
    artifacts, drive, attempt = campaign
    series = attempt/'native/E1_s901/data/timeseries.csv'
    series.write_bytes(b'x'*(2*2**20))
    (attempt/'child.log').write_text('line\n', encoding='utf-8')
    ds.sync_finished_attempts(artifacts, drive)
    logs = drive/ds.ATTEMPT_LOGS/RELATIVE
    assert (logs/'child.log').is_file() and not (logs/'native/E1_s901/data/timeseries.csv').exists()


def test_what_the_sync_removes_from_drive_is_emptied_first_and_the_previous_checkpoint_stays(campaign, monkeypatch):
    """Drive keeps removed files in its trash and the trash takes storage (owner, 2026-12-18)."""
    artifacts, drive, attempt = campaign
    ds.sync_finished_attempts(artifacts, drive)
    removed = []
    real = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.is_file() and ds.INPROGRESS in self.parts:
            removed.append((self.name, self.stat().st_size))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'unlink', unlink)
    _episode(attempt/'native/E1_s901', 2)
    ds.sync_finished_attempts(artifacts, drive)
    assert not any(name.startswith('state_ep') for name, _ in removed)
    _episode(attempt/'native/E1_s901', 3)
    ds.sync_finished_attempts(artifacts, drive)
    assert ('state_ep_00001.pt', 0) in removed
    resume = drive/ds.INPROGRESS/RELATIVE/'native/E1_s901/resume'
    assert sorted(p.name for p in resume.glob('state_ep_*')) == ['state_ep_00002.pt', 'state_ep_00003.pt']


def _three_synced(campaign):
    artifacts, drive, attempt = campaign
    ds.sync_finished_attempts(artifacts, drive)
    for episode in (2, 3):
        _episode(attempt/'native/E1_s901', episode)
        ds.sync_finished_attempts(artifacts, drive)
    return artifacts, drive, attempt, drive/ds.INPROGRESS/RELATIVE/'native/E1_s901'


@pytest.mark.parametrize('lost', ['state', 'segment', 'both'])
def test_a_checkpoint_that_never_finished_its_upload_falls_back_to_the_previous_one(campaign, tmp_path, lost):
    """factura_v31, 2026-12-18: Drive held the newest manifest, not its state, and had removed the older states."""
    artifacts, drive, attempt, job = _three_synced(campaign)
    if lost in ('state', 'both'):
        (job/'resume/state_ep_00003.pt').unlink()
    if lost in ('segment', 'both'):
        sorted((job/'data/trace.csv.segments').glob('*.gz'))[-1].unlink()
    new = tmp_path/'new'
    report = ds.restore_finished_attempts(drive, new, 'c')
    assert report['restored_inprogress'] == report['restored_previous_checkpoint'] == [RELATIVE]
    local = new/RELATIVE/'native/E1_s901'
    assert list(ds.checkpoint_marker(new/RELATIVE).values()) == [2]
    assert not list(local.rglob(ds.PREVIOUS_MANIFEST))
    _resume().rewind_artifacts_to_checkpoint(local)
    whole = (attempt/'native/E1_s901/data/trace.csv').read_bytes()
    part = (local/'data/trace.csv').read_bytes()
    assert whole.startswith(part) and part.endswith(b'2,199999,0.25\n')
    _episode(local, 3)                                 # it trains that episode again and the copy is whole again
    report = ds.sync_finished_attempts(new, drive)
    assert report['inprogress_copied'] == [RELATIVE] and not report['inprogress_conflicts']
    assert ds.restore_finished_attempts(drive, tmp_path/'third', 'c')['restored_inprogress'] == [RELATIVE]
    assert list(ds.checkpoint_marker(tmp_path/'third'/RELATIVE).values()) == [3]


AGENTS, STEPS = 3, 40
TRACE_HEADER = 'action_l2,agent,agent_index,algorithm,episode,episode_step,global_step,reward,scenario,time_step\r\n'


def _real_episode(job, episode, checkpoint=None):
    """Both series as the launcher writes them: one row per step, one per step and agent."""
    import torch
    (job/'data').mkdir(parents=True, exist_ok=True)
    for name, header in (('timeseries.csv', 'algorithm,episode,episode_step,global_step,reward_sum,scenario,time_step\r\n'),
                         ('trace.csv', TRACE_HEADER)):
        with open(job/'data'/name, 'a', encoding='utf-8', newline='') as stream:
            if stream.tell() == 0:
                stream.write(header)
            for step in range(STEPS):
                at = episode*STEPS + step
                if name == 'timeseries.csv':
                    stream.write(f'MATD3,{episode},{step},{at},1.5,E1,{step}\r\n')
                    continue
                for agent in range(AGENTS):
                    stream.write(f'0.5,Building_{agent},{agent},MATD3,{episode},{step},{at},0.25,E1,{step}\r\n')
    if checkpoint is not None:
        _resume().save_episode_checkpoint(job, algorithm='MATD3', episode=checkpoint,
                                          modules={'net': torch.nn.Linear(2, 2)})


def _short_trace(campaign, extra_bytes):
    """The copy in Drive of config_17/18 of MATD3: warm-up and episodes 0-3 trained, a trace that ends after 1."""
    import shutil
    artifacts, drive, attempt = campaign
    shutil.rmtree(attempt/'native')
    job = attempt/'native/E1_s901'
    for episode in (0, 1):                            # the warm-up numbers its own episodes from 0 as well
        _real_episode(job, episode)
    for episode in range(4):
        _real_episode(job, episode, checkpoint=episode + 1)
        if episode == 1:
            held = (job/'data/trace.csv').stat().st_size
    whole = (job/'data/trace.csv').read_bytes()
    ds.sync_finished_attempts(artifacts, drive)
    data = _segments(drive).parent
    shutil.rmtree(_segments(drive))
    (data/'trace.csv').write_bytes(whole[:held + extra_bytes])
    return drive, data, whole, held


def _trace_rows(path):
    import csv
    with open(path, newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


@pytest.mark.parametrize('extra', [0, 20, 100])       # whole steps, half a row, one step with an agent missing
def test_a_trace_shorter_than_its_checkpoint_never_costs_the_training(campaign, tmp_path, extra):
    """SPEC-018 D-18.36: the attempt goes on from its last checkpoint; no measurement is invented."""
    drive, data, whole, held = _short_trace(campaign, extra)
    report = ds.restore_finished_attempts(drive, tmp_path/'new', 'c')
    assert report['restored_inprogress'] == report['restored_with_series_gap'] == [RELATIVE]
    assert not report['rejected']
    attempt = tmp_path/'new'/RELATIVE
    job = attempt/'native/E1_s901'
    assert max(ds.checkpoint_marker(attempt).values()) == 4 and ds.verified_checkpoint(attempt)
    rows, original = _trace_rows(job/'data/trace.csv'), (tmp_path/'whole.csv')
    original.write_bytes(whole)
    original = _trace_rows(original)
    assert len(rows) == len(original) == 6*STEPS*AGENTS                 # the count the exact resume of MATD3 needs
    measured = 4*STEPS*AGENTS
    assert (job/'data/trace.csv').read_bytes()[:held] == whole[:held] and rows[:measured] == original[:measured]
    for row, real in zip(rows[measured:], original[measured:]):
        assert row == dict(real, action_l2='', reward='')               # its place, and nothing measured
    gap = json.loads((attempt/ds.SERIES_GAP).read_text())['series']['native/E1_s901/data/trace.csv']
    assert gap['checkpoint_episode'] == 4 and gap['kept_bytes'] == held and gap['recorded_bytes'] == len(whole)
    assert (gap['rows_with_measurements'], gap['rows_without_measurements']) == (measured, 2*STEPS*AGENTS)
    assert gap['first_missing'] == {'episode': '2', 'episode_step': '0', 'global_step': '80'}
    assert gap['last_missing'] == {'episode': '3', 'episode_step': '39', 'global_step': '159'}
    _resume().rewind_artifacts_to_checkpoint(job)
    assert len(_trace_rows(job/'data/trace.csv')) == len(rows)          # the resume neither refuses nor cuts it
    assert ds.sync_finished_attempts(tmp_path/'new', drive)['inprogress_current'] == [RELATIVE]
    _real_episode(job, 4, checkpoint=5)               # the next checkpoint travels whole, with its declared gap
    assert ds.sync_finished_attempts(tmp_path/'new', drive)['inprogress_copied'] == [RELATIVE]
    assert (drive/ds.INPROGRESS/RELATIVE/ds.SERIES_GAP).is_file() and not (data/'trace.csv').exists()
    again = ds.restore_finished_attempts(drive, tmp_path/'third', 'c')
    assert again['restored_inprogress'] == [RELATIVE] and 'restored_with_series_gap' not in again
    assert ((tmp_path/'third'/RELATIVE/'native/E1_s901/data/trace.csv').read_bytes()
            == (job/'data/trace.csv').read_bytes())


@pytest.mark.parametrize('damage', ['other bytes', 'other rows', 'short timeseries', 'no trace', 'state'])
def test_a_gap_that_cannot_be_told_exactly_is_refused_as_before(campaign, tmp_path, damage):
    drive, data, whole, held = _short_trace(campaign, 0)
    trace, series = data/'trace.csv', data/'timeseries.csv'
    if damage == 'other bytes':
        trace.write_bytes(b'9'*len(whole))            # the recorded size with other content is not a missing part
    elif damage == 'other rows':
        lines = trace.read_bytes().splitlines(keepends=True)
        trace.write_bytes(b''.join(lines[:1] + lines[1 + AGENTS:]))     # a step missing in the middle
    elif damage == 'short timeseries':
        series.write_bytes(series.read_bytes()[:-400])
    elif damage == 'no trace':
        trace.unlink()
    else:
        state = next((data.parent/'resume').glob('state_ep_00004*'))
        state.write_bytes(state.read_bytes()[:-1])
    report = ds.restore_finished_attempts(drive, tmp_path/'new', 'c')
    assert list(report['rejected']) == [RELATIVE] and not report.get('restored_with_series_gap')
    assert not (tmp_path/'new'/RELATIVE).exists()


def test_nothing_leaves_drive_while_its_replacement_waits_for_the_upload(campaign, monkeypatch):
    artifacts, drive, attempt = campaign
    monkeypatch.setattr(ds, '_uploaded', lambda path: False)
    artifacts, drive, attempt, job = _three_synced(campaign)
    assert len(list((job/'resume').glob('state_ep_*'))) == 3
    (attempt/'completion.json').write_text('{"training_complete": true}', encoding='utf-8')
    assert ds.sync_finished_attempts(artifacts, drive)['copied'] == [RELATIVE] and job.is_dir()
    monkeypatch.setattr(ds, '_uploaded', lambda path: True)
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_released'] == [RELATIVE] and not job.exists()


# -- a full disk is an interruption --------------------------------------------------------------------------------
def _ended(attempt: Path, evidence, reasons):
    if evidence is not None:
        (attempt/'learning_evidence.json').write_text(json.dumps(evidence), encoding='utf-8')
    (attempt/'completion.json').write_text(json.dumps({'training_complete': False, 'reasons': reasons}),
                                           encoding='utf-8')


@pytest.mark.parametrize('evidence, reasons, full', [
    ({'verified': False, 'error': 'OSError: [Errno 28] No space left on device'}, ['interrupted_or_failed'], True),
    ({'verified': False, 'salvage': 'OSError: No space left on device'}, ['completed_with_salvage'], True),
    (None, ['evidence_not_persisted'], True),
    ({'verified': False, 'error': 'ValueError: nan'}, ['interrupted_or_failed'], False),
    ({'verified': True, 'salvage': None}, ['constraint_terms_dominate_weighted_axes'], False),
])
def test_a_full_disk_is_told_from_a_result(campaign, evidence, reasons, full):
    _, _, attempt = campaign
    _ended(attempt, evidence, reasons)
    assert fc.disk_full_end(attempt, {'reasons': reasons}) is full


def test_a_retry_without_checkpoint_does_not_hide_the_attempt_that_has_one(campaign):
    artifacts, _, attempt = campaign
    (attempt.with_name('try_02')/'native').mkdir(parents=True)
    cut = {'training_complete': False, 'reasons': ['interrupted_without_completion']}
    attempts = [dict(cut, path=RELATIVE), dict(cut, path=RELATIVE.replace('try_01', 'try_02'))]
    assert fc.resumable_attempt(attempts, artifacts) == attempts[0]


def test_a_reopened_attempt_replaces_its_failed_copy_in_drive_without_deleting_it(campaign, tmp_path):
    artifacts, drive, attempt = campaign
    ds.sync_finished_attempts(artifacts, drive)
    _ended(attempt, {'verified': False, 'error': '[Errno 28]'}, ['interrupted_or_failed'])
    assert ds.sync_finished_attempts(artifacts, drive)['copied'] == [RELATIVE]    # the failed decision reached Drive
    new = tmp_path/'new'
    assert ds.restore_finished_attempts(drive, new, 'c')['restored_failed'] == [RELATIVE]
    fc.reopen_disk_full(new/RELATIVE)
    assert ds.reopened(new/RELATIVE) and (new/RELATIVE/'disk_full/01/completion.json').is_file()
    assert not ds.restore_finished_attempts(drive, new, 'c')['conflicts']
    _episode(new/RELATIVE/'native/E1_s901', 2)
    report = ds.sync_finished_attempts(new, drive)
    assert report['reopened'] == [RELATIVE] and not report['conflicts']
    assert len(list((drive/'disk_full').rglob('completion.json'))) == 1    # set aside, never deleted
    assert ds.restore_finished_attempts(drive, tmp_path/'third', 'c')['restored_inprogress'] == [RELATIVE]
    (new/RELATIVE/'completion.json').write_text('{"training_complete": true}', encoding='utf-8')
    assert ds.sync_finished_attempts(new, drive)['copied'] == [RELATIVE]


def test_a_stage_stopped_by_a_full_disk_continues_every_attempt_where_it_was(tmp_path):
    """run_stage writes no result and no try_02 for a full disk; the relaunch goes on in the same folder."""
    from tests.fresh_training.factories import configured_pilot
    from tests.fresh_training.test_campaign_contract import _learned
    config = REPO/'configs/experiments/iquitos.yaml'
    artifacts = tmp_path/'campaign'
    fc.prepare_campaign(config, REPO, artifact_root=artifacts)
    manifest, first = artifacts/'campaign_manifest.json', []

    def full(treatment, root):
        if treatment['algorithm'] != 'MAAC':
            return _learned(treatment, root)
        first.append(root)
        _episode(root/'native/E1_s901', 2)
        evidence = {'verified': False, 'error': 'OSError: [Errno 28] No space left on device'}
        (root/'learning_evidence.json').write_text(json.dumps(evidence), encoding='utf-8')
        return evidence
    result = fc.run_stage(manifest, 'pilot', full, REPO, authorized=True, max_attempts=2)
    assert result['status'] == 'incomplete' and first and len(set(first)) == len(first)
    assert not any((root/'completion.json').exists() or root.with_name('try_02').exists() for root in first)
    # The previous code recorded the same end as a failure: it is reopened, with its files kept.
    (first[0]/'completion.json').write_text(json.dumps(
        {'training_complete': False, 'reasons': ['interrupted_or_failed']}), encoding='utf-8')
    again = []

    def relaunch(treatment, root):
        again.append(root)
        assert fc.has_verified_checkpoint(root) and not (root/'completion.json').exists()
        return _learned(treatment, root)
    result = fc.run_stage(manifest, 'pilot', relaunch, REPO, authorized=True, max_attempts=2)
    assert result['completed_treatments'] == configured_pilot(config).treatments
    assert sorted(again) == sorted(first) and (first[0]/'disk_full/01/completion.json').is_file()


# -- the pool admits by disk ---------------------------------------------------------------------------------------
def _run(shared, treatments, guarded, **pool):
    report = {'phases': [], 'stopped_at_phase': None, 'status': 'training_complete'}
    pool = {'chain': 'MAAC', 'stage': 'hpo', 'reservations': {'MAAC': {'ram_gib': 1.0}}, **pool}
    thread = threading.Thread(target=shared.run, daemon=True, args=(
        [{'algorithms': ['MAAC'], 'treatments': treatments}], guarded, pool, report))
    thread.start()
    return thread, report


def _rows(count):
    return [{'algorithm': 'MAAC', 'treatment_id': f't{k}', 'episodes': 20} for k in range(count)]


def test_the_pool_admits_what_the_disk_holds_until_every_attempt_ends():
    need = phases.disk_need_gib({'episodes': 20})
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 8}, limit=8,
                        disk_free_gib=lambda: phases.DISK_RESERVE_GIB + 2.5*need)
    running, peak, lock = set(), [], threading.Lock()

    def guarded(treatment):
        with lock:
            running.add(treatment['treatment_id'])
            peak.append(len(running))
        time.sleep(0.1)
        with lock:
            running.discard(treatment['treatment_id'])
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True}
    thread, report = _run(shared, _rows(6), guarded)
    thread.join(30)
    shared.close()
    assert not thread.is_alive() and report['status'] == 'training_complete' and max(peak) == 2


def test_a_resumed_attempt_counts_only_what_it_still_has_to_write():
    need = phases.disk_need_gib({'episodes': 20})
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 8}, limit=8,
                        disk_free_gib=lambda: phases.DISK_RESERVE_GIB + 0.5*need)
    thread, report = _run(shared, _rows(1), lambda t: {'treatment_id': 't0', 'training_complete': True},
                          disk_used=lambda row: int(0.8*need*2**30))
    thread.join(10)
    shared.close()
    assert report['status'] == 'training_complete'


def test_an_idle_pool_without_disk_ends_with_its_reason(monkeypatch):
    monkeypatch.setattr(phases, 'DISK_WAIT_SECONDS', 0.0)
    shared = SharedPool({'ram_gib': 100.0, 'vram_gib': None, 'cpu_count': 8}, limit=8, disk_free_gib=lambda: 1.0)
    thread, report = _run(shared, _rows(5), lambda t: pytest.fail('admitted without disk'))
    thread.join(10)
    shared.close()
    assert report['status'] == 'incomplete'
    assert {r['error'] for r in report['phases'][0]['results']} == {'insufficient_resources:disk'}


# -- the launched campaign accepts the corrected code --------------------------------------------------------------
V31_CAMPAIGN = 'fresh_iquitos_20261217_factura_v31'
V31_COLAB_SOURCE = '0366f8a54f341fbe773fd56b80173972cd7e27383f6ce35ab7c6f2bf2f55dc37'   # manifest in Drive, 2026-12-18
V31_LOCAL_SOURCE = '1e348ae58c0aa94733134725b740a5107da2feaa5c425afe60365e9ae1eba083'   # declared by ZIP da7ddf33


def test_the_v31_amendment_rebuilds_the_launched_source(monkeypatch):
    from uc3m.application.training import integrity
    payload = integrity.read_source_amendment(REPO, V31_CAMPAIGN)
    assert payload['from_source_sha256'] == V31_COLAB_SOURCE and payload['base_revision'] == 'da7ddf33'
    # attempt_trust.py entered the amendment with SPEC-018 D-18.40; drive_sync.py changed again with D-18.41,
    # D-18.43 and D-18.44.
    assert set(payload['files']) == {
        'governance/decision_traceability.yaml', 'uc3m/application/training/attempt_trust.py',
        'uc3m/application/training/chains.py',
        'uc3m/application/training/drive_sync.py', 'uc3m/application/training/fresh_campaign.py',
        'uc3m/application/training/integrity.py', 'uc3m/application/training/phases.py'}
    monkeypatch.setattr(integrity, 'read_source_amendment',
                        lambda root, campaign: dict(payload, from_source_sha256=V31_LOCAL_SOURCE))
    assert integrity.amended_source_reasons(REPO, V31_CAMPAIGN, V31_LOCAL_SOURCE) == []
