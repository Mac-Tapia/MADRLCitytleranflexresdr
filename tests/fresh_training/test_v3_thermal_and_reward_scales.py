"""SPEC-015 D-M3-23: the v3 layer's thermostat, observed indoor temperature and per-building reward references.

Probes of 2026-12-02 on train_2023: full cooling drove the 5R1C air of Building_1 to -24.35 C while every agent
observed, and the comfort penalty priced, the uncontrolled data temperature (25.33 C whatever the action); and with
one 20 kWh reference for every building of the dataset then active (iquitos_v6_trial13, the site before D-V6-62) the
carbon terms of five buildings, Building_7 and Building_8 among them, sat at term_bound in 88-100 % of the hours. All of it lives in citylearn/v3 (thermal, reward) and the v3 Dec-POMDP, never in the v2 original.
Since SPEC-016 D-V6-62 the probes use site buildings: Building_0 and the large loads Building_7 and Building_8 that saturated.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from citylearn.v3.environment import make_citylearn_v3_env
from citylearn.v3.thermal import ISO13790Building

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SCHEMA = REPO/CAMPAIGN['dataset_root']/'splits/train_2023/schema.json'
sys.path.insert(0, str(REPO/'tools/dataset'))
import building_ids as bi  # noqa: E402

# SPEC-016 D-V6-74, D-V6-118: one code, Building_0..13; probes look them up by that number.
_NAMES = json.loads(SCHEMA.read_text(encoding='utf-8')) if SCHEMA.is_file() else None
Building_0, Building_7, Building_8 = ((bi.dataset_name(_NAMES, 0), bi.dataset_name(_NAMES, 7), bi.dataset_name(_NAMES, 8))
                 if _NAMES else (None, None, None))


def _env():
    return make_citylearn_v3_env(schema_path=SCHEMA, scenario='E1', seed=0, episode_time_steps=48,
                                 normalize_observations=False)


def _cooling(env, level):
    core = getattr(env.env, 'unwrapped', env.env)
    actions = {}
    for index, agent in enumerate(env.possible_agents):
        vector = np.zeros(env.action_space(agent).shape, dtype=np.float32)
        for j, name in enumerate(core.action_names[index]):
            if 'cooling' in name:
                vector[j] = level
        actions[agent] = vector
    return core, actions


@pytest.mark.parametrize('level', [0.0, 1.0])
def test_the_agents_observe_the_air_their_cooling_leaves_and_never_below_the_comfort_band(level):
    env = _env()
    env.reset()
    core, actions = _cooling(env, level)
    buildings = [b for b in core.buildings if isinstance(b, ISO13790Building)]
    assert buildings
    for _ in range(14):
        observations, *_ = env.step(actions)
        for building in buildings:
            t = building.time_step
            simulated = float(building.energy_simulation.indoor_dry_bulb_temperature[t - 1])
            floor = building.dynamics.set_point - float(building.energy_simulation.comfort_band[t - 1])
            # never colder than the comfort edge, unless the as-billed operation itself goes colder
            as_billed_air = float(building.energy_simulation.indoor_dry_bulb_temperature_without_control[t - 1])
            assert simulated >= min(floor, as_billed_air) - 0.5, (building.name, simulated)
            values = dict(zip(env.observation_names(building.name), observations[building.name]))
            assert values['indoor_dry_bulb_temperature'] == pytest.approx(simulated, abs=1e-3)
    env.close()


def test_full_cooling_changes_what_the_agent_observes():
    seen = {}
    for level in (0.0, 1.0):
        env = _env()
        env.reset()
        core, actions = _cooling(env, level)
        for _ in range(14):
            observations, *_ = env.step(actions)
        seen[level] = dict(zip(env.observation_names(Building_0), observations[Building_0]))[
            'indoor_dry_bulb_temperature']
        env.close()
    assert seen[1.0] < seen[0.0] - 1.0


def test_the_reward_baseline_is_the_kpi_baseline_and_sees_the_air_conditioning():
    # SPEC-015 D-M3-23: baseline_net was net - storage - commanded EV energy, so the agent's own cooling sat inside
    # its baseline and carbon_delta/cost_delta never saw it. It is now evaluate_v2's reference of each step.
    from citylearn.v3.baseline import uncontrolled_net_kwh
    env = _env()
    env.reset()
    core, actions = _cooling(env, 1.0)
    for vector in actions.values():
        vector[:] = np.where(vector == 0, 0.5, vector)     # BESS and EV move too
    reward = core.reward_function
    recorded = {b.name: [] for b in core.buildings}
    for _ in range(20):
        env.step(actions)
        for building, component in zip(core.buildings, reward._last_component_breakdown['components']):
            recorded[building.name].append(component['baseline_net'])
    differs = 0
    for building in core.buildings:
        expected = np.asarray(building.net_electricity_consumption_without_storage_and_partial_load, dtype=float)[:20]
        assert np.allclose(recorded[building.name], expected, atol=1e-4), building.name
        assert np.allclose([uncontrolled_net_kwh(building, t) for t in range(20)], expected, atol=1e-4)
        differs += not np.allclose(expected, np.asarray(building.net_electricity_consumption, dtype=float)[:20])
    assert differs   # full cooling, BESS and EV move the controlled net away from the reference
    env.close()


def _ci_import_run(action):
    """Saturation share and mean normalized carbon_ci_import per building over a 48-step window."""
    env = make_citylearn_v3_env(schema_path=SCHEMA, scenario='E1', seed=0, episode_time_steps=48)
    env.reset()
    core = getattr(env.env, 'unwrapped', env.env)
    reward = core.reward_function
    actions = {a: np.full(env.action_space(a).shape, action, dtype=np.float32) for a in env.possible_agents}
    saturated, norms = np.zeros(len(core.buildings)), []
    for _ in range(47):
        env.step(actions)
        components = reward._last_component_breakdown['components']
        saturated += [c['sat_carbon_ci_import'] for c in components]
        norms.append([c['norm_carbon_ci_import'] for c in components])
    names = [b.name for b in core.buildings]
    env.close()
    return names, reward, saturated/47, np.mean(norms, axis=0)


def test_each_building_reward_reference_follows_its_own_load_and_the_terms_stop_saturating():
    # SPEC-015 D-M3-25 (2026-12-03): each term is divided by its own mean magnitude without control, per building
    # (carbon_import_term for carbon_ci_import), so without control it has mean magnitude about 1 and does not sit at
    # term_bound (with one 20 kWh reference five buildings, Building_7 and Building_8 among them, saturated in 88-100 % of the hours). A policy
    # that imports much more than the uncontrolled run is clipped at term_bound = 4 x that mean by design: holding
    # BESS, EV and cooling at 0.5 for 47 h imports 5-6 x more and saturates up to about half of the steps (measured
    # on trial14 2026-12-03), so the D-M3-23 check "< 25 % at 0.5" no longer describes the reward.
    names, reward, sat_idle, norm_idle = _ci_import_run(0.0)
    scales = dict(zip(names, reward.metadata['building_reference_scales']))
    assert scales[Building_7] > 10 and scales[Building_8] > 10 and min(scales.values()) >= 1.0
    refs = np.asarray(reward._baseline_refs['carbon_import_term'], dtype=float)
    assert reward._baseline_refs['method'] == 'uncontrolled_mean_magnitude'
    assert refs.size == len(names) and (refs > 0).all() and refs.max() > 10*refs.min()   # each building its own
    assert sat_idle.max() < 0.10, dict(zip(names, sat_idle.round(2)))
    assert norm_idle.max() < 1.5, dict(zip(names, norm_idle.round(2)))
    _, _, sat_half, norm_half = _ci_import_run(0.5)
    assert (norm_half > norm_idle).all()          # the term sees the extra import of the control
    assert sat_half.max() < 1.0, dict(zip(names, sat_half.round(2)))   # graded, never a constant penalty
