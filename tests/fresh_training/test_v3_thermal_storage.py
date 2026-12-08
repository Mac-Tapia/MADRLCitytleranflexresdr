"""SPEC-016 D-V6-119 and D-V6-120: PV system losses, PV normalization by the simulated array, actions only on devices
that exist, and thermal storage actions sized with their own tank (citylearn.v3.thermal.ISO13790Building)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
ROOT = REPO/CAMPAIGN['dataset_root']
SPLIT = ROOT/'splits/train_2023'
sys.path.insert(0, str(REPO/'tools/dataset'))


def test_pv_system_losses_are_the_cited_pvwatts_defaults():
    import size_der_microgrids as sd
    economics = sd.load_economics()
    losses = economics['pv']['system_losses_pct']
    assert losses['status'] == 'cited' and 'NREL/TP-6A20-62641' in losses['source']
    assert sd.pv_system_losses_pct(economics) == pytest.approx(14.08, abs=0.01)


@pytest.mark.skipif(not (ROOT/'raw/weather/2023.parquet').is_file(), reason='campaign weather not built')
def test_pv_series_is_per_kw_of_the_simulated_array_and_carries_the_losses():
    import pandas as pd
    import fix_solar_pvlib as fs
    import size_der_microgrids as sd
    weather = pd.read_parquet(ROOT/'raw/weather/2023.parquet')
    _, module = fs.select_sandia_module()
    padded = sd.pv_ac_w_per_kw(weather, 441, module).sum()      # 30 strings of 15 = 450 modules simulated
    full = sd.pv_ac_w_per_kw(weather, 450, module).sum()
    assert padded == pytest.approx(full, rel=2e-3)               # no inflation from padding the last string
    lossless = sd.pv_ac_w_per_kw(weather, 450, module, losses_pct=0.0).sum()
    assert full/lossless == pytest.approx(1 - 0.1408, abs=0.01)


def _schema():
    if not (SPLIT/'schema.json').is_file():
        pytest.skip('campaign splits not built')
    return json.loads((SPLIT/'schema.json').read_text(encoding='utf-8'))


def test_a_building_without_battery_has_no_bess_action_or_observation():
    schema = _schema()
    for name, building in schema['buildings'].items():
        has_bess = float(((building.get('electrical_storage') or {}).get('attributes') or {}).get('capacity') or 0) > 0
        assert ('electrical_storage' in (building.get('inactive_actions') or [])) is not has_bess, name
        assert ('electrical_storage_soc' in (building.get('inactive_observations') or [])) is not has_bess, name


def test_the_project_froze_the_splits_and_checked_every_device():
    _schema()
    report = json.loads((ROOT/'v3_device_check.json').read_text(encoding='utf-8'))
    assert report['ok'] and report['problems'] == [] and report['decision'] == 'SPEC-016 D-V6-120'
    assert set(report['splits']) == {'train_2023', 'validation_2024', 'test_2025'}


def test_prepare_refuses_a_dataset_the_project_did_not_freeze_and_writes_nothing(tmp_path):
    sys.path.insert(0, str(REPO))
    from uc3m.application.training.fresh_campaign import require_frozen_dataset
    (tmp_path/'dataset_acceptance.json').write_text(json.dumps({'dataset_verified': True}), encoding='utf-8')
    with pytest.raises(ValueError, match='splits not frozen'):
        require_frozen_dataset(tmp_path)
    for name in ('split_manifest.json', 'normalizer.json', 'split_smoke.json'):
        (tmp_path/name).write_text('{}', encoding='utf-8')
    (tmp_path/'v3_device_check.json').write_text(json.dumps({'ok': False, 'problems': ['x']}), encoding='utf-8')
    with pytest.raises(ValueError, match='device check failed'):
        require_frozen_dataset(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['dataset_acceptance.json', 'normalizer.json',
                                                          'split_manifest.json', 'split_smoke.json',
                                                          'v3_device_check.json']


def test_dhw_tank_charges_with_its_own_capacity_and_serves_the_demand():
    _schema()
    sys.path[:0] = [str(REPO), str(REPO/'CityLearn')]
    from citylearn.v3.environment import make_citylearn_v3_env
    env = make_citylearn_v3_env(schema_path=SPLIT/'schema.json', scenario='E1', seed=0, episode_time_steps=12)
    core = env.env
    while hasattr(core, 'env'):
        core = core.env
    env.reset(seed=0)
    agents = list(env.possible_agents)
    for b, names in zip(core.buildings, core.action_names):
        assert ('electrical_storage' in names) is (float(b.electrical_storage.capacity or 0) > 0), b.name
    for t in range(10):
        value = 1.0 if t < 5 else -1.0
        env.step({a: np.asarray([value if n == 'dhw_storage' else 0.0 for n in names], dtype=np.float32)
                  for a, names in zip(agents, core.action_names)})
    tanks = [b for b in core.buildings if float(b.dhw_storage.capacity or 0) > 0]
    if not tanks:
        # SPEC-016 D-V6-127 (owner 2026-12-08): the configured dataset has no DHW heater, so no tank to charge
        schema = json.loads((SPLIT/'schema.json').read_text(encoding='utf-8'))
        assert not any('dhw_device' in b for b in schema['buildings'].values())
        return
    for b in tanks:
        soc = np.asarray(b.dhw_storage.soc[:10], dtype=float)
        assert soc[:5].max() > 0.9, (b.name, soc)                 # charged by its own capacity
        assert soc[5:].min() < soc[:5].max(), (b.name, soc)       # discharged into the demand
