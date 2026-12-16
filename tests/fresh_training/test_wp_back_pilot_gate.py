"""WP-BACK: the learning gate of the pilot (SPEC-015 D-M3-24(6)) and the CLI around it, after the audit of 2026-12-04.

Per algorithm, over the trusted attempt of every pilot unit (scenario, seed):

* trend on the training episodes only: the rows carry ``training_phase`` (warm-up excluded), internal evaluations
  are excluded, and the episode count must be the planned one plus the declared warm-up, else the gate fails
  closed (A2). The noise is estimated across >= 2 seeds, a pooled variance of 0 fails, and the thresholds are a
  one-sided Student t on (T-1)(n-1) degrees of freedom, floored at a fraction of |no-control reward| (M1, A1);
* control: the deterministic evaluation of each unit's final checkpoint beats its no-control reference, on every
  unit and on the mean by the declared margin (M2);
* the gate file binds the campaign and the sha256 of every attempt it judged; the CLI and run_stage refuse
  ``hpo_screen``/``hpo`` without a gate that still binds (M3). ``prepare`` refuses a pilot that cannot decide (A1).
"""
import json
import math
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pytest
import yaml

from uc3m.application.training import cli
from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training import pilot_gate as pg

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
ALGORITHMS = ['HAPPO', 'MATD3', 'MAAC']
SEEDS = (901, 902, 903)
LEARNS = {901: [-1.30, -1.20, -1.10], 902: [-1.31, -1.22, -1.12], 903: [-1.29, -1.19, -1.09]}
WARMUP = {'MATD3': 3}


def _kpis(totals, warmup=0, evaluation=()):
    rows = [{'episode': i, 'training_phase': 'warmup', 'reward_terms_mean': {'total': -5.0}} for i in range(warmup)]
    rows += [{'episode': warmup + i, 'training_phase': 'train', 'reward_terms_mean': {'total': t}}
             for i, t in enumerate(totals)]
    rows += [{'episode': len(rows) + i, 'training_phase': 'train', 'evaluation': True,
              'reward_terms_mean': {'total': t}} for i, t in enumerate(evaluation)]
    return rows


def synthetic_attempts(root, series=None, *, scenarios=('E1',), seeds=SEEDS, rows=None):
    """Trusted pilot attempts as pilot_gate.pilot_attempts returns them (the trust rule is tested on a campaign)."""
    attempts = {}
    for algorithm in ALGORITHMS:
        for scenario in scenarios:
            for seed in seeds:
                path = f'pilot/{algorithm.lower()}/{scenario.lower()}/seed_{seed}/try_01'
                totals = (series or {}).get((algorithm, seed), LEARNS.get(seed, LEARNS[901]))
                kpis = (rows or {}).get((algorithm, seed)) or _kpis(totals, WARMUP.get(algorithm, 0))
                attempts[(algorithm, scenario, seed)] = {
                    'attempt': Path(root)/path, 'path': path, 'resolved': {'episodes': 3},
                    'evidence': {'supervision': {'episode_kpis': kpis}}}
    return attempts


def reference_for(attempts, value=-2.0):
    units = {(s, seed) for (_, s, seed) in attempts}
    return {'rows': [{'scenario': s, 'seed': seed, 'reward_mean': value} for s, seed in sorted(units)]}


def evaluation_for(attempts, value=-1.0, overrides=None):
    return {'rows': [{'path': entry['path'], 'reward_mean': (overrides or {}).get(key, value)}
                     for key, entry in attempts.items()]}


def gate_on(monkeypatch, tmp_path, attempts, *, reference=None, evaluation=None):
    monkeypatch.setattr(pg, 'pilot_attempts', lambda artifacts, manifest=None: (attempts, []))
    return pg.pilot_learning_gate(tmp_path, ALGORITHMS, warmup=WARMUP, manifest={'campaign_id': 'c'},
                                  reference=reference_for(attempts) if reference is None else reference,
                                  evaluation=evaluation_for(attempts) if evaluation is None else evaluation)


# --- A1: the configured pilot must be able to decide -------------------------------------------------------------

def test_the_configured_pilot_shape_can_decide_the_gate():
    """configs/experiments/iquitos.yaml: >= 2 seeds per algorithm and >= 2 training episodes, so the noise and its
    t threshold exist and a clear learning trend of that shape passes (owner: 3 pilot seeds for v22)."""
    config = fc.load_campaign_config(CONFIG, REPO)
    rows = [t.as_dict() for t in fc.build_dag(config, REPO).treatments if t.stage == 'pilot']
    assert pg.pilot_shape_reasons(rows) == []
    for algorithm in ALGORITHMS:
        units = sorted({pg.unit_key(r['scenario'], r['seed']) for r in rows if r['algorithm'] == algorithm})
        episodes = {int(r['episodes']) for r in rows if r['algorithm'] == algorithm}.pop()
        series = [[-1.3 + 0.1*t + 0.01*((u + t) % 2) for t in range(episodes)] for u in range(len(units))]
        sigma, dof = pg.pooled_noise(series)
        assert sigma is not None and sigma > 0 and dof == (episodes - 1)*(len(units) - 1)
        mean = sum(s[-1] - s[0] for s in series)/len(series)
        assert mean > pg.t_quantile(dof)*sigma/math.sqrt(len(series))


