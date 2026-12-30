"""I09: real local copying with interruption, malicious paths and strict restore."""
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from tests.fresh_training.factories import configured_pilot
from tests.fresh_training.test_drive_sync import CONFIG, REPO, _attempt, _inprogress_in_drive, _prepared_local
from tests.fresh_training.test_security_and_acceptance import CAMPAIGN_ID, _campaign
from uc3m.application.training import drive_sync as ds


@pytest.mark.parametrize('relative', ['sub/../../outside.txt', '../outside.txt', 'C:/outside.txt'])
def test_restore_never_writes_a_manifest_path_outside_artifacts(tmp_path, relative):
    drive, target = tmp_path/'drive', tmp_path/'local'
    drive.mkdir()
    outside = tmp_path/'outside.txt'
    outside.write_bytes(b'original')
    (drive/ds.MANIFEST).write_text(json.dumps({'files': {relative: hashlib.sha256(b'original').hexdigest()},
                                               'attempts': {}}), encoding='utf-8')
    report = ds.restore_finished_attempts(drive, target, CAMPAIGN_ID)
    assert relative in report['conflicts'] or relative in report['rejected']
    assert outside.read_bytes() == b'original'


def test_restore_recovers_a_published_attempt_with_pending_manifest(tmp_path, monkeypatch):
    manifest_path = _campaign(tmp_path/'source')
    source, drive, target = manifest_path.parent, tmp_path/'drive', tmp_path/'restored'
    original = ds._write_manifest

    def disconnect_after_attempt_publish(root, manifest):
        if manifest.get('attempts'):
            raise KeyboardInterrupt('session lost after rename')
        return original(root, manifest)

    monkeypatch.setattr(ds, '_write_manifest', disconnect_after_attempt_publish)
    with pytest.raises(KeyboardInterrupt):
        ds.sync_finished_attempts(source, drive)
    monkeypatch.setattr(ds, '_write_manifest', original)
    shutil.rmtree(source)  # only this test's disposable source, as on loss of a runtime
    report = ds.restore_finished_attempts(drive, target, CAMPAIGN_ID)
    assert len(report['restored_complete']) == 1 and not report['rejected']
    state = json.loads((drive/ds.MANIFEST).read_text(encoding='utf-8'))
    assert len(state['attempts']) == 1 and not state.get('pending_attempts')


def test_sync_recovers_an_identical_orphan_and_rechecks_recorded_digest(tmp_path):
    manifest = _campaign(tmp_path/'source')
    source, drive = manifest.parent, tmp_path/'drive'
    attempt = next(source.rglob('attempt.json')).parent
    relative = attempt.relative_to(source)
    shutil.copytree(attempt, drive/relative)
    report = ds.sync_finished_attempts(source, drive)
    assert not report['conflicts']
    next((drive/relative).rglob('*.pt')).write_bytes(b'changed on drive')
    # WP-BACK hallazgo 9: a registered finished attempt is compared by its root entries in each sync; a byte changed
    # deeper on Drive is caught by the restore, which verifies every byte.
    conflicts = ds.sync_finished_attempts(source, drive)['conflicts']
    restored = ds.restore_finished_attempts(drive, tmp_path/'restored', CAMPAIGN_ID)
    assert relative.as_posix() in conflicts or restored['rejected'].get(relative.as_posix()) == [
        'drive_copy_digest_mismatch']


def test_conflicts_make_the_drive_cli_fail(tmp_path, capsys):
    source, drive = tmp_path/'source', tmp_path/'drive'
    source.mkdir()
    drive.mkdir()
    (source/'campaign_manifest.json').write_text('{"campaign_id":"fresh_one_v1"}', encoding='utf-8')
    (drive/'campaign_manifest.json').write_text('{"campaign_id":"fresh_other_v1"}', encoding='utf-8')
    assert ds.main(['--artifacts', str(source), '--drive', str(drive), '--sync']) == 2
    assert json.loads(capsys.readouterr().out)['conflicts']


