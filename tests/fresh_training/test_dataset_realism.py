"""Realism contract of the active Iquitos campaign dataset.

Owner criteria (2026-11-01): every dataset calculation is realistic and traceable;
rooftop PV and BESS are sized by the MicroGrids LP on pvlib AC per kWp; every
building is grid-connected, nothing is curtailed and export is credited at the
building's purchase price (user decision, net billing scenario); one schedule per building
across modules (SPEC-016 D-V6-76: its own, inferred from its bills, no building type); heat pumps frozen at
the calibration values; controlled machines inside the bills; the bills close against what CityLearn actually
simulates.

Superseded since then: the v5 EV pilot by the fleet of SPEC-016 (D-V6-27 to D-V6-35, D-V6-45; bound by
test_write_ev_v6.py), the controlled machines by base load (D-V6-1) and the constant carbon factor by the measured
factor of each year of the isolated grid (D-V6-106, owner 2026-12-05: "simulaciones reales con datos reales").

Unit tests use tmp_path; integration tests read the active dataset (configs/experiments/iquitos.yaml) and fail
(never skip) when it is absent.
"""
import csv
import json
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))
CAMPAIGN = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']
DATASET = CAMPAIGN/'dataset'
REGISTRY = yaml.safe_load((REPO/'configs/dataset/building_operation.yaml').read_text(encoding='utf-8'))
# SPEC-016 D-V6-62: the site keeps only buildings with measured bills over the whole period
# SPEC-019 D-19.5: the site's N buildings come from its registry, never a fixed list
SITE = tuple(sorted(int(b) for b in REGISTRY['buildings']))
# SPEC-016 D-V6-74: from trial15 the dataset names are Building_0..13 with original_id; SITE stays the inventory IDs
import building_ids as bi  # noqa: E402
ORIGINS = {'measured', 'model', 'cited', 'assumption', 'design_rule', 'derived', 'user_decision'}


def _json(path):
    assert path.is_file(), f'{path.relative_to(REPO)} missing: build the active dataset first'
    return json.loads(path.read_text(encoding='utf-8'))


def _schema():
    return _json(DATASET/'schema.json')


def _csv_column(path, column):
    with open(path, newline='', encoding='utf-8') as stream:
        return [row[column] for row in csv.DictReader(stream)]


# ── registry and configuration (unit) ───────────────────────────────────────

def test_registry_declares_each_buildings_own_operation():
    # SPEC-016 D-V6-76: every site building has its own operation block with origin, method and fit error; its
    # public schedule source (D-V6-77) and its declared bill-fit limitation (D-V6-81) sit next to it
    from uc3m.application.dataset.operation import OperatingSchedule
    assert {int(b) for b in REGISTRY['buildings']} == set(SITE) and 'schedules' not in REGISTRY
    for b, row in REGISTRY['buildings'].items():
        assert set(row) <= {'operation', 'dhw', 'public_source', 'bill_fit_limitation'}, (b, set(row))
        if 'public_source' in row:            # searched with its date; a source found is cited
            source = row['public_source']
            assert source.get('retrieved'), b
            assert source.get('origin') == 'cited' if source.get('found') else source.get('note'), b
        OperatingSchedule.from_block(row['operation'])
        assert row['operation']['method'] and 'passes_criteria' in row['operation']['fit_error'], b


def test_der_economics_declares_source_and_status():
    economics = yaml.safe_load((REPO/'configs/dataset/der_economics.yaml').read_text(encoding='utf-8'))
    # SPEC-016 D-V6-116: the battery costs are cited (NREL ATB 2024) or derived from cited values
    allowed = {'repository_example', 'design_rule', 'assumption_pending_user_verification', 'cited', 'cited_derived'}
    for group in ('pv', 'bess', 'project'):
        for name, entry in economics[group].items():
            assert entry['status'] in allowed, (group, name)
            assert entry.get('source'), (group, name)
    assert economics['export']['price_ratio_to_purchase'] == 1.0
    assert economics['export']['curtailment_allowed'] is False and economics['export']['origin'] == 'user_decision'


