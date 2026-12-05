"""Stages train by phases (owner, 2026-11-01); factura_v21 has one phase {HAPPO, MATD3, MAAC} (SPEC-015 D-M3-27).

Inside a phase treatments run in parallel up to a worker limit derived from measured
GPU, RAM and CPU; the next phase starts only when every treatment of the previous one
is training_complete. Phases are declared in the campaign YAML, validated, recorded in
the manifest, and change nothing else: verified attempts are still reused and every
new attempt still starts from episode zero. The behaviour between phases is still the code's
(the campaign has one phase of HAPPO, MATD3 and MAAC); those tests split the three into
{HAPPO, MATD3} then {MAAC} in a synthetic campaign (tests/fresh_training/test_attempt_acceptance.py two_phase_campaign).
"""
import json
import threading
from pathlib import Path

import pytest
import yaml

from tests.fresh_training.factories import configured_pilot
from tests.fresh_training.test_attempt_acceptance import CAMPAIGN_AGENTS, TWO_PHASES, _stage_learner, two_phase_campaign
from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
# SPEC-015 D-M3-26/D-M3-27 (factura_v21): the thesis's three MADRL in one phase.
PHASES = [['HAPPO', 'MATD3', 'MAAC']]
# SPEC-018 D-18.3 and SPEC-015 D-M3-36: the configured pilot trains each algorithm on E1 with the development seeds.
PILOT = configured_pilot(CONFIG)


def _fitted(phase) -> int:
    """The workers the planner gives a phase: its treatments, capped by its CPU, RAM and VRAM bounds."""
    return min(PILOT.treatments, *phase['bounds'].values())
NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']


@pytest.fixture
def two_phase_manifest(tmp_path):
    """A synthetic layout {HAPPO, MATD3} then {MAAC}, prepared in tmp_path/'campaign'."""
    with two_phase_campaign(tmp_path/'campaign') as manifest_path:
        yield manifest_path


@pytest.fixture
def one_seed_manifest(tmp_path):
    """The campaign's one phase with one pilot treatment per algorithm (pool mechanics), in tmp_path/'campaign'."""
    with two_phase_campaign(tmp_path/'campaign', phases=PHASES) as manifest_path:
        yield manifest_path


def _config_copy(tmp_path, phases):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['training_phases'] = phases
    path = tmp_path/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload), encoding='utf-8')
    return path


def test_campaign_config_declares_one_phase():
    config = fc.load_campaign_config(CONFIG, REPO)
    assert [list(p) for p in config['training_phases']] == PHASES
    assert sorted(PHASES[0]) == sorted(config['algorithms'])


# Phases must cover the campaign's algorithms exactly once: a missing or repeated algorithm, an empty phase, no
# phase, or an algorithm outside the campaign are refused.
@pytest.mark.parametrize('phases', [[['HAPPO'], ['MATD3']], [['HAPPO', 'MATD3', 'HAPPO'], ['MAAC']],
                                    [[], ['HAPPO', 'MATD3', 'MAAC']], [],
                                    [['HAPPO', 'QMIX'], ['MATD3', 'MAAC']]])
def test_invalid_phases_are_refused(tmp_path, phases):
    with pytest.raises(ValueError):
        fc.load_campaign_config(_config_copy(tmp_path, phases), REPO)


def _prepared(tmp_path):
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')
    return tmp_path/'campaign/campaign_manifest.json'


def test_manifest_records_the_phases(tmp_path):
    manifest = json.loads(_prepared(tmp_path).read_text(encoding='utf-8'))
    assert manifest['training_phases'] == PHASES


def test_a_two_phase_manifest_records_its_phases(two_phase_manifest):
    manifest = json.loads(two_phase_manifest.read_text(encoding='utf-8'))
    assert manifest['training_phases'] == TWO_PHASES


def test_second_phase_never_starts_after_a_failure(two_phase_manifest):
    # Two phases (synthetic, D-M3-27): the barrier between phases is still the code's.
    manifest_path = two_phase_manifest
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
    called = []

    def learner(treatment, attempt_root):
        called.append(treatment['algorithm'])
        if treatment['algorithm'] == 'MATD3':
            raise RuntimeError('native launcher crashed')
        return good(treatment, attempt_root)

    result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True)
    assert sorted(called) == ['HAPPO', 'MATD3']
    assert result['status'] == 'incomplete' and result['stopped_at_phase'] == 0
    by_algorithm = {t['treatment_id'].split('/')[1]: t for t in result['treatments']}
    assert by_algorithm['happo']['training_complete'] is True
    assert by_algorithm['matd3']['training_complete'] is False
    assert by_algorithm['maac']['attempts'] == []
    assert [p['algorithms'] for p in result['phases']] == [['HAPPO', 'MATD3']]


