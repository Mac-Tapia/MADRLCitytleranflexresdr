"""WP-BACK hallazgos 2, 3, 9 y 13 (2026-12-04) of the Drive sync.

* 2: an OSError of Drive on one campaign file, retained checkpoint or evaluation file never aborts the sync, and the
  in-progress checkpoints are copied before anything else;
* 3: the in-progress copy is incremental (only new or changed files) and never carries ``native_cache``;
* 9: a registered finished attempt is compared by its root entries only, not by walking all its files;
* 13: a rewritable stage log whose Drive bytes changed is skipped (``stage_log_skipped``), not a restore-wide conflict.
"""
import json
import shutil
from pathlib import Path

from tests.fresh_training.test_drive_sync import _attempt, _inprogress_in_drive
from tests.fresh_training.test_drive_sync_recovery import _episode_checkpoint
from uc3m.application.training import drive_sync as ds


def _fail_copy2_for(monkeypatch, predicate):
    real = ds.shutil.copy2

    def copy2(source, target, *args, **kwargs):
        if predicate(Path(source)):
            raise OSError(5, 'Input/output error (Drive)')
        return real(source, target, *args, **kwargs)
    monkeypatch.setattr(ds.shutil, 'copy2', copy2)


def test_a_drive_error_on_a_campaign_file_does_not_stop_the_sync(tmp_path, monkeypatch):
    relative, drive = _inprogress_in_drive(tmp_path)
    artifacts = tmp_path/'campaign'
    (artifacts/'stages').mkdir(exist_ok=True)
    (artifacts/'stages/pilot_result.json').write_text('{"status": "x"}', encoding='utf-8')
    (artifacts/'stages/pilot.json').write_text('{"treatments": []}', encoding='utf-8')
    _episode_checkpoint(artifacts/relative/'native/E1_s901', 8)
    order = []
    real_inprogress = ds._sync_inprogress
    monkeypatch.setattr(ds, '_sync_inprogress', lambda *a: order.append('inprogress') or real_inprogress(*a))
    real_files = ds._campaign_files
    monkeypatch.setattr(ds, '_campaign_files', lambda root: order.append('files') or real_files(root))
    _fail_copy2_for(monkeypatch, lambda source: source.name == 'pilot_result.json')
    report = ds.sync_finished_attempts(artifacts, drive)                # no OSError escapes
    assert order[:2] == ['inprogress', 'files']
    assert 'stages/pilot_result.json' in report['copy_retry']
    assert 'stages/pilot.json' in report['files']
    assert report['inprogress_copied'] == [relative]
    assert set(ds.checkpoint_marker(drive/ds.INPROGRESS/relative).values()) == {8}
    assert not [p for p in drive.rglob('*') if ds.is_staging_name(p.name)]


def test_a_drive_error_on_a_retained_checkpoint_is_retried(tmp_path, monkeypatch):
    artifacts, drive = tmp_path/'artifacts', tmp_path/'drive'
    for name in ('a', 'b'):
        folder = artifacts/'retained/hpo'/name
        _episode_checkpoint(folder/'native/E1_s901', 3)
        (folder/'retained.json').write_text(json.dumps(
            {'checkpoints': [{'path': 'native/E1_s901/resume', 'episode': 3}]}), encoding='utf-8')
    real = ds.shutil.copytree

    def copytree(source, target, *args, **kwargs):
        if Path(source).name == 'a':
            raise OSError(5, 'Input/output error (Drive)')
        return real(source, target, *args, **kwargs)
    monkeypatch.setattr(ds.shutil, 'copytree', copytree)
    manifest = ds._read_manifest(drive)
    report = {}
    drive.mkdir()
    ds._sync_retained(artifacts, drive, manifest, report)
    assert report['retained_retry'] == ['retained/hpo/a'] and report['retained_copied'] == ['retained/hpo/b']
    assert (artifacts/'retained/hpo/a').is_dir() and not (artifacts/'retained/hpo/b').exists()