def test_the_three_algorithms_train_six_pilot_episodes():
    """SPEC-015 D-M3-59 (owner 2026-12-08): the same pilot horizon for the three (D-M3-56 gave 6 to HAPPO alone)."""
    config = fc.load_campaign_config(CONFIG, REPO)
    assert 'episodes_by_algorithm' not in config['stages']['pilot']
    dag = fc.build_dag(config, REPO)
    pilot = [t for t in dag.treatments if t.stage == 'pilot']
    episodes = {(t.algorithm, t.episodes) for t in pilot}
    assert episodes == {('HAPPO', 6), ('MATD3', 6), ('MAAC', 6)}
    for treatment in pilot:
        arguments = list(treatment.native_arguments)
        assert arguments[arguments.index('--episodes') + 1] == str(treatment.episodes)
        if '--num-env-steps' in arguments:
            assert arguments[arguments.index('--num-env-steps') + 1] == str(treatment.episodes*8760)
    # the other stages keep one R for every algorithm
    for stage in ('hpo_screen', 'hpo', 'confirm', 'sensitivity'):
        assert len({t.episodes for t in dag.treatments if t.stage == stage}) == 1, stage
    budget = dag.budget()["pilot"]
    assert budget['episodes'] == 9*6


def test_episodes_by_algorithm_still_reaches_every_pilot_attempt(tmp_path):
    """SPEC-015 D-M3-56: the pilot key keeps working for a campaign that declares it."""
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['pilot']['episodes_by_algorithm'] = {'HAPPO': 4}
    path = REPO/'configs'/'experiments'/f'_tmp_d_m3_56_ok_{tmp_path.name}.yaml'
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding='utf-8')
    try:
        dag = fc.build_dag(fc.load_campaign_config(path, REPO), REPO)
    finally:
        path.unlink()
    episodes = {(t.algorithm, t.episodes) for t in dag.treatments if t.stage == 'pilot'}
    assert episodes == {('HAPPO', 4), ('MATD3', 6), ('MAAC', 6)}


@pytest.mark.parametrize('stage, value, message', [
    ('hpo', {'HAPPO': 6}, 'only the pilot'), ('pilot', {'EXTRA_MADRL': 6}, 'not an algorithm'),
    ('pilot', {'HAPPO': 0}, 'positive integer'), ('pilot', {'HAPPO': True}, 'positive integer'),
    ('pilot', {}, 'must map')])
def test_episodes_by_algorithm_is_refused_outside_the_pilot_or_malformed(tmp_path, stage, value, message):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['pilot'].pop('episodes_by_algorithm', None)
    payload['stages'][stage]['episodes_by_algorithm'] = value
    path = REPO/'configs'/'experiments'/f'_tmp_d_m3_56_{tmp_path.name}.yaml'
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding='utf-8')
    try:
        with pytest.raises(ValueError, match=message):
            fc.load_campaign_config(path, REPO)
    finally:
        path.unlink()


@pytest.fixture
def scratch():
    # Campaign inputs must resolve inside the project (integrity._relative).
    from tests.fresh_training.factories import repo_scratch
    with repo_scratch('pilotgate_') as owned:
        yield owned


def _config(folder, **pilot):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['pilot'].update(pilot)
    path = folder/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding='utf-8')
    return path


@pytest.mark.parametrize('pilot, reason', [({'seeds': [901]}, 'pilot_seeds_below_2'),
                                           ({'seeds': [901, 902], 'episodes': 1}, 'pilot_training_episodes_below_2')])
def test_prepare_refuses_a_pilot_that_cannot_decide(tmp_path, scratch, pilot, reason):
    with pytest.raises(ValueError, match=reason):
        fc.prepare_campaign(_config(scratch, **pilot), REPO, artifact_root=tmp_path/'campaign')
    assert not (tmp_path/'campaign').exists()


# --- M1: noise, t threshold, relative floor ----------------------------------------------------------------------

def test_every_algorithm_learning_on_every_unit_passes(monkeypatch, tmp_path):
    gate = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path))
    assert gate['passed'] is True
    for name in ALGORITHMS:
        row = gate['algorithms'][name]
        assert sorted(row['units']) == [f'E1/seed_{s}' for s in SEEDS]       # (scenario, seed), none overwritten
        assert row['degrees_of_freedom'] == 2*2 and row['t_quantile'] == pytest.approx(2.1318, abs=1e-4)
        assert row['seed_tolerance'] == pytest.approx(max(row['t_quantile']*row['episode_noise'],
                                                          0.01*2.0))
        assert row['passed'] is True


def test_identical_seeds_have_no_noise_estimate_and_fail(monkeypatch, tmp_path):
    same = {(a, s): LEARNS[901] for a in ALGORITHMS for s in SEEDS}
    gate = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, same))
    assert gate['passed'] is False and 'episode_noise_zero' in gate['algorithms']['HAPPO']['reasons']


def test_a_tiny_trend_below_the_scale_floor_does_not_pass(monkeypatch, tmp_path):
    # Almost noiseless, but +0.004 over the pilot: below 1 % of |no-control reward| (0.02).
    tiny = {(a, s): [-1.300 + d, -1.298 - d, -1.296 + d] for a in ALGORITHMS for s, d in zip(SEEDS, (0, 1e-5, 2e-5))}
    row = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, tiny))['algorithms']['HAPPO']
    assert 0 < row['mean_improvement'] < row['scale_floor'] == pytest.approx(0.02)
    assert row['trend_passed'] is False and row['passed'] is False


