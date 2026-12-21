"""SPEC-018 D-18.37: the restore of factura_v31 on 2026-12-20 took more than four hours and the idle session closed.

Cell 2.1 read about 62 GiB of finished attempts twice over the Drive mount, one attempt after another, and every new
Colab session stopped in 1.5b on the campaign manifests a clone brings from Git. These tests pin the repair: each Drive
copy is read once and verified on its local copy, several attempts are copied at once with the same report, a refused
in-progress attempt stops cell 2.1, and 1.5b sets the repository copy aside by itself.
"""
from __future__ import annotations

import json
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest

from uc3m.application.training import drive_sync as ds

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/colab'))

import colab_session as cs  # noqa: E402

NAMES = ('try_01', 'try_02', 'try_03', 'try_04', 'try_05')


def _attempt(root: Path, name: str) -> None:
    path = root/'pilot'/name
    path.mkdir(parents=True)
    (path/'attempt.json').write_text('{}', encoding='utf-8')
    (path/'native.bin').write_bytes(b'weights-' + name.encode() * 1000)
    (path/'completion.json').write_text(json.dumps({'training_complete': True}), encoding='utf-8')


@pytest.fixture
def synced(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    tmp_path = tmp_path.resolve()
    local, drive = tmp_path/'local', tmp_path/'drive'
    for name in NAMES:
        _attempt(local, name)
    assert sorted(ds.sync_finished_attempts(local, drive)['copied']) == [f'pilot/{n}' for n in NAMES]
    return tmp_path, drive


def _trusted(artifacts, campaign, attempt):
    return []


def test_a_fresh_restore_reads_each_drive_copy_once_and_copies_attempts_at_once(synced, monkeypatch):
    tmp_path, drive = synced
    serial_target = tmp_path/'serial'
    monkeypatch.setattr(ds, 'RESTORE_WORKERS', 1)
    serial = ds.restore_finished_attempts(drive, serial_target, 'c', trust=_trusted)

    hashed, active, peak, guard = [], [0], [0], threading.Lock()
    snapshot_digest, copy_verified = ds._snapshot_digest, ds._copy_verified

    def digest(path, manifest, relative):
        hashed.append(Path(path))
        return snapshot_digest(path, manifest, relative)

    def copy(*args, **kwargs):
        with guard:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        try:
            time.sleep(0.2)                           # long enough for the other workers to start theirs
            return copy_verified(*args, **kwargs)
        finally:
            with guard:
                active[0] -= 1
    monkeypatch.setattr(ds, '_snapshot_digest', digest)
    monkeypatch.setattr(ds, '_copy_verified', copy)
    monkeypatch.setattr(ds, 'RESTORE_WORKERS', 4)
    parallel = ds.restore_finished_attempts(drive, tmp_path/'parallel', 'c', trust=_trusted)

    assert parallel == serial and parallel['restored_complete'] == [f'pilot/{n}' for n in NAMES]
    assert not parallel['rejected'] and not parallel['conflicts']
    assert peak[0] > 1                                # several attempts were copied at the same time
    assert hashed and not [p for p in hashed if drive in p.parents]   # no Drive copy was hashed besides its copy
    for name in NAMES:
        assert (tmp_path/'parallel/pilot'/name/'native.bin').read_bytes() == (drive/'pilot'/name/'native.bin').read_bytes()
    assert not [p for p in (tmp_path/'parallel').rglob('*') if ds.is_staging_name(p.name)]


def test_a_changed_drive_copy_is_rejected_after_a_single_copy(synced, monkeypatch):
    tmp_path, drive = synced
    (drive/'pilot/try_03/native.bin').write_bytes(b'tampered on drive')
    copies, copy_verified = [], ds._copy_verified

    def copy(function, source, *args, **kwargs):
        copies.append(Path(source).name)
        return copy_verified(function, source, *args, **kwargs)
    monkeypatch.setattr(ds, '_copy_verified', copy)
    report = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'c', trust=_trusted)
    assert report['rejected'] == {'pilot/try_03': ['drive_copy_digest_mismatch']}
    assert copies.count('try_03') == 1                # never copied again once the Drive copy is known to differ
    assert report['restored_complete'] == [f'pilot/{n}' for n in NAMES if n != 'try_03']
    assert not (tmp_path/'fresh/pilot/try_03').exists()
    assert not [p for p in (tmp_path/'fresh').rglob('*') if ds.is_staging_name(p.name)]