def test_directory_digest_streams_and_preserves_its_existing_identity(tmp_path, monkeypatch):
    data = b'01234567'*(300000)
    (tmp_path/'weights.pt').write_bytes(data)
    expected = hashlib.sha256(b'weights.pt\0'+data+b'\0').hexdigest()
    from pathlib import Path
    original = Path.read_bytes

    def no_checkpoint_read_bytes(path):
        assert path.suffix != '.pt', 'checkpoint digest must stream'
        return original(path)

    monkeypatch.setattr(Path, 'read_bytes', no_checkpoint_read_bytes)
    assert ds.directory_digest(tmp_path) == expected


def test_present_attempt_is_not_reported_trusted_only_because_it_exists(tmp_path):
    manifest = _campaign(tmp_path/'source')
    evidence = next(manifest.parent.rglob('learning_evidence.json'))
    value = json.loads(evidence.read_text(encoding='utf-8'))
    value['verified'] = False
    evidence.write_text(json.dumps(value), encoding='utf-8')
    drive = tmp_path/'drive'
    ds.sync_finished_attempts(manifest.parent, drive)
    report = ds.restore_finished_attempts(drive, manifest.parent, CAMPAIGN_ID)
    assert report['rejected'] and not report['present']


def test_restore_does_not_touch_another_local_campaign(tmp_path):
    manifest = _campaign(tmp_path/'source')
    drive, target = tmp_path/'drive', tmp_path/'other'
    ds.sync_finished_attempts(manifest.parent, drive)
    target.mkdir()
    local = target/'campaign_manifest.json'
    local.write_text('{"campaign_id":"fresh_other_v1"}', encoding='utf-8')
    report = ds.restore_finished_attempts(drive, target, CAMPAIGN_ID)
    assert report['conflicts'] and list(target.iterdir()) == [local]


def test_evaluation_and_registered_analysis_append_without_copying_native_model_again(tmp_path, monkeypatch):
    manifest_path = _campaign(tmp_path/'source')
    source, drive, target = manifest_path.parent, tmp_path/'drive', tmp_path/'restored'
    attempt = next(source.rglob('attempt.json')).parent
    assert not ds.sync_finished_attempts(source, drive)['conflicts']
    folder = attempt/'evaluation/validation_2024'
    folder.mkdir(parents=True)
    (folder/'kpi_report.json').write_text('{"report":1}', encoding='utf-8')
    analysis = source/'analysis/confirm_validation_2024'
    analysis.mkdir(parents=True)
    (analysis/'seed_table.json').write_text('{"rows":[]}', encoding='utf-8')
    (analysis/'analysis_manifest.json').write_text('{"files":{}}', encoding='utf-8')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['analyses'] = {'confirm:validation_2024': {
        'path': 'analysis/confirm_validation_2024/analysis_manifest.json',
        'sha256': ds._file_digest(analysis/'analysis_manifest.json')}}
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    original = ds.shutil.copytree
    def no_second_training_copy(src, dst, *args, **kwargs):
        assert src != attempt, 'postprocessing must not recopy the native checkpoint'
        return original(src, dst, *args, **kwargs)
    monkeypatch.setattr(ds.shutil, 'copytree', no_second_training_copy)
    assert not ds.sync_finished_attempts(source, drive)['conflicts']
    report = ds.restore_finished_attempts(drive, target, CAMPAIGN_ID)
    assert len(report['restored_complete']) == 1 and not report['conflicts'] and not report['rejected']
    assert (target/folder.relative_to(source)/'kpi_report.json').read_text() == '{"report":1}'
    assert (target/analysis.relative_to(source)/'seed_table.json').is_file()
    next((drive/attempt.relative_to(source)).rglob('*.pt')).write_bytes(b'corrupt')
    # WP-BACK hallazgo 9: the sync compares root entries of a registered attempt; the restore verifies every byte.
    conflicts = ds.sync_finished_attempts(source, drive)['conflicts']
    again = ds.restore_finished_attempts(drive, tmp_path/'again', CAMPAIGN_ID)
    assert conflicts or again['rejected']


