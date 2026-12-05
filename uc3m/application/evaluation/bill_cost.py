"""Evaluated cost: the bill with capacity charge (owner decision D02, 2026-11-04).

The bill is computed from the physical trace and the official tariff table, not from
the price the simulator used, which a scenario may flatten. Per building and month:

    energy = sum_t max(P(t), 0) dt x energy rate + sum_t min(P(t), 0) dt x export price(t)
             export credited at the export tariff of the trace (series 'export_price', SPEC-016 D-V6-69,
             SPEC-018 D-18.9); a trace without that series (trial14 and earlier) keeps net billing at the
             energy rate (owner, 2026-11-01)
    demand = max(0, max P(t) in 18:00-23:00) x demand rate
    fixed  = fixed charge, once per calendar month in the trace

The evaluated gain of the bill is taken on its controllable part, energy + demand: the fixed
charge does not depend on the control and is reported apart (``bill_fixed_charge``), outside the
gain denominator (SPEC-015 D-M3-28, m16; kpi_contract.FIXED_PART_OF).

Without IGV. Not modeled: reactive energy, public lighting, rural electrification and the
regulation's multi-month averaging of distribution capacity. A month only partly in the
trace pays the whole demand and fixed charge, so only complete splits are scientific
results. A missing rate makes the bill unavailable, never zero.
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Tuple

from uc3m.application.dataset.construction import PEAK_HOURS

RateKey = Tuple[int, int, int]  # building (inventory number), year, month
_BUILDING = re.compile(r'Building_(\d+)')
_ORIGINAL = re.compile(r'B?(\d+)')


# SPEC-016 D-V6-74: the table is keyed by the inventory number; trial15 names the buildings Building_0..13 and
# records the inventory ID as original_id ('B04'). Without original_id the name's number is the inventory number.
def schema_building_numbers(buildings: Mapping[str, Mapping]) -> Dict[str, int]:
    numbers = {}
    for name, attributes in buildings.items():
        original = (attributes or {}).get('original_id')
        found = _ORIGINAL.fullmatch(str(original)) if original is not None else _BUILDING.fullmatch(name)
        if found is None:
            raise ValueError(f'{name}: no inventory number (original_id {original!r})')
        numbers[name] = int(found.group(1))
    return numbers


def _inventory_number(trace, name: str) -> Optional[int]:
    origins = getattr(trace, 'building_origins', None) or {}
    if name in origins:
        return origins[name]
    found = _BUILDING.fullmatch(name)
    return None if found is None else int(found.group(1))


@dataclass(frozen=True)
class BillRate:
    tariff: str
    energy_usd_kwh: float
    demand_usd_kw_month: float
    fixed_usd_month: float

    def __post_init__(self):
        for value in (self.energy_usd_kwh, self.demand_usd_kw_month, self.fixed_usd_month):
            if not math.isfinite(value) or value < 0:
                raise ValueError(f'{self.tariff}: a bill rate must be finite and non-negative, got {value}')


def load_bill_tariffs(path: Path) -> Dict[RateKey, BillRate]:
    rates: Dict[RateKey, BillRate] = {}
    with open(path, newline='', encoding='utf-8') as handle:
        for row in csv.DictReader(handle):
            key = (int(row['building']), int(row['year']), int(row['month']))
            if key in rates:
                raise ValueError(f'duplicate bill rate {key}')
            rates[key] = BillRate(row['tariff'], float(row['energy_usd_kwh']), float(row['demand_usd_kw_month']),
                                  float(row['fixed_usd_month']))
    return rates


def bill_components(trace, rates: Mapping[RateKey, BillRate]) -> Optional[Dict[str, float]]:
    dt = trace.hours_per_step
    energy = demand = fixed = 0.0
    purchase = credit = 0.0    # SPEC-018 D-18.19: energy = purchase - credit, reported apart for the thesis
    moments = [datetime.fromisoformat(stamp) for stamp in trace.timestamps]
    months = sorted({(moment.year, moment.month) for moment in moments})
    per_building = {}          # audit 2026-12-05: the same bill per building (sums to the district)
    for name in trace.building_ids:
        start = (energy, demand, fixed, purchase, credit)
        number = _inventory_number(trace, name)
        if number is None:
            return None
        power = trace.series_by_building[name]['net_power']
        export_price = trace.series_by_building[name].get('export_price')
        for year, month in months:
            rate = rates.get((number, year, month))
            if rate is None:
                return None
            steps = [t for t, moment in enumerate(moments) if (moment.year, moment.month) == (year, month)]
            bought = math.fsum(max(power[t], 0.0) for t in steps)*dt*rate.energy_usd_kwh
            if export_price is None:
                energy += math.fsum(power[t] for t in steps)*dt*rate.energy_usd_kwh
                sold = -math.fsum(min(power[t], 0.0) for t in steps)*dt*rate.energy_usd_kwh   # net billing
            else:
                energy += math.fsum(max(power[t], 0.0) for t in steps)*dt*rate.energy_usd_kwh
                energy += math.fsum(min(power[t], 0.0)*export_price[t] for t in steps)*dt
                sold = -math.fsum(min(power[t], 0.0)*export_price[t] for t in steps)*dt
            purchase += bought
            credit += sold
            block_peak = max((power[t] for t in steps if moments[t].hour in PEAK_HOURS), default=0.0)
            demand += max(0.0, block_peak)*rate.demand_usd_kw_month
            fixed += rate.fixed_usd_month
        e, d, f, p, c = (now - before for now, before in zip((energy, demand, fixed, purchase, credit), start))
        per_building[name] = {'energy_usd': e, 'demand_usd': d, 'fixed_usd': f, 'total_usd': e + d + f,
                              'energy_purchase_usd': p, 'export_credit_usd': c}
    return {'energy_usd': energy, 'demand_usd': demand, 'fixed_usd': fixed, 'total_usd': energy + demand + fixed,
            'energy_purchase_usd': purchase, 'export_credit_usd': credit, 'buildings': per_building}


def bill_measures(rates: Mapping[RateKey, BillRate]) -> Dict[str, Callable]:
    """KPI measures for kpi_contract.compute_fresh_kpis(extra_measures=...)."""
    def part(key):
        def measure(trace):
            parts = bill_components(trace, rates)
            return None if parts is None else parts[key]
        return measure
    return {'bill_cost': part('total_usd'), 'bill_energy_cost': part('energy_usd'),
            'bill_demand_charge': part('demand_usd'), 'bill_fixed_charge': part('fixed_usd')}
