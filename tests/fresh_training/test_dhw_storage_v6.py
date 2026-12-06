"""SPEC-016 D-V6-108 (finding M6): a controllable DHW tank where a building has a DHW heater, and D-V6-109: the site is
only its own buildings (filtered inventory, no assumed tariff).

The tank follows CityLearn's own sizing convention (StorageTank.autosize: capacity = max(demand) x safety_factor;
Nweye et al. 2022, Energy and AI 10:100202: hours of the maximum demand), fixed in the schema on the design year.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))
import build_fresh_campaign_dataset as bf  # noqa: E402
from uc3m.application.evaluation import tuple_contract as tc  # noqa: E402


def _dataset(tmp_path, dhw_by_building):
    years = np.array([2023]*4 + [2024]*4)
    schema = {'actions': {'dhw_storage': {'active': False}}, 'observations': {}, 'buildings': {}}
    for b, demand in dhw_by_building.items():
        pd.DataFrame({'dhw_demand': demand}).to_csv(tmp_path/f'Building_{b}.csv', index=False)
        config = {'energy_simulation': f'Building_{b}.csv', 'inactive_actions': []}
        if demand is not None and max(demand) > 0:
            config['dhw_device'] = {'type': 'citylearn.energy_model.ElectricHeater',
                                    'attributes': {'nominal_power': 300.0, 'efficiency': 0.85}}
        schema['buildings'][f'Building_{b}'] = config
    return schema, years


def test_the_rule_is_declared_with_its_sources():
    rule = bf.dhw_storage_rule()
    assert rule['hours_of_maximum_demand']['value'] == 3.0 and rule['loss_coefficient']['value'] == 0.008
    assert 'citylearn_challenge_2021' in rule['hours_of_maximum_demand']['source']
    assert '100202' in rule['hours_of_maximum_demand']['source']


def test_a_building_with_a_dhw_heater_gets_a_tank_of_hours_times_its_design_year_peak(tmp_path):
    schema, years = _dataset(tmp_path, {5: [1.0, 4.0, 2.0, 0.5, 9.0, 9.0, 9.0, 9.0], 2: [0.0]*8})
    audit = bf.add_dhw_storage(tmp_path, schema, (5, 2), years)
    tank = schema['buildings']['Building_5']['dhw_storage']
    # 3 h x 4 kWh (the 2023 maximum; the 2024 hours are not the design year)
    assert tank == {'type': 'citylearn.energy_model.StorageTank', 'autosize': False,
                    'attributes': {'capacity': 12.0, 'loss_coefficient': 0.008}}
    assert 'dhw_storage' not in schema['buildings']['Building_2']
    assert schema['actions']['dhw_storage'] == {'active': True}
    assert schema['observations']['dhw_storage_soc']['active'] is True
    assert 'dhw_storage' in schema['buildings']['Building_2']['inactive_actions']
    assert 'dhw_storage' not in schema['buildings']['Building_5']['inactive_actions']
    assert audit['decision'] == 'SPEC-016 D-V6-108' and audit['buildings']['Building_5']['capacity_kwh'] == 12.0


def test_without_any_dhw_heater_the_action_stays_inactive(tmp_path):
    schema, years = _dataset(tmp_path, {2: [0.0]*8, 3: [0.0]*8})
    audit = bf.add_dhw_storage(tmp_path, schema, (2, 3), years)
    assert audit['buildings'] == {} and schema['actions']['dhw_storage'] == {'active': False}
    assert all('dhw_storage' not in row for row in schema['buildings'].values())


def test_a_heater_without_design_year_demand_is_refused(tmp_path):
    schema, years = _dataset(tmp_path, {5: [0.0]*4 + [3.0]*4})
    with pytest.raises(ValueError, match='D-V6-108'):
        bf.add_dhw_storage(tmp_path, schema, (5,), years)


def test_the_tuple_contract_requires_the_tank_action_only_where_the_schema_declares_the_tank():
    kwargs = {'chargers': [], 'has_storage': True, 'has_cooling': True}
    names = ['electrical_storage', 'cooling_device', 'dhw_storage']
    assert tc.action_violations('Building_3', names, has_dhw_storage=True, **kwargs) == []
    assert any('DHW tank has no action' in v for v in
               tc.action_violations('Building_3', names[:2], has_dhw_storage=True, **kwargs))
    assert any('without a DHW tank' in v for v in tc.action_violations('Building_0', names, **kwargs))
    assert tc.action_violations('Building_0', names[:2], **kwargs) == []


def test_the_raw_inventory_keeps_only_the_site_rows_with_the_source_hash(tmp_path):
    source = tmp_path/'building.csv'
    source.write_bytes(b'ID_Edificio,Nombre_Edificio,Area_Techada_m2\nB_01,A,1.0\nB_02,B,2.0\nB_03,C,3.0\n')
    target = tmp_path/'copy.csv'
    record = bf.filter_inventory(source, target, (2, 3))
    assert target.read_bytes() == b'ID_Edificio,Nombre_Edificio,Area_Techada_m2\nB_02,B,2.0\nB_03,C,3.0\n'
    assert record['source_sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert record['sha256'] == hashlib.sha256(target.read_bytes()).hexdigest()
    assert record['kept'] == [2, 3] and record['dropped'] == [1]
    with pytest.raises(ValueError, match=r'\[4\]'):
        bf.filter_inventory(source, tmp_path/'other.csv', (2, 4))


def test_a_building_without_a_bill_tariff_raises_instead_of_an_assumed_one(tmp_path):
    assert bf.building_tariff(2, 2023, 1, {(2, 2023, 1): {'tariff': 'MT3'}}, {}) == ('MT3', 'bill')
    assert bf.building_tariff(2, 2023, 2, {}, {2: 'BT3'}) == ('BT3', 'building_mode')
    with pytest.raises(ValueError, match='D-V6-109'):
        bf.building_tariff(2, 2023, 3, {}, {})
    raw = tmp_path/'raw'
    (raw/'buildingcsv').mkdir(parents=True)
    for b in bf.BUILDINGS:
        (raw/'buildingcsv'/f'Building_{b}.csv').write_text('E;Mes;Anio;Tarifa\nX;ene;2023;\n', encoding='utf-8')
    with pytest.raises(ValueError, match='names no tariff'):
        bf.read_tariffs(raw)
