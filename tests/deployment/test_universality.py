"""SPEC-019 D-19.3(b) and FR-019.3: the deployment chain is universal, checked with data internal to the test.

A synthetic cold site with 5 buildings (not the 14 of Iquitos), electric heating, two connection points in the SEIN
and a reference backend goes through every deployment gate without editing code: site template (FR-019.1/019.7),
data checklist (FR-019.2), partition by connection point (FR-019.10), coordination with the grid operators and
projection (FR-019.8/019.9), per-building safety layer (FR-019.4, D-19.4(c)), compute plan (FR-019.11) and, when the CityLearn
submodule is present, one v3 episode per team with the reference backend (SPEC-017 FR-017.3).

Nothing here is a site, a dataset or a result (D-19.3(b)): round synthetic values in a temporary folder.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from uc3m.application.deployment import compute_plan as cp
from uc3m.application.deployment import data_checklist as dc
from uc3m.application.deployment import grid_coordination as gc
from uc3m.application.deployment import partition as pt
from uc3m.application.deployment import safety_layer as sl
from uc3m.application.deployment import site_template as st

from tests.deployment.conftest import LINK

N_BUILDINGS, STEPS, HOURS = 5, 48, 12
OUTDOOR, SET_POINT = 2.0, 21.0
ASSIGNMENT = {'Building_0': 'P1', 'Building_1': 'P1', 'Building_2': 'P1', 'Building_3': 'P2', 'Building_4': 'P2'}
NOW = datetime(2027, 7, 1, 19, tzinfo=timezone(timedelta(hours=-5)))


def _cold_schema(root: Path) -> Path:
    """A cold site with electric heating, in the CityLearn v3 schema format (as SPEC-017 FR-017.6 acceptance)."""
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
    schema = {'random_seed': 0, 'root_directory': None, 'central_agent': False,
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


@pytest.fixture
def cold_site(tmp_path, site_writer, buildings_writer):
    site = site_writer(tmp_path/'site', assignment=ASSIGNMENT)
    buildings_writer(tmp_path/'site/bills', N_BUILDINGS)
    return site, _cold_schema(tmp_path/'dataset')


def test_every_deployment_gate_passes_on_a_cold_site_of_five_buildings(cold_site, record_factory):
    site_path, schema_path = cold_site
    repo = site_path.parent
    # FR-019.1 / FR-019.7: the site is complete, with its connection points and their limits
    report = st.check_site(site_path, repo=repo)
    assert report.ok, [str(i) for i in report.issues]
    raw = yaml.safe_load(site_path.read_text(encoding='utf-8'))
    points = {p.id: p for p in st.connection_points(raw, repo)}
    # FR-019.2: the minimum data of every building, before building anything
    checklist = dc.check_folder(repo/raw['building_data']['bills_dir'])
    assert checklist.ok and len(checklist.buildings) == N_BUILDINGS
    # FR-019.10: one team per connection point, from the existing schema
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    teams = pt.partition_schema(schema, pt.declared(st.building_assignment(raw, repo)),
                                root_directory=schema_path.parent)
    assert [(t.point, len(t.buildings)) for t in teams] == [('P1', 3), ('P2', 2)]
    # FR-019.8 / FR-019.9: each point under its own limits and the operator's condition
    condition = gc.SystemCondition('normal', NOW + timedelta(hours=1), 'COES')
    for team in teams:
        decision = gc.decide_point(points[team.point].limits(), NOW, condition=condition)
        assert decision.mode == gc.MADRL
        dispatch = [gc.BuildingDispatch(b, team.point, 10.0, (200.0,)) for b in team.buildings]
        projection = gc.project_point(dispatch, decision)
        assert projection.projected_kw <= decision.import_limit_kw + 1e-9
    # FR-019.4: the per-building guard on the heating action
    guard = sl.guard_building({'indoor_temperature': 19.0}, {'indoor_temperature': (10.0, 25.0)}, [0.4],
                              [(0.0, 1.0)], [1.0])
    assert guard.source == sl.POLICY
    # FR-019.11: compute plan of the two teams from (synthetic) pilot records
    record = record_factory('r1', 'REFERENCE', agents=N_BUILDINGS, episodes=1, wall_s=50.0, ram_gib=1.0,
                            vram_gib=1.0)
    plan = cp.concession_plan([record], {t.point: len(t.buildings) for t in teams}, episodes=2,
                              memory_budget_gib=4.0, memory_budget_source='synthetic device of the test')
    assert plan.algorithms['REFERENCE'].oversized == () and plan.algorithms['REFERENCE'].max_team_agents == 20


def test_each_team_runs_a_v3_episode_with_a_reference_backend(cold_site):
    bc = pytest.importorskip('citylearn.v3.backend_contract')
    from citylearn.v3.environment import make_citylearn_v3_env
    _, schema_path = cold_site
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    teams = pt.partition_schema(schema, pt.declared(ASSIGNMENT), root_directory=schema_path.parent)

    def policy_factory(environment, seed):
        rng = np.random.default_rng(seed)
        return lambda observations: {agent: rng.uniform(environment.action_space(agent).low,
                                                        environment.action_space(agent).high)
                                     for agent in observations}

    bc.register_backend(bc.MADRLBackend(name='REFERENCE_DEPLOYMENT', action_interface='continuous',
                                        reward='per_agent', uses_global_state=False,
                                        adapter='citylearn.dec_pomdp:CityLearnDecPOMDPEnv',
                                        policy_factory=policy_factory, source='SPEC-019 FR-019.3 acceptance test'))
    try:
        for team in teams:
            path = schema_path.parent/f'team_{team.point}.json'
            path.write_text(json.dumps(team.schema), encoding='utf-8')
            env = make_citylearn_v3_env(schema_path=path, scenario='E1', seed=0, episode_time_steps=24)
            try:
                report = bc.check_contract(env)
                assert report.passed, report.failures
                assert report.n_agents == len(team.buildings)          # each team is its own Dec-POMDP
                result = bc.run_smoke_episode(env, 'REFERENCE_DEPLOYMENT', steps=HOURS, seed=1)
                assert result.steps == HOURS and result.agents == len(team.buildings)
                assert np.isfinite(result.total_reward)
            finally:
                env.close()
    finally:
        bc.unregister_backend('REFERENCE_DEPLOYMENT')