def test_a_screening_candidate_refused_by_a_scientific_criterion_is_settled_and_the_stage_moves_on(tmp_path,
                                                                                                  monkeypatch):
    # SPEC-015 D-M3-23: a screening treatment whose supervision showed the constraint terms dominating was a
    # failed attempt, so the stage stayed 'incomplete', the CLI exited 1, cell 7.2 stopped the chain and every
    # relaunch trained it again from zero. It is an infeasible candidate: settled once, never trained again,
    # and the stage is done; the evaluation lists it as infeasible and the acceptance re-reads its decision.
    from tests.fresh_training.test_pipeline import synthetic_evaluate
    from uc3m.application import pipeline
    from uc3m.application.training.fresh_acceptance import verify_fresh_acceptance
    manifest_path = _prepared(tmp_path)
    # The screen's own behaviour; its pilot gate (audit M3) is tested in test_wp_back_pilot_gate.py.
    monkeypatch.setattr(fc, 'verify_pilot_gate', lambda artifacts, manifest: (True, None))
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    rows = json.loads((manifest_path.parent/'stages/hpo_screen.json').read_text(encoding='utf-8'))['treatments']
    dominated = next(r['treatment_id'] for r in rows if r['algorithm'] == 'MATD3')
    calls = []

    def learner(treatment, attempt_root):
        calls.append(treatment['treatment_id'])
        def mutate(e):
            if treatment['treatment_id'] == dominated:
                e['supervision'].update(constraint_dominance_ratio=50.0)
        return _stage_learner(algorithm_config, CAMPAIGN_AGENTS, mutate)(treatment, attempt_root)

    result = fc.run_stage(manifest_path, 'hpo_screen', learner, REPO, authorized=True, max_attempts=2,
                          workers=[4])
    assert calls.count(dominated) == 1
    assert result['status'] == 'training_settled' and result['settled_treatments'] == 1
    assert result['completed_treatments'] == len(rows) - 1
    calls.clear()
    again = fc.run_stage(manifest_path, 'hpo_screen', learner, REPO, authorized=True, max_attempts=2, workers=[4])
    assert calls == [] and again['status'] == 'training_settled'
    evaluated = pipeline.evaluate_stage(manifest_path, project_root=REPO, stage='hpo_screen',
                                        split='validation_2024', evaluate=synthetic_evaluate, workers=1)
    assert evaluated['failed'] == [] and evaluated['infeasible'] == [dominated]
    reasons = verify_fresh_acceptance(manifest_path).reasons
    assert not [r for r in reasons if r.endswith(':hpo_screen')]


def test_outside_the_tuning_stages_a_scientific_refusal_is_retried_not_settled(tmp_path):
    manifest_path = _prepared(tmp_path)
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    calls = []

    def learner(treatment, attempt_root):
        calls.append(treatment['algorithm'])
        def mutate(e):
            if treatment['algorithm'] == 'MATD3':
                e['supervision'].update(constraint_dominance_ratio=50.0)
        return _stage_learner(algorithm_config, CAMPAIGN_AGENTS, mutate)(treatment, attempt_root)

    result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True, max_attempts=2, workers=[2])
    assert calls.count('MATD3') == 2*len(PILOT.seeds)          # each MATD3 treatment retried once
    assert result['status'] == 'incomplete' and result['settled_treatments'] == 0


def test_treatments_of_a_phase_run_in_parallel_with_unique_attempts(tmp_path):
    manifest_path = _prepared(tmp_path)
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
    barrier = threading.Barrier(3, timeout=30)

    def learner(treatment, attempt_root):
        barrier.wait()  # three treatments of the phase are inside the learner at once (D-M3-27)
        return good(treatment, attempt_root)

    result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True, workers=[3])
    assert result['status'] == 'training_complete' and result['completed_treatments'] == PILOT.treatments
    roots = [t['attempts'][0]['path'] for t in result['treatments']]
    assert len(set(roots)) == PILOT.treatments
    assert [p['workers'] for p in result['phases']] == [3]
    registry = json.loads((manifest_path.parent/'treatments.json').read_text(encoding='utf-8'))
    assert len(registry['treatments']) == PILOT.treatments


