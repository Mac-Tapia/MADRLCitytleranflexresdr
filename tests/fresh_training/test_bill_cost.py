"""Evaluated cost = bill with capacity charge (owner decision D02, 2026-11-04; SPEC-013).

Unit tests use analytic traces. The artifact tests read the versioned bill tariff table
and the active dataset (configs/experiments/iquitos.yaml) and fail (never skip) when they are absent.
"""
import csv
import json
import sys
from pathlib import Path

import pytest
import yaml

from uc3m.application.evaluation.bill_cost import BillRate, bill_components, bill_measures, load_bill_tariffs
from uc3m.application.evaluation.kpi_contract import PhysicalTrace, compute_fresh_kpis, load_kpi_catalog, validate_kpi_report

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))
CATALOG = REPO/'configs/evaluation/kpis.yaml'
TABLE = REPO/'data/tariffs/osinergmin/bill_tariffs.csv'
ACTIVE = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']
UNITS = {'net_power': 'kW', 'carbon_intensity': 'kgCO2/kWh', 'price': 'USD/kWh', 'battery_throughput': 'kWh'}
RATES = {(1, 2024, 1): BillRate('MT3', 0.10, 10.0, 5.0), (1, 2024, 2): BillRate('MT3', 0.20, 20.0, 5.0)}


def stamps(start_day='2024-01-31', hours=48):
    from datetime import datetime, timedelta
    start = datetime.fromisoformat(f'{start_day}T00:00:00-05:00')
    return tuple((start + timedelta(hours=h)).isoformat() for h in range(hours))


def trace(power, name='Building_1', price=0.5):
    n = len(power)
    return PhysicalTrace(stamps(hours=n), 3600, (name,),
                         {name: {'net_power': tuple(power), 'battery_throughput': (0.0,)*n, 'price': (price,)*n}},
                         {'carbon_intensity': (0.5,)*n, 'price': (price,)*n}, UNITS, 'USD', 'test', 'hash')


def profile(day_one, day_two):
    """Two days, one hour in each month: {hour: kW} over a 1 kW base."""
    return [day_one.get(h, 1.0) for h in range(24)] + [day_two.get(h, 1.0) for h in range(24)]


def test_energy_demand_and_fixed_by_month():
    parts = bill_components(trace(profile({18: 7.0, 12: 30.0}, {22: 3.0})), RATES)
    energy_one = (22*1.0 + 7.0 + 30.0)*0.10
    energy_two = (23*1.0 + 3.0)*0.20
    assert parts['energy_usd'] == pytest.approx(energy_one + energy_two)
    assert parts['demand_usd'] == pytest.approx(7.0*10.0 + 3.0*20.0)  # the 30 kW at 12:00 is outside the block
    assert parts['fixed_usd'] == pytest.approx(10.0)
    assert parts['total_usd'] == pytest.approx(parts['energy_usd'] + parts['demand_usd'] + parts['fixed_usd'])


def test_peak_block_is_18_to_22_inclusive():
    outside = bill_components(trace(profile({17: 50.0, 23: 50.0}, {})), RATES)['demand_usd']
    assert outside == pytest.approx(1.0*10.0 + 1.0*20.0)


def test_export_is_credited_but_never_a_negative_demand():
    parts = bill_components(trace([-5.0]*48), RATES)
    assert parts['demand_usd'] == 0.0
    assert parts['energy_usd'] == pytest.approx(-5.0*24*0.10 - 5.0*24*0.20)


def export_trace(power, export_price, price=0.5):
    """A trace with the export price series of SPEC-016 D-V6-69 (CityLearn electricity_export_pricing)."""
    n, name = len(power), 'Building_1'
    return PhysicalTrace(stamps(hours=n), 3600, (name,),
                         {name: {'net_power': tuple(power), 'battery_throughput': (0.0,)*n, 'price': (price,)*n,
                                 'export_price': tuple(export_price)}},
                         {'carbon_intensity': (0.5,)*n}, dict(UNITS, export_price='USD/kWh'), 'USD', 'test', 'hash')