def test_tou_blocks_scaled_to_printed_total(tmp_path):
    from uc3m.application.dataset import construction as cn
    path = tmp_path/'Building_2.csv'
    path.write_text('E;Mes;Año;EnergiaActivaHoraPunta;EnergiaActivaFueraPunta;EnergiaReactiva;FactorCarga;'
                    'totalEnergiaActiva;TotalFacturado;Tarifa\n'
                    'X;ene;2023;100,0;400,0;0;0,5;600,0;10,0;MT3\n'
                    'X;feb;2023;100,0;400,0;0;0,5;505,0;10,0;MT3\n'
                    'X;mar;2023;100,0;400,0;0;0,5;50,0;10,0;MT3\n', encoding='utf-8')
    jan, feb, mar = cn.parse_billing_csv(path, 4, scale_tou_to_printed_total=True)
    assert jan.energy_kwh == pytest.approx(600.0) and jan.peak_kwh == pytest.approx(120.0)
    assert 'tou_scaled_to_printed_total' in jan.flags and 'total_mismatch' in jan.flags
    assert feb.energy_kwh == pytest.approx(500.0) and 'tou_scaled_to_printed_total' not in feb.flags  # within 2 %
    # A printed total outside 0.5..2 x the registers is a transcription error: registers kept, flagged.
    assert mar.energy_kwh == pytest.approx(500.0) and 'printed_total_implausible' in mar.flags
    legacy = cn.parse_billing_csv(path, 4)
    assert legacy[0].energy_kwh == pytest.approx(500.0)  # the earlier campaign rule is unchanged


def test_carbon_factor_of_each_year_is_measured_from_the_plant_fuel():
    # SPEC-016 D-V6-106: fuel of the Iquitos plants (MINEM Anexo 9) over their production (Anexo 7), IPCC 2006
    from uc3m.application.dataset import grid_carbon as gc
    factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(REPO/'configs/dataset/grid_emissions.yaml'),
                                         (2023, 2024, 2025))
    assert factors[2023]['value'] == pytest.approx(0.6937, abs=5e-4) and factors[2023]['origin'] == 'measured'
    assert factors[2024]['value'] == pytest.approx(0.7065, abs=5e-4) and factors[2024]['origin'] == 'measured'
    assert factors[2025]['value'] == factors[2024]['value'] and factors[2025]['origin'] == 'assumption'
    assert factors[2025]['same_as'] == 2024 and factors[2025]['reason']


def test_citylearn_cooling_cop_matches_heat_pump():
    import numpy as np
    from citylearn.energy_model import HeatPump
    import distill_building_loads as dl
    t_out = np.array([20.0, 26.5, 34.0])
    pump = HeatPump(nominal_power=10.0, efficiency=0.21, target_cooling_temperature=8.5)
    assert dl.citylearn_cooling_cop(t_out, 0.21, 8.5) == pytest.approx(pump.get_cop(t_out, heating=False))


# ── built dataset (integration) ──────────────────────────────────────────────
# Every realism gate holds in the active dataset (configs/experiments/iquitos.yaml).

def test_pv_within_roof_bound():
    sizing = _json(CAMPAIGN/'audit/der_sizing_microgrids.json')
    schema = _schema()
    for b in SITE:
        row = sizing['buildings'][str(b)]
        config = schema['buildings'][bi.dataset_name(schema, b)]
        kwp = config['pv']['attributes']['nominal_power']
        assert kwp == pytest.approx(row['pv_kwp'], abs=1e-6)
        assert kwp <= row['roof_bound_kwp'] + 1e-6, b
        solar = [float(v) for v in _csv_column(DATASET/config['energy_simulation'], 'solar_generation')[:8760]]
        assert sum(solar)*kwp/1000.0 == pytest.approx(row['annual_pv_kwh_2023'], rel=1e-3, abs=1.0)


def test_microgrids_optimal_and_prosumpy_check_recorded():
    sizing = _json(CAMPAIGN/'audit/der_sizing_microgrids.json')
    assert sizing['solver'] == 'appsi_highs'
    for b in SITE:
        row = sizing['buildings'][str(b)]
        assert row['termination_condition'] == 'optimal', b
        check = row['prosumpy']
        for key in ('self_consumption_pct', 'grid_import_kwh', 'peak_import_kw'):
            assert set(check[key]) == {'no_der', 'pv_only', 'pv_bess'}, (b, key)
        schema = _schema()
        battery = schema['buildings'][bi.dataset_name(schema, b)].get('electrical_storage')
        if row['bess_kwh'] > 0:
            assert battery['attributes']['capacity'] == pytest.approx(row['bess_kwh'])
    assert sizing['sensitivity']['capex_relative_change'] == [-0.3, 0.3]
    assert 'material_change' in sizing['sensitivity']


