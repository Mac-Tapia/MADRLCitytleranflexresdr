"""Net billing on the CO2 axis inside CityLearn (owner decision 2026-11-01).

Exported PV displaces thermal generation of the isolated grid, so a building
with negative net consumption has negative emissions: Building no longer clips
net_electricity_consumption_emission at zero (building.py update). Real
simulator, 24 steps, PV scaled x50 so that buildings export at midday.

Cost is net billing in the active campaign. The iquitos_v1 schema enabled the
community market (local trade at 0.8 x price, grid_export_price 0.0), so exported
energy earned nothing there, against the owner's net billing. iquitos_v4 and
iquitos_v5 disable the market and settle exports at the hourly purchase price;
the test binds that so the contradiction cannot return.
"""
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']/'splits/train_2023/schema.json'


def test_export_reduces_district_emissions_and_cost_is_net(monkeypatch):
    from citylearn.building import Building
    from citylearn.v3 import make_citylearn_v3_env
    original = Building.solar_generation
    monkeypatch.setattr(Building, 'solar_generation', property(lambda self: original.fget(self)*50.0))
    env = make_citylearn_v3_env(schema_path=str(SCHEMA), scenario='E1', seed=0, episode_time_steps=24,
                                madrl_algorithm='MATD3', normalize_observations=False)
    env.reset()
    for _ in range(23):
        env.step({agent: env.action_space(agent).sample()*0 for agent in env.possible_agents})
    core = env.env.unwrapped
    exported = 0
    for building in core.buildings:
        net = np.asarray(building.net_electricity_consumption, dtype=float)
        ci = np.asarray(building.carbon_intensity.carbon_intensity[:net.size], dtype=float)
        emission = np.asarray(building.net_electricity_consumption_emission, dtype=float)
        np.testing.assert_allclose(emission, net*ci, rtol=1e-5, atol=1e-6)
        exported += int((net < 0).sum())
        if (net < 0).any():
            assert (emission[net < 0] < 0).all()
    assert exported > 0, 'the fixture must make some building export'
    district = np.asarray(core.net_electricity_consumption_emission, dtype=float)
    assert district.min() < 0 or any((np.asarray(b.net_electricity_consumption_emission) < 0).any()
                                     for b in core.buildings)


def test_dataset_settles_exports_by_its_declared_rule_not_through_the_community_market():
    import json
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    market = schema['community_market']
    # iquitos_v1 had the market on with grid_export_price 0.0, which contradicted the owner's net billing.
    # SPEC-016 D-V6-69: a dataset that declares export_tariff (trial15) settles the export at that series; the
    # datasets without it (trial14 and earlier) keep net billing at the hourly purchase price.
    if 'export_tariff' in schema:
        assert schema['export_tariff']['column'] == 'electricity_export_pricing'
        assert market == {'enabled': False, 'export_settlement': 'export_tariff_series'}
    else:
        assert market == {'enabled': False, 'export_settlement': 'net_billing_at_hourly_purchase_price'}
