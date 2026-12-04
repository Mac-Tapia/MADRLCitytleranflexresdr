"""SPEC-015: resource requirements follow the active dataset and each HPO candidate.

The requirements were fixed numbers from iquitos_v1 (1 850 EVs). Nobody recomputed them when the
campaign moved to iquitos_v5, whose observations are ten times smaller, so the guard would have
refused the replay-heavy learners everywhere. These tests measure the real training environments of the configured
campaign and bind every declared requirement to the project's own estimators.
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from uc3m.adapters.algorithms import native_entrypoint as ne

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
EPISODE = 8760


def _yaml(path):
    return yaml.safe_load((REPO/path).read_text(encoding='utf-8'))


NATIVE = _yaml('configs/algorithms/native.yaml')
CAMPAIGN = _yaml('configs/experiments/iquitos.yaml')
SCHEMA = REPO/CAMPAIGN['dataset_root']/'splits/train_2023/schema.json'
GRID = NATIVE['hyperparameter_grid']['hidden_dimension']


def _scripts():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))


@pytest.fixture(scope='module')
def matd3_dims():
    _scripts()
    import citylearn_v3_training_common as common
    sys.path.insert(0, str(REPO/'external/off-policy'))
    from offpolicy.utils.util import get_dim_from_space
    env = common.CityLearnOffPolicyVecEnv(schema_path=str(SCHEMA), scenario='E1', seed=0,
                                          episode_time_steps=EPISODE, algorithm='MATD3')
    return {'num_agents': int(env.num_agents), 'obs_dim': int(env.observation_space[0].shape[0]),
            'share_obs_dim': int(env.share_observation_space[0].shape[0]),
            'act_dim': int(np.sum(get_dim_from_space(env.action_space[0])))}


def test_the_rule_reproduces_the_margin_of_the_previous_numbers():
    # The v1 replay estimate of 65.3 GiB was declared as 72: the same 10 % margin.
    assert ne.requirement_from_estimate(65.3, ne.RAM_FLOOR_GIB) == 72
    assert ne.requirement_from_estimate(1.0, ne.RAM_FLOOR_GIB) == ne.RAM_FLOOR_GIB
    assert ne.requirement_from_estimate(0.5, ne.VRAM_FLOOR_GIB) == ne.VRAM_FLOOR_GIB




def test_the_matd3_reservation_is_its_measured_peak_and_holds_its_replay(matd3_dims):
    # SPEC-015 D-M3-16: the 8 GiB of factura_v16/v17 were the replay estimate, below the 15.49 GiB measured.
    _scripts()
    from citylearn_v3_training_common import effective_matd3_per_policy_buffer_size, estimate_matd3_replay_ram_gib
    row = NATIVE['algorithms']['MATD3']
    per_policy = effective_matd3_per_policy_buffer_size(int(row['fixed']['buffer_size']),
                                                        num_agents=matd3_dims['num_agents'])
    replay = estimate_matd3_replay_ram_gib(per_policy_buffer=per_policy, **matd3_dims)
    peaks = row['measured_peaks']
    assert row['runtime_requirements'] == {
        'min_ram_gib': ne.requirement_from_estimate(peaks['ram_gib'], ne.RAM_FLOOR_GIB),
        'min_vram_gib': ne.requirement_from_estimate(peaks['vram_reserved_gib'], ne.VRAM_FLOOR_GIB),
        'applies_from_episode_time_steps': 1000}
    assert row['runtime_requirements']['min_ram_gib'] >= ne.requirement_from_estimate(replay, ne.RAM_FLOOR_GIB)


def test_happo_and_maac_reserve_their_measured_peaks():
    happo, maac = NATIVE['algorithms']['HAPPO'], NATIVE['algorithms']['MAAC']
    assert happo['runtime_requirements']['min_ram_gib'] == ne.requirement_from_estimate(
        happo['measured_peaks']['ram_gib'], ne.RAM_FLOOR_GIB)
    for row in (happo, maac):
        assert row['runtime_requirements']['min_vram_gib'] == ne.requirement_from_estimate(
            row['measured_peaks']['vram_reserved_gib'], ne.VRAM_FLOOR_GIB)
    # MAAC's replay grows with the stage (min(1e6, run steps + one episode)); test_author_capacity.py sizes the
    # replay of the longest stage inside this reservation.
    assert maac['runtime_requirements']['min_ram_gib'] >= ne.requirement_from_estimate(
        maac['measured_peaks']['ram_gib'], ne.RAM_FLOOR_GIB)


INTERFACE_KEYS = {'discrete_action_mode', 'action_grid_levels'}   # D-M3-9/D-M3-10: the action grid, not capacity
# Author update rules (owner 2026-11-29), bound to external/ by test_author_capacity.py; not capacity either.
UPDATE_RULE_KEYS = {'action_aggregation', 'max_grad_norm', 'grad_norm_clip', 'train_interval', 'num_random_episodes',
                    'reward_scale', 'norm_rews'}
# SPEC-015 D-M3-24 (factura_v21): exploration, entropy and minibatch rules of the learning fixes; not capacity.
LEARNING_FIX_KEYS = {'act_noise_std', 'num_mini_batch'}


def test_native_capacity_is_unchanged():
    algorithms = NATIVE['algorithms']
    capacity = {name: {k: v for k, v in row['fixed'].items()
                       if k not in INTERFACE_KEYS | UPDATE_RULE_KEYS | LEARNING_FIX_KEYS}
                for name, row in algorithms.items()}
    assert set(capacity) == {'HAPPO', 'MATD3', 'MAAC'}   # SPEC-015 D-M3-26: the thesis's three MADRL
    # Five 8760-step episodes per policy: 5 x 8760 x 14 buildings (744600 with 17 until factura_v20; D-V6-62).
    assert capacity['MATD3']['buffer_size'] == 5*EPISODE*14 == 613200
    assert capacity['MAAC'] == {'batch_size': 1024, 'buffer_length': 1000000, 'steps_per_update': 100,
                                'num_updates': 4}
    # the 3 act on the common grid of 5 levels per equipment
    assert algorithms['MAAC']['fixed']['discrete_action_mode'] == 'grid'
    assert algorithms['HAPPO']['fixed']['action_grid_levels'] == algorithms['MATD3']['fixed']['action_grid_levels'] == 5


def test_every_requirement_is_finite_and_at_least_the_floor():
    for name, row in NATIVE['algorithms'].items():
        req = row['runtime_requirements']
        values = [req['min_ram_gib'], req['min_vram_gib']]
        assert all(math.isfinite(v) and v >= ne.VRAM_FLOOR_GIB for v in values), name
        assert req['min_ram_gib'] >= ne.RAM_FLOOR_GIB, name


def test_a_phase_reserves_each_declared_vram_not_zero():
    # Reading a missing min_vram_gib as 0 would let an algorithm reserve no VRAM and overpack the GPU.
    from uc3m.application.training.phases import device_vram, phase_budget, worker_limit
    requirements = {name: row['runtime_requirements'] for name, row in NATIVE['algorithms'].items()}
    algorithms = list(CAMPAIGN['algorithms'])
    measured = {'ram_gib': 500.0, 'vram_gib': 80.0, 'cpu_count': 32}
    budget = phase_budget(algorithms, measured, requirements, {}, episode_time_steps=EPISODE, treatments=36)
    for name in algorithms:
        assert budget['reservations'][name]['vram_gib'] == requirements[name]['min_vram_gib'] > 0, name
    largest = max(algorithms, key=lambda name: requirements[name]['min_vram_gib'])
    short = worker_limit(algorithms, requirements,
                         {'ram_gib': 500.0, 'vram_gib': device_vram(requirements[largest]['min_vram_gib']) - 0.5,
                          'cpu_count': 32}, episode_time_steps=EPISODE)
    assert short['workers'] == 0 and f'insufficient_resources:{largest}:vram' in short['reasons']


def test_a_fresh_attempt_never_resumes_and_an_interrupted_one_resumes_exactly():
    # SPEC-015 D-M3-14: the entrypoint owns the resume flag; a treatment can never pass it.
    assert ne.native_arguments(['--seed', '1'])[-1] == '--no-resume'
    assert ne.native_arguments(['--seed', '1', '--no-resume'], resume=True) == ['--seed', '1', '--resume-exact']
    with pytest.raises(ValueError):
        ne.native_arguments(['--resume-exact'])
