"""Incremental Drive persistence and restore of finished attempts (owner 2026-11-01).

«el entrenamiento [local] es parcial y microentrenamiento; el entrenamiento largo se va
a almacenar en Drive». Finished attempts (completion.json) are copied as soon as they
finish, verified by digest, never while in progress; a new session restores them with
the campaign registry before relaunching, so run_stage reuses the verified attempt and
repeats from zero only what was not finished.
"""
import json
import shutil
from pathlib import Path

import pytest

from tests.fresh_training.factories import configured_pilot
from tests.fresh_training.test_attempt_acceptance import two_phase_campaign
from uc3m.application.training import drive_sync as ds
from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
# SPEC-015 D-M3-26 (factura_v21): one pilot attempt per algorithm of the campaign (HAPPO, MATD3, MAAC).
PILOT = configured_pilot(CONFIG).treatments   # SPEC-018 D-18.3: every algorithm on each development seed


@pytest.fixture
def two_phase_manifest(tmp_path):
    """SPEC-015 D-M3-26/D-M3-27: a synthetic layout {HAPPO, MATD3} then {MAAC} in tmp_path/'campaign'."""
    with two_phase_campaign(tmp_path/'campaign') as manifest_path:
        yield manifest_path


def _attempt(root, name, *, finished=True, complete=True):
    path = root/'pilot'/name
    path.mkdir(parents=True)
    (path/'attempt.json').write_text('{}', encoding='utf-8')
    (path/'native.bin').write_bytes(b'weights-' + name.encode())
    if finished:
        (path/'completion.json').write_text(json.dumps({'training_complete': complete}), encoding='utf-8')
    return path


