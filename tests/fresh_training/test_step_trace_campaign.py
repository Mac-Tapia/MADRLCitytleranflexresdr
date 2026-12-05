"""Campaign-level readers of the step trace (SPEC-018 D-18.6, independent audit of 2026-12-04: M-3, M-4, L-1, L-2).

M-3: sensitivity variants share scenario and seed (results_catalog._of_candidate); the figure data of one variant
     never mixes the traces of another (its references carry another weighted reward).
M-4: the reward-term panel keeps only the training episodes (training_phase 'train', not an internal evaluation,
     SPEC-015 D-M3-34/D-M3-37), one variant, and checks supervision.json by sha256 when learning_evidence.json
     records it; without that sha256 the attempt is reported as not verified.
L-1: the trace stages are validated against the stages of the campaign, and an empty ``evaluation`` section means
     the default, the same in the loader and in step_trace_stages.
L-2: the stages come from the frozen campaign configuration (inputs.config of campaign_manifest.json, sha256
     checked), the repository configuration only as a declared fallback.

The two real 48-step evaluations of test_step_trace (seeds 901 and 902) feed M-3; nothing is trained.
"""
import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from tests.fresh_training.test_step_trace import (SECOND_SEED, SEED, SPLIT, _synthetic_full_split,  # noqa: F401
                                                  real_evaluation, wp_alg_interface)
from tests.fresh_training.test_step_trace_figures import _rewrite

REPO = Path(__file__).resolve().parents[2]
ALL_STAGES = {'pilot': {}, 'hpo_screen': {}, 'hpo': {}, 'confirm': {}, 'sensitivity': {}}


@pytest.fixture(scope='module')
def evaluated(tmp_path_factory):
    traced, _, second = real_evaluation(tmp_path_factory.mktemp('step_trace'))
    return {SEED: traced.folder, SECOND_SEED: second.folder}


def _attempt(root, stage, algorithm, seed, variant=None, scenario='E1'):
    planned = '/'.join([stage, algorithm.lower(), scenario.lower()] + ([variant] if variant else []) + [f'seed_{seed}'])
    return SimpleNamespace(stage=stage, scenario=scenario, algorithm=algorithm, seed=seed, attempt_root=root,
                           treatment_id=planned, planned_treatment_id=planned)


def _campaign(tmp_path, monkeypatch, attempts, stages=ALL_STAGES):
    """A campaign_manifest.json (without inputs.config: the declared repository fallback) and its attempts."""
    from uc3m.application.evaluation import results_catalog
    manifest = tmp_path/'campaign_manifest.json'
    manifest.write_text(json.dumps({'campaign_id': 'fixture', 'stages': stages}), encoding='utf-8')
    monkeypatch.setattr(results_catalog, 'discover_attempts', lambda _path: list(attempts))
    monkeypatch.setattr(results_catalog, 'read_evaluation_report',
                        lambda attempt, split, require_full_split=False: ({}, 'digest'))
    return manifest


def _variant_attempt(tmp_path, folder, variant, seed, scale=None):
    """An attempt root holding a copy of a real evaluation; ``scale`` multiplies the reward terms of its two
    references, as another weighting of the reward of a sensitivity variant does."""
    root = tmp_path/f'{variant}_{seed}'
    shutil.copytree(folder, root/'evaluation'/SPLIT)
    if scale is not None:
        def reweighted(trace):
            columns = {name: (values*np.float32(scale) if '/reward_term/' in name else values)
                       for name, values in trace.columns.items()}
            return replace(trace, columns=columns)
        for candidate in ('rbc', 'no_storage_reference'):
            _rewrite(root/'evaluation'/SPLIT, candidate, reweighted)
    return _attempt(root, 'sensitivity', 'rbc_control', seed, variant)


def test_m3_each_sensitivity_variant_has_its_own_figure_data(evaluated, tmp_path, monkeypatch):
    from uc3m.application.evaluation.step_trace import campaign_figure_data, figure_data
    attempts = [_variant_attempt(tmp_path, evaluated[SEED], 'p050', SEED),
                _variant_attempt(tmp_path, evaluated[SECOND_SEED], 'p050', SECOND_SEED),
                _variant_attempt(tmp_path, evaluated[SEED], 'p080', SEED, scale=2.0)]
    manifest = _campaign(tmp_path, monkeypatch, attempts)
    # Without a variant the two weightings would be merged (seed 901 twice, references of another reward).
    data = campaign_figure_data(manifest, 'sensitivity', SPLIT, 'E1')
    assert data['status'] == 'variant_required' and data['variants'] == ['p050', 'p080']
    first = campaign_figure_data(manifest, 'sensitivity', SPLIT, 'E1', candidate='p050')
    assert first['status'] == 'ok' and first['variant'] == 'p050' and first['missing'] == []
    assert first['candidates']['rbc_control']['seeds'] == [SEED, SECOND_SEED]
    assert first['candidates']['RBC']['seeds'] == [SEED, SECOND_SEED]
    second = campaign_figure_data(manifest, 'sensitivity', SPLIT, 'E1', candidate='p080')
    assert second['status'] == 'ok' and second['candidates']['rbc_control']['seeds'] == [SEED]
    assert second['candidates']['rbc_control']['median_seed'] == SEED
    assert campaign_figure_data(manifest, 'sensitivity', SPLIT, 'E1', candidate='p999')['status'] == 'no_trace'
    # figure_data itself refuses entries of two variants and a repeated seed of one algorithm.
    entries = [{'algorithm': 'rbc_control', 'seed': SEED, 'folder': a.attempt_root/'evaluation'/SPLIT,
                'variant': v} for a, v in ((attempts[0], 'p050'), (attempts[2], 'p080'))]
    with pytest.raises(ValueError, match='variants'):
        figure_data(entries, split=SPLIT)
    with pytest.raises(ValueError, match='twice'):
        figure_data([dict(entries[0]), dict(entries[0])], split=SPLIT)


