"""SPEC-018 D-18.17: read-only mirror of a campaign's Drive folder (drive_sync.mirror_campaign_readonly).

The Drive tree is synthetic: a finished attempt, its evaluation and an analysis registered in a
drive_sync_manifest.json built here with the module's own digests. No training or simulation runs.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from uc3m.application.training import drive_sync as ds

CAMPAIGN = 'fresh_iquitos_20261204_factura_v22'
ATTEMPT = 'confirm/HAPPO/E1/seed_1001/try_01'


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, (dict, list)):
        data = json.dumps(data, indent=1)
    path.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _drive(tmp_path: Path, campaign_id: str = CAMPAIGN) -> Path:
    drive = tmp_path/'drive'/'iquitos_factura_v22'/campaign_id/'outputs'
    _write(drive/'campaign_manifest.json', {'campaign_id': campaign_id, 'analyses': {}})
    _write(drive/'stages'/'confirm_result.json', {'campaign_id': campaign_id, 'stage': 'confirm'})
    attempt = drive/ATTEMPT
    _write(attempt/'attempt.json', {'treatment': 'confirm-happo-e1-1001'})
    _write(attempt/'completion.json', {'training_complete': True})
    _write(attempt/'checkpoints'/'model.bin', b'\x00\x01' * 512)
    _write(attempt/'evaluation'/'test_2025'/'kpi_report.json', {'context': {'seed': 1001}})
    _write(drive/'analysis'/'confirm_test_2025'/'analysis_manifest.json', {'stage': 'confirm'})
    files = {rel: _sha(drive/rel) for rel in ('campaign_manifest.json', 'stages/confirm_result.json')}
    post = {rel: _sha(drive/rel) for rel in (ATTEMPT + '/evaluation/test_2025/kpi_report.json',
                                             'analysis/confirm_test_2025/analysis_manifest.json')}
    manifest = {'campaign_id': campaign_id, 'files': files, 'post_files': post,
                'attempts': {ATTEMPT: ds.directory_digest(attempt, training_only=True)},
                'attempt_scopes': {ATTEMPT: 'training_v1'}}
    _write(drive/ds.MANIFEST, manifest)
    return drive


def _tree(root: Path):
    """Every file under ``root`` with its bytes digest and mtime: the read-only proof."""
    return {p.relative_to(root).as_posix(): (_sha(p), p.stat().st_mtime_ns)
            for p in sorted(root.rglob('*')) if p.is_file()}


def test_drive_mirror_copies_verified_files_and_never_writes_to_the_source(tmp_path):
    drive = _drive(tmp_path)
    before = _tree(drive.parent.parent)
    mirror = tmp_path/'mirror'/'iquitos_factura_v22'/CAMPAIGN
    report = ds.mirror_campaign_readonly(drive, mirror)
    assert report['status'] == 'complete', report
    assert _tree(drive.parent.parent) == before              # no lock, no manifest rewrite, no staging in Drive
    assert not (drive/'.sync.lock').exists()
    for rel in ('campaign_manifest.json', 'stages/confirm_result.json', ATTEMPT + '/checkpoints/model.bin',
                ATTEMPT + '/evaluation/test_2025/kpi_report.json',
                'analysis/confirm_test_2025/analysis_manifest.json'):
        assert _sha(mirror/rel) == _sha(drive/rel)
    assert ATTEMPT in report['copied'] and 'campaign_manifest.json' in report['copied']
    record = json.loads((mirror/ds.MIRROR_RECORD).read_text(encoding='utf-8'))
    assert record['decision'] == 'D-18.17' and record['drive_manifest_sha256'] == _sha(drive/ds.MANIFEST)
    assert not any(ds.is_staging_name(p.name) for p in mirror.rglob('*'))


def test_drive_mirror_is_idempotent_and_does_not_copy_what_already_matches(tmp_path):
    drive = _drive(tmp_path)
    mirror = tmp_path/'mirror'
    ds.mirror_campaign_readonly(drive, mirror)
    stamp = (mirror/ATTEMPT/'checkpoints'/'model.bin').stat().st_mtime_ns
    again = ds.mirror_campaign_readonly(drive, mirror)
    assert again['status'] == 'complete' and again['copied'] == [] and again['updated'] == []
    assert ATTEMPT in again['unchanged']
    deep = ds.mirror_campaign_readonly(drive, mirror, deep=True)   # re-reads every byte, still nothing to copy
    assert deep['copied'] == [] and deep['conflicts'] == []
    assert (mirror/ATTEMPT/'checkpoints'/'model.bin').stat().st_mtime_ns == stamp


def test_drive_mirror_detects_a_corrupted_drive_copy_and_does_not_mirror_it(tmp_path):
    drive = _drive(tmp_path)
    _write(drive/ATTEMPT/'checkpoints'/'model.bin', b'\xff' * 1024)      # bytes no longer match the manifest
    _write(drive/'analysis'/'confirm_test_2025'/'analysis_manifest.json', {'stage': 'tampered'})
    mirror = tmp_path/'mirror'
    report = ds.mirror_campaign_readonly(drive, mirror)
    assert report['status'] == 'incomplete'
    assert ATTEMPT in report['drive_mismatch']
    assert 'analysis/confirm_test_2025/analysis_manifest.json' in report['drive_mismatch']
    assert not (mirror/ATTEMPT).exists()
    assert not (mirror/'analysis'/'confirm_test_2025'/'analysis_manifest.json').exists()
    # the evaluation of an attempt that was not mirrored is not mirrored either
    assert ATTEMPT + '/evaluation/test_2025/kpi_report.json' in report['skipped']


def test_drive_mirror_reports_a_changed_local_copy_without_overwriting_it(tmp_path):
    drive = _drive(tmp_path)
    mirror = tmp_path/'mirror'
    ds.mirror_campaign_readonly(drive, mirror)
    _write(mirror/ATTEMPT/'checkpoints'/'model.bin', b'local edit')
    report = ds.mirror_campaign_readonly(drive, mirror, deep=True)
    assert report['status'] == 'incomplete' and ATTEMPT in report['conflicts']
    assert (mirror/ATTEMPT/'checkpoints'/'model.bin').read_bytes() == b'local edit'


def test_drive_mirror_updates_a_campaign_file_that_changed_in_drive(tmp_path):
    drive = _drive(tmp_path)
    mirror = tmp_path/'mirror'
    ds.mirror_campaign_readonly(drive, mirror)
    _write(drive/'campaign_manifest.json', {'campaign_id': CAMPAIGN, 'analyses': {'confirm:test_2025': {}}})
    manifest = json.loads((drive/ds.MANIFEST).read_text(encoding='utf-8'))
    manifest['files']['campaign_manifest.json'] = _sha(drive/'campaign_manifest.json')
    _write(drive/ds.MANIFEST, manifest)
    report = ds.mirror_campaign_readonly(drive, mirror)
    assert report['updated'] == ['campaign_manifest.json']
    assert _sha(mirror/'campaign_manifest.json') == _sha(drive/'campaign_manifest.json')


def test_drive_mirror_refuses_a_foreign_campaign_and_a_missing_manifest(tmp_path):
    drive = _drive(tmp_path)
    mirror = tmp_path/'mirror'
    _write(mirror/'campaign_manifest.json', {'campaign_id': 'fresh_other_v1'})
    assert ds.mirror_campaign_readonly(drive, mirror)['status'] == 'refused'
    empty = tmp_path/'empty_drive'
    empty.mkdir()
    refused = ds.mirror_campaign_readonly(empty, tmp_path/'m2')
    assert refused['status'] == 'refused' and 'drive_sync_manifest.json' in refused['reason']


def test_drive_mirror_refuses_a_destination_inside_the_drive_folder(tmp_path):
    drive = _drive(tmp_path)
    with pytest.raises(ValueError):
        ds.mirror_campaign_readonly(drive, drive/'mirror')


def test_the_mirror_brings_the_tutorial_figures_gates_and_delivery_without_writing_to_drive(tmp_path):
    """D-18.22: figures/ (figures/datos too), gates/ and delivery/ sit beside outputs/ and are not in the manifest."""
    import os
    drive = _drive(tmp_path)
    campaign = drive.parent
    _write(campaign/'figures'/'datos'/'datos_clima.png', b'\x89PNG' * 64)
    _write(campaign/'figures'/'confirm'/'fig1_ejes.png', b'\x89PNG' * 32)
    _write(campaign/'gates'/'software_gate.json', {'passed': True})
    _write(campaign/'delivery'/'model_selection.json', {'winner': 'HAPPO'})
    _write(campaign/'figures'/'.partial.fig.png.tmp', b'unfinished')
    before = _tree(drive.parent.parent)
    mirror = tmp_path/'mirror'/'iquitos_factura_v22'/CAMPAIGN
    assert ds.mirror_campaign_readonly(drive, mirror)['status'] == 'complete'
    report = ds.mirror_campaign_folders(drive, mirror)
    assert report['status'] == 'complete' and report['decision'] == 'D-18.22', report
    assert _tree(drive.parent.parent) == before                       # read-only on Drive
    local = mirror/ds.CAMPAIGN_FOLDERS_DIR
    for rel in ('figures/datos/datos_clima.png', 'figures/confirm/fig1_ejes.png', 'gates/software_gate.json',
                'delivery/model_selection.json'):
        assert _sha(local/rel) == _sha(campaign/rel) and rel in report['copied']
    assert not (local/'figures'/'.partial.fig.png.tmp').exists()
    again = ds.mirror_campaign_folders(drive, mirror)                 # idempotent
    assert again['copied'] == [] and again['unchanged'] == 4
    _write(campaign/'figures'/'confirm'/'fig1_ejes.png', b'\x89PNG' * 48)   # redrawn in Colab
    os.utime(campaign/'figures'/'confirm'/'fig1_ejes.png', (1, 2_000_000_000))
    assert ds.mirror_campaign_folders(drive, mirror)['copied'] == ['figures/confirm/fig1_ejes.png']
    assert _sha(local/'figures/confirm/fig1_ejes.png') == _sha(campaign/'figures/confirm/fig1_ejes.png')
    empty = ds.mirror_campaign_folders(drive.parent/'nothing'/'outputs', tmp_path/'other')
    assert empty['absent'] == list(ds.CAMPAIGN_FOLDERS) and empty['status'] == 'complete'