def test_export_credited_at_the_capped_busbar_price_without_curtailment():
    # SPEC-016 D-V6-121: the LP credits each exported kWh at the effective busbar price of its hour, capped at the
    # purchase energy price of that hour, so the mean credit never exceeds the mean purchase price.
    sizing = _json(CAMPAIGN/'audit/der_sizing_microgrids.json')
    for b in SITE:
        row = sizing['buildings'][str(b)]
        assert row['lp']['curtailed_kwh'] == pytest.approx(0.0, abs=1e-6), b
        assert 'D-V6-121' in row['lp']['export_price_rule'], b
        assert 0.0 < row['lp']['export_price_usd_per_kwh'] <= row['price_usd_per_kwh'] + 1e-12, b
        assert row['lp']['lost_load_kwh'] == pytest.approx(0.0, abs=1e-6), b
    # Local peer trading is a different mechanism: the community market stays off.
    assert _schema()['community_market']['enabled'] is False
    rules = [e for e in _json(CAMPAIGN/'provenance.json')['quantities'] if e['name'] == 'export_credit_rule']
    assert rules and rules[0]['origin'] == 'user_decision' and 'Iquitos' in rules[0]['reason']


def test_every_provenance_quantity_has_an_origin_class():
    provenance = _json(CAMPAIGN/'provenance.json')
    quantities = provenance['quantities']
    assert len(quantities) >= 30
    for entry in quantities:
        assert entry['origin'] in ORIGINS, entry
        assert entry.get('name') and 'value' in entry, entry
        if entry['origin'] == 'assumption':
            assert entry['assumption'] is True and entry.get('reason'), entry
        if entry['origin'] in {'measured', 'cited'}:
            assert entry.get('source'), entry
    names = {e['name'] for e in quantities}
    for required in ('pv_kwp', 'bess_kwh', 'carbon_intensity', 'cooling_efficiency',
                     'pv_capex_usd_per_wp', 'monthly_energy_targets'):
        assert required in names, required
    # SPEC-016 D-V6-1: v6 has no controlled machine (its energy stays in the base load), so no machine cycle
    # EV battery: v6 declares it per vehicle class (SPEC-016 D-V6-27..35); v5 had one pilot value.
    assert 'ev_battery_kwh' in names or {f'ev_{c}_battery_kwh' for c in ('moto', 'mototaxi', 'pickup')} <= names
    assert 'controlled_machine_cycle_kwh' not in names


def test_one_own_schedule_per_building_across_modules():
    # SPEC-016 D-V6-76: no module records a building type; the schedule inside the dataset (building_metadata.json,
    # covered by dataset_hash) equals the audit of the fit, and the audit's sha256 is the one recorded.
    import hashlib
    audit_path = CAMPAIGN/'audit/building_operation.json'
    audit = _json(audit_path)
    metadata = _json(DATASET/'building_metadata.json')
    assert 'building_types' not in metadata
    inside = metadata['building_operation']
    assert inside['audit_sha256'] == hashlib.sha256(audit_path.read_bytes()).hexdigest()
    assert set(inside['buildings']) == set(audit['buildings']) and len(audit['buildings']) == len(SITE)
    for name, row in inside['buildings'].items():
        assert all(audit['buildings'][name][key] == value for key, value in row.items()), name
    for b, row in _json(CAMPAIGN/'audit/der_sizing_microgrids.json')['buildings'].items():
        assert 'building_type' not in row, b


def test_heat_pump_parameters_in_schema_equal_the_declared_and_the_frozen_ones():
    schema = _schema()
    # SPEC-016 D-V6-76 (4): one design COP, hence one heat-pump efficiency, for every building (scope district)
    declared = {e['scope']: e['value'] for e in _json(CAMPAIGN/'provenance.json')['quantities']
                if e['name'] == 'cooling_efficiency'}
    assert set(declared) == {'district'}
    for b in SITE:
        device = schema['buildings'][bi.dataset_name(schema, b)]['cooling_device']['attributes']
        assert device['efficiency'] == pytest.approx(declared['district']), b
    split = _json(CAMPAIGN/'split_manifest.json')['fixed_device_sizes']
    assert set(split) == {bi.dataset_name(schema, b) for b in SITE}
    for key, devices in split.items():
        attributes = schema['buildings'][key]['cooling_device']['attributes']
        assert devices['cooling_device']['efficiency'] == pytest.approx(attributes['efficiency'])
        assert devices['cooling_device']['target_cooling_temperature'] == pytest.approx(
            attributes['target_cooling_temperature'])