def test_the_inprogress_copy_is_incremental_and_skips_the_native_cache(tmp_path, monkeypatch):
    relative, drive = _inprogress_in_drive(tmp_path)
    attempt = tmp_path/'campaign'/relative
    (attempt/'native_cache').mkdir()
    (attempt/'native_cache/building.pkl').write_bytes(b'x'*1000)
    (attempt/'child.log').write_text('line\n', encoding='utf-8')
    _episode_checkpoint(attempt/'native/E1_s901', 8)
    first = ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert first['inprogress_copied'] == [relative]
    target = drive/ds.INPROGRESS/relative
    assert not (target/'native_cache').exists() and (target/'child.log').is_file()
    copied = []
    real = ds._copy_file_atomic
    monkeypatch.setattr(ds, '_copy_file_atomic', lambda source, dest: copied.append(
        Path(source).relative_to(attempt).as_posix()) or real(source, dest))
    _episode_checkpoint(attempt/'native/E1_s901', 9)
    second = ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert second['inprogress_copied'] == [relative]
    # Only the new checkpoint files travel (episode 9's state); unchanged files are not copied again.
    assert copied and all('resume' in path for path in copied) and 'child.log' not in copied
    assert set(ds.checkpoint_marker(target).values()) == {9} and ds.verified_checkpoint(target)
    # SPEC-018 D-18.35: episode 8's state stays with its manifest as the previous generation, in case the new one never
    # finishes its upload; nothing else the attempt no longer holds is left.
    local = {p.relative_to(attempt).as_posix() for p in attempt.rglob('*') if p.is_file()
             and 'native_cache' not in p.parts}
    remote = {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
    extra = {Path(name).name for name in remote - local}
    assert local <= remote and extra == {ds.PREVIOUS_MANIFEST, 'state_ep_00008.pt'}
    _episode_checkpoint(attempt/'native/E1_s901', 10)
    ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert not list(target.rglob('state_ep_00008.pt')) and list(target.rglob('state_ep_00009.pt'))
    # The restore from that incremental copy is a verified checkpoint at episode 9.
    restored = tmp_path/'restored'
    report = {'rejected': {}}
    ds._restore_inprogress(drive, restored, ds._read_manifest(drive), report)
    assert report['restored_inprogress'] == [relative]
    assert set(ds.checkpoint_marker(restored/relative).values()) == {10}


def test_a_registered_finished_attempt_is_checked_by_its_root_entries_only(tmp_path, monkeypatch):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    assert ds.sync_finished_attempts(local, drive)['copied'] == ['pilot/try_01']
    walked = []
    real = ds._stat_fingerprint
    monkeypatch.setattr(ds, '_stat_fingerprint', lambda path, **kw: walked.append(path) or real(path, **kw))
    report = ds.sync_finished_attempts(local, drive)
    assert report['already_synced'] == ['pilot/try_01'] and walked == []
    # A root file that changes is still seen and checked in full.
    (local/'pilot/try_01/completion.json').write_text('{"training_complete": false, "x": 1}', encoding='utf-8')
    assert ds.sync_finished_attempts(local, drive)['conflicts'] == ['pilot/try_01']


def test_a_changed_stage_log_in_drive_does_not_void_the_restore(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    (local/'stages').mkdir()
    (local/'stages/pilot_gpu_memory.json').write_text('{"peak_used_mib": 1}', encoding='utf-8')
    (local/'stages/owner_authorizations.jsonl').write_text('{"stage": "pilot"}\n', encoding='utf-8')
    ds.sync_finished_attempts(local, drive)
    (drive/'stages/pilot_gpu_memory.json').write_text('{"peak_used_mib": 2}', encoding='utf-8')   # rewritten
    restored = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'x',
                                            trust=lambda artifacts, campaign, attempt: [])
    assert restored['stage_log_skipped'] == ['stages/pilot_gpu_memory.json']
    assert not restored['conflicts'] and restored['restored_complete'] == ['pilot/try_01']
    assert (tmp_path/'fresh/stages/owner_authorizations.jsonl').is_file()
    shutil.rmtree(tmp_path/'fresh')
