"""SPEC-016 FR-016.6 and FR-016.9: every BESS of the configured dataset conserves energy.

FR-016.6 asks for an annual energy-conservation check of the BESS (charge x efficiency - discharge - change of the
state of charge); FR-016.9 keeps every gate of iquitos_v5 and adds those of FR-016.1 to FR-016.8. The build of the
configured campaign is frozen (SPEC-018 D-18.31, SPEC-016 D-V6-139, owner 2026-12-15: factura_v30 is the definitive version), so the
check runs here on the built dataset, step by step through CityLearn v3 with dispatched batteries: the stored energy
of each hour equals the previous one after the datasheet standby loss plus the energy in at the round-trip
efficiency (charge) or out at its inverse (discharge). FR-016.1 (each measured block closed) and FR-016.2 (base
load above 0 every hour) are checked by tests/fresh_training/test_distill_physical.py.
"""
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SPLIT = REPO/CONFIG['dataset_root']/'splits/train_2023'
HOURS = 24*14


@pytest.mark.skipif(not (SPLIT/'schema.json').is_file(), reason='the configured split is not built here')
def test_every_bess_conserves_energy_hour_by_hour_and_over_the_window():
    from citylearn.dec_pomdp import make_citylearn_v3_simulator
    env = make_citylearn_v3_simulator(str(SPLIT/'schema.json'), random_seed=0)
    env.reset()
    rng = np.random.default_rng(0)
    for _ in range(HOURS + 1):   # the last compared hour must be simulated
        # charge or discharge every battery at random levels of the common grid, the rest idle
        env.step([[float(rng.choice([-1.0, -0.25, 0.0, 0.25, 1.0])) if name == 'electrical_storage' else 0.0
                   for name in names] for names in env.action_names])
    checked = 0
    for building in env.buildings:
        storage = building.electrical_storage
        if storage is None or not storage.capacity:
            continue
        capacity, loss = float(storage.capacity), float(storage.loss_coefficient)
        rte = np.sqrt(np.asarray(storage.efficiency_history[1:HOURS + 1], dtype=float))
        soc = np.asarray(storage.soc[:HOURS + 1], dtype=float)
        balance = np.asarray(storage.energy_balance[1:HOURS + 1], dtype=float)
        stored = soc*capacity
        moved = np.where(balance >= 0, balance*rte, balance/rte)
        expected = stored[:-1]*(1.0 - loss) + moved
        # float32 SOC of a ~300 kWh battery: about 1e-4 kWh of rounding per hour
        np.testing.assert_allclose(stored[1:], expected, atol=2e-3, err_msg=building.name)
        # annual-form identity of FR-016.6 over the window: in x efficiency - out / efficiency - standby loss = change
        standby = float(np.sum(stored[:-1]*loss))
        assert float(np.sum(moved)) - standby == pytest.approx(stored[-1] - stored[0], abs=2e-3*HOURS)
        assert np.any(balance > 0) and np.any(balance < 0), building.name   # the window really dispatched
        assert np.all(soc[1:] >= 1.0 - float(storage.depth_of_discharge) - 2e-3), building.name
        checked += 1
    assert checked == sum(1 for b in env.buildings if b.electrical_storage is not None and b.electrical_storage.capacity)
    assert checked == 14