def test_controlled_machines_left_and_the_distillation_closes_on_the_bills():
    # D-V6-1: their energy is base load, so the measured blocks close without a machine term.
    assert not any('washing_machines' in building for building in _schema()['buildings'].values())
    assert not list(DATASET.glob('Washing_Machine_*.csv'))
    with open(CAMPAIGN/'audit/distillation_report.csv', newline='', encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    assert {row['building_id'] for row in rows} == {str(b) for b in SITE}
    for row in rows:
        assert abs(float(row['delta_%'])) < 1e-3, (row['building_id'], row['year'], row['mes'])


def test_carbon_intensity_is_the_measured_factor_of_each_hours_year():
    # SPEC-016 D-V6-106: every hour carries the factor of its year (a dataset built before D-V6-106 fails here)
    from uc3m.application.dataset import grid_carbon as gc
    from site_time import hourly_index
    years = tuple(yaml.safe_load((REPO/'configs/sites/iquitos.yaml').read_text(encoding='utf-8'))['campaign_years']['years'])
    factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(REPO/'configs/dataset/grid_emissions.yaml'), years)
    values = [float(v) for v in _csv_column(DATASET/'carbon_intensity.csv', 'carbon_intensity')]
    hour_years = hourly_index(years, 'America/Lima').year
    assert len(values) == len(hour_years)
    for year in years:
        seen = {round(v, 9) for v, y in zip(values, hour_years) if y == year}
        assert seen == {round(factors[year]['value'], 9)}, year


def test_bills_close_against_citylearn_no_control_simulation():
    report = _json(CAMPAIGN/'audit/citylearn_balance.json')
    assert report['split'] == 'train_2023' and report['tolerance_relative'] <= 0.01
    assert set(report['buildings']) == {str(b) for b in SITE}
    for b, row in report['buildings'].items():
        assert len(row['months']) == 12 and row['passed'], (b, row['max_relative_error'])
    assert 'peak_check' in report and len(report['peak_check']) == len(SITE)


def test_acceptance_records_realism_gates():
    acceptance = _json(CAMPAIGN/'dataset_acceptance.json')
    assert acceptance['dataset_verified'] is True
    for gate in ('hourly_balance', 'citylearn_balance', 'microgrids_optimal', 'ev_fleet_written'):
        assert acceptance['gates'][gate] is True, gate


def test_export_step_is_credited_at_the_declared_export_price():
    """No-control CityLearn step with PV surplus: net cost = -export x that hour's export price. SPEC-016 D-V6-69:
    with export_tariff (trial15) the export price is the electricity_export_pricing series; without it (trial14 and
    earlier) it is the hour's purchase price (net billing)."""
    schema = _schema()
    declared = 'export_tariff' in schema
    assert schema['community_market']['enabled'] is False and 'grid_export_price' not in schema['community_market']
    assert schema['community_market']['export_settlement'] == (
        'export_tariff_series' if declared else 'net_billing_at_hourly_purchase_price')
    from citylearn.dec_pomdp import make_citylearn_v3_simulator   # SPEC-016 D-V6-115
    env = make_citylearn_v3_simulator(str(CAMPAIGN/'splits/train_2023/schema.json'))
    env.reset()
    assert env.community_market_enabled is False
    office = bi.dataset_name(_json(CAMPAIGN/'splits/train_2023/schema.json'), 0)   # Building_0 municipal office, roof PV >> load
    building = next(b for b in env.buildings if b.name == office)
    zero = [[0.0]*len(names) for names in env.action_names]
    for _ in range(48):
        env.step(zero)
        t = env.time_step - 1
        net = float(building.net_electricity_consumption[t])
        if net < 0:
            purchase = float(building.pricing.electricity_pricing[t])
            price = float(building.electricity_export_pricing[t]) if declared else purchase
            # CityLearn stores the cost series as float32 (relative precision ~6e-8).
            assert float(building.net_electricity_consumption_cost[t]) == pytest.approx(net*price, rel=1e-6)
            assert net*price < 0
            if declared:
                assert price != pytest.approx(purchase)          # never the purchase price (D-V6-69)
            break
    else:
        pytest.fail(f'no exporting step for {office} (Building_0) in the first 48 h')
    rules = [e for e in _json(CAMPAIGN/'provenance.json')['quantities'] if e['name'] == 'export_settlement_citylearn']
    assert rules and rules[0]['origin'] == 'user_decision'