def test_an_improvement_within_the_noise_does_not_pass(monkeypatch, tmp_path):
    noisy = {(a, s): v for a in ALGORITHMS for s, v in
             zip(SEEDS, ([-1.30, -1.10, -1.20], [-1.30, -1.50, -1.20], [-1.30, -1.12, -1.20]))}
    row = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, noisy))['algorithms']['HAPPO']
    assert row['mean_improvement'] > 0 and row['mean_improvement'] < row['mean_tolerance']
    assert row['passed'] is False


def test_one_flat_unit_is_outvoted_but_two_are_not(monkeypatch, tmp_path):
    one = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, {('MAAC', 903): [-1.29, -1.30, -1.29]}))
    assert one['algorithms']['MAAC']['trend_passed'] is True
    two = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, {('MAAC', 902): [-1.31, -1.32, -1.31],
                                                                        ('MAAC', 903): [-1.29, -1.30, -1.29]}))
    assert two['algorithms']['MAAC']['passed'] is False and two['passed'] is False


def test_two_scenarios_sharing_a_seed_are_two_units(monkeypatch, tmp_path):
    attempts = synthetic_attempts(tmp_path, scenarios=('E1', 'E2'), seeds=(901, 902))
    row = gate_on(monkeypatch, tmp_path, attempts)['algorithms']['HAPPO']
    assert sorted(row['units']) == ['E1/seed_901', 'E1/seed_902', 'E2/seed_901', 'E2/seed_902']


# --- A2: phases, evaluations and episode count --------------------------------------------------------------------

def test_the_warmup_is_excluded_by_its_phase(monkeypatch, tmp_path):
    # MATD3's random warm-up starts high (-5 is replaced by better values) and must not count as learning.
    rows = {('MATD3', s): [dict(r, reward_terms_mean={'total': 0.0}) if r['training_phase'] == 'warmup' else r
                           for r in _kpis(LEARNS[s], 3)] for s in SEEDS}
    row = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, rows=rows))['algorithms']['MATD3']
    assert row['units']['E1/seed_901']['train_rewards'] == LEARNS[901] and row['passed'] is True


def test_rows_without_a_training_phase_fail_closed(monkeypatch, tmp_path):
    bare = {('HAPPO', s): [{k: v for k, v in r.items() if k != 'training_phase'} for r in _kpis(LEARNS[s])]
            for s in SEEDS}
    row = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, rows=bare))['algorithms']['HAPPO']
    assert row['passed'] is False and any('episode_training_phase_missing' in r for r in row['reasons'])


def test_an_episode_count_off_the_plan_fails_closed(monkeypatch, tmp_path):
    # MATD3 without its 3 declared warm-up episodes, HAPPO with one extra training episode.
    rows = {('MATD3', s): _kpis(LEARNS[s]) for s in SEEDS}
    rows.update({('HAPPO', s): _kpis(LEARNS[s] + [-1.0]) for s in SEEDS})
    gate = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, rows=rows))
    for name in ('MATD3', 'HAPPO'):
        assert gate['algorithms'][name]['passed'] is False
        assert any('episode_count_mismatch' in r for r in gate['algorithms'][name]['reasons'])
    assert gate['algorithms']['MAAC']['passed'] is True


def test_internal_evaluation_episodes_are_excluded(monkeypatch, tmp_path):
    rows = {('HAPPO', s): _kpis(LEARNS[s], evaluation=[5.0, 5.0]) for s in SEEDS}
    row = gate_on(monkeypatch, tmp_path, synthetic_attempts(tmp_path, rows=rows))['algorithms']['HAPPO']
    assert row['units']['E1/seed_901']['train_rewards'] == LEARNS[901] and row['passed'] is True


# --- M2: deterministic evaluation of the final checkpoint (recorded, not decisive since D-M3-55) ------------------

def test_the_control_uses_the_final_evaluation_not_the_last_training_episode(monkeypatch, tmp_path):
    attempts = synthetic_attempts(tmp_path)
    # Training ends at ~-1.1 (above -2.0), but the deterministic evaluation of the final checkpoint is worse.
    gate = gate_on(monkeypatch, tmp_path, attempts, evaluation=evaluation_for(attempts, value=-2.5))
    row = gate['algorithms']['HAPPO']
    assert row['trend_passed'] is True and row['control_passed'] is False
    assert row['every_unit_beats_no_control'] is False and row['majority_beats_no_control'] is False
    # SPEC-015 D-M3-55 (owner 2026-12-08): the trend decides; the control is recorded for the reader.
    assert pg.CONTROL_DECIDES_PILOT is False and row['control_decides'] is False and gate['control_decides'] is False
    assert row['passed'] is True and gate['passed'] is True and 'recorded, not decisive' in gate['rule']


def test_every_unit_must_beat_the_reference_and_both_counts_are_recorded(monkeypatch, tmp_path):
    attempts = synthetic_attempts(tmp_path)
    worse = {key: -2.1 for key in attempts if key[2] == 903}           # one unit of each algorithm below -2.0
    row = gate_on(monkeypatch, tmp_path, attempts, evaluation=evaluation_for(attempts, -1.0, worse))
    happo = row['algorithms']['HAPPO']
    assert happo['mean_beats_no_control_by_margin'] is True and happo['majority_beats_no_control'] is True
    assert happo['every_unit_beats_no_control'] is False and happo['control_passed'] is False
    assert happo['passed'] is True                                     # D-M3-55: the trend decides


