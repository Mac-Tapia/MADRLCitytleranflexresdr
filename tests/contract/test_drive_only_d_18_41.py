"""SPEC-018 D-18.41: a completed attempt is restored to Colab without the files only Drive needs to keep.

factura_v31 on 2026-12-24: after the restore of 164 finished attempts the H100 disk held 172 GB of 236 GB and the pool
admitted only 10-12 attempts. A finished HPO MAAC attempt was 2.1-2.3 GB, mostly its per-episode models and its
compressed step trace; the campaign reads neither from a finished attempt. These tests pin the repair: those files
stay in Drive, every byte is still verified against the recorded digest, the local copy passes the same checks as a
full one at every later restore and sync, and nothing recorded is ever replaced.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath

import pytest

from uc3m.application.training import drive_sync as ds
from uc3m.application.training import integrity

RUN = 'native/E1_s901'
KEPT = ('attempt.json', 'learning_evidence.json', 'completion.json', 'segment_durations.jsonl',
        f'{RUN}/checkpoints/model.pt', f'{RUN}/data/results.json', f'{RUN}/data/timeseries.csv',
        f'{RUN}/Upper_case.csv', f'{RUN}/resume/checkpoint_episode_20.pt', f'{RUN}/resume/manifest.json')
DRIVE_ONLY = (f'{RUN}/data/trace.csv.gz', f'{RUN}/checkpoints/checkpoint_episode_1.pt',
              f'{RUN}/checkpoints/checkpoint_episode_20.pt', f'{RUN}/checkpoints/checkpoint_latest.pt',
              'native_cache/citylearn_csv_abc.pkl')


def _attempt(root: Path, relative: str, *, complete=True, model=f'{RUN}/checkpoints/model.pt') -> Path:
    path = root/relative
    for name in KEPT + DRIVE_ONLY:
        (path/name).parent.mkdir(parents=True, exist_ok=True)
        (path/name).write_bytes(name.encode() * 500)
    (path/'completion.json').write_text(json.dumps({'training_complete': complete}), encoding='utf-8')
    (path/'learning_evidence.json').write_text(json.dumps({'checkpoint_files': [model]}), encoding='utf-8')
    return path


def _trusted(artifacts, campaign, attempt):
    return []


@pytest.fixture
def synced(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    tmp_path = tmp_path.resolve()
    origin, drive = tmp_path/'origin', tmp_path/'drive'
    _attempt(origin, 'hpo/maac/try_01')
    _attempt(origin, 'hpo/maac/try_02', complete=False)
    assert sorted(ds.sync_finished_attempts(origin, drive)['copied']) == ['hpo/maac/try_01', 'hpo/maac/try_02']
    return tmp_path, drive


def _files(root: Path):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())


def test_the_rule_names_only_trace_rolling_and_episode_models_and_the_csv_cache(tmp_path):
    attempt = _attempt(tmp_path, 'a')
    rule = ds.drive_only_rule(attempt)
    assert [name for name in KEPT + DRIVE_ONLY if rule(name)] == list(DRIVE_ONLY)
    assert not rule('evaluation/native/x/data/trace.csv.gz') and not rule('trace.csv.gz')
    # a model the evidence names stays local, whatever its name
    named = _attempt(tmp_path, 'b', model=f'{RUN}/checkpoints/checkpoint_latest.pt')
    assert not ds.drive_only_rule(named)(f'{RUN}/checkpoints/checkpoint_latest.pt')
    # an unfinished attempt (resumed from its episode models) and one without a named bundle keep everything
    assert ds.drive_only_rule(_attempt(tmp_path, 'c', complete=False)) is None
    (attempt/'learning_evidence.json').write_text('{}', encoding='utf-8')
    assert ds.drive_only_rule(attempt) is None


def test_a_completed_attempt_is_restored_without_its_drive_only_files_and_verified_whole(synced):
    tmp_path, drive = synced
    local = tmp_path/'colab'
    report = ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    assert report['restored_complete'] == ['hpo/maac/try_01'] and report['restored_failed'] == ['hpo/maac/try_02']
    assert not report['conflicts'] and not report['rejected']
    assert _files(local/'hpo/maac/try_01') == sorted(KEPT)
    assert not (local/'hpo/maac/try_01/native_cache').exists()
    assert _files(local/'hpo/maac/try_02') == sorted(KEPT + DRIVE_ONLY)      # unfinished: resumable, kept whole
    assert _files(drive/'hpo/maac/try_01') == sorted(KEPT + DRIVE_ONLY)      # Drive keeps every file
    manifest = ds._read_manifest(drive)
    rule = ds.drive_only_rule(local/'hpo/maac/try_01')
    assert ds._combined_digests(local/'hpo/maac/try_01', drive/'hpo/maac/try_01', rule, with_drive=True) == (
        manifest['attempts']['hpo/maac/try_01'], manifest['attempts']['hpo/maac/try_01'])

    again = ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    assert sorted(again['present']) == ['hpo/maac/try_01', 'hpo/maac/try_02'] and not again['conflicts']


def test_a_kept_file_that_differs_is_still_refused(synced):
    tmp_path, drive = synced
    local = tmp_path/'colab'
    ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    (local/'hpo/maac/try_01'/f'{RUN}/checkpoints/model.pt').write_bytes(b'other weights')
    assert ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)['conflicts'] == ['hpo/maac/try_01']


def test_a_changed_drive_only_file_in_drive_is_refused(synced):
    tmp_path, drive = synced
    (drive/'hpo/maac/try_01'/f'{RUN}/data/trace.csv.gz').write_bytes(b'changed')
    report = ds.restore_finished_attempts(drive, tmp_path/'colab', 'c', trust=_trusted)
    assert report['rejected']['hpo/maac/try_01'] == ['drive_copy_digest_mismatch']
    assert not (tmp_path/'colab/hpo/maac/try_01').exists()


@pytest.mark.parametrize('deep', [False, True])
def test_the_sync_of_a_restored_attempt_finds_it_unchanged(synced, deep):
    tmp_path, drive = synced
    local = tmp_path/'colab'
    ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    shutil.copy2(drive/'campaign_manifest.json', local) if (drive/'campaign_manifest.json').is_file() else None
    report = ds.sync_finished_attempts(local, drive, deep=deep)
    assert not report['conflicts'] and 'hpo/maac/try_01' in report['already_synced']
    # the full check (stats recorded before the restore are gone) reads the Drive-only files from Drive
    manifest = ds._read_manifest(drive)
    manifest['attempt_stats'].pop('hpo/maac/try_01')
    ds._write_manifest(drive, manifest)
    report = ds.sync_finished_attempts(local, drive, deep=deep)
    assert not report['conflicts'] and 'hpo/maac/try_01' in report['already_synced']
    assert _files(drive/'hpo/maac/try_01') == sorted(KEPT + DRIVE_ONLY)


def test_a_recorded_attempt_is_never_replaced_by_other_bytes(synced):
    tmp_path, drive = synced
    local = tmp_path/'colab'
    ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    recorded = ds._read_manifest(drive)['attempts']['hpo/maac/try_01']
    held = tmp_path/'held'
    shutil.move(str(drive/'hpo/maac/try_01'), str(held))        # the Drive copy is gone
    report = ds.sync_finished_attempts(local, drive)
    assert report['conflicts'] == ['hpo/maac/try_01'] and not (drive/'hpo/maac/try_01').exists()
    assert ds._read_manifest(drive)['attempts']['hpo/maac/try_01'] == recorded


def test_the_digest_orders_files_as_colab_does_on_every_platform(tmp_path):
    root = tmp_path/'a'
    for name in ('b.txt', 'Data/x', 'data/y', 'C', 'a-b/z', 'a/z'):
        (root/name).parent.mkdir(parents=True, exist_ok=True)
        (root/name).write_bytes(name.encode())
    expected = hashlib.sha256()
    for name in sorted(_files(root), key=PurePosixPath):
        expected.update(name.encode() + b'\0' + (root/name).read_bytes() + b'\0')
    assert ds.directory_digest(root) == expected.hexdigest()


def test_the_change_is_amendable_and_outside_the_training_code():
    assert 'uc3m/application/training/drive_sync.py' in integrity.AMENDABLE_SOURCE_FILES
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'CityLearn/scripts'))
    import episode_resume
    grouped = {name for files in episode_resume.CODE_GROUPS.values() for name in files}
    assert not any(name.endswith('drive_sync.py') for name in grouped)