def test_bill_credits_export_at_the_export_tariff_of_the_step():
    # SPEC-018 D-18.9: import at the monthly energy rate, export at the export price of each step, never netted.
    power = [3.0, -2.0]*24
    export_price = [0.03 + 0.001*t for t in range(48)]
    parts = bill_components(export_trace(power, export_price), RATES)
    by_hand = sum(p*(0.10 if t < 24 else 0.20) if p >= 0 else p*export_price[t] for t, p in enumerate(power))
    assert parts['energy_usd'] == pytest.approx(by_hand)
    netted = bill_components(trace(power), RATES)['energy_usd']
    assert parts['energy_usd'] > netted     # the export earns less than the purchase price it used to offset


def test_bill_reports_purchase_and_export_credit_apart():
    # SPEC-018 D-18.19: energy = purchase - credit, both reported, with and without the export price series.
    power = [3.0, -2.0]*24
    export_price = [0.03 + 0.001*t for t in range(48)]
    parts = bill_components(export_trace(power, export_price), RATES)
    purchase = sum(p*(0.10 if t < 24 else 0.20) for t, p in enumerate(power) if p > 0)
    credit = sum(-p*export_price[t] for t, p in enumerate(power) if p < 0)
    assert parts['energy_purchase_usd'] == pytest.approx(purchase)
    assert parts['export_credit_usd'] == pytest.approx(credit) and parts['export_credit_usd'] > 0
    assert parts['energy_usd'] == pytest.approx(purchase - credit)
    netted = bill_components(trace(power), RATES)
    assert netted['export_credit_usd'] == pytest.approx(sum(-p*(0.10 if t < 24 else 0.20)
                                                            for t, p in enumerate(power) if p < 0))
    assert netted['energy_usd'] == pytest.approx(netted['energy_purchase_usd'] - netted['export_credit_usd'])


def test_energy_cost_kpi_settles_export_at_the_export_tariff():
    from uc3m.application.evaluation.kpi_contract import _quantity
    power, export_price = [4.0, -3.0]*24, [0.09]*48
    settled = _quantity(export_trace(power, export_price), 'energy_cost')
    assert settled == pytest.approx(sum(p*0.5 if p >= 0 else p*0.09 for p in power))
    assert _quantity(trace(power), 'energy_cost') == pytest.approx(sum(power)*0.5)


def test_bill_ignores_the_price_the_simulator_flattened():
    cheap, dear = trace([2.0]*48, price=0.01), trace([2.0]*48, price=0.99)
    assert bill_components(cheap, RATES) == bill_components(dear, RATES)


@pytest.mark.parametrize('name, rates', [('Building_2', RATES), ('District', RATES),
                                         ('Building_1', {(1, 2024, 1): RATES[(1, 2024, 1)]})])
def test_missing_rate_is_unavailable_not_zero(name, rates):
    assert bill_components(trace([1.0]*48, name=name), rates) is None


# SPEC-016 D-V6-74, D-V6-118: the bill table is keyed by the building index; original_id, when present, wins.
def test_the_bill_reads_the_rate_of_the_inventory_building_not_of_the_dataset_name():
    from uc3m.application.evaluation.bill_cost import schema_building_numbers
    numbers = schema_building_numbers({'Building_0': {'original_id': 'Building_1'}, 'Building_7': {}})
    assert numbers == {'Building_0': 1, 'Building_7': 7}      # original_id first, the name's number without it
    with pytest.raises(ValueError):
        schema_building_numbers({'Building_0': {'original_id': 'B02'}})   # the old inventory code (D-V6-118)
    power = profile({18: 7.0, 12: 30.0}, {22: 3.0})
    plain = trace(power, name='Building_1')
    zero = trace(power, name='Building_0')
    origin = PhysicalTrace(zero.timestamps, 3600, zero.building_ids, zero.series_by_building, zero.district_series,
                           UNITS, 'USD', 'test', 'hash', building_origins={'Building_0': 1})
    assert bill_components(zero, RATES) is None                 # no rate for building 0: unavailable, never zero

    def district(parts):
        return {k: v for k, v in parts.items() if k != 'buildings'}   # names differ per building

    assert district(bill_components(origin, RATES)) == district(bill_components(plain, RATES))
    assert origin.as_dict()['building_origins'] == {'Building_0': 1}
    assert 'building_origins' not in plain.as_dict()           # trial14 traces keep their hash
    with pytest.raises(ValueError, match='building_origins'):
        PhysicalTrace(zero.timestamps, 3600, zero.building_ids, zero.series_by_building, zero.district_series,
                      UNITS, 'USD', 'test', 'hash', building_origins={'Building_9': 9})


