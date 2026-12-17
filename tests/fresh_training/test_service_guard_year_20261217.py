"""SPEC-016 D-V6-140: on the campaign's own dataset no policy can fail the comfort check of the service gate.

factura_v30 reached its HPO promotion before anybody saw that the 48 attempts failed the gate. This check runs the 5R1C
of every building over a whole year with requests of 0, small, 0.25 and random, before any training.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'CityLearn'))


def _dataset():
    config = yaml.safe_load((ROOT/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    return ROOT/config['dataset_root']/'splits'


def _hot_hours(building, action) -> int:
    sim, hot = building.energy_simulation, 0
    building.dynamics.reset()
    for t in range(len(sim.cooling_demand_without_control) - 1):
        building.time_step = building.cooling_device.time_step = t
        building.update_cooling_demand(action(building))
        building.update_indoor_dry_bulb_temperature()
        set_point = float(sim.indoor_dry_bulb_temperature_cooling_set_point[t])
        hot += (set_point > 0.0 and float(sim.occupant_count[t]) >= 1.0
                and float(sim.indoor_dry_bulb_temperature[t]) > set_point + float(sim.comfort_band[t]))
    return hot


@pytest.mark.parametrize('split', ['train_2023', 'validation_2024'])
def test_no_cooling_request_leaves_more_hot_hours_than_the_as_billed_operation(split):
    schema = _dataset()/split/'schema.json'
    if not schema.is_file():
        pytest.skip(f'{split} is not on this machine')
    from citylearn.citylearn import CityLearnEnv
    from citylearn.v3 import service_guard, thermal
    hours = {}
    import numpy as np
    draw = np.random.default_rng(901)
    for name, action in (('guard', lambda b: service_guard.cooling_action(b, 0.0)),
                         # a small request closes the windows of the 5R1C: it once left hot hours a zero one did not
                         ('small', lambda b: service_guard.cooling_action(b, 0.1)),
                         ('quarter', lambda b: service_guard.cooling_action(b, 0.25)),
                         ('random', lambda b: service_guard.cooling_action(b, float(draw.choice([0, .25, .5, .75, 1])))),
                         ('billed', thermal.as_billed_cooling_action)):
        env = CityLearnEnv(str(schema), central_agent=False)
        env.reset()
        assert all(b._service_guard for b in env.buildings)
        hours[name] = {b.name: _hot_hours(b, action) for b in env.buildings}
    # 0, not only <= the as-billed hours: the no-control reference runs with the guard too, and the gate of D-M3-64
    # admits nothing above it
    for name in ('guard', 'small', 'quarter', 'random'):
        assert sum(hours[name].values()) == 0, (name, hours)
