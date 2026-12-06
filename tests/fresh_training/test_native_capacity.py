"""Native capacity without silent clamps (owner instruction 2026-11-01).

"los MADRL entrenan a su máxima potencia y su naturaleza sin restricciones":
each backend runs with its author/native capacity on 8760-step episodes on the
Colab GPUs of the modular notebook. Nothing is shrunk silently: when the
measured resources cannot hold the configuration, the run is refused before
training, with the numbers.
"""
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
NATIVE = REPO/'configs/algorithms/native.yaml'
EPISODE = 8760
# Measured on data/campaigns/iquitos_v1/splits/train_2023 (CityLearnV3BackendAdapter), the site before D-V6-62;
# its agent count is the joint observation over the local one.
OBS, JOINT_OBS, ACT = 357, 6069, 44
AGENTS = JOINT_OBS // OBS


def _native():
    return yaml.safe_load(NATIVE.read_text(encoding='utf-8'))


# --- native.yaml ----------------------------------------------------------------------------------------

def test_native_config_has_no_clamps_and_declares_runtime_requirements():
    native = _native()
    for name, row in native['algorithms'].items():
        assert 'native_clamps' not in row, name
        requirements = row['runtime_requirements']
        assert set(requirements) >= {'min_ram_gib', 'min_vram_gib'}, name
        assert requirements['min_ram_gib'] > 0
        assert row['optimizer_owners'], name          # owned by another session, kept
    assert set(native['algorithms']) == {'HAPPO', 'MATD3', 'MAAC'}   # SPEC-015 D-M3-26


def test_off_policy_replay_holds_five_episodes_or_the_whole_run():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from citylearn_v3_training_common import effective_matd3_per_policy_buffer_size
    native = _native()['algorithms']
    # SPEC-016 D-V6-62: one policy per building of the configured dataset (14 since iquitos_v6_trial14).
    from tests.fresh_training.test_attempt_acceptance import CAMPAIGN_AGENTS
    total = int(native['MATD3']['fixed']['buffer_size'])
    assert total == 5*EPISODE*CAMPAIGN_AGENTS == 613200
    per_policy = effective_matd3_per_policy_buffer_size(total, num_agents=CAMPAIGN_AGENTS)
    assert per_policy == 5*EPISODE
    # MAAC keeps its author's 1e6 transitions (SPEC-015 D-M3-5); the launcher's lossless bound
    # still holds the whole run of the longest stage (20 episodes since D-M3-17; the bound checks 50).
    longest = max(int(stage['episodes']) for stage in yaml.safe_load(
        (REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['stages'].values())
    assert longest == 20
    assert int(native['MAAC']['fixed']['buffer_length']) >= 50*EPISODE + EPISODE >= longest*EPISODE + EPISODE


def test_the_estimators_reproduce_the_historical_iquitos_v1_numbers():
    # With the v1 dims above the estimators give the numbers that were declared then; the current
    # requirements are bound to the ACTIVE dataset in test_runtime_requirements.py.
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from citylearn_v3_training_common import effective_matd3_per_policy_buffer_size, estimate_matd3_replay_ram_gib
    per_policy = effective_matd3_per_policy_buffer_size(5*EPISODE*AGENTS, num_agents=AGENTS)
    assert estimate_matd3_replay_ram_gib(per_policy_buffer=per_policy, num_agents=AGENTS, obs_dim=OBS,
                                         share_obs_dim=JOINT_OBS, act_dim=ACT) == pytest.approx(35.8, abs=0.05)


# --- pre-launch resource check ----------------------------------------------------------------------

def _requirements():
    return {name: row['runtime_requirements'] for name, row in _native()['algorithms'].items()}


def test_resource_check_refuses_insufficient_ram_and_vram():
    from uc3m.adapters.algorithms import native_entrypoint as ne
    requirements = _requirements()['MAAC']
    short_ram = requirements['min_ram_gib'] - 1.0 - ne.RESOURCE_TOLERANCE_GIB
    short_vram = requirements['min_vram_gib'] - 1.0 - ne.RESOURCE_TOLERANCE_GIB
    low_ram = ne.check_runtime_resources('MAAC', requirements, episode_time_steps=EPISODE,
                                         measure=lambda: {'ram_gib': short_ram, 'vram_gib': 200.0})
    assert not low_ram['accepted'] and 'insufficient_resources:MAAC:ram' in low_ram['reasons']
    low_vram = ne.check_runtime_resources('MAAC', requirements, episode_time_steps=EPISODE,
                                          measure=lambda: {'ram_gib': 500.0, 'vram_gib': short_vram})
    assert 'insufficient_resources:MAAC:vram' in low_vram['reasons']
    no_gpu = ne.check_runtime_resources('MAAC', requirements, episode_time_steps=EPISODE,
                                        measure=lambda: {'ram_gib': 500.0, 'vram_gib': None})
    assert 'insufficient_resources:MAAC:vram' in no_gpu['reasons']
    ok = ne.check_runtime_resources('MAAC', requirements, episode_time_steps=EPISODE,
                                    measure=lambda: {'ram_gib': 500.0, 'vram_gib': 200.0})
    assert ok['accepted'] and ok['reasons'] == [] and ok['measured']['ram_gib'] == 500.0


def test_resource_check_does_not_bind_short_smoke_episodes():
    from uc3m.adapters.algorithms import native_entrypoint as ne
    check = ne.check_runtime_resources('MATD3', _requirements()['MATD3'], episode_time_steps=168,
                                       measure=lambda: {'ram_gib': 12.0, 'vram_gib': None})
    assert check['accepted'] and check['enforced'] is False
    assert check['measured'] == {'ram_gib': 12.0, 'vram_gib': None}


def test_measure_runtime_resources_reports_real_numbers():
    from uc3m.adapters.algorithms import native_entrypoint as ne
    measured = ne.measure_runtime_resources()
    assert measured['ram_gib'] > 0
    assert measured['vram_gib'] is None or measured['vram_gib'] > 0