# --- D-M3-23: audit of dc548d46 (C1-C5, P4 and the CLI exit of a quarantined restore) -----------------------


def _episode_checkpoint(folder, episode):
    import sys
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    er.save_episode_checkpoint(folder, algorithm='HAPPO', episode=episode, modules={'net': torch.nn.Linear(2, 2)})


def _drive_staging(drive):
    return sorted(p.name for p in Path(drive).rglob('*') if ds.is_staging_name(p.name))


def test_c1_a_rejected_drive_attempt_number_is_never_reused_by_the_relaunch(tmp_path, monkeypatch, capsys):
    # The restore of a valid Drive checkpoint fails locally (FUSE read errors); before D-M3-23 the relaunch
    # created try_01 again and its first sync replaced the Drive copy (episode 2) by the new one (episode 1).
    from uc3m.application.training import fresh_campaign as fc
    from tests.fresh_training.test_campaign_contract import _learned
    campaign, drive = tmp_path/'campaign', tmp_path/'drive'
    fc.prepare_campaign(CONFIG, REPO, artifact_root=campaign)
    manifest_path = campaign/'campaign_manifest.json'
    cut = []

    first_seed = configured_pilot(CONFIG).seeds[0]     # SPEC-018 D-18.3: the pilot has several seeds

    def learner(treatment, attempt_root):
        if treatment['algorithm'] == 'MATD3' and int(treatment['seed']) == first_seed:
            cut.append(attempt_root)
            (attempt_root/'native/E1_s901').mkdir(parents=True)
            _episode_checkpoint(attempt_root/'native/E1_s901', 2 if len(cut) == 1 else 1)
            raise KeyboardInterrupt
        return _learned(treatment, attempt_root)
    with pytest.raises(KeyboardInterrupt):
        fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    relative = cut[0].relative_to(campaign).as_posix()
    assert ds.sync_finished_attempts(campaign, drive)['inprogress_copied'] == [relative]
    shutil.rmtree(campaign)
    campaign_id = json.loads((drive/'campaign_manifest.json').read_text(encoding='utf-8'))['campaign_id']
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    real = ds._copy_tree                 # the copy of the restore (SPEC-018 D-18.43)

    def drive_read_error(source, target, *args, **kwargs):
        if ds.INPROGRESS in Path(source).parts:
            raise OSError(5, 'Input/output error (Drive)')
        return real(source, target, *args, **kwargs)
    monkeypatch.setattr(ds, '_copy_tree', drive_read_error)
    code = ds.main(['--artifacts', str(campaign), '--drive', str(drive), '--campaign-id', campaign_id, '--restore'])
    report = json.loads(capsys.readouterr().out)
    assert list(report['rejected']) == [relative] and report.get('quarantined') == [relative]
    assert code == 0 and not (campaign/relative).exists()
    monkeypatch.setattr(ds.shutil, 'copytree', real)
    with pytest.raises(KeyboardInterrupt):
        fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    ds.sync_finished_attempts(campaign, drive)
    kept = drive/ds.INPROGRESS/relative
    assert ds.verified_checkpoint(kept) and set(ds.checkpoint_marker(kept).values()) == {2}
    assert cut[1].name == 'try_02'                                  # try_01 stays reserved by Drive


def test_c1_a_rejected_finished_copy_reserves_its_number_and_exits_zero(tmp_path, capsys):
    local, drive, fresh = tmp_path/'local', tmp_path/'drive', tmp_path/'fresh'
    _attempt(local, 'try_01')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    ds.sync_finished_attempts(local, drive)
    (drive/'pilot/try_01/native.bin').write_bytes(b'tampered on drive')
    code = ds.main(['--artifacts', str(fresh), '--drive', str(drive), '--campaign-id', 'x', '--restore'])
    report = json.loads(capsys.readouterr().out)
    assert report['rejected'] == {'pilot/try_01': ['drive_copy_digest_mismatch']}
    assert report.get('quarantined') == ['pilot/try_01'] and code == 0
    from uc3m.application.training import fresh_policy as fp
    assert fp._next_attempt_number(fresh, fresh/'pilot') == 2
    # A rejected entry beside an existing local folder is not quarantined: the CLI still fails.
    (fresh/'pilot/try_01').mkdir(parents=True)
    assert ds.main(['--artifacts', str(fresh), '--drive', str(drive), '--campaign-id', 'x', '--restore']) == 2


