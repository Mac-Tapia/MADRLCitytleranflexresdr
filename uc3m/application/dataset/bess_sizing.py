# Decisions implemented here (governance/decision_traceability.yaml):
#   P-V6-4: BESS model PowerPlus LiFe2433P in parallel units
#   D-V6-116: the v6 BESS is the MicroGrids LP optimum with the catalog battery (size_bess_lp, lp_battery_parameters)
#   D-V6-130: the BESS is at least the battery that covers the design night (size_bess_night)
#   D-V6-138: the catalog depth of discharge is the datasheet's 0.8 (shut-down SoC 20 %); the LP minimum SOC and the
#             night sizing use it
"""BESS of iquitos_v6 (FR-016.6): the economic optimum of the MicroGrids LP with the catalog battery (SPEC-016 D-V6-116).

The MicroGrids LP, run at build time by tools/dataset/size_der_microgrids.solve_microgrids (a reference-only build tool, governance/dependency_roles.yaml), minimizes the net present cost of
each building (energy and peak-block demand charge of its own tariff, export, investment, O&M and replacement) and
returns the optimal battery energy. The battery it optimizes is the commercial model of CityLearn's catalog
(data/misc/battery_choices.yaml, each with its datasheet URL; the first model that declares efficiency, depth of
discharge and loss coefficient): lp_battery_parameters gives the LP its round trip, depth of discharge and
energy/power ratio, so the optimum is the one of the battery the schema installs. size_bess_lp turns the optimum into
catalog units in parallel; a building whose optimum is below one unit's minimum gets no battery.
Replaces D-V6-104 (energy balance of the peak block) and D-V6-7/D-V6-30 (surplus day), which were design rules.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml


@dataclass(frozen=True)
class BatteryModel:
    name: str
    capacity_kwh: float
    nominal_power_kw: float
    efficiency: float
    depth_of_discharge: float
    loss_coefficient: float


@dataclass(frozen=True)
class BessSize:
    model: BatteryModel
    design_day: int
    required_kwh: float
    required_kw: float
    units: int
    capacity_kwh: float
    nominal_power_kw: float
    shaved_kw: float = 0.0
    sizing_function: str = 'surplus_ev'


def load_battery_catalog(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def select_catalog_model(catalog: dict) -> BatteryModel:
    for name, entry in catalog.items():
        a = entry['attributes']
        if all(a.get(k) is not None for k in ('efficiency', 'depth_of_discharge', 'loss_coefficient')):
            return BatteryModel(name, float(a['capacity']), float(a['nominal_power']), float(a['efficiency']),
                                float(a['depth_of_discharge']), float(a['loss_coefficient']))
    raise ValueError('no catalog battery declares efficiency, depth of discharge and loss coefficient')


MIN_BESS_KWH = 1.0   # below this the LP optimum is reported as no battery (size_der_microgrids.MIN_BESS_KWH)


def lp_battery_parameters(model: BatteryModel) -> dict:
    """MicroGrids battery parameters of a catalog model (SPEC-016 D-V6-116).

    CityLearn applies the square root of the round-trip efficiency on each way, so the LP's charge and discharge
    efficiencies are sqrt(round trip); its minimum state of charge is 1 - depth of discharge; its maximum charge and
    discharge times are capacity / nominal power (the energy/power ratio of the module).
    """
    one_way = math.sqrt(model.efficiency)
    hours = model.capacity_kwh/model.nominal_power_kw
    return {'charge_efficiency': one_way, 'discharge_efficiency': one_way,
            'minimum_soc_fraction': 1.0 - model.depth_of_discharge,
            'max_charge_time_h': hours, 'max_discharge_time_h': hours}


def size_bess_lp(lp_bess_kwh: float, model: BatteryModel, *, min_kwh: float = MIN_BESS_KWH) -> BessSize:
    """Catalog units of the LP optimum: the nearest whole number of modules, at least one when the LP installs any."""
    lp_bess_kwh = max(float(lp_bess_kwh), 0.0)
    units = 0 if lp_bess_kwh < min_kwh else max(1, int(round(lp_bess_kwh/model.capacity_kwh)))
    return BessSize(model=model, design_day=-1, required_kwh=lp_bess_kwh,
                    required_kw=lp_bess_kwh*model.nominal_power_kw/model.capacity_kwh, units=units,
                    capacity_kwh=units*model.capacity_kwh, nominal_power_kw=units*model.nominal_power_kw,
                    sizing_function='microgrids_lp')


def _month_of_day(month_of_hour, n_days: int) -> np.ndarray:
    if month_of_hour is None:
        return np.zeros(n_days, dtype=int)            # one group: the shave is held against the year's maximum
    months = np.asarray(month_of_hour).reshape(-1, 24)
    if len(months) != n_days or np.any(months != months[:, :1]):
        raise ValueError('month_of_hour must be aligned with the series and constant within each day')
    return months[:, 0].astype(int)


def sustained_shave_kw(block_days: np.ndarray, *, month_of_day: np.ndarray, deliverable_kwh: float,
                       power_kw: float, tolerance_kw: float = 1e-4) -> float:
    """SPEC-016 D-V6-116 (gate): the flat peak shave the sized battery sustains on every day.

    For a shave S, the threshold of month m is max(M_m - S, 0), with M_m the month's maximum peak-block import; the
    energy a day needs is the area of its block import above that threshold (Oudalov, Cherkaoui & Beguin 2007, IEEE
    PowerTech, peak-shaving sizing). S is the largest value, at most the battery power, whose need fits the
    deliverable energy on every day of every month. The dataset gate checks that the CityLearn v3 battery delivers it.
    """
    days = np.asarray(block_days, dtype=float)
    months = np.asarray(month_of_day)
    if deliverable_kwh <= 0 or power_kw <= 0 or not days.size:
        return 0.0
    peaks = {m: float(days[months == m].max()) for m in np.unique(months)}

    def fits(shave):
        for m, peak in peaks.items():
            threshold = max(peak - shave, 0.0)
            if np.clip(days[months == m] - threshold, 0.0, None).sum(axis=1).max() > deliverable_kwh + 1e-9:
                return False
        return True

    low, high = 0.0, min(float(power_kw), max(peaks.values()))
    if fits(high):
        return high
    while high - low > tolerance_kw:
        middle = 0.5*(low + high)
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


# SPEC-016 D-V6-130 (owner, 2026-12-08: "aumentar la capacidad del BESS para toda la noche y cargar el EV cuando el
# sol ya no cubra"). The dispatch rule every MADRL learns (DS 031-2026-EM art. 14.1, autoproduccion first): PV serves
# the EV, then the loads, then charges the BESS; the BESS holds that charge until PV no longer covers the building and
# then serves the EV and the loads through the night. NIGHT_PERCENTILE is the planning percentile of D-V6-43.
NIGHT_PERCENTILE = 95.0


def night_requirement_kwh(pv_kwh, load_kwh, ev_kwh, *, charge_efficiency: float, discharge_efficiency: float,
                          hours_per_day: int = 24) -> np.ndarray:
    """Energy the BESS must deliver each night, limited by the PV surplus of that day it can store.

    For day k: the stored energy is the PV surplus (PV - load - EV, >= 0) of the day up to its last surplus hour,
    times the charge efficiency; the night is from that hour to the first surplus hour of the next day (or the end
    of the series); its need is the deficit (load + EV - PV, >= 0) over the night. The delivered energy is
    min(need, stored x discharge efficiency). A day without surplus stores nothing (0)."""
    pv = np.asarray(pv_kwh, dtype=float)
    demand = np.asarray(load_kwh, dtype=float) + np.asarray(ev_kwh, dtype=float)
    if pv.shape != demand.shape or pv.size % hours_per_day:
        raise ValueError('pv, load and ev must be aligned whole days')
    surplus = np.clip(pv - demand, 0.0, None)
    deficit = np.clip(demand - pv, 0.0, None)
    n_days = pv.size//hours_per_day
    surplus_hours = np.flatnonzero(surplus > 0.0)
    out = np.zeros(n_days)
    for k in range(n_days):
        start, end = k*hours_per_day, (k + 1)*hours_per_day
        day_hours = surplus_hours[(surplus_hours >= start) & (surplus_hours < end)]
        if not day_hours.size:
            continue
        last = int(day_hours[-1])
        later = surplus_hours[surplus_hours >= end]
        night_end = int(later[0]) if later.size else pv.size
        stored = float(surplus[start:last + 1].sum())*float(charge_efficiency)
        need = float(deficit[last + 1:night_end].sum())
        out[k] = min(need, stored*float(discharge_efficiency))
    return out


def size_bess_night(pv_kwh, load_kwh, ev_kwh, model: BatteryModel, lp_size: BessSize, *,
                    percentile: float = NIGHT_PERCENTILE) -> BessSize:
    """SPEC-016 D-V6-130: the larger of the LP optimum (D-V6-116) and the battery that covers the design night.

    Capacity for the night = P95 of the nightly delivered energy / (discharge efficiency x depth of discharge),
    rounded UP to whole catalog modules; the LP size is never reduced (a building without PV surplus keeps it)."""
    params = lp_battery_parameters(model)
    nights = night_requirement_kwh(pv_kwh, load_kwh, ev_kwh, charge_efficiency=params['charge_efficiency'],
                                   discharge_efficiency=params['discharge_efficiency'])
    design_kwh = float(np.percentile(nights, percentile)) if nights.size else 0.0
    required = design_kwh/(params['discharge_efficiency']*model.depth_of_discharge) if design_kwh > 0 else 0.0
    units = int(math.ceil(required/model.capacity_kwh - 1e-9)) if required >= MIN_BESS_KWH else 0
    if units <= lp_size.units:
        return lp_size
    return BessSize(model=model, design_day=int(np.argmin(np.abs(nights - design_kwh))), required_kwh=required,
                    required_kw=required*model.nominal_power_kw/model.capacity_kwh, units=units,
                    capacity_kwh=units*model.capacity_kwh, nominal_power_kw=units*model.nominal_power_kw,
                    sizing_function='night_coverage')