def test_only_finished_attempts_are_copied_verified_and_never_overwritten(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    _attempt(local, 'try_02', finished=False)                      # in progress
    (local/'campaign_manifest.json').parent.mkdir(parents=True, exist_ok=True)
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    (local/'treatments.json').write_text('{}', encoding='utf-8')
    first = ds.sync_finished_attempts(local, drive)
    assert first['copied'] == ['pilot/try_01'] and (drive/'pilot/try_01/native.bin').is_file()
    assert not (drive/'pilot/try_02').exists()
    assert {'campaign_manifest.json', 'treatments.json'} <= set(first['files'])
    assert ds.sync_finished_attempts(local, drive)['already_synced'] == ['pilot/try_01']
    (local/'pilot/try_01/native.bin').write_bytes(b'changed later')
    assert ds.sync_finished_attempts(local, drive)['conflicts'] == ['pilot/try_01']
    assert (drive/'pilot/try_01/native.bin').read_bytes() == b'weights-try_01'


def _prepared_local(local):
    (local/'stages').mkdir(parents=True)
    (local/'campaign_manifest.json').write_text('{"campaign_id": "fresh_x_v1"}', encoding='utf-8')
    (local/'stages'/'pilot_gpu_memory.json').write_text('{"peak_used_mib": 1}', encoding='utf-8')
    (local/'stages'/'pilot.json').write_text('{"treatments": []}', encoding='utf-8')


def test_a_cut_after_replacing_a_file_does_not_wedge_the_restore(tmp_path):
    local, drive, fresh = tmp_path/'local', tmp_path/'drive', tmp_path/'fresh'
    _prepared_local(local)
    ds.sync_finished_attempts(local, drive)
    (local/'stages'/'pilot_gpu_memory.json').write_text('{"peak_used_mib": 2}', encoding='utf-8')
    new_digest = ds._file_digest(local/'stages'/'pilot_gpu_memory.json')
    # The state a cut leaves: the new bytes are on Drive and only the write-ahead entry names them.
    manifest = ds._read_manifest(drive)
    manifest['pending_files']['stages/pilot_gpu_memory.json'] = new_digest
    ds._write_manifest(drive, manifest)
    shutil.copy2(local/'stages'/'pilot_gpu_memory.json', drive/'stages'/'pilot_gpu_memory.json')
    report = ds.restore_finished_attempts(drive, fresh, 'fresh_x_v1')
    assert report['conflicts'] == []
    assert (fresh/'stages'/'pilot_gpu_memory.json').read_text(encoding='utf-8') == '{"peak_used_mib": 2}'


def test_sync_leaves_no_write_ahead_entry_behind(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _prepared_local(local)
    ds.sync_finished_attempts(local, drive)
    assert ds._read_manifest(drive)['pending_files'] == {}


def test_a_newer_local_stage_log_is_kept_but_a_changed_plan_is_a_conflict(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _prepared_local(local)
    ds.sync_finished_attempts(local, drive)
    (local/'stages'/'pilot_gpu_memory.json').write_text('{"peak_used_mib": 9}', encoding='utf-8')
    report = ds.restore_finished_attempts(drive, local, 'fresh_x_v1')
    assert report['conflicts'] == [] and report['kept_local'] == ['stages/pilot_gpu_memory.json']
    assert '9' in (local/'stages'/'pilot_gpu_memory.json').read_text(encoding='utf-8')
    (local/'stages'/'pilot.json').write_text('{"treatments": [1]}', encoding='utf-8')
    assert ds.restore_finished_attempts(drive, local, 'fresh_x_v1')['conflicts'] == ['stages/pilot.json']


def test_restore_verifies_digest_and_trust(tmp_path):
    local, drive, fresh = tmp_path/'local', tmp_path/'drive', tmp_path/'fresh'
    _attempt(local, 'try_01')
    _attempt(local, 'try_02', complete=False)
    _attempt(local, 'try_03')
    ds.sync_finished_attempts(local, drive)
    (drive/'pilot/try_03/native.bin').write_bytes(b'tampered on drive')
    report = ds.restore_finished_attempts(drive, fresh, 'fresh_x_v1',
                                          trust=lambda artifacts, campaign, attempt: [])
    assert report['restored_complete'] == ['pilot/try_01'] and report['restored_failed'] == ['pilot/try_02']
    assert report['rejected'] == {'pilot/try_03': ['drive_copy_digest_mismatch']}
    untrusted = ds.restore_finished_attempts(drive, tmp_path/'other', 'fresh_x_v1',
                                             trust=lambda artifacts, campaign, attempt: ['untrusted_checkpoint'])
    assert 'pilot/try_01' in untrusted['rejected'] and not (tmp_path/'other/pilot/try_01').exists()


def test_restore_then_relaunch_reuses_the_verified_attempt(tmp_path):
    from tests.fresh_training.test_campaign_contract import _learned
    campaign, drive = tmp_path/'campaign', tmp_path/'drive'
    fc.prepare_campaign(CONFIG, REPO, artifact_root=campaign)
    manifest_path = campaign/'campaign_manifest.json'
    calls = []

    def learner(treatment, attempt_root):
        calls.append(treatment['treatment_id'])
        return _learned(treatment, attempt_root)
    first = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    assert first['completed_treatments'] == PILOT and len(calls) == PILOT
    synced = ds.sync_finished_attempts(campaign, drive)
    assert len(synced['copied']) == PILOT and 'treatments.json' in synced['files']
    tries_before = sorted(p.parent.relative_to(campaign).as_posix() for p in campaign.rglob('attempt.json'))

    shutil.rmtree(campaign)                                       # the Colab session is lost
    manifest = json.loads((drive/'campaign_manifest.json').read_text(encoding='utf-8'))
    restored = ds.restore_finished_attempts(drive, campaign, manifest['campaign_id'])
    assert len(restored['restored_complete']) == PILOT and not restored['rejected']
    calls.clear()
    second = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    assert calls == [] and second['completed_treatments'] == PILOT
    assert all(t['reused_verified_attempt'] for t in second['treatments'])
    tries_after = sorted(p.parent.relative_to(campaign).as_posix() for p in campaign.rglob('attempt.json'))
    assert tries_after == tries_before                             # no new attempt was created


def test_interrupted_attempt_is_never_restored_as_complete(tmp_path, two_phase_manifest):
    # Two phases (synthetic, D-M3-26/D-M3-27): a session cut in phase 1 leaves phase 2 never started.
    from tests.fresh_training.test_campaign_contract import _learned
    campaign, drive = tmp_path/'campaign', tmp_path/'drive'
    manifest_path = two_phase_manifest
    interrupted = []

    def learner(treatment, attempt_root):
        if treatment['algorithm'] == 'MATD3' and not interrupted:
            interrupted.append(attempt_root)
            ds.sync_finished_attempts(campaign, drive)            # sync while MATD3 is still running
            raise KeyboardInterrupt
        return _learned(treatment, attempt_root)
    with pytest.raises(KeyboardInterrupt):
        fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    ds.sync_finished_attempts(campaign, drive)
    relative = interrupted[0].relative_to(campaign).as_posix()
    assert relative not in json.loads((drive/ds.MANIFEST).read_text(encoding='utf-8'))['attempts']
    shutil.rmtree(campaign)
    manifest = json.loads((drive/'campaign_manifest.json').read_text(encoding='utf-8'))
    ds.restore_finished_attempts(drive, campaign, manifest['campaign_id'])
    assert not (campaign/relative).exists()
    calls = []

    def relaunch(treatment, attempt_root):
        calls.append((treatment['algorithm'], attempt_root.name))
        return _learned(treatment, attempt_root)
    result = fc.run_stage(manifest_path, 'pilot', relaunch, REPO, authorized=True)
    # HAPPO finished before the interruption and is reused; MATD3 (interrupted) and the
    # treatment that never started run from zero in new attempts.
    assert [algorithm for algorithm, _ in calls] == ['MATD3', 'MAAC']
    assert result['completed_treatments'] == 3
    matd3 = [t for t in result['treatments'] if '/matd3/' in t['treatment_id']][0]
    assert matd3['reused_verified_attempt'] is False


def test_an_attempt_cut_with_a_checkpoint_is_restored_and_continues_in_its_own_folder(tmp_path, two_phase_manifest):
    # SPEC-015 D-M3-14: a session that ends during MATD3 leaves an episode checkpoint; Drive keeps the running
    # attempt, the new session restores it and the relaunch continues it (no new attempt, no episode zero).
    import sys
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    from tests.fresh_training.test_campaign_contract import _learned
    campaign, drive = tmp_path/'campaign', tmp_path/'drive'
    manifest_path = two_phase_manifest
    cut = []

    def learner(treatment, attempt_root):
        if treatment['algorithm'] == 'MATD3' and not cut:
            cut.append(attempt_root)
            output = attempt_root/'native/E1_s901'
            (output/'data').mkdir(parents=True)
            (output/'data/timeseries.csv').write_text('ep1\nep2\n', encoding='utf-8')
            er.save_episode_checkpoint(output, algorithm='MATD3', episode=2, modules={'net': torch.nn.Linear(2, 2)})
            raise KeyboardInterrupt                                # the Colab session ends here
        return _learned(treatment, attempt_root)
    with pytest.raises(KeyboardInterrupt):
        fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    synced = ds.sync_finished_attempts(campaign, drive)
    relative = cut[0].relative_to(campaign).as_posix()
    assert synced['inprogress_copied'] == [relative]
    assert ds.sync_finished_attempts(campaign, drive)['inprogress_current'] == [relative]   # no new copy
    shutil.rmtree(campaign)
    manifest = json.loads((drive/'campaign_manifest.json').read_text(encoding='utf-8'))
    restored = ds.restore_finished_attempts(drive, campaign, manifest['campaign_id'])
    assert restored['restored_inprogress'] == [relative] and not restored['rejected']
    assert er.checkpoint_episode(campaign/relative/'native/E1_s901') == 2
    calls = []

    def relaunch(treatment, attempt_root):
        calls.append((treatment['algorithm'], attempt_root.relative_to(campaign).as_posix()))
        return _learned(treatment, attempt_root)
    result = fc.run_stage(manifest_path, 'pilot', relaunch, REPO, authorized=True)
    assert result['completed_treatments'] == 3
    assert ('MATD3', relative) in calls                            # the same folder, try_01
    matd3 = [t for t in result['treatments'] if '/matd3/' in t['treatment_id']][0]
    assert [a['path'] for a in matd3['attempts']] == [relative]
    # Once finished, its in-progress copy is released from Drive.
    released = ds.sync_finished_attempts(campaign, drive)
    assert released['inprogress_released'] == [relative] and not (drive/ds.INPROGRESS/relative).exists()


def _inprogress_in_drive(tmp_path):
    import sys
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    attempt = artifacts/'hpo_screen/happo/e1/config_02/seed_901/try_01'
    (attempt/'native/E1_s901').mkdir(parents=True)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    er.save_episode_checkpoint(attempt/'native/E1_s901', algorithm='HAPPO', episode=7,
                               modules={'net': torch.nn.Linear(2, 2)})
    (artifacts/'campaign_manifest.json').write_text(json.dumps({'campaign_id': 'c', 'spec_hash': 'h'}), encoding='utf-8')
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_copied']
    return attempt.relative_to(artifacts).as_posix(), drive


def test_a_restore_cut_by_a_drive_error_is_retried_and_leaves_no_staging(tmp_path, monkeypatch):
    # SPEC-015 D-M3-22, factura_v19 2026-12-02: a Drive read error in the middle of the in-progress restore left
    # 'try_01.restoring_<hex>' in the seed folder; the attempt numbering refused it, the treatment failed and the
    # pool admitted nothing more. The copy is retried from an empty staging folder and nothing is left behind.
    relative, drive = _inprogress_in_drive(tmp_path)
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    real, calls = shutil.copytree, []

    def flaky(source, target, *args, **kwargs):
        calls.append(target)
        if len(calls) == 1:
            Path(target).mkdir(parents=True)
            (Path(target)/'attempt.json').write_text('{}', encoding='utf-8')
            raise OSError(5, 'Input/output error (Drive)')
        return real(source, target, *args, **kwargs)
    monkeypatch.setattr(ds.shutil, 'copytree', flaky)
    fresh = tmp_path/'fresh'
    restored = ds.restore_finished_attempts(drive, fresh, 'c')
    assert restored['restored_inprogress'] == [relative] and not restored['rejected']
    seed = (fresh/relative).parent
    assert [p.name for p in seed.iterdir()] == ['try_01']                  # no staging copy, old or new
    staged = [Path(t) for t in calls if Path(t).parent == seed]       # copytree recurses into subfolders
    assert len(staged) == 2 and all(t.name.startswith('.restoring_try_01_') for t in staged)  # hidden, not try_NN


def test_a_restore_that_keeps_failing_is_rejected_without_staging(tmp_path, monkeypatch):
    relative, drive = _inprogress_in_drive(tmp_path)
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    tries = []

    def broken(source, target, *args, **kwargs):
        tries.append(target)
        Path(target).mkdir(parents=True)
        raise OSError(5, 'Input/output error (Drive)')
    monkeypatch.setattr(ds.shutil, 'copytree', broken)
    fresh = tmp_path/'fresh'
    restored = ds.restore_finished_attempts(drive, fresh, 'c')
    assert restored['rejected'] == {relative: ['untrusted_inprogress_copy:OSError']}
    assert len(tries) == ds.COPY_TRIES
    seed = (fresh/relative).parent
    assert not seed.exists() or not any(seed.iterdir())


def test_staging_copies_never_occupy_an_attempt_number(tmp_path):
    # The 'try_01.restoring_<hex>' left in Colab by factura_v19 and the new hidden names are not attempts:
    # the next attempt of the treatment is still numbered after the real try_NN folders.
    from uc3m.application.training.fresh_policy import _existing_attempts
    base = tmp_path/'seed_901'
    (base/'try_01').mkdir(parents=True)
    (base/'try_01.restoring_5a31fdeebac441329f621a8d053f4903').mkdir()
    (base/'.restoring_try_02_0123456789abcdef').mkdir()
    (base/'.partial_try_02_fedcba9876543210').mkdir()
    assert _existing_attempts(base) == ('try_01',)
    (base/'try_x').mkdir()
    with pytest.raises(ValueError, match='occupied by another role'):
        _existing_attempts(base)


def test_an_unverified_checkpoint_in_drive_is_never_restored(tmp_path):
    import sys
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    attempt = artifacts/'pilot/matd3/e1/seed_901/try_01'
    (attempt/'native/E1_s901').mkdir(parents=True)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    er.save_episode_checkpoint(attempt/'native/E1_s901', algorithm='MATD3', episode=1,
                               modules={'net': torch.nn.Linear(2, 2)})
    (artifacts/'campaign_manifest.json').write_text(json.dumps({'campaign_id': 'c', 'spec_hash': 'h'}), encoding='utf-8')
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_copied']
    state = next((drive/ds.INPROGRESS).rglob('state_ep_*.pt'))
    state.write_bytes(b'tampered')
    restored = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'c')
    assert restored['rejected'] == {'pilot/matd3/e1/seed_901/try_01': ['inprogress_checkpoint_unverified']}
    assert not (tmp_path/'fresh/pilot').exists()


def test_every_unfinished_attempt_keeps_its_logs_in_drive_from_its_first_minute(tmp_path):
    """SPEC-015 D-M3-51 (owner 2026-12-06): an attempt cut before its first episode checkpoint keeps its log, series and timings in
    Drive; the copy follows each sync, skips checkpoints and weights, is never restored, and goes once finished."""
    local, drive, fresh = tmp_path/'local', tmp_path/'drive', tmp_path/'fresh'
    _prepared_local(local)
    attempt = _attempt(local, 'try_01', finished=False)          # no resume/ checkpoint yet
    (attempt/'child.log').write_text('episode 1 step 10\n', encoding='utf-8')
    (attempt/'segment_durations.jsonl').write_text('{"seconds": 3}\n', encoding='utf-8')
    (attempt/'native/E1/data').mkdir(parents=True)
    (attempt/'native/E1/data/timeseries.csv').write_text('episode,reward_mean\n0,1.0\n', encoding='utf-8')
    (attempt/'native/E1/resume').mkdir(parents=True)
    (attempt/'native/E1/resume/state_ep_00001.pt').write_bytes(b'state')
    (attempt/'native_cache').mkdir()
    (attempt/'native_cache/cache.json').write_text('{}', encoding='utf-8')
    report = ds.sync_finished_attempts(local, drive)
    logs = drive/ds.ATTEMPT_LOGS/'pilot/try_01'
    assert report['attempt_logs_copied'] == ['pilot/try_01'] and report['inprogress_copied'] == []
    assert (logs/'child.log').read_text(encoding='utf-8') == 'episode 1 step 10\n'
    assert (logs/'segment_durations.jsonl').is_file() and (logs/'native/E1/data/timeseries.csv').is_file()
    assert (logs/'attempt.json').is_file()
    assert not (logs/'native.bin').exists() and not (logs/'native/E1/resume').exists()
    assert not (logs/'native_cache').exists() and not (drive/'pilot/try_01').exists()
    # unchanged files are not copied again; a grown log is
    assert ds.sync_finished_attempts(local, drive)['attempt_logs_copied'] == []
    with open(attempt/'child.log', 'a', encoding='utf-8') as log:
        log.write('episode 1 step 20\n')
    assert ds.sync_finished_attempts(local, drive)['attempt_logs_copied'] == ['pilot/try_01']
    assert (logs/'child.log').read_text(encoding='utf-8').endswith('step 20\n')
    # the restore reads the Drive manifest only: the log copy never comes back as an attempt
    restored = ds.restore_finished_attempts(drive, fresh, 'fresh_x_v1')
    assert restored['conflicts'] == [] and not (fresh/'pilot/try_01').exists()
    assert not (fresh/ds.ATTEMPT_LOGS).exists()
    # once the attempt finishes and its full copy is recorded, the log copy is released
    (attempt/'completion.json').write_text(json.dumps({'training_complete': False}), encoding='utf-8')
    done = ds.sync_finished_attempts(local, drive)
    assert done['copied'] == ['pilot/try_01'] and (drive/'pilot/try_01/child.log').is_file()
    assert done['attempt_logs_released'] == ['pilot/try_01'] and not logs.exists()
    assert ds._read_manifest(drive)[ds.ATTEMPT_LOGS] == {}
