"""P10: the post-training pipeline composes existing use cases; it never trains.

status → freeze (HPO, validation only) → evaluate (frozen policies) → analyze (seed
table + scientific report) → deliver. Every step reads the explicit campaign, never
overwrites a result and reports refusals as data. Frozen evaluations run in parallel
worker processes because each attempt writes only inside its own folder.
"""
import ast
import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from tests.fresh_training.factories import configured_pilot
from tests.fresh_training.test_attempt_acceptance import CAMPAIGN_AGENTS, _stage_learner
from uc3m.application import pipeline
from uc3m.application.evaluation import fresh_analysis as fa
from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
SPLIT = 'validation_2024'
# SPEC-015 D-M3-26 (factura_v21): the campaign's algorithms (HAPPO, MATD3, MAAC); the pilot trains each on E1 with
# the development seeds (SPEC-018 D-18.3, SPEC-015 D-M3-36), as the code plans it.
ALGORITHMS = tuple(fc.load_campaign_config(CONFIG, REPO)['algorithms'])
PILOT_PLAN = configured_pilot(CONFIG)
PILOT = PILOT_PLAN.treatments


def synthetic_evaluate(attempt_root, split_id, campaign_root, **_):
    """Writes the evaluate_frozen layout (kpi_report.json + evaluation_manifest.json)."""
    attempt_root = Path(attempt_root)
    folder = attempt_root/'evaluation'/split_id
    if (folder/'kpi_report.json').exists():
        raise FileExistsError(folder)
    record = json.loads((attempt_root/'attempt.json').read_text(encoding='utf-8'))
    treatment = json.loads((attempt_root/'resolved_treatment.json').read_text(encoding='utf-8'))
    evidence = json.loads((attempt_root/'learning_evidence.json').read_text(encoding='utf-8'))
    report = {'context': {'campaign_id': evidence['campaign_id'], 'treatment_id': record['treatment_id'],
                          'algorithm': treatment['algorithm'], 'scenario': treatment['scenario'],
                          'seed': int(record['seed']), 'split': split_id},
              'axis_gains': {'flexibility': 0.1, 'co2_emissions': 0.2, 'energy_cost': 0.3},
              'trace_hash': '1'*64, 'baseline_trace_hash': '2'*64,
              'service_gate': {'reference': 'rbc', 'checks': {}, 'passed': True}}   # SPEC-015 D-M3-23
    folder.mkdir(parents=True)
    path = folder/'kpi_report.json'
    path.write_text(json.dumps(report), encoding='utf-8')
    rows = {'train_2023': 8760, 'validation_2024': 8784, 'test_2025': 8760}[split_id]
    runs = {label: {'split': split_id, 'training_updates': 0, 'completed_steps': rows, 'trace_hash': digest}
            for label, digest in [('control', report['trace_hash']), ('baseline', report['baseline_trace_hash'])]}
    physical = folder/'frozen_runs.json'
    physical.write_text(json.dumps(runs), encoding='utf-8')
    (folder/'evaluation_manifest.json').write_text(json.dumps(
        {'schema_version': 2, 'split': split_id, 'expected_full_split_rows': rows,
         'files': {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in (path, physical)}}),
        encoding='utf-8')
    return report


@pytest.fixture()
def campaign(tmp_path):
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')
    manifest_path = tmp_path/'campaign/campaign_manifest.json'
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    fc.run_stage(manifest_path, 'pilot', _stage_learner(algorithm_config, CAMPAIGN_AGENTS), REPO, authorized=True)
    return manifest_path


def test_status_lists_reasons_after_cut(campaign):
    attempt = next(p for p in campaign.parent.rglob('model.pt'))
    attempt.write_bytes(b'corrupted after a session cut')
    rows = pipeline.stage_status(campaign)
    assert len(rows) == PILOT == len(ALGORITHMS)*len(PILOT_PLAN.seeds)
    refused = [r for r in rows if not r['accepted']]
    assert len(refused) == 1 and any('untrusted_checkpoint' in reason for reason in refused[0]['reasons'])
    assert all(r['accepted'] for r in rows if r is not refused[0])
    assert {'stage', 'treatment_id', 'algorithm', 'scenario', 'seed', 'attempt_id'} <= set(rows[0])


def test_evaluate_refuses_to_report_success_before_stage_results(campaign, capsys):
    (campaign.parent/'stages/pilot_result.json').unlink()
    assert pipeline.main(['evaluate', '--manifest', str(campaign), '--stage', 'pilot']) == 2
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report['status'] == 'incomplete'
    assert report['planned'] == PILOT and len(report['failed']) == PILOT
    assert all(row['reason'] == 'training_result_not_available' for row in report['failed'])


def test_evaluate_checks_written_evidence_before_reporting_success(campaign):
    result = pipeline.evaluate_stage(campaign, stage='pilot', evaluate=lambda *_: None)
    assert len(result['failed']) == PILOT and not result['evaluated']
    assert all('evaluation artifact' in row['reason'] for row in result['failed'])


@pytest.mark.parametrize('workers', [1, 2])
def test_evaluate_skips_existing_and_reports(campaign, workers):
    first = pipeline.evaluate_stage(campaign, project_root=REPO, stage='pilot', split=SPLIT,
                                    evaluate=synthetic_evaluate, workers=workers)
    assert len(first['evaluated']) == PILOT and first['existing'] == [] and first['failed'] == []
    second = pipeline.evaluate_stage(campaign, project_root=REPO, stage='pilot', split=SPLIT,
                                     evaluate=synthetic_evaluate, workers=workers)
    assert second['evaluated'] == [] and len(second['existing']) == PILOT and second['failed'] == []


