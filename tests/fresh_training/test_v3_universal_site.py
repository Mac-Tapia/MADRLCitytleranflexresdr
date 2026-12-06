"""SPEC-017 FR-017.6 acceptance: a synthetic cold site with 3 buildings (not 14) and electric heating, and a minimal
reference backend beyond the three of the thesis, run an episode on the CityLearn v3 layer without editing it.

The site is internal test data, never a published example (SPEC-019 D-19.3): round synthetic values, no real place.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from citylearn.v3 import backend_contract as bc
from citylearn.v3.environment import make_citylearn_v3_env

N_BUILDINGS, STEPS, HOURS = 3, 48, 12
SET_POINT, OUTDOOR = 21.0, 2.0


def _write_site(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    weather = {'outdoor_dry_bulb_temperature': OUTDOOR, 'outdoor_relative_humidity': 60.0,
               'diffuse_solar_irradiance': 0.0, 'direct_solar_irradiance': 0.0}
    weather.update({f'{c}_predicted_{k}': v for c, v in list(weather.items()) for k in (1, 2, 3)})
    pd.DataFrame(weather, index=range(STEPS)).to_csv(root/'weather.csv', index=False)
    pd.DataFrame({'electricity_pricing': 0.1, **{f'electricity_pricing_predicted_{k}': 0.1 for k in (1, 2, 3)}},
                 index=range(STEPS)).to_csv(root/'pricing.csv', index=False)
    pd.DataFrame({'carbon_intensity': 0.2}, index=range(STEPS)).to_csv(root/'carbon_intensity.csv', index=False)
    buildings = {}
    for b in range(N_BUILDINGS):
        name = f'Building_{b}'
        pd.DataFrame({'month': 7, 'hour': np.arange(STEPS) % 24 + 1, 'minutes': 0, 'day_type': 1,
                      'daylight_savings_status': 0, 'indoor_dry_bulb_temperature': 18.0,
                      'average_unmet_cooling_setpoint_difference': 0.0, 'indoor_relative_humidity': 50.0,
                      'non_shiftable_load': 2.0 + b, 'dhw_demand': 0.0, 'cooling_demand': 0.0,
                      'heating_demand': 5.0, 'solar_generation': 0.0, 'hvac_mode': 2, 'occupant_count': 10},
                     index=range(STEPS)).to_csv(root/f'{name}.csv', index=False)
        buildings[name] = {
            'include': True, 'energy_simulation': f'{name}.csv', 'weather': 'weather.csv',
            'carbon_intensity': 'carbon_intensity.csv', 'pricing': 'pricing.csv',
            'inactive_observations': [], 'inactive_actions': [], 'type': 'citylearn.v3.thermal.ISO13790Building',
            'dynamics': {'type': 'citylearn.v3.thermal.ISO13790Dynamics',
                         'attributes': {'floor_area_m2': 500.0, 'envelope_w_m2k': 1.5, 'solar_aperture_fraction': 0.02,
                                        'ventilation_m3_s': 0.2, 'set_point': SET_POINT, 'pressure_kpa': 65.0}},
            'heating_device': {'type': 'citylearn.energy_model.ElectricHeater', 'autosize': False,
                               'attributes': {'nominal_power': 50.0, 'efficiency': 0.95}}}
    observations = ('hour', 'outdoor_dry_bulb_temperature', 'indoor_dry_bulb_temperature', 'non_shiftable_load',
                    'net_electricity_consumption')
    schema = {'random_seed': 0, 'root_directory': str(root), 'central_agent': False,
              'simulation_start_time_step': 0, 'simulation_end_time_step': STEPS - 1, 'episode_time_steps': STEPS,
              'rolling_episode_split': False, 'random_episode_split': False, 'seconds_per_time_step': 3600,
              'observations': {k: {'active': True, 'shared_in_central_agent': k in observations[:2]}
                               for k in observations},
              'actions': {'heating_device': {'active': True}},
              'agent': {'type': 'citylearn.agents.base.BaselineAgent', 'attributes': {}},
              'reward_function': {'type': 'citylearn.reward_function.RewardFunction', 'attributes': {}},
              'buildings': buildings}
    path = root/'schema.json'
    path.write_text(json.dumps(schema), encoding='utf-8')
    return path


def _random_policy(environment, seed):
    rng = np.random.default_rng(seed)
    return lambda observations: {agent: rng.uniform(environment.action_space(agent).low,
                                                    environment.action_space(agent).high)
                                 for agent in observations}


@pytest.fixture
def env(tmp_path):
    environment = make_citylearn_v3_env(schema_path=_write_site(tmp_path/'site'), scenario='E1', seed=0,
                                        episode_time_steps=24)
    yield environment
    environment.close()


def _buildings(environment):
    for attr in ('citylearn_env', 'env', '_env'):
        if hasattr(environment, attr):
            return getattr(environment, attr).buildings
    raise AssertionError('the Dec-POMDP wrapper does not expose its CityLearn environment')


def test_a_cold_site_of_three_buildings_and_a_new_backend_run_an_episode_without_editing_the_layer(env):
    report = bc.check_contract(env)
    assert report.passed, report.failures
    assert report.n_agents == N_BUILDINGS                       # any number of buildings, not the 14 of Iquitos
    bc.register_backend(bc.MADRLBackend(name='REFERENCE_UNIVERSAL', action_interface='continuous',
                                        reward='per_agent', uses_global_state=False,
                                        adapter='citylearn.dec_pomdp:CityLearnDecPOMDPEnv',
                                        policy_factory=_random_policy, source='FR-017.6 acceptance test'))
    try:
        result = bc.run_smoke_episode(env, 'REFERENCE_UNIVERSAL', steps=HOURS, seed=1)
    finally:
        bc.unregister_backend('REFERENCE_UNIVERSAL')
    assert result.steps == HOURS and result.agents == N_BUILDINGS and np.isfinite(result.total_reward)
    for building in _buildings(env):
        assert type(building).__name__ == 'ISO13790Building'
        heat = np.asarray(building.energy_simulation.heating_demand[:HOURS], dtype=float)
        indoor = float(building.energy_simulation.indoor_dry_bulb_temperature[HOURS - 1])
        assert heat.sum() > 0.0                                 # the heater ran on the cold site
        assert indoor > OUTDOOR + 10.0                          # and kept the zone far above the 2 C outdoors