def test_no_worker_fits_means_no_training(tmp_path):
    manifest_path = _prepared(tmp_path)
    called = []
    result = fc.run_stage(manifest_path, 'pilot', lambda t, r: called.append(t), REPO, authorized=True,
                          workers=[0])
    assert called == [] and result['status'] == 'insufficient_resources'
    assert result['completed_treatments'] == 0


def test_prepare_prints_the_plan_per_phase(tmp_path, monkeypatch, capsys):
    from uc3m.application.training import cli
    monkeypatch.setattr(cli, '_artifact_root', lambda root, cfg: tmp_path/'campaign')
    monkeypatch.setattr(cli, '_measured_resources', lambda: {'ram_gib': 100.0, 'vram_gib': 100.0, 'cpu_count': 8})
    assert cli.main(['--config', str(CONFIG), '--stage', 'prepare']) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    plan = report['phase_plan']
    pilot = plan['pilot']
    assert [p['algorithms'] for p in pilot] == PHASES
    assert [p['treatments'] for p in pilot] == [PILOT.treatments]
    # Owner 2026-11-29: each attempt reserves its own requirement. SPEC-015 D-M3-27 (factura_v21): the measured
    # peak x 1.10 of the factura_v20 pilot (HAPPO 4 / 1, MATD3 10 / 1, MAAC 5 / 4 GiB of RAM / VRAM); the three
    # fit together on 100 / 100 GiB (all the treatments the CPU bound allows).
    assert [p['workers'] for p in pilot] == [_fitted(pilot[0])] and pilot[0]['workers'] >= len(PHASES[0])
    for name in PHASES[0]:
        declared = NATIVE[name]['runtime_requirements']
        reserved = pilot[0]['reservations'][name]
        assert (reserved['ram_gib'], reserved['vram_gib']) == (declared['min_ram_gib'], declared['min_vram_gib'])
        assert reserved['cpu_count'] >= 1
    assert pilot[0]['capacity']['vram_gib'] == 100.0
    assert pilot[0]['episode_time_steps'] == 8760
    confirm = plan['confirm']
    assert [p['treatments'] for p in confirm] == [108]     # 3 algorithms x 3 scenarios x 12 confirmatory seeds
    assert confirm[0]['workers'] >= 1 and 'bounds' in confirm[0] and 'reasons' in confirm[0]
    assert report['measured_resources']['cpu_count'] == 8


def test_pilot_on_an_80_gb_gpu_trains_the_three_algorithms_together(tmp_path, monkeypatch, capsys):
    # A100 80 GB exposes ~74.5 GiB. SPEC-015 D-M3-27: the three pilots of factura_v21 train at once in one phase.
    from uc3m.application.training import cli
    monkeypatch.setattr(cli, '_artifact_root', lambda root, cfg: tmp_path/'campaign')
    monkeypatch.setattr(cli, '_measured_resources', lambda: {'ram_gib': 83.0, 'vram_gib': 74.5, 'cpu_count': 12})
    assert cli.main(['--config', str(CONFIG), '--stage', 'prepare']) == 0
    pilot = json.loads(capsys.readouterr().out.strip().splitlines()[-1])['phase_plan']['pilot']
    from uc3m.application.training.phases import device_vram
    assert len(pilot) == 1 and pilot[0]['reasons'] == [] and pilot[0]['workers'] == _fitted(pilot[0])
    assert pilot[0]['workers'] >= len(PHASES[0])
    reserved = pilot[0]['reservations']
    assert sum(device_vram(reserved[name]['vram_gib']) for name in PHASES[0]) <= 74.5


def test_a_gpu_below_the_heaviest_vram_requirement_refuses_the_phase_with_its_reason(tmp_path, monkeypatch, capsys):
    # factura_v21: MAAC has the largest VRAM requirement of the campaign (4 GiB, D-M3-27) plus its CUDA context;
    # a device below it refuses the phase with MAAC's reason instead of training it out of memory.
    from uc3m.application.training import cli
    from uc3m.application.training.phases import device_vram
    heaviest = max(PHASES[0], key=lambda name: NATIVE[name]['runtime_requirements']['min_vram_gib'])
    assert heaviest == 'MAAC'
    short = device_vram(NATIVE[heaviest]['runtime_requirements']['min_vram_gib']) - 0.5
    monkeypatch.setattr(cli, '_artifact_root', lambda root, cfg: tmp_path/'campaign')
    monkeypatch.setattr(cli, '_measured_resources', lambda: {'ram_gib': 83.0, 'vram_gib': short, 'cpu_count': 12})
    assert cli.main(['--config', str(CONFIG), '--stage', 'prepare']) == 0
    pilot = json.loads(capsys.readouterr().out.strip().splitlines()[-1])['phase_plan']['pilot']
    assert pilot[0]['workers'] == 0 and 'insufficient_resources:MAAC:vram' in pilot[0]['reasons']