def _supervision(root, detail, evidence):
    root.mkdir(parents=True, exist_ok=True)
    raw = json.dumps({'supervision': {'episodes_detail': detail}}, indent=2).encode('utf-8')
    (root/'supervision.json').write_bytes(raw)
    evidence = dict(evidence, verified=True, trajectory_episode_steps=[e['steps'] for e in detail])
    if evidence.pop('with_sha256', False):
        evidence['supervision_sha256'] = hashlib.sha256(raw).hexdigest()
    (root/'learning_evidence.json').write_text(json.dumps(evidence), encoding='utf-8')
    return root


def _episode(index, value, phase='train', evaluation=False):
    return {'episode': index, 'steps': 8, 'reward_terms_mean': {'flex': value}, 'training_phase': phase,
            'evaluation': evaluation}


def test_m4_reward_terms_keep_only_training_episodes_of_one_variant(tmp_path, monkeypatch):
    from uc3m.application.evaluation.step_trace import reward_term_episodes
    detail = [_episode(0, -9.0, phase='warmup'), _episode(1, -1.0), _episode(2, -50.0, evaluation=True),
              _episode(3, -0.5), _episode(3, -0.4), _episode(4, -7.0, phase='mixed'),
              {'episode': 5, 'steps': 8, 'reward_terms_mean': {'flex': -8.0}}]       # no phase tag: never 'train'
    p050 = _supervision(tmp_path/'p050', detail, {'with_sha256': True})
    p080 = _supervision(tmp_path/'p080', [_episode(0, -3.0), _episode(1, -2.0)], {})
    attempts = [_attempt(p050, 'sensitivity', 'HAPPO', SEED, 'p050'), _attempt(p080, 'sensitivity', 'HAPPO', SEED, 'p080')]
    manifest = _campaign(tmp_path, monkeypatch, attempts)
    mixed = reward_term_episodes(manifest, 'sensitivity', 'E1')
    assert mixed['status'] == 'variant_required' and mixed['variants'] == ['p050', 'p080']
    out = reward_term_episodes(manifest, 'sensitivity', 'E1', candidate='p050')
    assert out['status'] == 'ok' and out['variant'] == 'p050'
    # warm-up, evaluation, mixed and untagged episodes are out; the resumed episode 3 counts once, its last record.
    assert out['algorithms']['HAPPO']['flex'] == [-1.0, -0.4]
    assert out['repeated_episodes_dropped'] == 1
    assert out['excluded_episodes'] == {'warmup': 1, 'evaluation': 1, 'mixed': 1, 'untagged': 1}
    assert out['supervision_integrity'] == {attempts[0].treatment_id: 'sha256_verified'}
    other = reward_term_episodes(manifest, 'sensitivity', 'E1', candidate='p080')
    assert other['algorithms']['HAPPO']['flex'] == [-3.0, -2.0]
    assert other['supervision_integrity'] == {attempts[1].treatment_id: 'not_verified_no_sha256'}
    # A supervision.json changed after its sha256 was recorded is rejected, never drawn.
    (p050/'supervision.json').write_bytes((p050/'supervision.json').read_bytes().replace(b'-0.4', b'-0.3'))
    refused = reward_term_episodes(manifest, 'sensitivity', 'E1', candidate='p050')
    assert refused['status'] == 'no_supervision' and 'sha256' in refused['rejected'][0]['reason']


