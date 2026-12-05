"""SPEC-018 D-18.10 / SPEC-016 D-V6-70: the no-control reference charges every EV unmanaged.

The uc3m no-control reference (``NoStorageReferencePolicy``) must be the same reference as CityLearn's reward and
KPI baseline (``citylearn.v3.baseline.uncontrolled_ev_charging``): every connected EV charges at once at the nominal
power of its socket until it is full or leaves, never discharges, and the BESS stays idle. Before D-18.10 it copied
the RBC's EV actions.

Real 48-step episode of train_2023 of the configured dataset (scenario E1, seed 901); nothing is trained.
"""
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
CAMPAIGN = REPO/CONFIG['dataset_root']
STEPS = 48
# The analytic reference mirrors the standby loss (a pre-D-V6-71 dataset such as trial14 carries CityLearn's random
# 0.0071/h, which a full 98.4 kWh pickup recharges at 0.768 kWh per connected hour), the first-hour arrival and a
# socket change without an hour away; it leaves out only the capacity degradation (about 1e-5 kWh per step).
# Measured on trial14 E1 seed 901 (2026-12-04): every building within 1e-3 kWh of 3-540 kWh. 2 % -> 0.1 %.
ENERGY_RTOL = 1e-3


def _probe():
    from uc3m.adapters.citylearn.policy_inference import NoStorageReferencePolicy

    class Probe(NoStorageReferencePolicy):
        """The reference unchanged; it keeps what reached the simulator and the CityLearn core of the episode."""

        def build_env(self, *args, **kwargs):
            adapter = super().build_env(*args, **kwargs)
            self.sent = []
            original = adapter._step

            def step(action_dict):
                self.sent.append({agent: np.asarray(value, dtype=np.float64).copy()
                                  for agent, value in action_dict.items()})
                return original(action_dict)
            adapter._step = step
            return adapter
    return Probe()


def test_the_no_control_reference_charges_every_ev_at_once_and_never_moves_the_bess():
    from citylearn.v3.baseline import uncontrolled_ev_charging
    from uc3m.adapters.citylearn.policy_inference import run_frozen_episode
    policy = _probe()
    run = run_frozen_episode(CAMPAIGN/'splits/train_2023', policy, CAMPAIGN, steps=STEPS, seed=901, scenario='E1',
                             scenario_catalog=REPO/CONFIG['scenario_catalog'], record_step_trace=False)
    assert run.completed_steps == STEPS and len(policy.sent) == STEPS
    adapter, core = policy.adapter, policy._core
    ev_channels = 0
    for sent in policy.sent:
        for agent in adapter.agents:
            names = list(adapter.action_names_by_agent[agent])
            high = np.asarray(adapter._act_spaces[agent].high, dtype=np.float64).reshape(-1)
            for position, name in enumerate(names):
                if name.startswith('electric_vehicle_storage'):
                    ev_channels += 1
                    assert sent[agent][position] == np.float32(min(1.0, high[position])), (agent, name)
                elif name == 'electrical_storage':
                    assert sent[agent][position] == 0.0, agent
    assert ev_channels > 0, 'the configured dataset has no EV socket'

    reference = uncontrolled_ev_charging(core.buildings, core.electric_vehicles)
    charged_any = False
    for building in core.buildings:
        simulated = float(np.sum(np.clip(building.chargers_electricity_consumption[:STEPS], 0.0, None)))
        expected = float(np.sum(reference[building.name]['grid_kwh'][:STEPS]))
        assert float(np.sum(np.clip(building.chargers_electricity_consumption[:STEPS], None, 0.0))) == 0.0, \
            f'{building.name}: the no-control reference discharged an EV'
        if expected > 0.0:
            charged_any = True
            assert simulated == __import__('pytest').approx(expected, rel=ENERGY_RTOL), building.name
        else:
            assert simulated == 0.0, building.name
    assert charged_any, 'no EV charged in the first 48 steps: the check would be empty'