# --- Phase budget: buffers sized to the parallel share, frozen per stage ------------------------------

# The native value is the configured one (MAAC's author 1e6 since SPEC-015 D-M3-5): a frozen budget
# whose native differs from the configuration is refused as phase_buffer_mismatch.
MAAC_NATIVE = int(yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
                  ['algorithms']['MAAC']['fixed']['buffer_length'])
# MATD3's native replay is the configured total of 5 episodes per policy (613200 = 5 x 8760 x 14 since D-V6-62);
# its floor is one episode per policy. The RAM costs are synthetic (iquitos_v1 figures), only the rule is tested.
MATD3_NATIVE = int(NATIVE['MATD3']['fixed']['buffer_size'])
MATD3_FLOOR = MATD3_NATIVE//5
MAAC_RULE = {'MAAC': {'key': 'buffer_length', 'flag': '--buffer-length', 'native': MAAC_NATIVE,
                      'ram_gib_per_unit': 2.2/43800, 'base_ram_gib': 5.8, 'min_value': 8760},
             'MATD3': {'key': 'buffer_size', 'flag': '--buffer-size', 'native': MATD3_NATIVE,
                       'ram_gib_per_unit': 35.8/744600, 'base_ram_gib': 4.2, 'min_value': MATD3_FLOOR}}


def _stage_budget(tmp_path, monkeypatch, measured, rules=MAAC_RULE):
    from uc3m.application.training import cli
    manifest_path = _prepared(tmp_path)
    config = fc.load_campaign_config(CONFIG, REPO)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    return cli, manifest_path, cli._stage_budget(manifest, manifest_path.parent, config, measured, 'pilot',
                                                 buffer_rules=rules)


def test_first_execute_freezes_buffers_and_records_adjustments(tmp_path, monkeypatch):
    # 26 GiB hold the phase with MATD3 at a share of the RAM; its replay shrinks from its native size to what the
    # share holds, never below one episode per policy, and the reduction is recorded. 6 GiB refuse the phase
    # with the figures (MATD3's floor alone is above them).
    cli, manifest_path, budget = _stage_budget(tmp_path, monkeypatch,
                                               {'ram_gib': 26.0, 'vram_gib': 100.0, 'cpu_count': 8})
    frozen = json.loads((manifest_path.parent/'stages/pilot_budget.json').read_text(encoding='utf-8'))
    matd3 = frozen['buffers']['MATD3']
    assert matd3['native'] == MATD3_NATIVE and MATD3_FLOOR <= matd3['effective'] < MATD3_NATIVE
    assert matd3['reduced'] is True
    assert {'algorithm': 'MATD3', 'key': 'buffer_size', 'native': MATD3_NATIVE,
            'effective': matd3['effective']} in budget['adjustments']
    assert len(budget['phases']) == 1 and budget['phases'][0]['workers'] == _fitted(budget['phases'][0])
    assert budget['phases'][0]['workers'] >= len(PHASES[0])
    _, _, tight = _stage_budget(tmp_path/'tight', monkeypatch, {'ram_gib': 6.0, 'vram_gib': 100.0, 'cpu_count': 8})
    assert tight['phases'][0]['workers'] == 0
    assert any(r.startswith('insufficient_resources') for r in tight['phases'][0]['reasons'])
    assert 'HAPPO' not in frozen['buffers']
    execution = budget['execution']['MATD3']
    assert execution['torch_threads'] >= 1 and 0 < execution['cuda_memory_fraction'] <= 1
    assert execution['worker_ram_gib'] > 0


def test_relaunch_keeps_frozen_buffers_and_only_refits_workers(tmp_path, monkeypatch):
    cli, manifest_path, first = _stage_budget(tmp_path, monkeypatch,
                                              {'ram_gib': 20.0, 'vram_gib': 100.0, 'cpu_count': 8})
    frozen = json.loads((manifest_path.parent/'stages/pilot_budget.json').read_text(encoding='utf-8'))
    config = fc.load_campaign_config(CONFIG, REPO)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    more = cli._stage_budget(manifest, manifest_path.parent, config,
                             {'ram_gib': 400.0, 'vram_gib': 100.0, 'cpu_count': 8}, 'pilot', buffer_rules=MAAC_RULE)
    assert more['buffers']['MATD3']['effective'] == frozen['buffers']['MATD3']['effective']  # never regrown
    tight = cli._stage_budget(manifest, manifest_path.parent, config,
                              {'ram_gib': 6.0, 'vram_gib': 100.0, 'cpu_count': 8}, 'pilot', buffer_rules=MAAC_RULE)
    phase = tight['phases'][0]
    assert phase['workers'] == 0 and any(r.startswith('insufficient_resources') for r in phase['reasons'])


