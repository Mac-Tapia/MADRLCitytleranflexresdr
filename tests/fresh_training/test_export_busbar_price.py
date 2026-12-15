"""SPEC-016 D-V6-121 and D-V6-122: the export price is the effective busbar price of the Osinergmin sheet in force,
the same price pays V2G, and the PV investment is the Iquitos plant's cited budget.

D-V6-121 (owner, 2026-12-06): every exported kWh, PV surplus, BESS discharge or the V2G discharge of a van, is paid the
effective busbar price of Electro Oriente MT of the monthly sheet (PBA) in force in that hour; no fixed value fills a
month. D-V6-122: the PV capex is the budget of the Central Solar Planta Fotovoltaica Milagros (Iquitos), IGV included.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))
import build_fresh_campaign_dataset as bf  # noqa: E402

CONFIG = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SPLIT = REPO/CONFIG['dataset_root']/'splits/train_2023'
BUSBAR = REPO/'data/tariffs/osinergmin/busbar_electro_oriente.csv'


def _sheets(path):
    rows = ['valid_from,resolutions,barra_power,barra_peak,barra_offpeak,efectivo_power,efectivo_peak,efectivo_offpeak',
            '2023-01-04,a,1,80.0,70.0,1,40.0,30.0',
            '2023-02-04,b,1,90.0,90.0,1,20.0,20.0']
    path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    return path


def test_each_hour_takes_the_sheet_in_force_and_its_peak_or_offpeak_price(tmp_path):
    index = pd.DatetimeIndex(['2023-01-04 00:00', '2023-01-04 18:00', '2023-02-03 23:00', '2023-02-04 00:00',
                              '2023-02-04 19:00']).tz_localize('America/Lima')
    fx = {(2023, 1): 4.0, (2023, 2): 2.0}
    usd, audit = bf.export_price_usd_kwh(index, fx, busbar=_sheets(tmp_path/'busbar.csv'))
    # ctm S/kWh / 100 / PEN per USD of the month; 18:00-22:00 is the peak block (PEAK_BLOCK_HOURS)
    assert np.allclose(usd, [0.30/4, 0.40/4, 0.30/2, 0.20/2, 0.20/2])
    assert [s['valid_from'] for s in audit['sheets']] == ['2023-01-04', '2023-02-04']
    assert audit['by_year'][2023]['before_compensation_ctm_pen_kwh']['max'] == 90.0   # recorded, never paid


def test_an_hour_before_the_first_sheet_stops_the_build(tmp_path):
    index = pd.DatetimeIndex(['2023-01-03 12:00']).tz_localize('America/Lima')
    with pytest.raises(ValueError, match='no busbar sheet in force'):
        bf.export_price_usd_kwh(index, {(2023, 1): 4.0}, busbar=_sheets(tmp_path/'busbar.csv'))


def test_the_configured_export_price_has_no_fixed_value_and_covers_every_dataset_hour():
    table = yaml.safe_load(bf.EXPORT_TARIFF_PATH.read_text(encoding='utf-8'))
    assert 'fallback' not in table and 'periods' not in table
    assert table['busbar_table'] == 'data/tariffs/osinergmin/busbar_electro_oriente.csv'
    assert 'V2G' in bf.EXPORT_TARIFF_PATH.read_text(encoding='utf-8')
    index = pd.date_range('2023-01-01', '2025-12-31 23:00', freq='h', tz='America/Lima')
    fx = {(y, m): 1.0 for y in (2023, 2024, 2025) for m in range(1, 13)}
    usd, audit = bf.export_price_usd_kwh(index, fx)
    sheets = pd.read_csv(BUSBAR, parse_dates=['valid_from'])
    assert set(np.round(usd*100, 4)) <= set(sheets['efectivo_peak']) | set(sheets['efectivo_offpeak'])
    assert sum(s['hours'] for s in audit['sheets']) == len(index)
    # the effective price stays below the price before compensation in every year (MCSA)
    for year in audit['by_year'].values():
        assert year['effective_ctm_pen_kwh']['max'] < year['before_compensation_ctm_pen_kwh']['min']


def test_the_sizing_lp_credits_pv_and_bess_exports_with_the_busbar_series(tmp_path):
    import size_der_microgrids as sd
    economics = yaml.safe_load((REPO/'configs/dataset/der_economics.yaml').read_text(encoding='utf-8'))
    for key, value in (('capex_usd_per_wh', 0.3), ('charge_efficiency', 0.98), ('discharge_efficiency', 0.98),
                       ('minimum_soc_fraction', 0.0), ('max_charge_time_h', 2.0), ('max_discharge_time_h', 2.0),
                       ('replacement_year', 15)):
        economics['bess'].setdefault(key, {'value': value})   # the builder derives them from the catalog battery
    energy = np.full(24, 0.10)
    busbar = np.linspace(0.06, 0.08, 24)
    tariff = {'energy_price': energy, 'export_price': busbar, 'period_month': np.ones(24, dtype=int),
              'peak_period': np.zeros(24, dtype=int), 'demand_charge': {1: 5.0}}
    assert np.array_equal(sd.export_prices(tariff, economics), busbar)
    data = sd._write_inputs(tmp_path, np.ones(24), np.zeros(24), 0.10, economics, 1.0, tariff).read_text(encoding='utf-8')
    block = data.split('param Export_Price_Hourly :=\n', 1)[1].split(';', 1)[0].split('\n')
    assert [float(line.split()[2]) for line in block if line.strip()] == pytest.approx(busbar.tolist())
    with pytest.raises(ValueError):
        sd.export_prices({**tariff, 'export_price': busbar[:-1]}, economics)
    # D-V6-121(e): a credit above the purchase price would let the LP buy and resell grid energy without bound
    above = busbar.copy()
    above[5] = 0.12
    with pytest.raises(ValueError, match='above the purchase price'):
        sd.export_prices({**tariff, 'export_price': above}, economics)
    assert np.array_equal(sd.export_prices({**tariff, 'export_price': bf.export_credit(above, energy)}, economics),
                          np.minimum(above, energy))


def test_the_export_credit_is_the_busbar_price_capped_at_the_purchase_price_of_the_hour():
    assert np.allclose(bf.export_credit([0.05, 0.11, 0.10], [0.10, 0.10, 0.10]), [0.05, 0.10, 0.10])
    with pytest.raises(ValueError):
        bf.export_credit([0.05], [0.10, 0.10])


def test_the_pv_capex_is_the_cited_iquitos_plant_budget():
    pv = yaml.safe_load((REPO/'configs/dataset/der_economics.yaml').read_text(encoding='utf-8'))['pv']['capex_usd_per_wp']
    assert pv['status'] == 'cited' and 'Milagros' in pv['source'] and '16 861 120,18' in pv['source']
    assert pv['value'] == pytest.approx(16_861_120.18/24e6, abs=1e-4)
    row = bf._from_config('pv_capex_usd_per_wp', pv)
    assert row['origin'] == 'cited' and not row['assumption']


@pytest.mark.skipif(not (SPLIT/'schema.json').is_file(), reason='configured dataset not built')
def test_an_exported_kwh_is_paid_the_export_price_and_the_van_never_exports_by_day():
    """One settlement of the building net at the effective busbar price (D-V6-69, D-V6-121), whatever exports.

    SPEC-016 D-V6-133 (owner 2026-12-15): outside the 18:00-23:00 peak block the pickup does V2B only, so it never
    discharges in an hour its building exports; in the peak block it may export above its floor. The agent here asks
    every pickup to discharge at every hour (the strongest request), for 60 days."""
    from citylearn.dec_pomdp import make_citylearn_v3_simulator
    env = make_citylearn_v3_simulator(str(SPLIT/'schema.json'), random_seed=0)
    env.reset()
    rule = env.schema['dispatch_rule']
    peak = set(int(h) for h in rule['peak_hours'])
    exported, day_discharge = None, 0.0
    for _ in range(24*60):
        hour = int(env.buildings[0].energy_simulation.hour[env.time_step])
        actions = [[(-1.0 if 'pickup' in name else 0.0) if 'electric_vehicle' in name else 0.0 for name in names]
                   for names in env.action_names]
        env.step(actions)
        t = env.time_step - 1
        for b in env.buildings:
            v2g = sum(min(float(c.electricity_consumption[t]), 0.0) for c in (b.electric_vehicle_chargers or []))
            net = float(b.net_electricity_consumption[t])
            if net < 0:
                exported = exported or (b, t, net)
                if hour not in peak:
                    day_discharge += -v2g
    assert exported, 'no hour with the building exporting'
    assert day_discharge == pytest.approx(0.0, abs=1e-6)           # D-V6-133: by day the pickup never exports
    b, t, net = exported
    assert b.net_electricity_consumption_cost[t] == pytest.approx(net*float(b.electricity_export_pricing[t]))
    assert float(b.electricity_export_pricing[t]) < float(b.pricing.electricity_pricing[t])
