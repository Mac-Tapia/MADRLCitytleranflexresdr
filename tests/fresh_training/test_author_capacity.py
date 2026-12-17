"""SPEC-015 D-M3-5: the three MADRL (HAPPO, MATD3, MAAC; D-M3-26) keep the native capacity of their authors (owner 2026-11-06).

Every value below is read from the authors' code in external/, not retyped, so a drift on either
side fails the gate. A project value may differ from the author only where the year-long episode
needs it and it gives at least the author's capacity: a larger replay, a wider network, or a
lossless bound that still holds the whole run. The one reduction kept is the number of parallel
environment copies (owner 2026-11-06: the Colab plan is not changed), and it must be declared.
"""
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
EXTERNAL = REPO/'external'
SCRIPTS = REPO/'CityLearn/scripts'
EPISODE = 8760
NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
# SPEC-015 D-M3-17 (factura_v18): the longest stage of the campaign (20 episodes), read from the config.
LONGEST_STAGE_EPISODES = max(int(stage['episodes']) for stage in yaml.safe_load(
    (REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['stages'].values())
ALGORITHMS = NATIVE['algorithms']
GRID_WIDTHS = NATIVE['hyperparameter_grid']['hidden_dimension']


def _text(path):
    return Path(path).read_text(encoding='utf-8')


def _argparse_default(source, flag):
    match = re.search(r'add_argument\(\s*["\']' + re.escape(flag) + r'["\'][^)]*?default\s*=\s*([A-Za-z_]+\([^)]*\)|[^,\s)]+)', source,
                      re.S)
    assert match, f'{flag} not found'
    return eval(match.group(1), {'int': int, 'float': float})  # literal defaults such as int(1e6)


@pytest.fixture(scope='module')
def author():
    happo = yaml.safe_load(_text(EXTERNAL/'HARL/harl/configs/algos_cfgs/happo.yaml'))
    offpolicy = _text(EXTERNAL/'off-policy/offpolicy/config.py')
    maac = _text(EXTERNAL/'MAAC/main.py')
    return {
        'HAPPO': {'ppo_epoch': happo['algo']['ppo_epoch'], 'critic_epoch': happo['algo']['critic_epoch'],
                  'actor_num_mini_batch': happo['algo']['actor_num_mini_batch'],
                  'critic_num_mini_batch': happo['algo']['critic_num_mini_batch'],
                  'width': max(happo['model']['hidden_sizes']),
                  'n_rollout_threads': happo['train']['n_rollout_threads']},
        'MATD3': {'buffer_size': _argparse_default(offpolicy, '--buffer_size'),
                  'batch_size': _argparse_default(offpolicy, '--batch_size'),
                  'width': _argparse_default(offpolicy, '--hidden_size')},
        'MAAC': {'buffer_length': _argparse_default(maac, '--buffer_length'),
                 'batch_size': _argparse_default(maac, '--batch_size'),
                 'steps_per_update': _argparse_default(maac, '--steps_per_update'),
                 'num_updates': _argparse_default(maac, '--num_updates'),
                 'width': max(_argparse_default(maac, '--pol_hidden_dim'),
                              _argparse_default(maac, '--critic_hidden_dim')),
                 'n_rollout_threads': _argparse_default(maac, '--n_rollout_threads')},
    }


def test_no_algorithm_declares_a_buffer_reduction_or_a_clamp():
    # phases.phase_budget can shrink a buffer to fit a parallel RAM share when a phase_buffer rule is
    # declared. Native capacity forbids it: refusing the phase is the only answer to missing memory.
    for name, row in ALGORITHMS.items():
        assert 'phase_buffer' not in row and 'native_clamps' not in row, name


def test_every_grid_width_is_at_least_the_authors(author):
    for name in ALGORITHMS:
        assert min(GRID_WIDTHS) >= author[name]['width'], name


def test_happo_keeps_the_author_update(author):
    source = _text(SCRIPTS/'train_citylearn_v3_happo.py')
    assert ALGORITHMS['HAPPO']['fixed']['action_grid_levels'] == 5      # D-M3-10: interface, not capacity
    assert _argparse_default(source, '--ppo-epoch') == author['HAPPO']['ppo_epoch']
    assert _argparse_default(source, '--critic-epoch') == author['HAPPO']['critic_epoch']
    # Automatic minibatches are ceil(n_rollout_threads / 8): one copy gives the author's single minibatch.
    assert _argparse_default(source, '--num-mini-batch') == 0
    assert author['HAPPO']['actor_num_mini_batch'] == author['HAPPO']['critic_num_mini_batch'] == 1
    # SPEC-015 D-M3-24 (factura_v21): the plan passes 4 minibatches, and the launcher clamps num_mini_batch to the
    # rollout threads only for the RNN policy. Since D-M3-31 each year is split into
    # PPO iterations, 40 of 219 steps since D-M3-74: the author's episode_length rounded to a divisor of the year.
    fragments = ALGORITHMS['HAPPO']['fixed']['rollout_fragments_per_episode']
    assert fragments == 40 and EPISODE % fragments == 0 and EPISODE//fragments == 219
    assert ALGORITHMS['HAPPO']['fixed']['num_mini_batch'] == 4
    assert ALGORITHMS['HAPPO']['fixed_flags']['num_mini_batch'] == '--num-mini-batch'
    assert EPISODE//ALGORITHMS['HAPPO']['fixed']['num_mini_batch'] == 2190
    assert re.search(r'if\s+[^\n]*use_recurrent_policy[^\n]*:\s*\n(\s*#[^\n]*\n)*\s*num_mini_batch = '
                     r'min\(num_mini_batch, rollout_threads\)', source)
    # One 8760-step episode per update holds more samples than the author's rollout.
    assert EPISODE >= author['HAPPO']['n_rollout_threads']*200


def test_matd3_keeps_at_least_the_author_replay_and_batch(author):
    sys.path.insert(0, str(SCRIPTS)) if str(SCRIPTS) not in sys.path else None
    from citylearn_v3_training_common import effective_matd3_per_policy_buffer_size
    fixed = ALGORITHMS['MATD3']['fixed']
    # SPEC-016 D-V6-62: one policy per building of the configured dataset (14 in iquitos_v6_trial14).
    from tests.fresh_training.test_attempt_acceptance import CAMPAIGN_AGENTS
    per_policy = effective_matd3_per_policy_buffer_size(int(fixed['buffer_size']), num_agents=CAMPAIGN_AGENTS)
    assert per_policy >= author['MATD3']['buffer_size']
    assert fixed['batch_size'] >= author['MATD3']['batch_size']


def test_maac_is_the_author_schema(author):
    fixed = ALGORITHMS['MAAC']['fixed']
    for key in ('buffer_length', 'batch_size', 'steps_per_update', 'num_updates'):
        assert fixed[key] == author['MAAC'][key], key
    for key in ('buffer_length', 'batch_size', 'steps_per_update', 'num_updates'):
        assert key in ALGORITHMS['MAAC']['fixed_flags'], key


def test_maac_lossless_bound_holds_the_whole_run():
    sys.path.insert(0, str(SCRIPTS)) if str(SCRIPTS) not in sys.path else None
    from train_citylearn_v3_maac import _effective_maac_buffer_length
    run = _effective_maac_buffer_length(ALGORITHMS['MAAC']['fixed']['buffer_length'],
                                        target_episodes=LONGEST_STAGE_EPISODES, episode_time_steps=EPISODE)
    assert run == LONGEST_STAGE_EPISODES*EPISODE + EPISODE


@pytest.mark.parametrize('name', ['HAPPO', 'MAAC'])
def test_the_single_environment_copy_is_declared(name, author):
    assert author[name]['n_rollout_threads'] > 1
    limitations = ' '.join(ALGORITHMS[name].get('declared_limitations', []))
    assert 'parallel environment' in limitations and str(author[name]['n_rollout_threads']) in limitations
    assert 'n_rollout_threads' not in ALGORITHMS[name]['fixed']


def test_maac_replay_on_the_active_dataset_fits_its_reservation():
    sys.path.insert(0, str(SCRIPTS)) if str(SCRIPTS) not in sys.path else None
    from citylearn_v3_training_common import CityLearnMAACVecEnv
    from uc3m.adapters.algorithms.native_entrypoint import RAM_FLOOR_GIB, requirement_from_estimate
    campaign = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    schema = REPO/campaign['dataset_root']/'splits/train_2023/schema.json'
    # The action interface the campaign trains (D-M3-10: the common grid, a MultiDiscrete head), not 'axis'.
    mode = ALGORITHMS['MAAC']['fixed']['discrete_action_mode']
    env = CityLearnMAACVecEnv(schema_path=str(schema), scenario='E1', seed=0, episode_time_steps=EPISODE,
                              action_bins=3, discrete_action_mode=mode, algorithm='MAAC')
    steps = LONGEST_STAGE_EPISODES*EPISODE + EPISODE
    obs = [int(space.shape[0]) for space in env.observation_space]
    actions = [int(space.n) if hasattr(space, 'n') else int(sum(space.nvec)) for space in env.action_space]
    assert mode == 'grid' and type(env.action_space[0]).__name__ == 'MultiDiscrete'
    # external/MAAC/utils/buffer.py: float32 obs, next_obs, actions and reward; uint8 done.
    replay_gib = steps*sum((2*o + a + 1)*4 + 1 for o, a in zip(obs, actions))/2**30
    reservation = ALGORITHMS['MAAC']['runtime_requirements']['min_ram_gib']
    assert reservation >= requirement_from_estimate(replay_gib, RAM_FLOOR_GIB), replay_gib


def _yaml_value(source, key):
    match = re.search(r'^\s+' + re.escape(key) + r':\s*([^\s#]+)', source, re.M)
    assert match, key
    return yaml.safe_load(match.group(1))


def _author_update_rules():
    """Update rules the authors set outside the capacity above, read from their code (owner 2026-11-29)."""
    happo = _text(EXTERNAL/'HARL/harl/configs/algos_cfgs/happo.yaml')
    offpolicy = _text(EXTERNAL/'off-policy/offpolicy/config.py')
    maac = _text(EXTERNAL/'MAAC/main.py')
    buffer = _text(EXTERNAL/'MAAC/utils/buffer.py')
    norm = re.search(r'def sample\(self, N, to_gpu=False, norm_rews=(True|False)\)', buffer)
    assert norm and not re.search(r'\.sample\([^)]*norm_rews', maac), 'author MAAC samples with the default'
    return {
        'HAPPO': {'fixed': {'action_aggregation': _yaml_value(happo, 'action_aggregation'),
                            'max_grad_norm': _yaml_value(happo, 'max_grad_norm')},
                  'defaults': {'--actor-lr': _yaml_value(happo, 'lr'), '--critic-lr': _yaml_value(happo, 'critic_lr')}},
        'MATD3': {'fixed': {'train_interval': _argparse_default(offpolicy, '--train_interval'),
                            'max_grad_norm': _argparse_default(offpolicy, '--max_grad_norm'),
                            'num_random_episodes': _argparse_default(offpolicy, '--num_random_episodes')},
                  'defaults': {'--lr': _argparse_default(offpolicy, '--lr')}},
        'MAAC': {'fixed': {'reward_scale': _argparse_default(maac, '--reward_scale'),
                           'norm_rews': norm.group(1).lower()},
                 'defaults': {'--pi-lr': _argparse_default(maac, '--pi_lr'), '--q-lr': _argparse_default(maac, '--q_lr')}},
    }


LAUNCHERS = {'HAPPO': 'happo', 'MATD3': 'matd3', 'MAAC': 'maac'}

# SPEC-015 D-M3-24 (factura_v21, owner 2026-12-03): declared departures from an author update rule, each with
# the value the plan passes. The launcher default stays the author's; the plan passes the declared value.
# SPEC-015 D-M3-53 (factura_v26, owner 2026-12-06): train_interval 25 replaces the 1 of D-M3-24.
D_M3_24_DEPARTURES = {'MATD3': {'train_interval': 25, 'num_random_episodes': 2}}


@pytest.mark.parametrize('name', sorted(LAUNCHERS))
def test_update_rules_are_the_authors_and_passed_by_the_plan(name):
    """A launcher default the plan never passes silently changes the algorithm (MATD3 updated every step,
    100 times the author's schedule): every author update rule is a fixed flag of native.yaml, equal to the
    author's value unless D-M3-24 declares the departure."""
    expected = _author_update_rules()[name]
    row = ALGORITHMS[name]
    departures = D_M3_24_DEPARTURES.get(name, {})
    for key, value in expected['fixed'].items():
        assert key in row['fixed_flags'], key
        planned = departures.get(key, value)
        assert str(row['fixed'][key]).lower() == str(planned).lower(), (key, row['fixed'][key], planned)
    if departures:
        assert any('D-M3-24' in text for text in row['declared_limitations'])
    source = _text(SCRIPTS/f'train_citylearn_v3_{LAUNCHERS[name]}.py')
    for key, value in expected['fixed'].items():
        flag = row['fixed_flags'][key]
        if flag == '--norm-rews':
            assert re.search(r'"--norm-rews", default=True', source)
        elif flag == '--action-aggregation':
            assert re.search(r'"--action-aggregation", default="' + value + '"', source)
        else:
            assert float(_argparse_default(source, flag)) == float(value), flag
    # Learning rates are grid values in HPO; outside it (pilot) the launcher default must be the author's.
    for flag, value in expected['defaults'].items():
        assert float(_argparse_default(source, flag)) == float(value), flag


def test_matd3_per_building_policies_are_declared():
    offpolicy = _text(EXTERNAL/'off-policy/offpolicy/config.py')
    assert re.search(r"'--share_policy', action='store_false',\s*default=True", offpolicy)
    source = _text(SCRIPTS/'train_citylearn_v3_matd3.py')
    assert 'all_args.share_policy = False' in source
    assert 'share_policy False' in ' '.join(ALGORITHMS['MATD3']['declared_limitations'])


def test_matd3_uncounted_warmup_is_the_author_runner():
    """SPEC-015 D-M3-24 (factura_v21): MATD3 passes num_random_episodes 2. The author runner turns it into 3
    random-action episodes (26280 steps, TD3's ~25000 start steps) before training, outside total_env_steps;
    native.yaml declares and counts them."""
    runner = _text(EXTERNAL/'off-policy/offpolicy/runner/mlp/mpe_runner.py')
    base = _text(EXTERNAL/'off-policy/offpolicy/runner/mlp/base_runner.py')
    assert ('num_warmup_episodes = max((int(self.batch_size//self.episode_length) + 1, '
            'self.args.num_random_episodes))') in runner
    assert 'for _ in range(int(num_warmup_episodes // self.num_envs) + 1):' in base
    assert re.search(r'if training_episode:\s+self\.total_env_steps \+= n_rollout_threads', runner)
    row = NATIVE['algorithms']['MATD3']
    episode_length, num_envs = 8760, 1   # iquitos_v6 episode; one parallel environment (declared)
    requested = max(row['fixed']['batch_size']//episode_length + 1, row['fixed']['num_random_episodes'])
    assert row['uncounted_warmup_episodes'] == int(requested//num_envs) + 1 == 3
    assert any('warm-up of 2 random-action episodes' in text for text in row['declared_limitations'])
    assert (row['uncounted_warmup_episodes'] - 1)*episode_length < 25000 < row['uncounted_warmup_episodes']*episode_length
    for name in ('HAPPO', 'MAAC'):
        assert 'uncounted_warmup_episodes' not in NATIVE['algorithms'][name]