def test_evaluate_reports_refusals_without_writing(campaign):
    # The real evaluator refuses these synthetic, unloadable models; the pipeline reports
    # each refusal as data and writes no evaluation.
    result = pipeline.evaluate_stage(campaign, project_root=REPO, stage='pilot', split=SPLIT)
    assert result['evaluated'] == [] and len(result['failed']) == PILOT
    assert all(item['reason'] for item in result['failed'])
    assert not any(campaign.parent.rglob('kpi_report.json'))
    # Total audit 2026-12-08: test_2025 is evaluated for confirm only, never for an earlier stage
    with pytest.raises(PermissionError):
        pipeline.evaluate_stage(campaign, project_root=REPO, stage='pilot', split='test_2025')


def test_analyze_writes_hashed_report_and_refuses_overwrite(campaign):
    pipeline.evaluate_stage(campaign, project_root=REPO, stage='pilot', split=SPLIT, evaluate=synthetic_evaluate)
    protocol = dataclasses.replace(fa.FrozenProtocol.default(), seeds=tuple(PILOT_PLAN.seeds))
    folder = pipeline.analyze_stage(campaign, stage='pilot', split=SPLIT, protocol=protocol)
    assert folder == campaign.parent/'analysis'/f'pilot_{SPLIT}'
    names = {'seed_table.json', 'scientific_report.json'}
    recorded = json.loads((folder/'analysis_manifest.json').read_text(encoding='utf-8'))['files']
    assert set(recorded) == names
    for name in names:
        assert recorded[name] == hashlib.sha256((folder/name).read_bytes()).hexdigest()
    assert json.loads((folder/'seed_table.json').read_text(encoding='utf-8'))['rows']
    with pytest.raises(FileExistsError):
        pipeline.analyze_stage(campaign, stage='pilot', split=SPLIT, protocol=protocol)


def test_pipeline_never_trains():
    source = Path(pipeline.__file__).read_text(encoding='utf-8')
    tree = ast.parse(source)
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert not any('native_entrypoint' in name or name == 'subprocess' for name in imported)
    called = {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
              for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert 'run_stage' not in called and 'create_attempt' not in called


def test_main_prints_json_and_exit_codes(campaign, tmp_path, capsys):
    assert pipeline.main(['status', '--manifest', str(campaign)]) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report['status'] == 'ok' and len(report['treatments']) == PILOT
    assert pipeline.main(['status', '--manifest', str(tmp_path/'missing.json')]) == 2
    refused = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert refused['status'] == 'refused' and refused['reason']


def test_freeze_without_hpo_results_is_blocked_not_hidden(campaign, capsys):
    # SPEC-015 D-M3-12: without the screening's promotion there is nothing to select among.
    code = pipeline.main(['freeze', '--manifest', str(campaign), '--config', str(CONFIG)])
    assert code == 2
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report['status'] == 'refused' and report['reason'] == 'hpo_promotion_missing'
    assert not (campaign.parent/fc.FREEZES_FILE).exists()
    # With a promotion but no HPO results every algorithm is blocked, never a hidden choice. The promotion covers
    # every algorithm of the campaign with its own screened candidates (D-M3-24: a subset of the shared grid).
    screen = json.loads((campaign.parent/'stages/hpo_screen.json').read_text(encoding='utf-8'))['treatments']
    planned = {a: sorted({r['candidate'] for r in screen if r['algorithm'] == a}, key=lambda c: int(c[1:]))
               for a in ALGORITHMS}
    entries = [{'algorithm': a, 'eta': 3, 'planned_candidates': planned[a], 'promoted': planned[a][:1],
                'ranking': [], 'infeasible': [], 'evaluation_manifest_sha256': ['e'*64]}
               for a in ALGORITHMS]
    fc.write_hpo_promotion(campaign, entries)
    code = pipeline.main(['freeze', '--manifest', str(campaign), '--config', str(CONFIG)])
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 2 and report['status'] == 'refused' and 'blocked' in report
    assert set(report['blocked']) == set(ALGORITHMS) == {'HAPPO', 'MATD3', 'MAAC'}
    assert not (campaign.parent/fc.FREEZES_FILE).exists()


def test_freeze_refuses_a_trained_attempt_without_its_validation_evaluation(campaign, capsys, monkeypatch):
    """Total audit 2026-12-08 (high): an unevaluated trained attempt no longer counts silently as infeasible."""
    screen = json.loads((campaign.parent/'stages/hpo_screen.json').read_text(encoding='utf-8'))['treatments']
    planned = {a: sorted({r['candidate'] for r in screen if r['algorithm'] == a}, key=lambda c: int(c[1:]))
               for a in ALGORITHMS}
    fc.write_hpo_promotion(campaign, [{'algorithm': a, 'eta': 3, 'planned_candidates': planned[a],
                                       'promoted': planned[a][:1], 'ranking': [], 'infeasible': [],
                                       'evaluation_manifest_sha256': ['e'*64]} for a in ALGORITHMS])
    row = {'algorithm': 'MAAC', 'candidate': planned['MAAC'][0], 'scenario': 'E1', 'seed': 901,
           'training_complete': True, 'evaluation_manifest_sha256': ''}
    monkeypatch.setattr(pipeline, '_validation_rows', lambda manifest, campaign_id, stage='hpo': {'MAAC': [row]})
    code = pipeline.main(['freeze', '--manifest', str(campaign), '--config', str(CONFIG)])
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 2 and report['reason'] == 'hpo_evaluation_incomplete'
    assert report['unevaluated'] == [f"MAAC/{planned['MAAC'][0]}/E1/seed_901"]
    assert not (campaign.parent/fc.FREEZES_FILE).exists()