def test_a_local_copy_that_fails_once_is_copied_again_and_restored(synced, monkeypatch):
    tmp_path, drive = synced
    snapshot_digest, failed = ds._snapshot_digest, []

    def digest(path, manifest, relative):
        if relative == 'pilot/try_02' and drive not in Path(path).parents and not failed:
            failed.append(path)
            return 'a local copy damaged in transit'
        return snapshot_digest(path, manifest, relative)
    monkeypatch.setattr(ds, '_snapshot_digest', digest)
    report = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'c', trust=_trusted)
    assert failed and not report['rejected']
    assert report['restored_complete'] == [f'pilot/{n}' for n in NAMES]


def test_a_local_copy_that_never_verifies_is_named_a_local_mismatch(synced, monkeypatch):
    tmp_path, drive = synced
    snapshot_digest = ds._snapshot_digest

    def digest(path, manifest, relative):
        if relative == 'pilot/try_04' and drive not in Path(path).parents:
            return 'every local copy damaged'
        return snapshot_digest(path, manifest, relative)
    monkeypatch.setattr(ds, '_snapshot_digest', digest)
    report = ds.restore_finished_attempts(drive, tmp_path/'fresh', 'c', trust=_trusted)
    assert report['rejected'] == {'pilot/try_04': ['local_copy_digest_mismatch']}
    assert (drive/'pilot/try_04/native.bin').is_file()          # the Drive evidence stays where it is


def test_in_progress_attempts_are_restored_at_once_with_the_same_report(tmp_path, monkeypatch):
    from tests.contract.test_disk_full_d_18_35 import _episode
    monkeypatch.setattr(ds, 'COPY_BACKOFF_SECONDS', 0.0)
    tmp_path = tmp_path.resolve()
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    (artifacts).mkdir()
    (artifacts/'campaign_manifest.json').write_text('{"campaign_id": "c", "spec_hash": "h"}', encoding='utf-8')
    relatives = [f'hpo/maac/e1/config_0{i}/seed_901/try_01' for i in (1, 2, 3)]
    for relative in relatives:
        attempt = artifacts/relative
        attempt.mkdir(parents=True)
        (attempt/'attempt.json').write_text('{"attempt_id": "a001"}', encoding='utf-8')
        _episode(attempt/'native/E1_s901', 1)
        _episode(attempt/'native/E1_s901', 2)
    assert sorted(ds.sync_finished_attempts(artifacts, drive)['inprogress_copied']) == relatives
    monkeypatch.setattr(ds, 'RESTORE_WORKERS', 1)
    serial = ds.restore_finished_attempts(drive, tmp_path/'serial', 'c')
    monkeypatch.setattr(ds, 'RESTORE_WORKERS', 8)
    parallel = ds.restore_finished_attempts(drive, tmp_path/'parallel', 'c')
    assert parallel == serial and parallel['restored_inprogress'] == relatives and not parallel['rejected']
    for relative in relatives:
        restored = tmp_path/'parallel'/relative
        assert ds.checkpoint_marker(restored) == ds.checkpoint_marker(artifacts/relative)
        assert ((restored/'native/E1_s901/data/trace.csv').read_bytes()
                == (artifacts/relative/'native/E1_s901/data/trace.csv').read_bytes())


def test_a_refused_in_progress_attempt_stops_cell_2_1():
    # The report names it by its attempt path; the reason says it was in progress (the stop never fired before).
    report = {'rejected': {'hpo/happo/e1/config_01/seed_901/try_01': ['inprogress_checkpoint_unverified'],
                           'hpo/maac/e2/config_09/seed_903/try_01': ['untrusted_inprogress_copy:OSError'],
                           'hpo_screen/matd3/e1/config_02/seed_902/try_01': ['drive_copy_digest_mismatch']}}
    assert cs.rejected_inprogress(report) == ['hpo/happo/e1/config_01/seed_901/try_01',
                                              'hpo/maac/e2/config_09/seed_903/try_01']
    assert cs.rejected_inprogress({'rejected': {'inprogress/pilot/maac/try_01': ['x']}}) == ['inprogress/pilot/maac/try_01']
    assert cs.rejected_inprogress({'rejected': {'pilot/happo/try_02': ['missing']}}) == []


