"""SPEC-018 D-18.17: completeness check and interpretation of a mirrored campaign (thesis_results).

SYNTHETIC VALUES ONLY. The verifier is injected: the real one (pipeline.read_verified_analysis) rebuilds the seed
table from attempts and is covered by tests/fresh_training; here it returns synthetic reports so that the
projection to the chapter 5 structure, the use of test_2025 only for decisions and the read-only contract on the
mirror are checked without any training or simulation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from uc3m.application.evaluation import thesis_results as tr
from tests.unit.test_hypotheses_rule import synthetic_report

CAMPAIGN = 'fresh_iquitos_20261204_factura_v22'


def _tree(root: Path):
    return {p.relative_to(root).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob('*')) if p.is_file()}


def _mirror(tmp_path: Path, analyses=('confirm:test_2025', 'confirm:validation_2024')) -> Path:
    mirror = tmp_path/'drive_mirror'/'iquitos_factura_v22'/CAMPAIGN
    mirror.mkdir(parents=True)
    registered = {}
    for key in analyses:
        stage, split = key.split(':')[:2]
        folder = mirror/'analysis'/f'{stage}_{split}'
        folder.mkdir(parents=True)
        (folder/'analysis_manifest.json').write_text('{}', encoding='utf-8')
        registered[key] = {'path': f'analysis/{stage}_{split}/analysis_manifest.json',
                           'sha256': hashlib.sha256(b'{}').hexdigest()}
    manifest = {'campaign_id': CAMPAIGN, 'storage_alias': 'iquitos_factura_v22', 'spec_hash': 'a'*64,
                'identity': {'source_git_head': 'e13ac711ae02f4dfa32b85d19b6801bdea473399', 'dataset_hash': 'c'*64},
                'stages': {}, 'analyses': registered}
    (mirror/'campaign_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return mirror


def _verifier(reports):
    def verify(manifest_path, stage, split, candidate=None):
        key = f'{stage}:{split}' + (f':{candidate}' if candidate else '')
        if key not in reports:
            raise ValueError(f'no registered analysis of {key}')
        folder = Path(manifest_path).parent/'analysis'/f'{stage}_{split}'
        protocol = SimpleNamespace(algorithms=('HAPPO', 'MATD3', 'MAAC'), seeds=tuple(range(1001, 1013)),
                                   alpha=0.05, split=split)
        return SimpleNamespace(stage=stage, split=split, folder=folder, manifest_sha256='f'*64, protocol=protocol,
                               report=reports[key], verification='read_verified_analysis')
    return verify


def test_thesis_results_check_reports_incomplete_on_an_empty_mirror(tmp_path):
    mirror = tmp_path/'empty'
    mirror.mkdir()
    checked = tr.check_mirror(mirror, tr.load_rule())
    assert checked['status'] == 'incomplete' and 'campaign_manifest.json' in str(checked['missing'])
    assert list(mirror.iterdir()) == []


def test_thesis_results_decide_on_test_2025_only_and_keep_the_mirror_read_only(tmp_path):
    mirror = _mirror(tmp_path)
    reports = {'confirm:test_2025': synthetic_report([0.2, 0.3, 0.5]),           # nothing detected on test
               'confirm:validation_2024': synthetic_report([0.001, 0.001, 0.001])}  # everything on validation
    before = _tree(mirror)
    out = tmp_path/'thesis_results'/'iquitos_factura_v22'/CAMPAIGN
    results = tr.interpret_mirror(mirror, out, tr.load_rule(), verifier=_verifier(reports), code_commit='abc123')
    assert _tree(mirror) == before
    assert [d['decision'] for d in results['hypotheses']['specific']] == ['null_not_rejected']*3
    assert results['hypotheses']['general']['decision'] == 'null_not_rejected'
    robustness = {r['key']: r for r in results['robustness']}
    assert robustness['confirm:validation_2024']['hypotheses']['general']['decision'] == 'alternative_supported'
    assert robustness['confirm:validation_2024']['role'] == 'robustez (no decide)'
    # sensitivity analyses are not there yet: the whole result is incomplete and names them
    assert results['status'] == 'incomplete'
    assert 'sensitivity:validation_2024:p055' in str(results['missing'])
    assert results['provenance']['campaign_source_git_head'].startswith('e13ac711')
    assert results['provenance']['interpreter_commit'] == 'abc123'
    assert results['provenance']['analyses']['confirm:test_2025']['analysis_manifest_sha256'] == 'f'*64
    written = json.loads((out/tr.RESULTS_JSON).read_text(encoding='utf-8'))
    assert written['decision'] == 'D-18.17'
    text = (out/tr.RESULTS_MD).read_text(encoding='utf-8')
    for heading in ('## 5.1 ', '## 5.1-bis', '## 5.2 ', '## 5.3 ', '### 5.3.13', '## 5.4 ', '### 5.4.9', '## 5.5 ',
                    '### 5.5.11', '## 5.6 ', '### 5.6.4', '## 5.7 ', '## 5.8 '):
        assert heading in text, heading
    assert 'No se rechaza HE10' in text and '14 edificios' in text and 'INCOMPLETO' in text
    assert 'MASAC' not in text


def test_thesis_results_without_the_decision_analysis_decide_nothing(tmp_path):
    mirror = _mirror(tmp_path, analyses=('confirm:validation_2024',))
    reports = {'confirm:validation_2024': synthetic_report([0.001, 0.001, 0.001])}
    out = tmp_path/'out'
    results = tr.interpret_mirror(mirror, out, tr.load_rule(), verifier=_verifier(reports))
    assert results['status'] == 'incomplete' and results['hypotheses']['status'] == 'incomplete'
    assert all(d['decision'] is None for d in results['hypotheses']['specific'])
    assert 'confirm:test_2025' in str(results['missing'])
    assert 'H0G' in (out/tr.RESULTS_MD).read_text(encoding='utf-8')


def test_thesis_results_refuse_an_output_inside_the_mirror(tmp_path):
    mirror = _mirror(tmp_path)
    with pytest.raises(ValueError):
        tr.interpret_mirror(mirror, mirror/'results', tr.load_rule(), verifier=_verifier({}))


def test_thesis_results_flag_a_protocol_with_other_algorithms(tmp_path):
    mirror = _mirror(tmp_path)
    reports = {'confirm:test_2025': synthetic_report([0.2, 0.3, 0.5]),
               'confirm:validation_2024': synthetic_report([0.2, 0.3, 0.5])}
    verify = _verifier(reports)

    def other_algorithms(*args, **kwargs):
        found = verify(*args, **kwargs)
        found.protocol.algorithms = ('HAPPO', 'MATD3')
        return found
    results = tr.interpret_mirror(mirror, tmp_path/'o', tr.load_rule(), verifier=other_algorithms)
    assert results['hypotheses']['status'] == 'incomplete'
    assert 'algorithms' in str(results['missing'])