def test_run_stage_applies_frozen_buffer_once_and_keeps_execution_out_of_identity(tmp_path):
    manifest_path = _prepared(tmp_path)
    (manifest_path.parent/'stages/pilot_budget.json').write_text(json.dumps(
        {'stage': 'pilot', 'buffers': {'MAAC': {'key': 'buffer_length', 'flag': '--buffer-length', 'native': MAAC_NATIVE,
                                                'effective': 8760, 'reduced': True}}}), encoding='utf-8')
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
    seen = {}

    def learner(treatment, attempt_root):
        seen[treatment['algorithm']] = treatment.get('execution')
        return good(treatment, attempt_root)

    execution = {a: {'torch_threads': 4, 'cuda_memory_fraction': 0.5, 'worker_ram_gib': 10.0, 'worker_vram_gib': 40.0}
                 for a in PHASES[0]}
    result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True, execution=execution)
    assert result['status'] == 'training_complete' and result['budget_sha256']
    assert seen['MAAC']['torch_threads'] == 4
    maac = next(t for t in result['treatments'] if '/maac/' in t['treatment_id'])
    resolved = json.loads((manifest_path.parent/maac['attempts'][0]['path']/'resolved_treatment.json')
                          .read_text(encoding='utf-8'))
    arguments = resolved['native_arguments']
    assert arguments.count('--buffer-length') == 1
    assert arguments[arguments.index('--buffer-length') + 1] == '8760'
    assert resolved['phase_buffer']['effective'] == 8760 and resolved['execution']['torch_threads'] == 4
    # Other execution parameters on a relaunch keep the identity: the verified attempts are reused.
    other = {a: dict(v, torch_threads=1, cuda_memory_fraction=1.0) for a, v in execution.items()}
    again = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True, execution=other)
    assert all(t['reused_verified_attempt'] for t in again['treatments'])


def test_execution_share_reaches_the_child_as_environment_only():
    from uc3m.application.training import cli
    env = cli._execution_env({'torch_threads': 4, 'cuda_memory_fraction': 0.5, 'worker_ram_gib': 41.5,
                              'worker_vram_gib': None, 'unrelated': 'x'})
    assert env == {'UC3M_TORCH_THREADS': '4', 'UC3M_CUDA_MEMORY_FRACTION': '0.5', 'UC3M_WORKER_RAM_GIB': '41.5'}


def test_stage_result_keeps_a_history_of_execution_per_launch(tmp_path):
    # Buffers are frozen per stage; parallelism and threads may change between runtimes and
    # every launch is recorded so that variation is visible in the stage result.
    manifest_path = _prepared(tmp_path)
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
    first = {a: {'torch_threads': 8, 'cuda_memory_fraction': 1.0, 'worker_ram_gib': 80.0, 'worker_vram_gib': 70.0}
             for a in PHASES[0]}
    second = {a: dict(v, torch_threads=4, cuda_memory_fraction=0.5) for a, v in first.items()}
    fc.run_stage(manifest_path, 'pilot', good, REPO, authorized=True, workers=[1], execution=first)
    result = fc.run_stage(manifest_path, 'pilot', good, REPO, authorized=True, workers=[2], execution=second)
    history = result['launch_history']
    assert [launch['workers'] for launch in history] == [[1], [2]]
    assert [launch['execution']['MAAC']['torch_threads'] for launch in history] == [8, 4]
    assert result['execution_may_vary_between_launches'] is True


def _vram():
    return {name: row['runtime_requirements']['min_vram_gib'] for name, row in NATIVE.items()
            if 'min_vram_gib' in row['runtime_requirements']}