def test_the_mean_must_beat_the_reference_by_the_declared_margin(monkeypatch, tmp_path):
    attempts = synthetic_attempts(tmp_path)
    row = gate_on(monkeypatch, tmp_path, attempts,
                  evaluation=evaluation_for(attempts, -1.99))['algorithms']['HAPPO']   # +0.01 < 0.02
    assert row['every_unit_beats_no_control'] is True and row['mean_beats_no_control_by_margin'] is False
    assert row['control_passed'] is False and row['passed'] is True    # D-M3-55: the trend decides


def test_a_missing_reference_fails_closed_and_a_missing_evaluation_only_leaves_the_control_unknown(monkeypatch,
                                                                                                   tmp_path):
    attempts = synthetic_attempts(tmp_path)
    gate = gate_on(monkeypatch, tmp_path, attempts, reference={'rows': []}, evaluation={'rows': []})
    row = gate['algorithms']['HAPPO']
    assert gate['passed'] is False and 'no_control_reference_unavailable' in row['reasons']   # no scale floor
    assert row['control_reasons'] == ['final_evaluation_unavailable']
    gate = gate_on(monkeypatch, tmp_path, attempts, evaluation={'rows': []})
    row = gate['algorithms']['HAPPO']
    assert row['passed'] is True and row['control_passed'] is False and row['reasons'] == []
    assert row['control_reasons'] == ['final_evaluation_unavailable']


def test_the_factura_v26_pilot_passes_maac_and_matd3_and_stops_on_happo(monkeypatch, tmp_path):
    """SPEC-015 D-M3-55: the recorded factura_v26 pilot under the new rule (training means per seed, 2026-12-07)."""
    series = {('HAPPO', 901): [-0.54184, -0.52856, -0.52657], ('HAPPO', 902): [-0.54575, -0.54454, -0.54188],
              ('HAPPO', 903): [-0.55448, -0.55728, -0.55297],
              ('MATD3', 901): [-0.51300, -0.48631, -0.47343], ('MATD3', 902): [-0.51813, -0.48400, -0.48326],
              ('MATD3', 903): [-0.51786, -0.49112, -0.47691],
              ('MAAC', 901): [-0.53205, -0.48749, -0.47977], ('MAAC', 902): [-0.53939, -0.49555, -0.47718],
              ('MAAC', 903): [-0.53211, -0.49468, -0.48356]}
    attempts = synthetic_attempts(tmp_path, series)
    evaluations = {('HAPPO', 'E1', 901): -0.51006, ('HAPPO', 'E1', 902): -0.51888, ('HAPPO', 'E1', 903): -0.54587,
                   ('MATD3', 'E1', 901): -0.46336, ('MATD3', 'E1', 902): -0.48316, ('MATD3', 'E1', 903): -0.48267,
                   ('MAAC', 'E1', 901): -0.46372, ('MAAC', 'E1', 902): -0.44886, ('MAAC', 'E1', 903): -0.46945}
    gate = gate_on(monkeypatch, tmp_path, attempts, reference=reference_for(attempts, -0.431637),
                   evaluation=evaluation_for(attempts, -1.0, evaluations))
    rows = gate['algorithms']
    assert rows['MAAC']['passed'] is True and rows['MATD3']['passed'] is True
    assert all(rows[a]['control_passed'] is False for a in ALGORITHMS)           # none beats the reference yet
    assert rows['HAPPO']['trend_passed'] is False and rows['HAPPO']['learning_units'] == 1
    assert gate['passed'] is False                                               # every algorithm must learn


# --- M3 and the CLI: a real campaign, its trusted pilot and the binding ---------------------------------------------

def _learner(treatment, attempt_root):
    from tests.fresh_training.test_campaign_contract import _learned
    algorithm, seed, episodes = treatment['algorithm'], int(treatment['seed']), int(treatment['episodes'])
    # SPEC-015 D-M3-56: HAPPO plans 6 pilot episodes; the series keeps the trend and the seed noise of LEARNS.
    totals = LEARNS[seed] if episodes == 3 else [LEARNS[seed][0] + 0.1*i + 0.01*((seed + i) % 2)
                                                  for i in range(episodes)]
    kpis = _kpis(totals, WARMUP.get(algorithm, 0))
    return _learned(treatment, attempt_root, supervision={'constraint_dominance_ratio': 0.2,
                                                          'saturation_fraction': 0.0, 'episode_kpis': kpis})


@pytest.fixture
def pilot_campaign(tmp_path, scratch, monkeypatch):
    config = _config(scratch, seeds=list(SEEDS))
    monkeypatch.setattr(cli, '_artifact_root', lambda root, cfg: tmp_path/'campaign')
    monkeypatch.setattr(cli, '_measured_resources', lambda: {'ram_gib': 100.0, 'vram_gib': 100.0, 'cpu_count': 64})
    fc.prepare_campaign(config, REPO, artifact_root=tmp_path/'campaign')
    artifacts = tmp_path/'campaign'
    result = fc.run_stage(artifacts/'campaign_manifest.json', 'pilot', _learner, REPO, authorized=True)
    assert result['status'] == 'training_complete'
    return config, artifacts


