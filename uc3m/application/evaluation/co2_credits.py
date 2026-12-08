# Decisions implemented here (governance/decision_traceability.yaml):
#   D-M3-66: carbon credits = PV replacing diesel (at once, exported or through the BESS) + direct EV CO2
"""Carbon credits of the site: the CO2 the PV and the EVs avoid (owner, 2026-12-08, SPEC-015 D-M3-66).

Owner's rules: every kWh the PV supplies replaces diesel generation of the isolated grid of Iquitos (Diesel B5,
SPEC-016 D-V6-106/D-V6-123), whether consumed on site, exported, or stored in the BESS and delivered later; the energy
the BESS takes from the grid in the valley hours (D-V6-131) is diesel shifted in time and earns no credit (the
condition of A6.4-AMM-003 v01.0 para. 14: storage credited only when charged by the renewable plant). The credits add
the direct CO2 the EVs avoid (D-V6-97). Per building and step, grid-side kWh (hourly steps: kWh = mean kW):

    load      = net - bess + pv                       every consumption of the building except the BESS
    pv_direct = min(pv, load)                         PV consumed at once (EVs and loads first, D-V6-131)
    surplus   = max(pv - load, 0)
    pv_charge = min(max(bess, 0), surplus)            BESS charge from the PV; the rest of the charge is grid
    pv_export = max(surplus - pv_charge, 0)           only the PV exports (D-V6-131)
    the BESS keeps two pools, PV and grid, mixed: a discharge d = max(-bess, 0) delivers the PV share
    pv_from_bess = d x PV pool / (PV pool + grid pool); both pools shrink in that proportion; the round-trip losses
    stay in the pools in the same proportion and never earn a credit (only the delivered discharge is credited)

    pv_credit_kg = sum (pv_direct + pv_export + pv_from_bess) x CI_t

The BESS energy charged from the grid and delivered in the peak (peak shaving) is reported apart, never as a credit:
co2_bess_grid_shift_kg = sum grid-origin discharge x CI_t - sum grid charge x CI_t (owner's question, 2026-12-08).
It replaces diesel in the peak, but the same diesel was burnt in the valley plus the round-trip losses; with the
one measured factor per year of Iquitos (D-V6-106) it is minus the losses x CI (<= 0). It would be a credit only if
the peak were served by less efficient diesel units, which needs hourly fuel data per unit the dataset lacks.

A decomposition for reporting and for the KPIs (co2_credits*), not a term added to the reward: the reward's CO2 axis
is the grid net minus the direct EV CO2 and already falls with every kWh the PV supplies.
"""
from __future__ import annotations

from typing import Dict, Optional, Sequence

import numpy as np


def pv_co2_credit(net: Sequence[float], pv: Sequence[float], bess: Optional[Sequence[float]],
                  intensity: Sequence[float], dt: float = 1.0) -> Dict[str, float]:
    """kg CO2 the PV of one building avoids, split by the way its energy reaches a consumer."""
    net = np.asarray(net, dtype=np.float64)
    pv = np.clip(np.asarray(pv, dtype=np.float64), 0.0, None)
    bess = np.zeros_like(net) if bess is None else np.asarray(bess, dtype=np.float64)
    ci = np.asarray(intensity, dtype=np.float64)
    if not (len(net) == len(pv) == len(bess) == len(ci)):
        raise ValueError('net, pv, bess and the carbon intensity must have the same steps')
    direct = export = stored = 0.0
    from_bess_kwh = grid_charge_kwh = 0.0
    grid_shift = 0.0          # kg: diesel avoided by the grid-origin discharge - diesel burnt by the grid charge
    pv_pool = grid_pool = 0.0
    for t in range(len(net)):
        load = net[t] - bess[t] + pv[t]
        pv_direct = min(pv[t], max(load, 0.0))
        surplus = max(pv[t] - max(load, 0.0), 0.0)
        charge = max(bess[t], 0.0)
        pv_charge = min(charge, surplus)
        pv_pool += pv_charge*dt
        grid_pool += (charge - pv_charge)*dt
        grid_shift -= (charge - pv_charge)*dt*ci[t]
        grid_charge_kwh += (charge - pv_charge)*dt
        pv_export = max(surplus - pv_charge, 0.0)
        discharge = max(-bess[t], 0.0)*dt
        pv_from_bess = 0.0
        pool = pv_pool + grid_pool
        if discharge > 0.0 and pool > 0.0:
            share = pv_pool/pool
            taken = min(discharge, pool)
            pv_from_bess = taken*share
            pv_pool -= pv_from_bess
            grid_pool -= taken - pv_from_bess
            grid_shift += (taken - pv_from_bess)*ci[t]
        direct += pv_direct*dt*ci[t]
        export += pv_export*dt*ci[t]
        stored += pv_from_bess*ci[t]
        from_bess_kwh += pv_from_bess
    return {'co2_avoided_pv_direct_kg': direct, 'co2_avoided_pv_export_kg': export,
            'co2_avoided_pv_via_bess_kg': stored, 'co2_avoided_pv_kg': direct + export + stored,
            'pv_via_bess_kwh': from_bess_kwh, 'bess_grid_charge_kwh': grid_charge_kwh,
            'co2_bess_grid_shift_kg': grid_shift}