def _fail_rename(monkeypatch, predicate):
    real = Path.rename

    def rename(self, target):
        if predicate(self, Path(target)):
            raise OSError(5, 'Input/output error (Drive)')
        return real(self, target)
    monkeypatch.setattr(Path, 'rename', rename)


def test_c2_a_drive_error_in_the_inprogress_swap_keeps_the_previous_copy_and_the_sync(tmp_path, monkeypatch):
    # WP-BACK hallazgo 3: the in-progress copy is incremental and in place; the new manifest is published last, so
    # a Drive error when it replaces the previous one leaves the previous verified checkpoint.
    relative, drive = _inprogress_in_drive(tmp_path)
    attempt = tmp_path/'campaign'/relative
    _episode_checkpoint(attempt/'native/E1_s901', 8)
    real = Path.replace

    def replace(self, target):
        if self.name.startswith('.partial_manifest.json_'):
            raise OSError(5, 'Input/output error (Drive)')
        return real(self, target)
    monkeypatch.setattr(Path, 'replace', replace)
    report = ds.sync_finished_attempts(tmp_path/'campaign', drive)          # no OSError escapes
    assert report['inprogress_retry'] == [relative]
    kept = drive/ds.INPROGRESS/relative
    assert ds.verified_checkpoint(kept) and set(ds.checkpoint_marker(kept).values()) == {7}
    assert not any(p.name.startswith('.old_') for p in kept.parent.iterdir())


def test_c2_restore_falls_back_to_a_verified_old_copy_and_the_next_sync_recopies(tmp_path):
    # The state a cut between the two renames leaves: only the hidden '.old_' sibling holds the checkpoint.
    relative, drive = _inprogress_in_drive(tmp_path)
    main = drive/ds.INPROGRESS/relative
    main.rename(ds._unique_staging(main, 'old'))
    fresh = tmp_path/'fresh'
    restored = ds.restore_finished_attempts(drive, fresh, 'c')
    assert restored['restored_inprogress'] == [relative] and not restored['rejected']
    assert set(ds.checkpoint_marker(fresh/relative).values()) == {7}
    synced = ds.sync_finished_attempts(fresh, drive)
    assert synced['inprogress_copied'] == [relative] and ds.verified_checkpoint(main)
    assert _drive_staging(drive) == []                               # the stale '.old_' copy is gone


def test_p4_restore_accepts_a_verified_copy_newer_than_the_manifest(tmp_path):
    # A cut between the swap and the manifest write: Drive holds episode 7, the manifest still names episode 6.
    relative, drive = _inprogress_in_drive(tmp_path)
    manifest = ds._read_manifest(drive)
    manifest['inprogress'][relative] = {k: v - 1 for k, v in manifest['inprogress'][relative].items()}
    ds._write_manifest(drive, manifest)
    restored = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'c')
    assert restored['restored_inprogress'] == [relative] and not restored['rejected']
    assert set(ds.checkpoint_marker(tmp_path/'fresh'/relative).values()) == {7}


