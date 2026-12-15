"""SPEC-016 D-V6-102 (owner 2026-12-05): the Dec-POMDP tuple written in docs/architecture/tupla_dec_pomdp.json is the
one the code builds, and every agent satisfies the universal dimensions of the model.

d_o_i = b_i + 7 c_i + 4 s_i + |G| + |F| + 2 (normalized; b_i = 21, or 22 with a DHW tank, D-V6-108; s_i sockets,
D-V6-111; 2 = debt and remaining time, D-V6-112), d_a_i = 2 + n_ch_i + h_i, d_s = sum_i d_o_i + |E|.
"""
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO/'tools/thesis/dec_pomdp_tuple.py'


@pytest.fixture(scope='module')
def measured():
    spec = importlib.util.spec_from_file_location('dec_pomdp_tuple', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, module.measure()


def test_the_written_tuple_is_the_one_the_code_builds(measured):
    module, tuple_ = measured
    assert json.loads(module.OUT_JSON.read_text(encoding='utf-8')) == json.loads(json.dumps(tuple_))


def test_the_connection_point_limits_import_only(measured):
    # SPEC-016 D-V6-135 (owner 2026-12-15): the export limit is None, kept as None (the build crashed on it once)
    _, t = measured
    assert t['grid_connection']['export_kw'] is None and t['grid_connection']['import_kw'] > 0


def test_every_agent_satisfies_the_universal_dimensions(measured):
    from citylearn.dec_pomdp import CityLearnDecPOMDPEnv
    from citylearn.v3.bill import FIELDS
    _, t = measured
    grid, bill = len(CityLearnDecPOMDPEnv.GRID_FIELDS), len(FIELDS)
    for agent in t['agents']:
        c, s = len(agent['vehicle_classes']), agent['chargers']
        tank = int('dhw_storage' in agent['actions'])
        # SPEC-016 D-V6-120: a building without battery has neither the BESS action nor its SOC observation
        bess = int('electrical_storage' in agent['actions'])
        assert ('electrical_storage_soc' in agent['observations']) is bool(bess), agent['agent']
        assert agent['own_values'] == 20 + bess + tank, agent['agent']
        # debt + remaining fraction (D-V6-112) + the pending direct CO2 credit where the direct term applies (D-V6-125)
        credit = int('ev_direct_co2_credit' in agent['observations'])
        assert agent['d_o'] == agent['own_values'] + 7*c + 4*s + grid + bill + 2 + credit, agent['agent']
        assert agent['observation_blocks'].get('vehiculos_por_toma', 0) == 4*s, agent['agent']
        assert agent['observations'][-1] == 'episode_remaining_fraction', agent['agent']
        assert agent['d_a'] == 1 + bess + s + tank, agent['agent']
        assert 'cooling_device' in agent['actions']
        assert agent['observation_bounds'] == [0.0, 1.0]
    # iquitos_v6_trial29: every building has a BESS (D-V6-130 raises it to the design night); none has a DHW tank
    assert sum('electrical_storage' not in a['actions'] for a in t['agents']) == 0
    assert sum('dhw_storage' in a['actions'] for a in t['agents']) == 0                # SPEC-016 D-V6-127
    assert t['critic_state_dim'] == t['sum_d_o'] + len(t['critic_extra'])
    assert len(t['agents']) == 14 and t['reward_aggregation'] == 'team_mean'
    assert set(t['scenarios']) == {'E1', 'E2', 'E3'}
    for scenario in t['scenarios'].values():
        assert sum(scenario['axis_weights'].values()) == pytest.approx(1.0)
