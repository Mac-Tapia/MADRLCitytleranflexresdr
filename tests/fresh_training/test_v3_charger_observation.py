"""SPEC-016 D-V6-49: charger observations aggregated per vehicle class in the CityLearn v3 layer.

Each socket stays its own action, but an agent observes, per vehicle class of its building, the share of sockets
occupied, the mean SOC connected, the pending energy, the next departure and the share incoming, instead of seven
values per socket. The same for the 3 MADRL (every backend adapter goes through the v3 Dec-POMDP).
SPEC-016 D-V6-111 (audit finding I3, 2026-12-05): besides the class aggregates, every controlled socket is observed
with four values (connected, SOC, pending energy, hours to departure), so the agent knows which socket holds which
vehicle (CityLearn v2, Nweye et al. 2025; EV2Gym, Orfanoudakis et al. 2025).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from citylearn.v3.environment import make_citylearn_v3_env

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SCHEMA = REPO/CAMPAIGN['dataset_root']/'splits/train_2023/schema.json'
sys.path.insert(0, str(REPO/'tools/dataset'))
import building_ids as bi  # noqa: E402

# SPEC-016 D-V6-74: trial15 names the buildings Building_0..13; probes look them up by inventory ID.
Building_1 = bi.dataset_name(json.loads(SCHEMA.read_text(encoding='utf-8')), 1) if SCHEMA.is_file() else None
# Building_1 has the largest fleet of the site, with the three classes (SPEC-016 D-V6-62)
FEATURES = ('occupied_fraction', 'soc_mean', 'pending_kwh', 'next_departure_h', 'incoming_fraction',
            'queue_count', 'queue_pending_kwh')      # D-V6-91 (owner 2026-12-05): the online queue, two per class


@pytest.fixture(scope='module')
def env():
    environment = make_citylearn_v3_env(schema_path=SCHEMA, scenario='E1', seed=0, episode_time_steps=48)
    yield environment
    environment.close()


SOCKET_FEATURES = ('connected', 'soc', 'pending_kwh', 'departure_h')


def test_every_agent_observes_its_classes_and_four_values_per_socket(env):
    names = env.observation_names(Building_1)
    b3 = next(b for b in env.env.buildings if b.name == Building_1)
    sockets = [f'ev_socket_{c.charger_id}_{f}' for c in b3.electric_vehicle_chargers for f in SOCKET_FEATURES]
    # D-V6-111: four per socket, in the building's charger order, never the seven native values of each socket
    assert [n for n in names if n.startswith('ev_socket_')] == sockets
    assert not any(n.startswith('electric_vehicle_charger_') for n in names)
    for kind in ('moto', 'mototaxi', 'pickup'):
        assert all(f'ev_{kind}_{f}' in names for f in FEATURES)
    actions = env.action_space(Building_1).shape[0]
    assert actions >= len(b3.electric_vehicle_chargers)              # every socket is still an action


def test_aggregates_match_the_chargers_of_the_building(env):
    observations, _ = env.reset()
    zero = {a: np.zeros(env.action_space(a).shape, dtype=np.float32) for a in env.possible_agents}
    for _ in range(10):                                              # into the morning arrivals
        observations, *_ = env.step(zero)
    names = env.observation_names(Building_1)
    values = dict(zip(names, observations[Building_1]))
    b3 = next(b for b in env.env.buildings if b.name == Building_1)
    sockets = [c for c in b3.electric_vehicle_chargers if '_moto_' in c.charger_id]
    t = b3.time_step
    connected = [c for c in sockets if c.charger_simulation.electric_vehicle_charger_state[t] == 1]
    expected = len(connected)/len(sockets)
    normalized = env.observation_space(Building_1).high.max() <= 1.0 + 1e-6
    assert values['ev_moto_occupied_fraction'] == pytest.approx(expected, abs=1e-5)
    if connected and not normalized:
        socs = [float(c.connected_electric_vehicle.battery.soc[t - 1]) for c in connected]
        assert values['ev_moto_soc_mean'] == pytest.approx(np.mean(socs), abs=1e-4)


def test_connected_vehicles_are_observed_with_their_simulated_soc(env):
    # SPEC-015 D-M3-23: soc[t] of a connected vehicle is written only when the next step charges it, so the
    # aggregate read 0.000 for every connected vehicle (probe of 2026-12-02: true SOC 0.48-1.0, observed 0). The
    # observation now reads the last simulated SOC, as CityLearn's own charger observation does.
    env.reset()
    half = {a: np.full(env.action_space(a).shape, 0.5, dtype=np.float32) for a in env.possible_agents}
    seen = 0
    for _ in range(20):
        observations, *_ = env.step(half)
        b3 = next(b for b in env.env.buildings if b.name == Building_1)
        t = b3.time_step
        values = dict(zip(env.observation_names(Building_1), observations[Building_1]))
        for kind in ('moto', 'mototaxi', 'pickup'):
            sockets = [c for c in b3.electric_vehicle_chargers if f'_{kind}_' in c.charger_id]
            connected = [c for c in sockets if c.charger_simulation.electric_vehicle_charger_state[t] == 1
                         and c.connected_electric_vehicle is not None]
            if not connected:
                continue
            true_mean = float(np.mean([c.connected_electric_vehicle.battery.soc[t - 1] for c in connected]))
            assert true_mean > 0
            assert values[f'ev_{kind}_soc_mean'] == pytest.approx(true_mean, abs=1e-4)   # normalized bound is 1
            seen += 1
    assert seen, 'no connected vehicle in the probe window'


def test_the_operational_gate_runs_the_3_backends_on_the_aggregated_observation():
    from citylearn.v3.backend_contract import operational_gate
    result = operational_gate(SCHEMA, steps=1, seed=0)
    assert result.passed, result.failures
    assert set(result.backends) >= {'HAPPO', 'MATD3', 'MAAC'}
