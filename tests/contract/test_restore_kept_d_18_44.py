"""SPEC-018 D-18.44: the restore no longer downloads the files it does not copy.

Measured on Drive on 2026-12-29: about 172 of the 219 GiB read by the restore of factura_v31 were files that D-18.41
leaves in Drive. A completed attempt whose Drive copy keeps its recorded names and sizes is restored reading only the
files it copies, each verified byte by byte; any difference goes back to the check of every byte.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.contract.test_drive_only_d_18_41 import DRIVE_ONLY, KEPT, RUN, _files, _trusted, synced  # noqa: F401
from uc3m.application.training import drive_sync as ds

RELATIVE = 'hpo/maac/try_01'


def _legacy(drive):
    """The manifest as it was before D-18.44: no ``kept`` digest."""
    manifest = ds._read_manifest(drive)
    for stats in manifest['attempt_stats'].values():
        stats.pop('kept', None)
    ds._write_manifest(drive, manifest)


def _never_read_drive_only(monkeypatch, drive):
    real, seen = Path.open, []

    def guarded(self, *args, **kwargs):
        if drive in self.parents and RELATIVE in self.as_posix() and self.as_posix().endswith(DRIVE_ONLY):
            seen.append(self)
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', guarded)
    monkeypatch.setattr(ds, '_combined_digests', lambda *a, **k: pytest.fail('the full check was not needed'))
    return seen


@pytest.mark.parametrize('legacy', [False, True])
def test_only_the_copied_files_are_read_and_the_next_restore_and_sync_agree(synced, monkeypatch, legacy):  # noqa: F811
    tmp_path, drive = synced
    recorded = ds._read_manifest(drive)
    if legacy:
        _legacy(drive)
    seen = _never_read_drive_only(monkeypatch, drive)
    local = tmp_path/'colab'
    report = ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)
    assert report['restored_complete'] == [RELATIVE] and not report['rejected'] and not seen
    assert _files(local/RELATIVE) == sorted(KEPT)
    assert all((local/RELATIVE/name).read_bytes() == (drive/RELATIVE/name).read_bytes() for name in KEPT)
    after = ds._read_manifest(drive)
    assert after['attempts'] == recorded['attempts']
    assert after['attempt_stats'][RELATIVE]['kept'] == recorded['attempt_stats'][RELATIVE]['kept']
    assert RELATIVE in ds.restore_finished_attempts(drive, local, 'c', trust=_trusted)['present']
    for deep in (False, True):
        synced_again = ds.sync_finished_attempts(local, drive, deep=deep)
        assert RELATIVE in synced_again['already_synced'] and not synced_again['conflicts']
    assert not seen


def test_a_copied_file_changed_in_drive_with_the_same_size_is_rejected(synced):  # noqa: F811
    tmp_path, drive = synced
    path = drive/RELATIVE/f'{RUN}/data/timeseries.csv'
    path.write_bytes(b'X' + path.read_bytes()[1:])
    report = ds.restore_finished_attempts(drive, tmp_path/'colab', 'c', trust=_trusted)
    assert report['rejected'][RELATIVE] == ['drive_copy_digest_mismatch']


@pytest.mark.parametrize('damage', ['shorter', 'missing', 'extra'])
@pytest.mark.parametrize('legacy', [False, True])
def test_a_drive_copy_with_other_names_or_sizes_gets_the_full_check(synced, damage, legacy):  # noqa: F811
    tmp_path, drive = synced
    if legacy:
        _legacy(drive)
    path = drive/RELATIVE/f'{RUN}/data/trace.csv.gz'
    if damage == 'shorter':
        path.write_bytes(path.read_bytes()[:-1])
    elif damage == 'missing':
        path.unlink()
    else:
        path.with_name('new.bin').write_bytes(b'new')
    report = ds.restore_finished_attempts(drive, tmp_path/'colab', 'c', trust=_trusted)
    assert report['rejected'][RELATIVE] == ['drive_copy_digest_mismatch']
    assert not (tmp_path/'colab'/RELATIVE).exists()


def test_a_legacy_copy_damaged_in_transit_is_copied_again(synced, monkeypatch):  # noqa: F811
    tmp_path, drive = synced
    _legacy(drive)
    real, damaged = ds._copy_hashed, []

    def copy(source, target):
        digest = real(source, target)
        if Path(source).name == 'model.pt' and not damaged:
            damaged.append(target)
            Path(target).write_bytes(b'bit rot')
        return digest
    monkeypatch.setattr(ds, '_copy_hashed', copy)
    report = ds.restore_finished_attempts(drive, tmp_path/'colab', 'c', trust=_trusted)
    assert damaged and report['restored_complete'] == [RELATIVE]
    name = f'{RUN}/checkpoints/model.pt'
    assert (tmp_path/'colab'/RELATIVE/name).read_bytes() == (drive/RELATIVE/name).read_bytes()


def test_the_trust_of_the_attempt_is_still_required(synced):  # noqa: F811
    tmp_path, drive = synced
    report = ds.restore_finished_attempts(drive, tmp_path/'colab', 'c', trust=lambda *args: ['not_trusted'])
    assert report['rejected'][RELATIVE] == ['not_trusted'] and not (tmp_path/'colab'/RELATIVE).exists()


def test_both_listings_give_the_same_fingerprint(synced):  # noqa: F811
    _, drive = synced
    assert ds._drive_fingerprint(drive/RELATIVE) == ds._stat_fingerprint(drive/RELATIVE, with_mtime=False)