def test_c3_an_unchanged_synced_attempt_is_not_rehashed_and_inprogress_goes_first(tmp_path, monkeypatch):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    assert ds.sync_finished_attempts(local, drive)['copied'] == ['pilot/try_01']
    events = []
    real_digest, real_finished, real_inprogress = ds.directory_digest, ds.finished_attempts, ds.inprogress_attempts

    def digest(path, **kwargs):
        events.append('digest')
        return real_digest(path, **kwargs)
    monkeypatch.setattr(ds, 'directory_digest', digest)
    monkeypatch.setattr(ds, 'finished_attempts', lambda root: events.append('finished') or real_finished(root))
    monkeypatch.setattr(ds, 'inprogress_attempts', lambda root: events.append('inprogress') or real_inprogress(root))
    report = ds.sync_finished_attempts(local, drive)
    assert report['already_synced'] == ['pilot/try_01'] and not report['conflicts']
    assert 'digest' not in events                                     # neither the local nor the Drive copy re-read
    assert events.index('inprogress') < events.index('finished')
    # A restore verifies every byte; the first sync of the new session does not hash the restored attempt again.
    fresh = tmp_path/'fresh'
    restored = ds.restore_finished_attempts(drive, fresh, 'x', trust=lambda artifacts, campaign, attempt: [])
    assert restored['restored_complete'] == ['pilot/try_01']
    events.clear()
    assert ds.sync_finished_attempts(fresh, drive)['already_synced'] == ['pilot/try_01']
    assert 'digest' not in events
    # A changed local attempt is still hashed and still a conflict.
    (local/'pilot/try_01/native.bin').write_bytes(b'changed later!')
    assert ds.sync_finished_attempts(local, drive)['conflicts'] == ['pilot/try_01']


def test_c4_files_vanishing_during_the_sync_are_skipped(tmp_path, monkeypatch):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _prepared_local(local)
    (local/'stages/pilot.json.tmpab12.tmp').write_text('{}', encoding='utf-8')     # write_json_atomic in flight
    (local/'stages/rotated.json').write_text('{}', encoding='utf-8')
    (local/'pilot/run/ckpt_old').mkdir(parents=True)
    real_digest, real_walk = ds._file_digest, os.walk

    def vanishing_digest(path):
        if Path(path).name.endswith('.tmp') or Path(path).name == 'rotated.json':
            Path(path).unlink(missing_ok=True)                     # renamed or rotated by its writer meanwhile
        return real_digest(path)

    def rotating_walk(top, *args, **kwargs):
        for directory, dirs, names in real_walk(top, *args, **kwargs):
            yield directory, dirs, names
            if Path(directory).name == 'run' and (Path(directory)/'ckpt_old').exists():
                shutil.rmtree(Path(directory)/'ckpt_old')           # a rotated checkpoint folder
    monkeypatch.setattr(ds, '_file_digest', vanishing_digest)
    monkeypatch.setattr(ds.os, 'walk', rotating_walk)
    report = ds.sync_finished_attempts(local, drive)
    assert not report['conflicts']
    assert 'stages/pilot.json' in report['files'] and not any(f.endswith('.tmp') for f in report['files'])
    assert 'stages/rotated.json' not in report['files']


def test_c5_a_copy_that_fails_its_digest_is_cleaned_and_retried(tmp_path, monkeypatch):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    _prepared_local(local)
    real_training, real_copy2 = ds._copy_training, ds.shutil.copy2

    def corrupt_training(source, target):
        real_training(source, target)
        (Path(target)/'native.bin').write_bytes(b'bit rot on the way')

    def corrupt_copy2(source, target, *args, **kwargs):
        result = real_copy2(source, target, *args, **kwargs)
        if Path(source).name == 'pilot.json':
            Path(target).write_text('{"treatments": ["bit rot"]}', encoding='utf-8')
        return result
    monkeypatch.setattr(ds, '_copy_training', corrupt_training)
    monkeypatch.setattr(ds.shutil, 'copy2', corrupt_copy2)
    report = ds.sync_finished_attempts(local, drive)
    assert not report['conflicts']
    assert set(report.get('copy_retry', [])) == {'pilot/try_01', 'stages/pilot.json'}
    assert ds._read_manifest(drive)['pending_attempts'] == {} and _drive_staging(drive) == []
    monkeypatch.setattr(ds, '_copy_training', real_training)
    monkeypatch.setattr(ds.shutil, 'copy2', real_copy2)
    report = ds.sync_finished_attempts(local, drive)
    assert report['copied'] == ['pilot/try_01'] and 'stages/pilot.json' in report['files']