def _repository_copy(tmp_path):
    """A clone with the Drive manifest that verifies and a local copy from Git prepared with another source."""
    from tests.ops.test_colab_session import _prepared_project
    manifest = _prepared_project(tmp_path)
    drive = tmp_path/'drive/campaign_manifest.json'
    drive.parent.mkdir(parents=True)
    shutil.copy2(manifest, drive)
    payload = json.loads(manifest.read_text(encoding='utf-8'))
    payload['inputs'] = {}                            # prepared on the PC with other inputs: the CLI refuses it
    manifest.write_text(json.dumps(payload), encoding='utf-8')
    (manifest.parent/'stages').mkdir()
    (manifest.parent/'stages/pilot.json').write_text('{}', encoding='utf-8')
    assert cs.campaign_inputs_changed(tmp_path, [drive]) == []
    assert cs.campaign_inputs_changed(tmp_path, [manifest]) != []
    return manifest.parent, drive


def test_1_5b_sets_the_repository_copy_aside_only_when_the_drive_campaign_verifies(tmp_path):
    local, drive = _repository_copy(tmp_path)
    aside = tmp_path/'fichas_de_github'
    moved = cs.set_aside_repository_copy(tmp_path, 'x', drive, aside_root=aside)
    assert moved == {'moved': True, 'reason': 'repository_copy_set_aside', 'to': str(aside/'x')}
    assert not local.exists() and (aside/'x/stages/pilot.json').is_file()
    assert (drive).is_file()                          # Drive is never touched
    assert cs.campaign_inputs_changed(tmp_path, [local/'campaign_manifest.json', drive]) == []
    assert cs.set_aside_repository_copy(tmp_path, 'x', drive, aside_root=aside)['reason'] == 'no_local_copy'


@pytest.mark.parametrize('case', ['drive_copy_not_verified', 'local_attempts', 'aside_exists', 'local_copy_matches'])
def test_1_5b_moves_nothing_in_any_other_case(tmp_path, case):
    local, drive = _repository_copy(tmp_path)
    aside = tmp_path/'fichas_de_github'
    if case == 'drive_copy_not_verified':
        drive.write_text('{', encoding='utf-8')
    elif case == 'local_attempts':
        attempt = local/'pilot/happo/e1/seed_901/try_01'
        attempt.mkdir(parents=True)
        (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    elif case == 'aside_exists':
        (aside/'x').mkdir(parents=True)
    else:
        shutil.copy2(drive, local/'campaign_manifest.json')
    before = sorted(p.relative_to(local).as_posix() for p in local.rglob('*'))
    assert cs.set_aside_repository_copy(tmp_path, 'x', drive, aside_root=aside)['moved'] is False
    assert cs.set_aside_repository_copy(tmp_path, 'x', drive, aside_root=aside)['reason'] == case
    assert sorted(p.relative_to(local).as_posix() for p in local.rglob('*')) == before


def test_the_notebook_sets_the_copy_aside_before_checking_and_queues_the_launch():
    notebook = json.loads((REPO/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb').read_text(encoding='utf-8'))
    sources = [''.join(cell['source']) for cell in notebook['cells']]
    cell = next(s for s in sources if s.startswith('# 1.5b '))
    assert cell.index('cs.set_aside_repository_copy(') < cell.index('changed = cs.campaign_inputs_changed(')
    assert "aside_root=Path(PROJECT_DIR).parent / 'fichas_de_github'" in cell
    restore = next(s for s in sources if s.startswith('# 2.1 '))
    assert '7.0, 7.1 y 7.2' in restore and '10 a 30 minutos' not in restore
    assert ds.RESTORE_WORKERS >= 2
