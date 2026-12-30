"""SPEC-018 D-18.43: the restore of 2026-12-29 ran for more than three hours without printing a line.

Each attempt read its many small files one after another over the Drive mount. These tests pin the repair: the files of
an attempt are read several at once, every byte is still verified, the report does not change and progress is printed.
"""
from __future__ import annotations

import json
import shutil
import threading
import time

import pytest

from uc3m.application.training import drive_sync as ds

RELATIVE = 'hpo/maac/try_01'


def _trusted(artifacts, campaign, attempt):
    return []


@pytest.fixture
def synced(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    tmp_path = tmp_path.resolve()
    attempt = tmp_path/'local'/RELATIVE
    for agent in range(24):
        folder = attempt/f'native/logs/agent{agent}/loss'
        folder.mkdir(parents=True)
        (folder/'events.out.tfevents.1').write_bytes(b'event-%d' % agent)
    (attempt/'native_cache').mkdir()
    for index in range(30):
        (attempt/f'native_cache/b{index}.csv').write_bytes(b'row-%d' % index)
    (attempt/'native/model.pt').write_bytes(b'model')
    (attempt/'native/trace.csv.gz').write_bytes(b'trace' * 1000)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    (attempt/'learning_evidence.json').write_text(json.dumps({'checkpoint_files': ['native/model.pt']}), encoding='utf-8')
    (attempt/'completion.json').write_text(json.dumps({'training_complete': True}), encoding='utf-8')
    assert ds.sync_finished_attempts(tmp_path/'local', tmp_path/'drive')['copied'] == [RELATIVE]
    return tmp_path


def _peak(monkeypatch, owner, name, applies):
    """The most calls of ``owner.name`` that ran at once, for those ``applies`` accepts."""
    real, guard, active, peak = getattr(owner, name), threading.Lock(), [0], [0]

    def slow(*args, **kwargs):
        if not applies(*args):
            return real(*args, **kwargs)
        with guard:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        try:
            time.sleep(0.02)
            return real(*args, **kwargs)
        finally:
            with guard:
                active[0] -= 1
    monkeypatch.setattr(owner, name, slow)
    return peak


def test_the_full_check_reads_the_small_drive_only_files_at_once(synced, monkeypatch):
    manifest = ds._read_manifest(synced/'drive')
    manifest['attempt_stats'].clear()                  # no recorded names and sizes: every byte is read
    ds._write_manifest(synced/'drive', manifest)
    reads = _peak(monkeypatch, ds, '_small_file', lambda path: True)
    report = ds.restore_finished_attempts(synced/'drive', synced/'fresh', 'c', trust=_trusted)
    assert report['restored_complete'] == [RELATIVE] and 1 < reads[0] <= 6


def test_one_attempt_reads_several_files_at_once_with_the_same_result(synced, monkeypatch):
    drive = synced/'drive'
    monkeypatch.setattr(ds, 'FILE_READERS', 1)
    serial = ds.restore_finished_attempts(drive, synced/'serial', 'c', trust=_trusted)
    monkeypatch.setattr(ds, 'FILE_READERS', 6)
    copies = _peak(monkeypatch, ds.shutil, 'copy2', lambda source, *rest: 'tfevents' in str(source))
    parallel = ds.restore_finished_attempts(drive, synced/'parallel', 'c', trust=_trusted)
    assert parallel == serial and parallel['restored_complete'] == [RELATIVE]
    assert 1 < copies[0] <= 6

    def content(root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in (root/RELATIVE).rglob('*') if p.is_file()}
    restored = content(synced/'parallel')
    assert restored == content(synced/'serial')
    assert not [name for name in restored if 'native_cache' in name or name.endswith('trace.csv.gz')]


@pytest.mark.parametrize('name', ['native/logs/agent3/loss/events.out.tfevents.1', 'native_cache/b7.csv',
                                  'native/trace.csv.gz'])
@pytest.mark.parametrize('limit', [4 * 2 ** 20, 4])       # read ahead, or streamed as a large file
def test_a_changed_drive_file_is_still_rejected(synced, monkeypatch, name, limit):
    monkeypatch.setattr(ds, 'READ_AHEAD_BYTES', limit)
    path = synced/'drive'/RELATIVE/name
    path.write_bytes(b'X' + path.read_bytes()[1:])
    if 'tfevents' not in name:                         # a file that is not copied: the full check (D-18.44)
        manifest = ds._read_manifest(synced/'drive')
        manifest['attempt_stats'].clear()
        ds._write_manifest(synced/'drive', manifest)
    report = ds.restore_finished_attempts(synced/'drive', synced/'fresh', 'c', trust=_trusted)
    assert report['rejected'] == {RELATIVE: ['drive_copy_digest_mismatch']}
    assert not (synced/'fresh'/RELATIVE).exists()


def test_a_drive_error_inside_a_folder_is_retried_and_leaves_nothing_half_copied(synced, monkeypatch):
    real, failed = shutil.copy2, []

    def flaky(source, *args, **kwargs):
        if 'agent5' in str(source) and not failed:
            failed.append(source)
            raise OSError(5, 'Input/output error')
        return real(source, *args, **kwargs)
    monkeypatch.setattr(ds.shutil, 'copy2', flaky)
    report = ds.restore_finished_attempts(synced/'drive', synced/'fresh', 'c', trust=_trusted)
    assert failed and report['restored_complete'] == [RELATIVE] and not report['rejected']
    assert not [p for p in (synced/'fresh').rglob('*') if ds.is_staging_name(p.name)]


def test_evaluation_files_come_back_and_a_changed_one_is_a_conflict(synced):
    evaluation = synced/'local'/RELATIVE/'evaluation'
    evaluation.mkdir()
    for index in range(5):
        (evaluation/f'r{index}.json').write_text(str(index), encoding='utf-8')
    ds.sync_finished_attempts(synced/'local', synced/'drive')
    names = [f'{RELATIVE}/evaluation/r{index}.json' for index in range(5)]
    report = ds.restore_finished_attempts(synced/'drive', synced/'fresh', 'c', trust=_trusted)
    assert [name for name in report['files'] if '/evaluation/' in name] == names and not report['conflicts']
    again = ds.restore_finished_attempts(synced/'drive', synced/'fresh', 'c', trust=_trusted)
    assert again['present'] == [RELATIVE] and not again['conflicts'] and not again['files']
    (synced/'drive'/names[2]).write_text('changed', encoding='utf-8')
    report = ds.restore_finished_attempts(synced/'drive', synced/'other', 'c', trust=_trusted)
    assert report['conflicts'] == [names[2]] and not (synced/'other'/names[2]).exists()


def test_the_restore_prints_its_progress_and_the_report_stays_the_last_json(synced, monkeypatch, capsys):
    monkeypatch.setattr(ds, 'PROGRESS_SECONDS', 0.02)
    _peak(monkeypatch, ds.shutil, 'copy2', lambda *args: True)
    ds.main(['--artifacts', str(synced/'fresh'), '--drive', str(synced/'drive'), '--restore', '--campaign-id', 'c'])
    captured = capsys.readouterr()
    assert isinstance(json.loads(captured.out), dict)         # stdout holds only the report
    lines = [line for line in captured.err.splitlines() if line.startswith('[restauración] intentos terminados')]
    assert '0 de 1' in lines[0] and '1 de 1' in lines[-1] and len(lines) > 2


def test_the_time_left_is_told_once_there_is_a_pace(monkeypatch):
    progress = ds._Progress('intentos terminados', 280)
    progress._began, progress._files, progress._bytes = time.monotonic() - 71 * 60, 0, 0
    assert 'faltan' not in progress.line()
    progress.done = 72
    assert '72 de 280' in progress.line() and '1 h 11 min' in progress.line()
    assert 'faltan unos 3 h 25 min' in progress.line()