def _decide(artifacts, evaluation_value=-1.0):
    manifest = json.loads((artifacts/'campaign_manifest.json').read_text(encoding='utf-8'))
    attempts, refused = pg.pilot_attempts(artifacts, manifest)
    assert not refused and len(attempts) == len(ALGORITHMS)*len(SEEDS)
    gate = pg.pilot_learning_gate(artifacts, ALGORITHMS, warmup=WARMUP, manifest=manifest,
                                  reference=reference_for(attempts),
                                  evaluation=evaluation_for(attempts, evaluation_value))
    pg.write_pilot_gate(artifacts, gate)
    return manifest, gate


def test_the_gate_binds_the_campaign_and_the_trusted_attempts(pilot_campaign):
    _, artifacts = pilot_campaign
    manifest, gate = _decide(artifacts)
    assert gate['passed'] is True and gate['campaign_id'] == manifest['campaign_id']
    assert gate['spec_hash'] == manifest['spec_hash'] and len(gate['attempts']) == 9
    assert all(row['completion_sha256'] and row['learning_evidence_sha256'] for row in gate['attempts'])
    assert pg.verify_pilot_gate(artifacts, manifest) == (True, None)
    assert pg.verify_pilot_gate(artifacts, dict(manifest, spec_hash='x'))[0] is False
    completion = artifacts/gate['attempts'][0]['path']/'completion.json'
    completion.write_text(completion.read_text(encoding='utf-8') + '\n', encoding='utf-8')
    passed, reason = pg.verify_pilot_gate(artifacts, manifest)
    assert passed is False and 'changed' in reason


def test_a_decided_gate_that_did_not_pass_is_informative_d_m3_67(pilot_campaign, monkeypatch):
    # SPEC-015 D-M3-67 (owner 2026-12-08): six pilot episodes are too early to judge learning; a decided, bound gate
    # that did not pass still admits the tuning stages, a missing gate never does.
    _, artifacts = pilot_campaign
    manifest, gate = _decide(artifacts)
    pg.write_pilot_gate(artifacts, dict(gate, passed=False))
    assert pg.PILOT_GATE_BLOCKS is False
    assert pg.verify_pilot_gate(artifacts, manifest) == (True, None)
    monkeypatch.setattr(pg, 'PILOT_GATE_BLOCKS', True)                     # the former blocking rule
    assert pg.verify_pilot_gate(artifacts, manifest)[0] is False
    monkeypatch.setattr(pg, 'PILOT_GATE_BLOCKS', False)
    (artifacts/'stages'/pg.PILOT_GATE_FILE).unlink()
    passed, reason = pg.verify_pilot_gate(artifacts, manifest)
    assert passed is False and 'missing' in reason


def test_run_stage_refuses_the_screen_without_a_bound_gate(pilot_campaign):
    _, artifacts = pilot_campaign
    with pytest.raises(PermissionError, match='needs a finished pilot'):
        fc.run_stage(artifacts/'campaign_manifest.json', 'hpo_screen', _learner, REPO, authorized=True)
    # A hand-written {"passed": true} binds nothing.
    (artifacts/'stages/pilot_learning_gate.json').write_text(json.dumps({'passed': True}), encoding='utf-8')
    with pytest.raises(PermissionError, match='another campaign identity'):
        fc.run_stage(artifacts/'campaign_manifest.json', 'hpo_screen', _learner, REPO, authorized=True)


@pytest.mark.parametrize('stage', ['hpo_screen', 'hpo'])
def test_the_tuning_stages_refuse_without_a_bound_pilot_gate(pilot_campaign, monkeypatch, capsys, stage):
    config, artifacts = pilot_campaign
    monkeypatch.setattr(cli.fc, 'run_stage', lambda *a, **k: pytest.fail('the stage ran without the pilot gate'))
    argv = ['--config', str(config), '--stage', stage, '--execute', '--owner-authorized', 'test 2026-12-04']
    for content in (None, json.dumps({'passed': False}), '{"passed": tr', json.dumps({'passed': True})):
        if content is not None:
            (artifacts/'stages/pilot_learning_gate.json').write_text(content, encoding='utf-8')
        assert cli.main(argv) == 3
        report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert report['status'] == 'pilot_gate_not_passed' and report['stage'] == stage
        assert 'relaunching reuses the same attempts' in report['action']


def test_a_bound_passed_gate_lets_the_screen_run(pilot_campaign, monkeypatch, capsys):
    config, artifacts = pilot_campaign
    _decide(artifacts)
    result = {'stage': 'hpo_screen', 'planned_treatments': 1, 'completed_treatments': 1, 'settled_treatments': 0,
              'failed_attempts': 0, 'phases': [], 'stopped_at_phase': None, 'status': 'training_complete',
              'budget_sha256': None}
    monkeypatch.setattr(cli.fc, 'run_stage', lambda *a, **k: result)
    argv = ['--config', str(config), '--stage', 'hpo_screen', '--execute', '--owner-authorized', 'test 2026-12-04']
    assert cli.main(argv) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report['status'] == 'training_complete' and report['artifacts'] == str(artifacts)


@pytest.mark.parametrize('error', [BrokenProcessPool('worker died'), OSError('drive'), ValueError('bad'),
                                   KeyError('x'), PermissionError('refused')])