def test_table_rejects_duplicates_and_bad_values(tmp_path):
    head = 'building,year,month,tariff,basis,energy_usd_kwh,demand_usd_kw_month,fixed_usd_month\n'
    row = '1,2024,1,MT3,bill,0.1,10,5\n'
    path = tmp_path/'t.csv'
    path.write_text(head + row, encoding='utf-8')
    assert load_bill_tariffs(path) == {(1, 2024, 1): BillRate('MT3', 0.1, 10.0, 5.0)}
    path.write_text(head + row + row, encoding='utf-8')
    with pytest.raises(ValueError):
        load_bill_tariffs(path)
    path.write_text(head + '1,2024,1,MT3,bill,nan,10,5\n', encoding='utf-8')
    with pytest.raises(ValueError):
        load_bill_tariffs(path)
    path.write_text(head + '1,2024,1,MT3,bill,0.1,-1,5\n', encoding='utf-8')
    with pytest.raises(ValueError):
        load_bill_tariffs(path)


def _report(control, base, extra):
    return compute_fresh_kpis(control, base, load_kpi_catalog(CATALOG), extra_measures=extra)


def test_cost_axis_is_the_bill():
    catalog = load_kpi_catalog(CATALOG)
    assert catalog.axes['energy_cost'] == ('bill_cost_total',)
    by_name = catalog.by_name()
    assert by_name['bill_cost_total'].primary and not by_name['energy_cost_total'].primary


def test_shaving_the_peak_block_gains_on_the_bill_with_same_energy():
    flat = trace([1.0]*48, price=0.1)
    peaky = trace(profile({18: 7.0, 10: 1.0 - 6.0}, {}), price=0.1)
    # Both consume the same energy in January; the control has no peak in the block.
    report = _report(flat, peaky, bill_measures(RATES))
    assert report.values['bill_cost_total']['value'] < report.values['bill_cost_total']['baseline']
    assert report.values['energy_cost_total']['delta'] == pytest.approx(0.0, abs=1e-9)
    assert report.axis_gains['energy_cost'] > 0


def test_without_the_table_the_primary_endpoint_fails_closed():
    report = _report(trace([1.0]*48), trace([1.0]*48), None)
    entry = report.values['bill_cost_total']
    assert entry['value'] is None and entry['cause'] == 'requires_injected_bill_tariffs'
    assert report.axis_gains['energy_cost'] is None
    assert any('bill_cost_total' in reason for reason in validate_kpi_report(report, load_kpi_catalog(CATALOG)).reasons)


def test_peak_billing_indicator_comes_from_the_bill():
    import yaml
    rows = {row['name']: row for row in yaml.safe_load(CATALOG.read_text(encoding='utf-8'))['thesis_indicators']}
    assert rows['peak_billing']['value_from'] == 'trace:bill_demand_charge'
    assert rows['peak_billing']['definition_status'] == 'defined'


# ── versioned table ──────────────────────────────────────────────────────────

