"""Pure acceptance-composition test with newly generated synthetic evidence.

No learner, simulator, historical model or measured scientific result is used.
This proves the gate can accept a complete contract and reject a changed one;
the four real learners are verified separately by test_real_learning.py.
"""
import hashlib
import json

import pytest
import subprocess
from pathlib import Path
import yaml

from tests.fresh_training.test_attempt_acceptance import CAMPAIGN_AGENTS, _stage_learner
from tests.fresh_training.test_pipeline import synthetic_evaluate
from tools.eval import build_campaign_statistical_report as report_tool
from uc3m.application import pipeline
from uc3m.application.evaluation import fresh_analysis as fa
from uc3m.application.evaluation.analysis_acceptance import verify_scientific_analysis
from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'


def _physical_contract_evaluate(attempt_root, split_id, campaign_root, **kwargs):
    report = synthetic_evaluate(attempt_root, split_id, campaign_root, **kwargs)
    folder = Path(attempt_root)/'evaluation'/split_id
    report.update(trace_hash='a'*64, baseline_trace_hash='b'*64,
                  balance_checks={'energy': {'passed': True}},
                  service_gate={'reference': 'rbc', 'checks': {}, 'passed': True},   # D-M3-23
                  reference_trace_hashes={'no_storage_reference': 'c'*64})
    # SPEC-015 D-M3-28 (I5): the axis gains against the second, no-control reference of the same episode.
    report['axis_gains_by_reference'] = {
        'rbc': dict(report['axis_gains']),
        'no_storage_reference': {axis: (None if gain is None else gain + 0.05)
                                 for axis, gain in report['axis_gains'].items()}}
    scenario = report['context']['scenario']
    report['comparable_kpi_gains'] = [{'name': name, 'gain': None if name == 'price_signal_deviation' else 0.1,
                                      'available': name != 'price_signal_deviation'}
                                     for _, (scen, kpis) in fa.comparable_kpis().items()
                                     if scen == scenario for name in kpis]
    (folder/'kpi_report.json').write_text(json.dumps(report), encoding='utf-8')
    rows = {'validation_2024': 8784, 'test_2025': 8760}[split_id]
    runs = {name: {'split': split_id, 'trace_hash': digest*64, 'completed_steps': rows,
                   'training_updates': 0} for name, digest in [('control', 'a'), ('baseline', 'b'), ('no_control', 'c')]}
    (folder/'frozen_runs.json').write_text(json.dumps(runs), encoding='utf-8')
    (folder/'evaluation_manifest.json').write_text(json.dumps({'schema_version': 2, 'split': split_id,
        'expected_full_split_rows': rows, 'files': {name: hashlib.sha256((folder/name).read_bytes()).hexdigest()
                                                  for name in ('kpi_report.json', 'frozen_runs.json')}}), encoding='utf-8')


def _retain_synthetic_hpo_checkpoints(manifest):
    """What the HPO retention (D-M3-19) leaves for every accepted HPO attempt: ``retained/<attempt>/resume``."""
    from uc3m.application.evaluation import results_catalog
    artifacts = manifest.parent
    for attempt in results_catalog.discover_attempts(manifest, accepted_only=True):
        if attempt.stage != 'hpo':
            continue
        resume = artifacts/'retained'/Path(attempt.attempt_root).relative_to(artifacts)/'native/resume'
        resume.mkdir(parents=True, exist_ok=True)
        state = resume/'state_ep_000001.pt'
        state.write_bytes(b'synthetic networks')
        (resume/'manifest.json').write_text(json.dumps({
            'schema': 'madrl.episode_resume.v1', 'episode': 1,
            'state': {'path': state.name, 'sha256': hashlib.sha256(state.read_bytes()).hexdigest()}}),
            encoding='utf-8')


