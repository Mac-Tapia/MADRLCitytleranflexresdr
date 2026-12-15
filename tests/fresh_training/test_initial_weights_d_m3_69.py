"""SPEC-015 D-M3-69 (owner 2026-12-08, «continuar los pesos»): confirm and sensitivity start from the retained
weights of the frozen HPO configuration, with a fixed seed assignment, a recorded sha256 and a trust check.
SPEC-015 D-M3-71 (owner 2026-12-15, factura_v30): the default is off, so confirm and sensitivity train from scratch."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training import initial_weights as iw


def _retained(artifacts: Path, attempt: str, payload: bytes = b'state') -> Path:
    resume = artifacts/'retained'/attempt/'native/E1_s901/resume'
    resume.mkdir(parents=True)
    (resume/'state_ep_00020.pt').write_bytes(payload)
    (resume/'manifest.json').write_text(json.dumps({
        'algorithm': 'MAAC', 'episode': 20,
        'state': {'path': 'state_ep_00020.pt', 'sha256': hashlib.sha256(payload).hexdigest()}}), encoding='utf-8')
    return resume


def test_the_twelve_seeds_take_the_development_seeds_in_turn():
    confirm = list(range(1001, 1013))
    assigned = [iw.assign(confirm, [903, 901, 902], seed) for seed in confirm]
    assert assigned == [901, 902, 903]*4
    assert [iw.assign([1001, 1002, 1003], [901, 902, 903], s) for s in (1001, 1002, 1003)] == [901, 902, 903]
    with pytest.raises(PermissionError):
        iw.assign([1001], [], 1001)


def test_the_record_binds_the_retained_file_and_the_trust_check_sees_a_change(tmp_path):
    resume = _retained(tmp_path, 'stages/hpo/maac/e1/c01/seed_901/try_01')
    record = iw.initial_weights_record(tmp_path, resume, 901)
    assert record['decision'] == 'D-M3-69' and record['source_seed'] == 901 and record['source_episode'] == 20
    assert record['path'] == 'retained/stages/hpo/maac/e1/c01/seed_901/try_01/native/E1_s901/resume'
    assert iw.verify_record(record) is True
    (resume/'state_ep_00020.pt').write_bytes(b'changed')
    assert iw.verify_record(record) is False
    with pytest.raises(PermissionError, match='changed'):
        iw.initial_weights_record(tmp_path, resume, 901)


def test_the_stage_rows_get_their_weights_and_a_missing_source_refuses(tmp_path, monkeypatch):
    resume = {seed: _retained(tmp_path, f'stages/hpo/maac/e1/c01/seed_{seed}/try_01', bytes([seed % 256]))
              for seed in (901, 902, 903)}
    monkeypatch.setattr(iw, 'hpo_sources', lambda manifest_path, chosen: (
        {('MAAC', 'E1'): resume} if chosen == {'MAAC': 'c01'} else {}))
    rows = [{'treatment_id': f'confirm/maac/e1/seed_{s}', 'algorithm': 'MAAC', 'scenario': 'E1', 'seed': s,
             'requires': ['configuration_freeze']} for s in range(1001, 1013)]
    # The frozen candidate is found by its hyperparameters among the manifest candidates, never by the free-text
    # reason of the freeze (a hand-written freeze has no JSON reason).
    hyper = {'learning_rate': 0.0003, 'hidden_dimension': 256, 'gamma': 0.99}
    (tmp_path/'campaign_manifest.json').write_text(json.dumps({'hpo_candidates_by_algorithm': {'MAAC': {
        'c00': {**hyper, 'gamma': 0.9999}, 'c01': hyper}}}), encoding='utf-8')
    freezes = {'MAAC': SimpleNamespace(reason='free text, not JSON', hyperparameters=hyper)}
    # D-M3-71: off by default, so no frozen row takes HPO weights even when they are retained.
    assert fc.CONTINUE_HPO_WEIGHTS is False
    assert fc._initial_weights(tmp_path/'campaign_manifest.json', rows, freezes) == {}
    monkeypatch.setattr(fc, 'CONTINUE_HPO_WEIGHTS', True)        # the D-M3-69 path, on an explicit owner choice
    out = fc._initial_weights(tmp_path/'campaign_manifest.json', rows, freezes)
    assert [out[r['treatment_id']]['source_seed'] for r in rows] == [901, 902, 903]*4
    rows.append({'treatment_id': 'confirm/maac/e2/seed_1001', 'algorithm': 'MAAC', 'scenario': 'E2', 'seed': 1001,
                 'requires': ['configuration_freeze']})
    with pytest.raises(PermissionError, match='no retained HPO weights'):
        fc._initial_weights(tmp_path/'campaign_manifest.json', rows, freezes)


def test_the_retained_weights_are_read_from_drive_when_drive_sync_freed_them(tmp_path):
    """drive_sync frees the local retained checkpoint after its verified Drive copy: the Drive copy is used."""
    artifacts, drive = tmp_path/'artifacts', tmp_path/'drive'
    attempt = artifacts/'stages/hpo/maac/e1/c01/seed_901/try_01'
    attempt.mkdir(parents=True)
    assert iw.retained_checkpoint(artifacts, attempt, drive) is None
    remote = _retained(drive, 'stages/hpo/maac/e1/c01/seed_901/try_01')
    assert iw.retained_checkpoint(artifacts, attempt, drive) == remote
    local = _retained(artifacts, 'stages/hpo/maac/e1/c01/seed_901/try_01')
    assert iw.retained_checkpoint(artifacts, attempt, drive) == local                 # the local copy first
    record = iw.initial_weights_record(artifacts, remote, 901)
    assert record['location'] == 'drive' and record['path'] is None and iw.verify_record(record)