def test_a_promotion_error_is_a_refusal_with_its_reason(pilot_campaign, monkeypatch, capsys, error):
    import uc3m.application.pipeline as pipeline
    config, artifacts = pilot_campaign
    _decide(artifacts)
    seen = {}

    def promote(*args, workers, **kwargs):
        seen['workers'] = workers
        raise error
    monkeypatch.setattr(pipeline, 'promote_hpo', promote)
    monkeypatch.setattr(cli.fc, 'run_stage', lambda *a, **k: pytest.fail('hpo ran without a promotion'))
    argv = ['--config', str(config), '--stage', 'hpo', '--execute', '--owner-authorized', 'test 2026-12-04']
    assert cli.main(argv) == 2
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report['status'] == 'promotion_refused' and type(error).__name__ in report['reason']
    from uc3m.application.training.phases import RAM_FLOOR_GIB
    reserve = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))['resource_authorization']['system_ram_reserve_gib']
    assert seen['workers'] == int((100.0 - reserve)//RAM_FLOOR_GIB) < 64


def test_the_evaluations_are_computed_once_and_reused_only_for_the_same_inputs(pilot_campaign):
    _, artifacts = pilot_campaign
    calls = []

    def run(root, request):
        calls.append((request['policy'], request['scenario'], request['seed'], request['steps']))
        return {'reward_mean': -2.0 if request['policy'] == 'no_control' else -1.0, 'steps_taken': request['steps'],
                'agents': 14, 'split': 'train_2023', 'deterministic': True}
    reference, evaluation = pg.ensure_pilot_evaluations(artifacts, REPO, run=run)
    references = sorted(c[1:3] for c in calls if c[0] == 'no_control')
    assert references == [('E1', s) for s in SEEDS]                             # once per unit, not per algorithm
    assert len([c for c in calls if c[0] == 'final_checkpoint']) == 9
    assert all(row['schema_sha256'] for row in reference['rows'])
    calls.clear()
    pg.ensure_pilot_evaluations(artifacts, REPO, run=run)
    assert calls == []                                                           # reused: same inputs
    # A recorded reference of another horizon is not reused.
    path = artifacts/'stages'/pg.NO_CONTROL_REFERENCE_FILE
    record = json.loads(path.read_text(encoding='utf-8'))
    record['rows'][0]['steps'] = 24
    path.write_text(json.dumps(record), encoding='utf-8')
    pg.ensure_pilot_evaluations(artifacts, REPO, run=run)
    assert [c[0] for c in calls] == ['no_control']


def _fake_value(request):
    return {'reward_mean': -2.0 if request['policy'] == 'no_control' else -1.0 - request['seed']/1e4,
            'steps_taken': request['steps'], 'agents': 14, 'split': 'train_2023', 'deterministic': True,
            'reward_terms_mean': {'flex': -1.5, 'comfort': -0.5}, 'kpis': {'grid_import': 1.0},
            'normalizer_sha256': 'n', 'split_sha256': 's', 'unrecorded': 'dropped'}


def test_the_rows_keep_the_terms_the_kpis_and_the_provenance(pilot_campaign):
    """SPEC-015 D-M3-58: each reference and evaluation row keeps the reward per term, the KPIs and the hashes."""
    _, artifacts = pilot_campaign
    pg.ensure_pilot_evaluations(artifacts, REPO, run=lambda root, request: _fake_value(request), workers=4)
    for name in (pg.NO_CONTROL_REFERENCE_FILE, pg.FINAL_EVALUATION_FILE):
        for row in json.loads((artifacts/'stages'/name).read_text(encoding='utf-8'))['rows']:
            assert row['reward_terms_mean'] == {'flex': -1.5, 'comfort': -0.5} and row['kpis'] == {'grid_import': 1.0}
            assert row['normalizer_sha256'] == 'n' and row['split_sha256'] == 's' and 'unrecorded' not in row
    manifest = json.loads((artifacts/'campaign_manifest.json').read_text(encoding='utf-8'))
    gate = pg.pilot_learning_gate(artifacts, ALGORITHMS, warmup=WARMUP, manifest=manifest)
    unit = gate['algorithms']['MAAC']['units']['E1/seed_901']
    assert unit['no_control_terms'] == unit['final_evaluation_terms'] == {'flex': -1.5, 'comfort': -0.5}


def test_the_evaluations_run_in_parallel_with_the_same_rows_as_one_at_a_time(pilot_campaign, tmp_path):
    """SPEC-015 D-M3-54: the 3 references and 9 evaluations run at once; the files equal the serial ones."""
    import shutil
    import threading
    _, artifacts = pilot_campaign
    serial = tmp_path/'serial'
    shutil.copytree(artifacts, serial)
    serial_calls = []

    def run_serial(root, request):
        serial_calls.append(request['policy'])
        return _fake_value(request)
    pg.ensure_pilot_evaluations(serial, REPO, run=run_serial, workers=1)
    # Every one of the 12 children must be running at the same time to cross the barrier.
    barrier = threading.Barrier(12, timeout=30)
    lock, live, peak, calls = threading.Lock(), [0], [0], []

    def run_parallel(root, request):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
            calls.append((request['policy'], request['seed'], request.get('attempt_root')))
        barrier.wait()
        with lock:
            live[0] -= 1
        return _fake_value(request)
    pg.ensure_pilot_evaluations(artifacts, REPO, run=run_parallel, workers=12)
    assert peak[0] == 12 and len(calls) == 12 and len(set(calls)) == 12          # each value launched once
    assert sorted(c[0] for c in calls) == sorted(serial_calls)
    for name in (pg.NO_CONTROL_REFERENCE_FILE, pg.FINAL_EVALUATION_FILE):
        parallel_rows = json.loads((artifacts/'stages'/name).read_text(encoding='utf-8'))
        serial_rows = json.loads((serial/'stages'/name).read_text(encoding='utf-8'))
        for rows in (parallel_rows, serial_rows):
            for row in rows['rows']:
                for key in ('path', 'schema_path'):
                    row.pop(key, None)
                row.pop('learning_evidence_sha256', None)
        assert parallel_rows == serial_rows                                       # same rows, same order


def test_a_failed_evaluation_keeps_the_finished_rows_and_launches_nothing_new(pilot_campaign):
    """SPEC-015 D-M3-54: a child that fails stops new launches; the rows already computed stay on disk."""
    import threading
    _, artifacts = pilot_campaign
    started, finished, lock = [], [], threading.Lock()

    def run(root, request):
        with lock:
            started.append(request['policy'])
            fail = request['policy'] == 'final_checkpoint' and len(started) >= 5
        if fail:
            raise ValueError('pilot final_checkpoint evaluation failed (exit 1)')
        with lock:
            finished.append(request['policy'])
        return _fake_value(request)
    with pytest.raises(ValueError, match='exit 1'):
        pg.ensure_pilot_evaluations(artifacts, REPO, run=run, workers=2)
    assert len(started) <= 6                                                     # the queue stopped
    reference = json.loads((artifacts/'stages'/pg.NO_CONTROL_REFERENCE_FILE).read_text(encoding='utf-8'))
    evaluation = json.loads((artifacts/'stages'/pg.FINAL_EVALUATION_FILE).read_text(encoding='utf-8'))
    assert len(reference['rows']) == 3                                           # references were first
    assert len(evaluation['rows']) == finished.count('final_checkpoint') >= 1    # finished ones are kept
    calls = []

    def again(root, request):
        calls.append(request['policy'])
        return _fake_value(request)
    pg.ensure_pilot_evaluations(artifacts, REPO, run=again, workers=2)
    assert 'no_control' not in calls and len(calls) == 12 - len(finished)       # only the missing ones


def test_the_cli_gives_the_evaluations_the_promotion_workers(monkeypatch):
    """SPEC-015 D-M3-54: the pilot evaluations use the bound of the HPO promotion (CPUs, RAM at RAM_FLOOR_GIB)."""
    from uc3m.application.training.phases import RAM_FLOOR_GIB
    assert cli.promotion_workers({'cpu_count': 24, 'ram_gib': 160.0}) == min(24, int(160//RAM_FLOOR_GIB))
    source = Path(cli.__file__).read_text(encoding='utf-8')
    assert 'ensure_pilot_evaluations(artifacts, root, manifest, run=run_pilot_child, workers=workers,' in source
    # SPEC-018 D-18.29: the workers come from _evaluation_slots; alone it gives the promotion bound, inside the
    # shared pool it holds that many slots (and their RAM) of the pool.
    measured = {'cpu_count': 24, 'ram_gib': 160.0}
    with cli._evaluation_slots(None, ['HAPPO'], measured) as workers:
        assert workers == cli.promotion_workers(measured)


def test_the_pilot_children_run_under_the_process_tree(monkeypatch, tmp_path):
    from uc3m.adapters import process_tree
    seen = {}

    def run_child(command, *, cwd, env, stdout, stderr=None):
        seen['command'] = command
        stdout.write('warning\n{"reward_mean": -1.5, "steps_taken": 4}\n')
        return 0
    monkeypatch.setattr(process_tree, 'run_child', run_child)
    from uc3m.application.training import cli  # SPEC-015 D-M3-47: the composition root launches the child
    value = cli.run_pilot_child(REPO, {'policy': 'final_checkpoint', 'schema_path': 's.json', 'scenario': 'E1',
                                       'seed': 901, 'scenario_catalog': 'c.yaml', 'steps': 4,
                                       'algorithm': 'MAAC', 'attempt_root': str(tmp_path)})
    assert value['reward_mean'] == -1.5
    assert '--attempt-root' in seen['command'] and 'final_checkpoint' in seen['command']


def test_the_frozen_rewards_are_per_agent_and_step(tmp_path):
    from types import SimpleNamespace
    from uc3m.adapters.citylearn.no_control_reward import frozen_reward
    seen = {}

    def run(split_dir, policy, campaign_root, **kwargs):
        seen.update(split=split_dir, root=campaign_root, policy=policy, **kwargs)
        return SimpleNamespace(policy='p', training_updates=0, contract={'agents': ['a', 'b']},
                               reward_terms={'steps': 4, 'totals': {'flex': -4.0, 'cost': -2.0, 'ev': -2.0}})
    schema = tmp_path/'dataset/splits/train_2023/schema.json'
    value = frozen_reward(schema, policy='final_checkpoint', scenario='E1', seed=901, scenario_catalog='c.yaml',
                          steps=4, algorithm='MAAC', attempt_root=tmp_path, run=run, policy_factory=lambda: 'model')
    assert value['reward_mean'] == -8.0/(4*2) and value['deterministic'] is True and seen['policy'] == 'model'
    assert seen['root'] == tmp_path/'dataset' and seen['seed'] == 901 and seen['steps'] == 4
    # SPEC-015 D-M3-58: the same reward split by term per agent and step, the KPIs and the provenance.
    assert value['reward_terms_mean'] == {'flex': -0.5, 'cost': -0.25, 'ev': -0.25}
    assert value['kpis'] == {} and value['normalizer_sha256'] is None

    def reported(*args, **kwargs):
        return SimpleNamespace(policy='p', training_updates=0,
                               contract={'agents': ['a'], 'normalizer_sha256': 'n', 'split_sha256': 's'},
                               citylearn_v3_report={'all_values': {'grid_import': 10.0, 'bad': 'x', 'nan': float('nan')}},
                               reward_terms={'steps': 2, 'totals': {'flex': -1.0}})
    value = frozen_reward(schema, policy='no_control', scenario='E1', seed=901, scenario_catalog='c.yaml', run=reported,
                          policy_factory=lambda: 'model')
    assert value['kpis'] == {'grid_import': 10.0} and value['normalizer_sha256'] == 'n' and value['split_sha256'] == 's'

    def updating(*args, **kwargs):
        return SimpleNamespace(policy='p', training_updates=3, contract={'agents': ['a']},
                               reward_terms={'steps': 1, 'totals': {'x': 1.0}})
    with pytest.raises(ValueError, match='optimizer step'):
        frozen_reward(schema, policy='final_checkpoint', scenario='E1', seed=901, scenario_catalog='c.yaml',
                      algorithm='MAAC', attempt_root=tmp_path, run=updating, policy_factory=lambda: 'model')


# --- unchanged CLI pieces -----------------------------------------------------------------------------------------

def test_the_gate_file_is_written_atomically(tmp_path, monkeypatch):
    from uc3m.application.training import persistence
    written = []
    original = persistence.write_json_atomic
    monkeypatch.setattr(persistence, 'write_json_atomic', lambda path, payload, **kw: written.append(path) or
                        original(path, payload, **kw))
    pg.write_pilot_gate(tmp_path, {'passed': True, 'algorithms': {}})
    assert written == [tmp_path/'stages'/'pilot_learning_gate.json']


def test_promotion_workers_follow_the_declared_ram():
    from uc3m.application.training.phases import RAM_FLOOR_GIB
    assert cli.promotion_workers({'ram_gib': 10.0, 'cpu_count': 64}) == int(10.0 // RAM_FLOOR_GIB)
    assert cli.promotion_workers({'ram_gib': 1.0, 'cpu_count': 64}) == 1
    assert cli.promotion_workers({'ram_gib': None, 'cpu_count': 64}) == 1
    assert cli.promotion_workers({'ram_gib': 400.0, 'cpu_count': 8}) == 8


def test_the_resource_probe_has_a_timeout_and_reads_the_last_json_line(monkeypatch):
    import subprocess
    seen = {}

    class Done:
        returncode = 0
        stdout = '{"ram_gib": 12.5, "vram_gib": null}\nwarning: something printed after\n'
        stderr = ''

    def run(*args, **kwargs):
        seen.update(kwargs)
        return Done()
    monkeypatch.setattr(cli.subprocess, 'run', run)
    assert cli._probe_resources() == {'ram_gib': 12.5, 'vram_gib': None}
    assert seen['timeout'] == cli.PROBE_TIMEOUT_SECONDS == 120

    def hung(*args, **kwargs):
        raise subprocess.TimeoutExpired('probe', 120)
    monkeypatch.setattr(cli.subprocess, 'run', hung)
    probe = cli._probe_resources()
    assert probe['ram_gib'] is None and 'timeout' in probe['torch_import_error']


def test_a_failed_attempt_during_a_cgroup_oom_kill_is_an_interruption(tmp_path):
    from uc3m.application.training.interruption import ChildKilled
    with pytest.raises(ChildKilled) as killed:
        cli.killed_from_outside(1, tmp_path, dmesg=lambda: '', oom_kills=(3, 4))
    assert 'oom_kill' in killed.value.evidence[0]
    cli.killed_from_outside(1, tmp_path, dmesg=lambda: '', oom_kills=(3, 3))
    check = json.loads((tmp_path/cli.EXIT_CHECK).read_text(encoding='utf-8'))
    assert check['dmesg_readable'] is True and check['cgroup_oom_kill'] == [3, 3]

    def unreadable():
        raise PermissionError('restricted')
    cli.killed_from_outside(1, tmp_path, dmesg=unreadable, oom_kills=(None, None))
    check = json.loads((tmp_path/cli.EXIT_CHECK).read_text(encoding='utf-8'))
    assert check['dmesg_readable'] is False


def test_the_cli_learner_defers_the_release_and_exposes_cancellation(tmp_path):
    learner = cli.native_learner(REPO, 'c', tmp_path, artifacts=tmp_path, retaining_stages=['hpo'])
    assert callable(learner.release) and callable(learner.check_cancelled) and callable(learner.wait_cancelled)
    assert '--defer-checkpoint-release' in cli.NATIVE_RELEASE_FLAGS