def test_hpo_candidates_remain_distinct_then_complete_test_analysis_reloads(tmp_path, owned_scratch, monkeypatch):
    subprocess.run(['powershell', '-ExecutionPolicy', 'Bypass', '-File',
                    'scripts/verify_project_context.ps1'], cwd=REPO, check=True)
    owned = owned_scratch
    config = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    config['campaign_id'] = 'fresh_synthetic_contract_20261101_v1'
    config['seeds']['development'] = [901]
    # SPEC-015 D-M3-36 (a): the pilot (seeds: development since SPEC-018 D-18.3) needs >= 2 seeds; this chain does
    # not train it, so it keeps its own two seeds while the tuning stages use the bounded development set.
    config['stages']['pilot']['seeds'] = [901, 902]
    algorithms = yaml.safe_load((REPO/config['algorithm_config']).read_text(encoding='utf-8'))
    algorithms['hyperparameter_grid'] = {'learning_rate': [0.0001], 'hidden_dimension': [128],
                                        'gamma': [0.99, 0.9999]}
    # SPEC-015 D-M3-24: the per-algorithm learning rates of the campaign are a subset of its own grid; this bounded
    # grid replaces it, so every algorithm searches the same two configurations here.
    for row in algorithms['algorithms'].values():
        row.pop('hyperparameter_grid_override', None)
    n = len(config['algorithms'])       # SPEC-015 D-M3-26 (factura_v21): HAPPO, MATD3 and MAAC
    algorithm_path = owned/'algorithms.yaml'
    algorithm_path.write_text(yaml.safe_dump(algorithms), encoding='utf-8')
    config['algorithm_config'] = algorithm_path.relative_to(REPO).as_posix()
    config_path = owned/'config.yaml'
    config_path.write_text(yaml.safe_dump(config), encoding='utf-8')
    fc.prepare_campaign(config_path, REPO, artifact_root=tmp_path/'campaign')
    manifest = tmp_path/'campaign/campaign_manifest.json'
    learner = _stage_learner(fc.load_algorithm_config(algorithm_path), CAMPAIGN_AGENTS)
    # The chain's readback; its pilot gate (audit M3) is tested in test_wp_back_pilot_gate.py.
    monkeypatch.setattr(fc, 'verify_pilot_gate', lambda artifacts, manifest: (True, None))
    # SPEC-015 D-M3-12: the screening trains every candidate; hpo refuses to train before the promotion.
    assert fc.run_stage(manifest, 'hpo_screen', learner, REPO, authorized=True)['status'] == 'training_complete'
    with pytest.raises(PermissionError, match='promotion'):
        fc.run_stage(manifest, 'hpo', learner, REPO, authorized=True)
    assert pipeline.freeze_hpo(manifest, config_path)['reason'] == 'hpo_promotion_missing'
    promoted = pipeline.promote_hpo(manifest, config_path, REPO, evaluate=_physical_contract_evaluate)
    # Two configurations per algorithm in this bounded fixture: ceil(2/3) = 1 promoted each. The screen trains
    # each configuration once, on E1 and the first development seed (D-M3-24).
    assert promoted['status'] == 'ok' and promoted['evaluated'] == n*2
    assert {len(labels) for labels in promoted['promoted'].values()} == {1}
    assert pipeline.promote_hpo(manifest, config_path, REPO)['reused'] is True       # published once
    assert fc.run_stage(manifest, 'hpo', learner, REPO, authorized=True)['status'] == 'training_complete'
    evaluated = pipeline.evaluate_stage(manifest, stage='hpo', split='validation_2024',
                                        evaluate=_physical_contract_evaluate)
    # Only the promoted candidates train and are evaluated: 3 algorithms x 1 candidate x 3 scenarios x 1 seed.
    assert len(evaluated['evaluated']) == n*3 and not evaluated['failed']
    selected = pipeline.freeze_hpo(manifest, config_path)
    frozen = json.loads((manifest.parent/fc.FREEZES_FILE).read_text(encoding='utf-8'))['freezes']
    for algorithm, labels in promoted['promoted'].items():
        assert json.loads(frozen[algorithm]['reason'])['chosen'] in labels      # chosen among the promoted
    assert selected['status'] == 'ok' and (manifest.parent/'test_unlock.json').is_file()
    # SPEC-015 D-M3-69: confirm continues the weights of the frozen HPO candidate, so it refuses without them.
    with pytest.raises(PermissionError, match='no retained HPO weights'):
        fc.run_stage(manifest, 'confirm', learner, REPO, authorized=True)
    _retain_synthetic_hpo_checkpoints(manifest)
    assert fc.run_stage(manifest, 'confirm', learner, REPO, authorized=True)['status'] == 'training_complete'
    confirm_records = [json.loads(path.read_text(encoding='utf-8'))
                       for path in manifest.parent.glob('confirm/**/resolved_treatment.json')]
    assert confirm_records and all(record['initial_weights']['decision'] == 'D-M3-69'
                                   and record['initial_weights']['source_stage'] == 'hpo'
                                   for record in confirm_records)
    # The test split stays closed until the candidate is chosen on validation.
    assert pipeline.main(['evaluate', '--manifest', str(manifest), '--split', 'test_2025']) == 2
    evaluated = pipeline.evaluate_stage(manifest, stage='confirm', split='validation_2024',
                                        evaluate=_physical_contract_evaluate)
    assert len(evaluated['evaluated']) == n*3*12 == 108 and not evaluated['failed']
    pipeline.analyze_stage(manifest, stage='confirm', split='validation_2024')
    assert pipeline.select_model(manifest, stage='confirm', split='validation_2024')
    evaluated = pipeline.evaluate_stage(manifest, stage='confirm', split='test_2025',
                                        evaluate=_physical_contract_evaluate)
    assert len(evaluated['evaluated']) == n*3*12 and not evaluated['failed']
    folder = pipeline.analyze_stage(manifest, stage='confirm', split='test_2025')
    assert verify_scientific_analysis(manifest, analysis_manifest=folder/'analysis_manifest.json')
    # D6: the single report tool reads this same analysis, with the 108 confirmatory attempts.
    arguments = ['--manifest', str(manifest), '--stage', 'confirm', '--split', 'test_2025']
    assert report_tool.main(arguments + ['--output-dir', str(tmp_path/'report')]) == 0
    written = json.loads((tmp_path/'report'/report_tool.REPORT_JSON).read_text(encoding='utf-8'))
    assert written['status'] == 'scientifically_complete' and written['scientific_acceptance'] is False
    # Every compared endpoint has n treatment rows, plus the 3 axes against the no-control reference (SPEC-015
    # D-M3-28, I5): a one-sample family per algorithm, with no between-algorithm comparison of its own.
    references = [t for t in written['treatments'] if t['endpoint'].endswith(fa.REFERENCE_SUFFIX)]
    assert len(references) == n*3
    assert written['excluded_attempts'] == [] and len(written['treatments']) == n*len(written['comparisons']) + n*3
    assert pipeline.main(['select', *arguments]) == 2      # the candidate is never chosen on the test split
    changed = next(manifest.parent.glob('confirm/**/evaluation/test_2025/frozen_runs.json'))
    changed.write_text('{}', encoding='utf-8')
    assert not verify_scientific_analysis(manifest)
    assert report_tool.main(arguments + ['--output-dir', str(tmp_path/'refused')]) == 2
    assert not (tmp_path/'refused').exists()
