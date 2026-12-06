"""SPEC-016 D-V6-106: measured carbon intensity of the isolated Iquitos grid, one factor per year.

CI_year = sum_fuel(gal x 3.785411784 L/gal x density kg/L / 1e6 Gg x NCV TJ/Gg x EF kgCO2/TJ) / (production MWh x 1000).
The arithmetic is checked by hand on a small fixture and against the configured MINEM records (2023 ~0.695 and
2024 ~0.707 kgCO2/kWh; 2025 repeats 2024 as a declared assumption).
"""
from pathlib import Path

import numpy as np
import pytest
import yaml

from uc3m.application.dataset import grid_carbon as gc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/dataset/grid_emissions.yaml'
L_PER_GAL = 3.785411784


def _fixture(tmp_path, **years):
    cfg = {'schema_version': 2, 'method': 'measured_fuel_over_production',
           'litres_per_gallon': {'value': L_PER_GAL, 'origin': 'cited', 'source': 'NIST'},
           'fuels': {'residual_6': {'emission_factor_kg_per_tj': {'value': 77400, 'origin': 'cited', 'source': 'IPCC'},
                                    'net_calorific_value_tj_per_gg': {'value': 40.4, 'origin': 'cited', 'source': 'IPCC'},
                                    'density_kg_per_l': {'value': 0.96, 'origin': 'assumption', 'reason': 'typical'}},
                     'diesel_2': {'emission_factor_kg_per_tj': {'value': 74100, 'origin': 'cited', 'source': 'IPCC'},
                                  'net_calorific_value_tj_per_gg': {'value': 43.0, 'origin': 'cited', 'source': 'IPCC'},
                                  'density_kg_per_l': {'value': 0.845, 'origin': 'assumption', 'reason': 'typical'}}},
           'years': years or {2023: {'origin': 'measured', 'fuel_gal': {'residual_6': 1000.0, 'diesel_2': 100.0},
                                     'production_mwh': 5.0},
                              2024: {'origin': 'assumption', 'same_as': 2023, 'reason': 'not published'}}}
    path = tmp_path/'grid_emissions.yaml'
    path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    return path


def test_the_factor_is_the_fuel_co2_over_the_production_by_hand(tmp_path):
    cfg = gc.load_grid_emissions(_fixture(tmp_path))
    factors = gc.yearly_carbon_intensity(cfg, (2023, 2024))
    residual = 1000.0*L_PER_GAL*0.96/1e6*40.4*77400       # kg CO2
    diesel = 100.0*L_PER_GAL*0.845/1e6*43.0*74100
    assert factors[2023]['co2_kg_by_fuel']['residual_6'] == pytest.approx(residual)
    assert factors[2023]['co2_kg_by_fuel']['diesel_2'] == pytest.approx(diesel)
    assert factors[2023]['value'] == pytest.approx((residual + diesel)/(5.0*1000.0))
    assert factors[2023]['origin'] == 'measured'
    assert factors[2024]['value'] == factors[2023]['value'] and factors[2024]['origin'] == 'assumption'
    assert factors[2024]['same_as'] == 2023 and factors[2024]['reason'] == 'not published'


def test_diesel_b5_counts_only_its_fossil_volume(tmp_path):
    path = _fixture(tmp_path)
    cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
    cfg['fuels']['diesel_2']['biogenic_volume_fraction'] = {'value': 0.05, 'origin': 'cited', 'source': 'DS 021-2007-EM'}
    path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(path), (2023,))
    assert factors[2023]['co2_kg_by_fuel']['diesel_2'] == pytest.approx(0.95*100.0*L_PER_GAL*0.845/1e6*43.0*74100)
    assert factors[2023]['co2_kg_by_fuel']['residual_6'] == pytest.approx(1000.0*L_PER_GAL*0.96/1e6*40.4*77400)
    cfg['fuels']['diesel_2']['biogenic_volume_fraction']['value'] = 1.0
    path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    with pytest.raises(ValueError):
        gc.yearly_carbon_intensity(gc.load_grid_emissions(path), (2023,))


def test_the_configured_minem_records_give_the_expected_factors():
    cfg = gc.load_grid_emissions(CONFIG)
    factors = gc.yearly_carbon_intensity(cfg, (2023, 2024, 2025))
    # D-V6-123: the diesel share burns as Diesel B5, 95 % fossil (0.6945 and 0.7069 counted it 100 % fossil)
    assert factors[2023]['value'] == pytest.approx(0.6937, abs=5e-4)
    assert factors[2024]['value'] == pytest.approx(0.7065, abs=5e-4)
    assert cfg['fuels']['diesel_2']['biogenic_volume_fraction']['value'] == 0.05
    assert 'biogenic_volume_fraction' not in cfg['fuels']['residual_6']
    assert factors[2025]['value'] == factors[2024]['value'] and factors[2025]['origin'] == 'assumption'
    # the per-plant sums written next to the totals add up (Genrent + Wartsila)
    assert cfg['years'][2023]['fuel_gal'] == {'residual_6': 22837237 + 59849, 'diesel_2': 46863 + 579988}
    assert cfg['years'][2024]['production_mwh'] == pytest.approx(401601.80 + 18133.16)
    for name, entry in gc.config_quantities(cfg):
        assert entry['origin'] in ('cited', 'assumption'), name
        assert entry.get('source') or entry.get('reason'), name


def test_each_hour_takes_the_factor_of_its_year(tmp_path):
    factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(_fixture(tmp_path)), (2023, 2024))
    years = [2023, 2023, 2024]
    values = gc.hourly_carbon_intensity(years, factors)
    assert np.allclose(values, [factors[2023]['value']]*2 + [factors[2024]['value']])
    with pytest.raises(ValueError, match='2025'):
        gc.hourly_carbon_intensity([2025], factors)


def test_an_undeclared_year_a_repeated_year_without_reason_and_the_old_constant_file_are_refused(tmp_path):
    cfg = gc.load_grid_emissions(_fixture(tmp_path))
    with pytest.raises(ValueError, match='2026'):
        gc.yearly_carbon_intensity(cfg, (2026,))
    bad = _fixture(tmp_path, **{'2023': {'origin': 'measured', 'fuel_gal': {'diesel_2': 1.0}, 'production_mwh': 1.0},
                                '2024': {'origin': 'assumption', 'same_as': 2023}})
    with pytest.raises(ValueError, match='reason'):
        gc.yearly_carbon_intensity(gc.load_grid_emissions(bad), (2024,))
    old = tmp_path/'old.yaml'
    old.write_text(yaml.safe_dump({'schema_version': 1, 'fuel_co2_emission_factor_kg_per_tj': {'value': 74100}}),
                   encoding='utf-8')
    with pytest.raises(ValueError, match='D-V6-106'):
        gc.load_grid_emissions(old)
