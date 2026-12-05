"""WP-BACK, audit of 2026-12-04: the Drive sync (M4-M7 and the low findings on it).

* M4: an in-progress copy whose Drive ``attempt.json`` names another attempt, or whose Drive checkpoint is newer
  than the local one, is a conflict: nothing is overwritten nor deleted;
* M5: the protected final copy (``--deep``) and every ``DEEP_CHECK_EVERY`` cycles compare every file of a finished
  attempt, not only its root entries;
* M6: a torn or unreadable Drive manifest refuses the sync without rewriting it; a manifest write that fails is
  retried and then reported, never an uncaught exception; the final copy waits for the run lock up to a deadline;
* M7: a checkpoint whose sha256 fails on Drive drops the recorded stats of its files, so the next sync copies them;
* low: ``.partial_`` leftovers nested inside an in-progress copy are removed; ``_copy_file_atomic`` is named for
  what it does (the checkpoint files are verified by sha256 against their manifest).
"""
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from tests.fresh_training.test_drive_sync import _attempt, _inprogress_in_drive
from uc3m.application.training import drive_sync as ds

REPO = Path(__file__).resolve().parents[2]


def _checkpoint(folder, episode, chunk=True):
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    er.save_episode_checkpoint(folder, algorithm='HAPPO', episode=episode, modules={'net': torch.nn.Linear(2, 2)},
                               **({'replay_chunk': {'o': np.full((4, 2), float(episode))}} if chunk else {}))


def _ids(path, attempt_id):
    (path/'attempt.json').write_text(json.dumps({'attempt_id': attempt_id}), encoding='utf-8')


# --- M4 --------------------------------------------------------------------------------------------------------------

def test_an_inprogress_copy_of_another_attempt_is_a_conflict_and_nothing_is_deleted(tmp_path):
    relative, drive = _inprogress_in_drive(tmp_path)
    attempt, target = tmp_path/'campaign'/relative, drive/ds.INPROGRESS/relative
    _ids(target, 'drive-attempt')
    _ids(attempt, 'local-attempt')
    before = sorted(p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file())
    _checkpoint(attempt/'native/E1_s901', 8, chunk=False)
    report = ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert relative in report['inprogress_conflicts'] and relative not in report['inprogress_copied']
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()) == before
    assert set(ds.checkpoint_marker(target).values()) == {7}


def test_a_newer_checkpoint_in_drive_is_never_overwritten(tmp_path):
    relative, drive = _inprogress_in_drive(tmp_path)
    attempt, target = tmp_path/'campaign'/relative, drive/ds.INPROGRESS/relative
    _checkpoint(target/'native/E1_s901', 9, chunk=False)            # Drive ahead (another session went further)
    manifest = ds._read_manifest(drive)
    manifest['inprogress'][relative] = {'native/E1_s901/resume/manifest.json': 6}   # forces a new copy
    ds._write_manifest(drive, manifest)
    report = ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert relative in report['inprogress_conflicts']
    assert set(ds.checkpoint_marker(target).values()) == {9} and set(ds.checkpoint_marker(attempt).values()) == {7}


# --- M5 --------------------------------------------------------------------------------------------------------------

