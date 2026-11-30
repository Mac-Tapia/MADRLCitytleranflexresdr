"""SPEC-015: resource requirements follow the active dataset and each HPO candidate.

The requirements were fixed numbers from iquitos_v1 (1 850 EVs). Nobody recomputed them when the
campaign moved to iquitos_v5, whose observations are ten times smaller, so the guard would have
refused MASAC everywhere. These tests measure the real training environments of the configured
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
def masac_dims():
    _scripts()
    from citylearn_v3_training_common import CityLearnSMACDiscreteEnv
    # D-M3-9/D-M3-10: the action interface the campaign declares for MASAC (the common grid)
    mode = NATIVE['algorithms']['MASAC']['fixed'].get('discrete_action_mode', 'axis')
    info = CityLearnSMACDiscreteEnv(schema_path=str(SCHEMA), scenario='E1', seed=0, episode_time_steps=EPISODE,
                                    action_bins=3, discrete_action_mode=mode, algorithm='MASAC').get_env_info()
    dims = {k: int(info[k]) for k in ('n_agents', 'obs_shape', 'state_shape', 'n_actions')}
    dims['action_branches'] = int(info['action_branches'][0]) if info.get('action_branches') else 1
    return dims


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


LONGEST = max(int(stage['episodes']) for stage in CAMPAIGN['stages'].values())


def _author_float64_replay_gib(episodes, dims):
    """The author's ReplayBuffer, every field float64 (external/MARL/src/common/replay_buffer.py)."""
    real = 2*dims['n_agents']*dims['obs_shape'] + 2*dims['state_shape'] + 1
    flags = dims['n_agents']*dims['action_branches'] + 3*dims['n_agents']*dims['n_actions'] + 2
    return episodes*EPISODE*(real + flags)*8/2**30


def test_masac_requirements_follow_the_measured_peak_and_the_compact_replay(masac_dims):
    # SPEC-015 D-M3-15/D-M3-16 (factura_v18): the v17 peak minus its float64 replay of 3 episodes is the process
    # base; the requirement adds the compact replay of the longest stage, x 1.10.
    _scripts()
    import train_citylearn_v3_masac as masac
    row = NATIVE['algorithms']['MASAC']
    fixed, declared, peaks = row['fixed'], row['runtime_requirements'], row['measured_peaks']
    author = _author_float64_replay_gib(peaks['episodes'], masac_dims)
    assert round(author, 2) == peaks['author_replay_gib']
    kept = min(fixed['buffer_size'], LONGEST)
    compact = masac.estimate_compact_replay_buffer_gib(buffer_size=kept, episode_limit=EPISODE, **masac_dims)
    assert compact < 0.2*_author_float64_replay_gib(kept, masac_dims)
    assert declared['min_ram_gib'] == ne.requirement_from_estimate(peaks['ram_gib'] - author + compact,
                                                                  ne.RAM_FLOOR_GIB) == 19
    assert 'declared_for_episodes' not in declared
    by_candidate = {int(k): v for k, v in declared['min_vram_gib_by_rnn_hidden_dim'].items()}
    measured = {int(k): v for k, v in peaks['vram_allocated_gib_by_rnn_hidden_dim'].items()}
    searched = row.get('hyperparameter_grid_override', {}).get('hidden_dimension', GRID)
    assert set(by_candidate) == set(measured) == set(searched) == set(GRID)
    window = fixed['sequence_burn_in'] + fixed['sequence_length']
    assert masac.MASAC_CRITIC_GPU_CALIBRATION >= 4.41
    for rnn in searched:
        assert by_candidate[rnn] == ne.requirement_from_estimate(measured[rnn], ne.VRAM_FLOOR_GIB), rnn
        critic = masac.estimate_masac_critic_gpu_gib(
            batch_episodes=fixed['critic_batch_size'], episode_limit=window, rnn_hidden_dim=rnn,
            qmix_hidden_dim=rnn//2, hyper_hidden_dim=rnn, n_agents=masac_dims['n_agents'],
            obs_shape=masac_dims['obs_shape'], n_actions=masac_dims['n_actions'],
            state_shape=masac_dims['state_shape'])
        assert by_candidate[rnn] >= ne.requirement_from_estimate(critic, ne.VRAM_FLOOR_GIB), rnn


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
# factura_v16: MASAC's sequence replay is a declared adaptation of its update, not capacity
# (tests/fresh_training/test_masac_sequence_replay.py).
SEQUENCE_KEYS = {'sequence_length', 'sequence_burn_in'}