def test_table_covers_every_building_and_month():
    # The site's buildings come from its operation registry (SPEC-019 D-19.5; SPEC-016 D-V6-62).
    from uc3m.application.dataset.site import load_default_site, site_buildings
    site = load_default_site()
    buildings = set(site_buildings(yaml.safe_load((REPO/site.files['building_operation']).read_text(encoding='utf-8'))))
    rates = load_bill_tariffs(TABLE)
    assert len(rates) == len(buildings)*36
    assert {key[0] for key in rates} == buildings and {key[1] for key in rates} == {2023, 2024, 2025}


def test_table_agrees_with_what_sized_the_dataset():
    rates = load_bill_tariffs(TABLE)
    sizing = json.loads((ACTIVE/'audit/der_sizing_microgrids.json').read_text(encoding='utf-8'))['buildings']
    for building, row in sizing.items():
        for month, value in row['demand_charge_usd_kw_month_2023'].items():
            assert rates[(int(building), 2023, int(month))].demand_usd_kw_month == pytest.approx(value, abs=1e-8)


def test_table_energy_agrees_with_the_dataset_price_files():
    rates = load_bill_tariffs(TABLE)
    # SPEC-016 D-V6-62: the active dataset prices only the site's buildings
    site = sorted(yaml.safe_load((REPO/'configs/dataset/building_operation.yaml').read_text(encoding='utf-8'))['buildings'])
    assert site == list(range(14))   # D-V6-118: Building_0..13
    # SPEC-016 D-V6-74, D-V6-118: the pricing file of a building carries its code (pricing_<k> for Building_k).
    from tools.dataset import building_ids as bi
    schema = json.loads((ACTIVE/'splits/train_2023/schema.json').read_text(encoding='utf-8'))
    assert sorted(bi.originals_by_name(schema).values()) == site
    for building in site:
        name = bi.dataset_name(schema, building)
        with open(ACTIVE/f"dataset/pricing_{name.split('_')[1]}.csv", newline='', encoding='utf-8') as handle:
            prices = [float(row['electricity_pricing']) for row in csv.DictReader(handle)]
        # Rows are hourly from 2023-01-01; 744 h = January, 2023 has 8760 h.
        assert rates[(building, 2023, 1)].energy_usd_kwh == pytest.approx(prices[0], abs=1e-8)
        assert rates[(building, 2024, 1)].energy_usd_kwh == pytest.approx(prices[8760], abs=1e-8)


# ── baseline comparison ──────────────────────────────────────────────────────

def test_baseline_summary_reports_the_bill(monkeypatch):
    import compare_campaign_baselines as tool
    monkeypatch.setattr(tool, 'load_rates', lambda: RATES)
    summary = tool.summarize_trace(trace(profile({18: 7.0}, {})))
    assert summary['bill_demand_usd'] == pytest.approx(7.0*10.0 + 1.0*20.0)
    assert summary['bill_total_usd'] == pytest.approx(summary['bill_energy_usd'] + summary['bill_demand_usd'] + 10.0)


def test_paired_delta_reports_the_bill():
    import compare_campaign_baselines as tool
    base = {'cost_usd': -10.0, 'co2_kg': -10.0, 'net_mwh': 0.0, 'district_peak_kw': 5.0, 'bill_total_usd': -100.0,
            'bill_demand_usd': 40.0}
    control = dict(base, bill_total_usd=-110.0, bill_demand_usd=30.0)
    delta = tool.paired_delta(control, base)
    assert delta['bill_usd'] == pytest.approx(-10.0) and delta['bill_percent'] == pytest.approx(-10.0)
    assert delta['bill_demand_usd'] == pytest.approx(-10.0)


def test_the_bill_of_each_building_adds_up_to_the_district():
    """Audit 2026-12-05: the same bill per building (here one building), so C5 can report it per building."""
    parts = bill_components(trace(profile({18: 7.0, 12: 30.0}, {22: 3.0})), RATES)
    for key in ('energy_usd', 'demand_usd', 'fixed_usd', 'total_usd', 'energy_purchase_usd', 'export_credit_usd'):
        assert sum(b[key] for b in parts['buildings'].values()) == pytest.approx(parts[key])