def test_run_stage_trains_the_one_phase_in_one_pool_with_admission_ceilings(one_seed_manifest):
    # SPEC-015 D-M3-27 (factura_v21): on the figures Colab measured (80 GB GPU) the three pilots are inside the
    # learner at once. The heaviest on the device (MAAC) enters first and holds what the two others (their VRAM
    # + their CUDA context) leave, minus its own context; each later one keeps at least its reservation.
    from uc3m.application.training import cli
    from uc3m.application.training.phases import CUDA_CONTEXT_GIB as ctx
    manifest_path = one_seed_manifest
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    config = fc.load_campaign_config(REPO/manifest['inputs']['config']['path'], REPO)
    measured = {'ram_gib': 163.96, 'vram_gib': 78.83, 'cpu_count': 12}
    budget = cli._stage_budget(manifest, manifest_path.parent, config, measured, 'pilot', freeze=False)
    assert budget['pool']['workers'] == 3
    algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
    barrier, seen = threading.Barrier(3, timeout=30), {}

    def learner(treatment, attempt_root):
        seen[treatment['algorithm']] = dict(treatment['execution'])
        barrier.wait()   # the three attempts are training at once
        return good(treatment, attempt_root)

    result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True,
                          workers=[p['workers'] for p in budget['phases']], execution=budget['execution'],
                          pool=budget['pool'])
    assert result['status'] == 'training_complete' and result['completed_treatments'] == 3
    vram = _vram()
    others = sum(vram[name] + ctx for name in ('HAPPO', 'MATD3'))
    assert seen['MAAC']['worker_vram_gib'] == pytest.approx(78.83 - others - ctx)
    for name in PHASES[0]:
        assert seen[name]['worker_vram_gib'] >= vram[name] - 1e-6     # the child's RESOURCE_TOLERANCE_GIB
    assert sum(seen[name]['worker_vram_gib'] + ctx for name in PHASES[0]) <= 78.83 + 1e-9
    assert sum(seen[name]['torch_threads'] for name in PHASES[0]) <= 12


def test_run_stage_trains_the_first_phase_together_and_fills_the_pool_with_the_second(tmp_path):
    # Owner 2026-11-29: the CLI plans one pool for the stage on the figures Colab measured (80 GB GPU); both
    # phase-1 pilots (HAPPO and MATD3) are inside the learner at the same time and each keeps its reservation.
    # Two phases (synthetic, D-M3-26/D-M3-27): phase 1 enters first, heaviest first, and phase 2 fills the pool.
    from uc3m.application.training import cli
    with two_phase_campaign(tmp_path/'campaign') as manifest_path:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        config = fc.load_campaign_config(REPO/manifest['inputs']['config']['path'], REPO)
        algorithms = [name for phase in TWO_PHASES for name in phase]
        measured = {'ram_gib': 163.96, 'vram_gib': 78.83, 'cpu_count': 12}
        budget = cli._stage_budget(manifest, manifest_path.parent, config, measured, 'pilot', freeze=False)
        assert budget['pool']['workers'] == len(algorithms)
        algorithm_config = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
        good = _stage_learner(algorithm_config, CAMPAIGN_AGENTS)
        barrier, seen = threading.Barrier(len(TWO_PHASES[0]), timeout=30), {}

        def learner(treatment, attempt_root):
            seen[treatment['algorithm']] = dict(treatment['execution'])
            if treatment['algorithm'] in TWO_PHASES[0]:
                barrier.wait()   # both phase-1 attempts are training at once
            return good(treatment, attempt_root)

        result = fc.run_stage(manifest_path, 'pilot', learner, REPO, authorized=True,
                              workers=[p['workers'] for p in budget['phases']], execution=budget['execution'],
                              pool=budget['pool'])
        assert result['status'] == 'training_complete' and result['completed_treatments'] == len(algorithms)
        # The first phase-1 attempt to enter holds what the other pilot attempts (their VRAM + their CUDA context)
        # leave, minus its own context; every attempt keeps at least its reservation (audit F1; factura_v16).
        from uc3m.application.training.phases import CUDA_CONTEXT_GIB as ctx
        vram = _vram()
        first = max(TWO_PHASES[0], key=lambda name: seen[name]['worker_vram_gib'])
        others = sum(vram[name] + ctx for name in algorithms if name != first)
        assert seen[first]['worker_vram_gib'] == pytest.approx(78.83 - others - ctx)
        for name in algorithms:
            assert seen[name]['worker_vram_gib'] >= vram[name] - 1e-6     # the child's RESOURCE_TOLERANCE_GIB
        assert sum(seen[name]['worker_vram_gib'] + ctx for name in TWO_PHASES[0]) <= 78.83 + 1e-9
        assert sum(seen[name]['torch_threads'] for name in TWO_PHASES[0]) <= 12