def _finished(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    (local/'pilot/try_01/native').mkdir()
    (local/'pilot/try_01/native/model.pt').write_bytes(b'model')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    assert ds.sync_finished_attempts(local, drive)['copied'] == ['pilot/try_01']
    (drive/'pilot/try_01/native/model.pt').write_bytes(b'mod')        # deep change in Drive, roots unchanged
    return local, drive


def test_the_deep_check_sees_a_change_below_the_root(tmp_path):
    local, drive = _finished(tmp_path)
    assert ds.sync_finished_attempts(local, drive)['already_synced'] == ['pilot/try_01']   # light check
    assert ds.sync_finished_attempts(local, drive, deep=True)['conflicts'] == ['pilot/try_01']


def test_every_nth_cycle_is_deep(tmp_path, monkeypatch):
    local, drive = _finished(tmp_path)
    monkeypatch.setattr(ds, 'DEEP_CHECK_EVERY', 3)
    seen = [ds.sync_finished_attempts(local, drive)['conflicts'] for _ in range(3)]
    assert ['pilot/try_01'] in seen


def test_the_cli_final_copy_asks_for_the_deep_check_and_waits_for_the_lock():
    from tools.colab import colab_session as cs
    argv = [sys.executable, '-m', 'uc3m.application.training.drive_sync', '--artifacts', 'a', '--drive', 'd',
            '--sync']
    final = cs.final_sync_argv(argv)
    assert '--deep' in final and '--lock-wait-seconds' in final and final[:len(argv)] == argv
    assert cs.final_sync_argv([sys.executable, '-c', 'pass']) == [sys.executable, '-c', 'pass']


# --- M6 --------------------------------------------------------------------------------------------------------------

def test_a_torn_drive_manifest_refuses_the_sync_without_rewriting_it(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    drive.mkdir()
    (drive/ds.MANIFEST).write_text('{"attempts": {"pilot/try', encoding='utf-8')
    assert ds.main(['--artifacts', str(local), '--drive', str(drive), '--sync']) == 2
    assert (drive/ds.MANIFEST).read_text(encoding='utf-8') == '{"attempts": {"pilot/try'
    with pytest.raises(ValueError, match='Drive manifest'):
        ds._read_manifest(drive)


def test_a_failed_manifest_write_is_retried_then_reported(tmp_path, monkeypatch):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    (local/'campaign_manifest.json').write_text('{"campaign_id": "x"}', encoding='utf-8')
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    real, calls = ds.write_json_atomic, []

    def flaky(path, payload, **kwargs):
        calls.append(path)
        if len(calls) == 1:
            raise OSError(5, 'Input/output error (Drive)')
        return real(path, payload, **kwargs)
    monkeypatch.setattr(ds, 'write_json_atomic', flaky)
    assert ds.sync_finished_attempts(local, drive)['copied'] == ['pilot/try_01']        # retried
    monkeypatch.setattr(ds, 'write_json_atomic', lambda *a, **k: (_ for _ in ()).throw(OSError(5, 'gone')))
    _attempt(local, 'try_02')
    report = ds.sync_finished_attempts(local, drive)                                      # no exception
    assert report['status'] == 'manifest_write_failed' and 'gone' in report['manifest_error']
    assert not [p for p in drive.rglob('*') if ds.is_staging_name(p.name)]


def test_the_final_copy_waits_for_the_run_lock(tmp_path):
    local, drive = tmp_path/'local', tmp_path/'drive'
    _attempt(local, 'try_01')
    drive.mkdir()
    held, release = threading.Event(), threading.Event()

    def hold():
        with ds.run_lock(drive/'.sync.lock'):
            held.set()
            release.wait(10)
    holder = threading.Thread(target=hold)
    holder.start()
    held.wait(10)
    with pytest.raises(OSError):
        ds.sync_finished_attempts(local, drive)                       # the periodic copy does not wait
    threading.Timer(1.0, release.set).start()
    started = time.monotonic()
    report = ds.sync_finished_attempts(local, drive, lock_wait_seconds=20)
    holder.join(10)
    assert report['copied'] == ['pilot/try_01'] and time.monotonic() - started >= 0.5


# --- M7 and the nested staging ------------------------------------------------------------------------------------

def test_a_checkpoint_that_fails_its_sha_on_drive_is_copied_again(tmp_path):
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    attempt = artifacts/'pilot/happo/e1/seed_901/try_01'
    (attempt/'native/E1_s901').mkdir(parents=True)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    (artifacts/'campaign_manifest.json').write_text(json.dumps({'campaign_id': 'c'}), encoding='utf-8')
    _checkpoint(attempt/'native/E1_s901', 1)
    relative = attempt.relative_to(artifacts).as_posix()
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_copied'] == [relative]
    target = drive/ds.INPROGRESS/relative
    chunk = next(p for p in target.rglob('*.npz'))
    chunk.write_bytes(bytes(len(chunk.read_bytes())))                 # same size, other bytes (a torn Drive write)
    _checkpoint(attempt/'native/E1_s901', 2)                          # the new manifest still names that chunk
    assert relative in ds.sync_finished_attempts(artifacts, drive)['inprogress_retry']
    assert ds.sync_finished_attempts(artifacts, drive)['inprogress_copied'] == [relative]
    assert ds.verified_checkpoint(target) and set(ds.checkpoint_marker(target).values()) == {2}


def test_nested_partial_leftovers_are_removed_from_an_inprogress_copy(tmp_path):
    relative, drive = _inprogress_in_drive(tmp_path)
    target = drive/ds.INPROGRESS/relative
    leftover = target/('native/E1_s901/.partial_child.log_' + '0'*32)
    leftover.write_bytes(b'half')
    _checkpoint(tmp_path/'campaign'/relative/'native/E1_s901', 8, chunk=False)
    ds.sync_finished_attempts(tmp_path/'campaign', drive)
    assert not leftover.exists()
    assert not [p for p in target.rglob('*') if ds.is_staging_name(p.name)]


def test_the_single_file_copy_is_named_for_what_it_does():
    assert hasattr(ds, '_copy_file_atomic') and not hasattr(ds, '_copy_file_verified')
