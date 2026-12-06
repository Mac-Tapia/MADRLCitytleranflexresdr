"""SPEC-016 FR-016.3, D-V6-16 and D-V6-17: air-conditioning capacity from the inventory and EM.030.

Peruvian norms give no AC capacity (EM.050 has no figures). Capacity = splits x 18 000 BTU/h plus,
for a building with a large system, the EM.030 outdoor-air load (Vbz = Rp*Pz + Ra*Az, Table 01) and
the occupant gain. The bill calibration (D-V6-14) checks the result; nothing comes from unverified W/m2 figures.
D-V6-76 (owner 2026-12-05): one occupancy density and outdoor-air rate for every building (hvac_norms.yaml
``occupancy``), no row by use type; the air changes by type of space (NTS 110) no longer apply.
"""
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

from buildingcsv_inputs import load_building_inventory  # noqa: E402
from uc3m.application.dataset import hvac_capacity as hc  # noqa: E402

NORMS_PATH = REPO/'configs/dataset/hvac_norms.yaml'
ORIGINS = {'measured', 'cited', 'design_rule', 'assumption', 'assumption_pending_user_verification'}


@pytest.fixture(scope='module')
def norms():
    return hc.load_hvac_norms(NORMS_PATH)


def test_moist_air_enthalpy_matches_the_psychrometric_reference():
    # 24 C and 50 % RH at sea level: about 47.8 kJ/kg of dry air (ASHRAE Fundamentals ch. 1).
    assert hc.moist_air_enthalpy_kj_per_kg(24.0, 50.0, 101.325) == pytest.approx(47.8, abs=0.15)
    assert hc.moist_air_enthalpy_kj_per_kg(24.0, 0.0, 101.325) == pytest.approx(1.006*24.0)
    assert hc.station_pressure_kpa(0.0) == pytest.approx(101.325)
    assert hc.station_pressure_kpa(115.02) == pytest.approx(101.325*(1 - 2.25577e-5*115.02)**5.2559)


def test_outdoor_design_enthalpy_is_the_declared_percentile_of_the_hourly_weather():
    t = np.array([25.0, 30.0, 35.0, 28.0])
    rh = np.array([80.0, 70.0, 50.0, 90.0])
    hourly = [hc.moist_air_enthalpy_kj_per_kg(a, b, 100.0) for a, b in zip(t, rh)]
    assert hc.outdoor_design_enthalpy(t, rh, 100.0, percentile=99.0) == pytest.approx(np.percentile(hourly, 99.0))


def test_split_only_building_has_18000_btu_per_hour_per_unit(norms):
    estimate = hc.hvac_capacity_kw(area_m2=1000.0, split_units=10, has_large_system=False,
                                   norms=norms, outdoor_enthalpy=80.0, indoor_enthalpy=48.0)
    assert estimate.kw_thermal == pytest.approx(10*18000*0.29307107/1000)
    assert estimate.components['ventilation_kw'] == 0.0 and estimate.components['occupants_kw'] == 0.0
    assert estimate.w_per_m2 == pytest.approx(estimate.kw_thermal*1000/1000.0)


def test_large_system_adds_the_em030_outdoor_air_and_the_occupants(norms):
    estimate = hc.hvac_capacity_kw(area_m2=1000.0, split_units=0, has_large_system=True,
                                   norms=norms, outdoor_enthalpy=80.0, indoor_enthalpy=48.0)
    people = 5/100*1000.0*norms['occupied_fraction']['value']        # Rd = 5 per 100 m2
    vbz_l_s = 2.5*people + 0.3*1000.0                                  # Rp = 2.5, Ra = 0.3
    density = norms['air_density_kg_m3']['value']
    assert estimate.components['people'] == pytest.approx(people)
    assert estimate.components['outdoor_air_l_s'] == pytest.approx(vbz_l_s)
    assert estimate.components['ventilation_kw'] == pytest.approx(density*vbz_l_s/1000*(80.0 - 48.0))
    assert estimate.components['occupants_kw'] == pytest.approx(people*norms['occupant_gain_w']['value']/1000)
    assert estimate.source['ventilation'].startswith('EM.030')


def test_one_occupancy_row_applies_to_every_building_and_no_row_by_use_type(norms):
    # D-V6-76: the same density and outdoor-air rate for every building, whatever its area or system
    row = hc.occupancy_row(norms)
    assert 'use_types' not in norms and row['origin'] in ORIGINS and row.get('source')
    small, large = (hc.zone_occupancy(area_m2=a, norms=norms) for a in (100.0, 2000.0))
    assert large[0]/small[0] == pytest.approx(20.0) and large[1]/small[1] == pytest.approx(20.0)
    with pytest.raises(ValueError, match='D-V6-76'):
        hc.occupancy_row({**norms, 'use_types': {'Office': row}})
    with pytest.raises(ValueError, match='D-V6-76'):
        hc.occupancy_row({k: v for k, v in norms.items() if k != 'occupancy'})


def test_negative_input_is_rejected(norms):
    with pytest.raises(ValueError):
        hc.hvac_capacity_kw(area_m2=-1.0, split_units=1, has_large_system=False,
                            norms=norms, outdoor_enthalpy=80.0, indoor_enthalpy=48.0)
    with pytest.raises(TypeError):     # a use type is no longer an input (D-V6-76)
        hc.hvac_capacity_kw(area_m2=100.0, use_type='Office', split_units=1, has_large_system=True,
                            norms=norms, outdoor_enthalpy=80.0, indoor_enthalpy=48.0)


def test_every_norm_value_declares_its_origin_and_cited_values_their_source():
    raw = yaml.safe_load(NORMS_PATH.read_text(encoding='utf-8'))
    entries = [v for v in raw.values() if isinstance(v, dict) and 'origin' in v]
    assert raw['occupancy'] in entries
    for entry in entries:
        assert entry['origin'] in ORIGINS, entry
        if entry['origin'] == 'cited':
            assert entry.get('source'), entry


def test_the_inventory_carries_no_use_type(norms):
    inventory = load_building_inventory()
    assert len(inventory) > 0     # SPEC-019 D-19.5: N from the inventory
    assert not any(hasattr(b, 'tipo_uso_citylearn') for b in inventory.values())


def test_capacity_of_the_site_buildings_no_longer_follows_the_modeled_demand(norms):
    capacity = hc.district_capacity(load_building_inventory(), norms, outdoor_enthalpy=80.0, indoor_enthalpy=48.0)
    assert len(capacity) == len(load_building_inventory()) and all(np.isfinite(c.kw_thermal) and c.kw_thermal > 0 for c in capacity.values())
    # iquitos_v5 autosized Building_2 from the modeled demand at 175.6 W/m2. The capacity covers exactly the buildings with
    # a measured bill file (SPEC-016 D-V6-62, D-V6-109).
    bills = {int(path.stem.split('_')[1]) for path in (REPO/'CityLearn/data/buildingcsv').glob('Building_*.csv')}   # D-V6-118
    assert set(capacity) == bills
    assert capacity[2].w_per_m2 < 175.6
