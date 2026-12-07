"""SPEC-015 D-M3-24 (factura_v21, owner 2026-12-03): the learning fixes after the factura_v20 screen.

The factura_v20 screen did not learn: HAPPO took 5 gradient steps per year and MATD3 ~88 updates per year with noise
that never crossed a grid level. These tests bind the HAPPO and MATD3 fixes, the reduced screen, the pilot learning
gate and the single winner among the thesis's three MADRL (SPEC-015 D-M3-26).
"""
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']
CONFIG = REPO/'configs/experiments/iquitos.yaml'


def _text(path):
    return Path(path).read_text(encoding='utf-8')


# --- MATD3 and HAPPO --------------------------------------------------------------------------------

def test_matd3_updates_as_often_as_maac_with_noise_that_crosses_a_level():
    # SPEC-015 D-M3-53 (factura_v26): train_interval 25 replaces the 1 of D-M3-24; the update rounds per
    # 3-episode attempt match MAAC's (steps_per_update 100 x num_updates 4).
    row = NATIVE['MATD3']
    assert row['fixed']['train_interval'] == 25
    steps = 3*8760
    maac = NATIVE['MAAC']['fixed']
    matd3_rounds = steps//row['fixed']['train_interval']
    maac_rounds = steps//maac['steps_per_update']*maac['num_updates']
    assert abs(matd3_rounds - maac_rounds) <= 0.01*maac_rounds
    assert any('D-M3-53' in text and 'train_interval 25' in text for text in row['declared_limitations'])
    assert not any('declared confound' in text for text in row['declared_limitations'])
    levels = row['fixed']['action_grid_levels']
    spacing = 2.0/(levels - 1)          # actions in [-1, 1] on 5 levels: 0.5
    assert row['fixed']['act_noise_std'] == spacing/2
    source = _text(SCRIPTS/'train_citylearn_v3_matd3.py')
    assert '"--act-noise-std"' in source and 'all_args.act_noise_std = float(args.act_noise_std)' in source
    offpolicy = _text(REPO/'external/off-policy/offpolicy/config.py')
    assert re.search(r"--act_noise_std", offpolicy)


def test_happo_takes_four_minibatches_per_episode():
    row = NATIVE['HAPPO']
    assert row['fixed']['num_mini_batch'] == 4
    happo = _text(REPO/'external/HARL/harl/configs/algos_cfgs/happo.yaml')
    ppo_epoch = int(re.search(r'^\s+ppo_epoch:\s*(\d+)', happo, re.M).group(1))
    assert ppo_epoch*row['fixed']['num_mini_batch'] == 20 > ppo_epoch*1


def test_maac_is_unchanged():
    assert NATIVE['MAAC']['fixed'] == {'batch_size': 1024, 'buffer_length': 1000000, 'steps_per_update': 100,
                                       'num_updates': 4, 'discrete_action_mode': 'grid', 'reward_scale': 100.0,
                                       'norm_rews': 'true'}


# --- the screen and the pilot gate ------------------------------------------------------------------

def test_the_screen_trains_each_candidate_on_e1_with_the_development_seeds():
    # D-M3-24(5) screened on E1 with seed 901; SPEC-018 D-18.3 (owner 2026-12-04) screens with the 3 development
    # seeds: 3 algorithms x 8 candidates x 3 seeds = 72 attempts.
    from uc3m.application.training import fresh_campaign as fc
    config = fc.load_campaign_config(CONFIG, REPO)
    dag = fc.build_dag(config, REPO)
    screen = [t for t in dag.treatments if t.stage == 'hpo_screen']
    hpo = [t for t in dag.treatments if t.stage == 'hpo']
    seeds = set(config['seeds']['development'])
    assert seeds == {901, 902, 903}
    assert len(screen) == 3*8*3 and {t.scenario for t in screen} == {'E1'} and {t.seed for t in screen} == seeds
    assert len(hpo) == 3*8*9 and {t.scenario for t in hpo} == {'E1', 'E2', 'E3'}


def test_a_screen_outside_the_promoted_seeds_is_refused(tmp_path):
    from uc3m.application.training import fresh_campaign as fc
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['hpo_screen']['seeds'] = [1001]
    path = tmp_path/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload), encoding='utf-8')
    with pytest.raises(ValueError, match='subset'):
        fc.load_campaign_config(path, REPO)


def test_the_pilot_gate_needs_every_algorithm_to_improve(tmp_path, monkeypatch):
    # The robust form of the owner (2026-12-04; tests/fresh_training/test_wp_back_pilot_gate.py): 3 seeds, the
    # training episodes tagged by training_phase (MATD3's 3 warm-up episodes excluded), a t threshold on the noise
    # across seeds and a deterministic evaluation of the final checkpoint above the no-control reference.
    from tests.fresh_training import test_wp_back_pilot_gate as wp
    algorithms = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))['algorithms']
    assert algorithms == ['HAPPO', 'MATD3', 'MAAC']
    assert wp.gate_on(monkeypatch, tmp_path, wp.synthetic_attempts(tmp_path))['passed'] is True
    flat = {('MATD3', seed): [-1.14, -1.14, -1.14] for seed in wp.SEEDS}
    gate = wp.gate_on(monkeypatch, tmp_path, wp.synthetic_attempts(tmp_path, flat))
    assert gate['passed'] is False and gate['algorithms']['MATD3']['passed'] is False
    assert gate['algorithms']['HAPPO']['passed'] is True and gate['algorithms']['MAAC']['passed'] is True
    only_happo = {k: v for k, v in wp.synthetic_attempts(tmp_path).items() if k[0] == 'HAPPO'}
    missing = wp.gate_on(monkeypatch, tmp_path, only_happo)
    assert missing['algorithms']['MAAC']['passed'] is False and missing['passed'] is False


# --- one winner -------------------------------------------------------------------------------------

def _evaluation(inference=None):
    algorithms = {name: {'hypervolume_of_means': hv, 'hypervolume_bootstrap_se': 0.01, 'n_seeds': 12}
                  for name, hv in (('HAPPO', 0.30), ('MATD3', 0.25), ('MAAC', 0.10))}
    return {'campaign_complete': True, 'algorithms': algorithms, **({'inference': inference} if inference else {})}


def test_the_campaign_always_names_one_winner():
    from uc3m.application.evaluation.model_selection import select_best_model
    descriptive = select_best_model(_evaluation({'omnibus_p_holm': 0.3, 'posthoc_significant': False, 'winner': None}))
    assert descriptive['winner'] == 'HAPPO' and descriptive['winner_basis'] == 'descriptive_hypervolume'
    inferential = select_best_model(_evaluation({'omnibus_p_holm': 0.01, 'posthoc_significant': True,
                                                 'winner': 'MATD3'}))
    assert inferential['winner'] == 'MATD3' and inferential['winner_basis'] == 'inferential'