def test_native_capacity_is_unchanged():
    algorithms = NATIVE['algorithms']
    capacity = {name: {k: v for k, v in row['fixed'].items()
                       if k not in INTERFACE_KEYS | UPDATE_RULE_KEYS | SEQUENCE_KEYS}
                for name, row in algorithms.items()}
    assert capacity['MASAC'] == {'buffer_size': 50, 'critic_batch_size': 32, 'critic_train_steps': 52}   # D-M3-18
    assert capacity['MATD3']['buffer_size'] == 744600
    assert capacity['MAAC'] == {'batch_size': 1024, 'buffer_length': 1000000, 'steps_per_update': 100,
                                'num_updates': 4}
    # the 4 act on the common grid of 5 levels per equipment
    assert algorithms['MASAC']['fixed']['discrete_action_mode'] == algorithms['MAAC']['fixed']['discrete_action_mode'] == 'grid'
    assert algorithms['HAPPO']['fixed']['action_grid_levels'] == algorithms['MATD3']['fixed']['action_grid_levels'] == 5


def _masac_check(native_args, ram=500.0, vram=200.0, steps=EPISODE):
    return ne.check_runtime_resources('MASAC', NATIVE['algorithms']['MASAC']['runtime_requirements'],
                                      episode_time_steps=steps, native_args=native_args,
                                      measure=lambda: {'ram_gib': ram, 'vram_gib': vram})


def test_the_guard_applies_the_vram_of_the_attempts_candidate():
    by_candidate = {int(k): v for k, v in
                    NATIVE['algorithms']['MASAC']['runtime_requirements']['min_vram_gib_by_rnn_hidden_dim'].items()}
    # factura_v16: with sequence replay every width of the shared grid has its own requirement; the guard applies
    # the attempt's own and refuses a candidate it has none for (test_a_candidate_without_a_declared_requirement).
    assert set(by_candidate) == set(GRID)
    for searched in GRID:
        assert _masac_check(['--rnn-hidden-dim', str(searched)], vram=by_candidate[searched])['accepted'] is True
        short = _masac_check(['--rnn-hidden-dim', str(searched)], vram=by_candidate[searched] - 1)
        assert short['accepted'] is False and 'insufficient_resources:MASAC:vram' in short['reasons']
        assert short['requirements']['min_vram_gib'] == by_candidate[searched]


@pytest.mark.parametrize('native_args', [['--rnn-hidden-dim', '64'], [], ['--rnn-hidden-dim', 'wide']])
def test_a_candidate_without_a_declared_requirement_is_refused(native_args):
    check = _masac_check(native_args)
    assert check['accepted'] is False
    assert any(reason.startswith('unsupported_candidate:MASAC:rnn_hidden_dim') for reason in check['reasons'])


def test_a_short_smoke_is_not_refused_for_its_candidate():
    assert _masac_check(['--rnn-hidden-dim', '64'], steps=168)['accepted'] is True


def test_every_requirement_is_finite_and_at_least_the_floor():
    for name, row in NATIVE['algorithms'].items():
        req = row['runtime_requirements']
        values = [req['min_ram_gib']] + ([req['min_vram_gib']] if 'min_vram_gib' in req
                                         else list(req['min_vram_gib_by_rnn_hidden_dim'].values()))
        assert all(math.isfinite(v) and v >= ne.VRAM_FLOOR_GIB for v in values), name
        assert req['min_ram_gib'] >= ne.RAM_FLOOR_GIB, name


def test_a_phase_reserves_the_largest_candidate_not_zero():
    # Any candidate of the grid may run in the phase. Reading a missing min_vram_gib as 0 would let
    # MASAC reserve no VRAM and pack 17 MASAC attempts on an 80 GB GPU instead of 6.
    from uc3m.application.training.phases import device_vram, phase_budget, worker_limit
    requirements = {name: row['runtime_requirements'] for name, row in NATIVE['algorithms'].items()}
    largest = max(requirements['MASAC']['min_vram_gib_by_rnn_hidden_dim'].values())
    measured = {'ram_gib': 500.0, 'vram_gib': 80.0, 'cpu_count': 32}
    plan = worker_limit(['HAPPO', 'MASAC'], requirements, measured, episode_time_steps=EPISODE)
    # Each worker also holds its CUDA context on the device (factura_v16).
    assert plan['bounds']['vram'] == int(80.0//device_vram(requirements['HAPPO']['min_vram_gib'])) and plan['workers'] >= 1
    budget = phase_budget(['HAPPO', 'MASAC'], measured, requirements, {}, episode_time_steps=EPISODE, treatments=36)
    assert budget['reservations']['MASAC']['vram_gib'] == largest and int(80.0//device_vram(largest)) == 6
    short = worker_limit(['HAPPO', 'MASAC'], requirements, {'ram_gib': 500.0, 'vram_gib': largest - 1, 'cpu_count': 32},
                         episode_time_steps=EPISODE)
    assert short['workers'] == 0 and 'insufficient_resources:MASAC:vram' in short['reasons']


def test_a_fresh_attempt_never_resumes_and_an_interrupted_one_resumes_exactly():
    # SPEC-015 D-M3-14: the entrypoint owns the resume flag; a treatment can never pass it.
    assert ne.native_arguments(['--seed', '1'])[-1] == '--no-resume'
    assert ne.native_arguments(['--seed', '1', '--no-resume'], resume=True) == ['--seed', '1', '--resume-exact']
    with pytest.raises(ValueError):
        ne.native_arguments(['--resume-exact'])