def test_l1_stages_are_validated_against_the_campaign_and_an_empty_section_is_the_default(tmp_path):
    from uc3m.application.evaluation.step_trace import (DEFAULT_STEP_TRACE_STAGES, resolve_trace_stages,
                                                        step_trace_stages, validate_trace_stages)
    campaign = ['pilot', 'confirm']
    assert validate_trace_stages(['confirm'], campaign_stages=campaign) == ('confirm',)
    with pytest.raises(ValueError, match='not stages of the campaign'):
        validate_trace_stages(['confirm', 'sensitivity'], campaign_stages=campaign)
    with pytest.raises(ValueError, match='unknown stages'):
        validate_trace_stages(['confirm'], campaign_stages=['confirm', 'custom'])
    for empty in (None, {}, {'step_trace_stages': None}):
        assert resolve_trace_stages(empty) == DEFAULT_STEP_TRACE_STAGES
        # the default keeps only the stages the campaign has (a campaign without sensitivity traces confirm)
        assert resolve_trace_stages(empty, campaign_stages=campaign) == ('confirm',)
    with pytest.raises(ValueError, match='empty'):
        resolve_trace_stages({'step_trace_stages': []})
    with pytest.raises(ValueError, match='mapping'):
        resolve_trace_stages(['confirm'])
    path = tmp_path/'experiment.yaml'
    for text in ('evaluation: {}\n', 'evaluation:\n', 'campaign_id: x\n'):
        path.write_text(text, encoding='utf-8')
        assert step_trace_stages(path) == DEFAULT_STEP_TRACE_STAGES, text


def _frozen_config(root, stages_text):
    path = root/'configs/experiments/frozen.yaml'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'campaign_id: x\nevaluation:\n  step_trace_stages: {stages_text}\n', encoding='utf-8')
    from uc3m.application.training.integrity import _file_sha256
    return {'stages': ALL_STAGES, 'inputs': {'config': {'kind': 'file', 'path': 'configs/experiments/frozen.yaml',
                                                        'sha256': _file_sha256(path)}}}


def test_l2_the_stages_come_from_the_frozen_campaign_configuration(tmp_path):
    from uc3m.application.evaluation.step_trace import EXPERIMENT_CONFIG, campaign_trace_stages
    manifest = _frozen_config(tmp_path, '[hpo]')
    stages, source = campaign_trace_stages(manifest, project_root=tmp_path)
    assert stages == ('hpo',) and source.startswith('campaign_config:configs/experiments/frozen.yaml@')
    (tmp_path/'configs/experiments/frozen.yaml').write_text('evaluation: {step_trace_stages: [confirm]}\n',
                                                             encoding='utf-8')
    with pytest.raises(PermissionError, match='frozen campaign'):
        campaign_trace_stages(manifest, project_root=tmp_path)
    stages, source = campaign_trace_stages({'stages': ALL_STAGES}, project_root=tmp_path)
    assert source == f'repository_fallback:{EXPERIMENT_CONFIG.name}' and stages == ('confirm', 'sensitivity')
    # A prepared campaign that holds fewer stages (the pilot-only fixture of conftest.native_attempts) keeps the
    # listed stages it has; a misspelt name is still refused.
    assert campaign_trace_stages({'stages': {'pilot': {}}}, project_root=tmp_path)[0] == ()
    pilot = _frozen_config(tmp_path, '[confirm, sensitivity]')
    pilot['stages'] = {'pilot': {}, 'confirm': {}}
    assert campaign_trace_stages(pilot, project_root=tmp_path)[0] == ('confirm',)
    _frozen_config(tmp_path, '[confim]')
    with pytest.raises(PermissionError):      # the file changed after pilot recorded its sha256
        campaign_trace_stages(pilot, project_root=tmp_path)
    with pytest.raises(ValueError, match='unknown stages'):
        campaign_trace_stages(_frozen_config(tmp_path, '[confim]'), project_root=tmp_path)


def test_l2_evaluate_frozen_reads_the_frozen_campaign_configuration(tmp_path, monkeypatch):
    """The repository lists confirm and sensitivity; the frozen configuration of this campaign lists hpo only: an
    hpo attempt must record the trace (a full split without it is refused) and a tampered one runs nothing."""
    from uc3m.application.evaluation import frozen_evaluation
    attempt, root, adapters = _synthetic_full_split(tmp_path, monkeypatch, stage='hpo')
    trusted = frozen_evaluation.read_trusted_attempt(attempt)
    trusted.manifest = _frozen_config(tmp_path, '[hpo]')
    monkeypatch.setattr(frozen_evaluation, 'REPO', tmp_path)
    seen = []
    run = adapters.run_frozen_episode
    adapters.run_frozen_episode = lambda *a, **k: seen.append(k['record_step_trace']) or run(*a, **k)
    with pytest.raises(RuntimeError, match='no step trace'):
        frozen_evaluation.evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters)
    assert seen == [True, True, True] and not (attempt/'evaluation').exists()
    config = tmp_path/'configs/experiments/frozen.yaml'
    config.write_text(yaml.safe_dump({'evaluation': {'step_trace_stages': ['confirm']}}), encoding='utf-8')
    seen.clear()
    with pytest.raises(PermissionError, match='frozen campaign'):
        frozen_evaluation.evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters)
    assert seen == [] and not (attempt/'evaluation').exists()
