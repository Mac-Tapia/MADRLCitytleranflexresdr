"""C5 of the thesis: energy balance of the trained policies evaluated on the dataset (SPEC-018 D-18.17).

Source: the verified per-step trace of each frozen evaluation of ``confirm``/``test_2025``
(``step_trace.read_step_trace``; roles ``control`` = trained policy, ``baseline`` = RBC, ``no_control`` = the
reference with the battery never dispatched). Nothing is simulated and no KPI is recomputed: the bill is read from
the verified ``kpi_report.json``. Steps must be hourly (``seconds_per_step`` 3600): the energy of a step in kWh is
its mean power in kW. Formulas, per building b and step t (sums over the split):

    grid_import_kwh        = sum max(net_power, 0)                  (public grid import)
    grid_export_kwh        = sum max(-net_power, 0)                 (export; import - export = sum net_power)
    pv_generation_kwh      = sum pv_generation
    pv_self_consumed_kwh   = sum max(0, pv_generation - max(-net_power, 0))
                             = sum min(pv, max(net_power + pv, 0)): the trace keeps only the net power, so an export
                             in a step with PV is attributed to PV; when the BESS or a V2G vehicle exports at the same
                             time this is a lower bound of the PV self-consumption
    bess_charge_kwh        = sum max(dSOC, 0) x capacity;  bess_discharge_kwh = sum max(-dSOC, 0) x capacity
    bess_throughput_kwh    = sum |dSOC| x capacity, dSOC_t = soc_t - soc_(t-1), soc_(-1) = initial_soc; capacity and
                             initial_soc of electrical_storage in the split schema (energy at the state of charge)
    ev_g2v_kwh             = sum over the chargers of max(ev_power, 0)
    ev_v2g_kwh             = sum over the chargers of min(ev_power, 0)   (sign of the trace: V2G <= 0)
    cooling_kwh            = sum cooling_electricity;  non_shiftable_kwh = sum non_shiftable_load
    heating_kwh, dhw_kwh, washing_machine_kwh = sum of heating_electricity, dhw_electricity,
                             washing_machine_electricity;  bess_grid_kwh = sum bess_electricity (grid side, signed)
    controlled_kwh         = sum of the terms the building's own agent acts on, read from its action names in the
                             trace (cooling_device / cooling_or_heating_device -> cooling, heating_device /
                             cooling_or_heating_device -> heating, dhw_storage -> DHW, electrical_storage -> BESS,
                             electric_vehicle_storage_* -> chargers); uncontrolled_kwh = the other load terms
                             (non-shiftable device, washing machines and any term without an action). Universal: the
                             split follows each building's actions, not a building type (audit 2026-12-05)
    balance_residual_kwh   = net_kwh - (controlled_kwh + uncontrolled_kwh - pv_generation_kwh): CityLearn's net
                             consumption is exactly these terms (Building.update_variables); the trace keeps float32,
                             so |residual| <= BALANCE_TOLERANCE x the gross energy, else the balance is refused
    <x>_peak_kwh / <x>_offpeak_kwh   for x in grid_import, net: steps with peak_block = 1 (bill tariff 18:00-23:00)
                                     and the others
    <x>_open_kwh / <x>_closed_kwh    steps inside / outside the operating hours of the building (D-V6-60): the
                                     occupied hours on days whose schedule factor is >= 0.5; ``None`` when the hours
                                     of the building are not resolved ("sin horario"), never invented

    co2_*_kg               CO2 with the PV counted as replaced diesel (co2_credits, owner 2026-12-08)
    co2_avoided_ev_direct_kg = sum ev_direct_co2_avoided (EV km replacing combustion, D-V6-97)
    co2_credits_total_kg   = co2_avoided_pv_kg (indirect) + co2_avoided_ev_direct_kg (direct)

District = sum of the buildings (an hours-split quantity only when every building has its hours). Each quantity is
given for the three roles and as the difference control - no_control. Across seeds: mean and Student t interval of
the 12 seeds (``fresh_analysis.t_interval``). Buildings are identified by their dataset code (Building_k, D-V6-118) and their inventory name.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Mapping, Optional

import numpy as np

from uc3m.application.evaluation.step_trace import (ROLES, StepTraceCorrupt, StepTraceMissing, read_step_trace,
                                                    recorded_candidates)

DECISION = 'D-18.17'
SECONDS_PER_STEP = 3600
BESS_QUANTITIES = ('bess_charge_kwh', 'bess_discharge_kwh', 'bess_throughput_kwh')
QUANTITIES = ('grid_import_kwh', 'grid_export_kwh', 'net_kwh', 'pv_generation_kwh', 'pv_self_consumed_kwh',
              'bess_charge_kwh', 'bess_discharge_kwh', 'bess_throughput_kwh', 'ev_g2v_kwh', 'ev_v2g_kwh',
              'cooling_kwh', 'non_shiftable_kwh', 'heating_kwh', 'dhw_kwh', 'washing_machine_kwh', 'bess_grid_kwh',
              'controlled_kwh', 'uncontrolled_kwh', 'balance_residual_kwh', 'grid_import_peak_kwh', 'grid_import_offpeak_kwh', 'net_peak_kwh',
              'net_offpeak_kwh', 'grid_import_open_kwh', 'grid_import_closed_kwh', 'net_open_kwh', 'net_closed_kwh',
              'co2_gross_without_pv_kg', 'co2_avoided_pv_self_consumed_kg', 'co2_avoided_pv_via_bess_kg',
              'co2_avoided_pv_export_kg', 'co2_avoided_pv_kg', 'co2_grid_net_kg', 'co2_bess_grid_shift_kg',
              'co2_avoided_ev_direct_kg', 'co2_credits_total_kg')
CO2_QUANTITIES = ('co2_gross_without_pv_kg', 'co2_avoided_pv_self_consumed_kg', 'co2_avoided_pv_via_bess_kg',
                  'co2_avoided_pv_export_kg', 'co2_avoided_pv_kg', 'co2_grid_net_kg', 'co2_bess_grid_shift_kg')
# owner, 2026-12-08: the carbon credits are the indirect CO2 (PV replacing diesel) plus the direct CO2 (EV km)
CREDIT_QUANTITIES = ('co2_avoided_ev_direct_kg', 'co2_credits_total_kg')
HOURS_SPLIT = ('grid_import_open_kwh', 'grid_import_closed_kwh', 'net_open_kwh', 'net_closed_kwh')
BILL_VALUES = ('bill_cost_total', 'bill_energy_cost', 'bill_demand_charge')
BALANCE_TOLERANCE = 1e-4      # float32 trace: relative to the gross energy of the building
# load term of the trace -> the action names that control it (CityLearn / citylearn.v3 action names)
CONTROL = {'cooling_electricity': ('cooling_device', 'cooling_or_heating_device'),
           'heating_electricity': ('heating_device', 'cooling_or_heating_device'),
           'dhw_electricity': ('dhw_storage',),
           'bess_electricity': ('electrical_storage',),
           'non_shiftable_electricity': (),
           'washing_machine_electricity': ()}
EV_ACTION_PREFIX = 'electric_vehicle_storage_'


def load_split(trace, building: str) -> Dict[str, float]:
    """Controlled and uncontrolled load (kWh) of one building, from its own action names; and the closure residual."""
    actions = set((trace.static.get('action_names') or {}).get(building) or ())
    controlled = uncontrolled = gross = 0.0
    for term, names in CONTROL.items():
        energy = _sum(trace.series(building, term))
        gross += _sum(np.abs(trace.series(building, term).astype(np.float64)))
        if actions.intersection(names):
            controlled += energy
        else:
            uncontrolled += energy
    for channel in trace.channels(building, 'ev_power'):
        power = trace.series(building, 'ev_power', channel).astype(np.float64)
        gross += _sum(np.abs(power))
        if f'{EV_ACTION_PREFIX}{channel}' in actions:
            controlled += _sum(power)
        else:
            uncontrolled += _sum(power)
    pv = trace.series(building, 'pv_generation').astype(np.float64)
    gross += _sum(pv)
    residual = _sum(trace.series(building, 'net_power')) - (controlled + uncontrolled - _sum(pv))
    if abs(residual) > BALANCE_TOLERANCE*max(gross, 1.0):
        raise ValueError(f'{trace.candidate}/{building}: the load terms do not add up to the net consumption '
                         f'(residual {residual:.3f} kWh of {gross:.1f} kWh gross)')
    return {'controlled_kwh': controlled, 'uncontrolled_kwh': uncontrolled, 'balance_residual_kwh': residual}


def _storage(schema: Mapping, building: str):
    attributes = (((schema.get('buildings') or {}).get(building) or {}).get('electrical_storage') or {}).get(
        'attributes') or {}
    capacity = attributes.get('capacity')
    return (None, None) if capacity is None else (float(capacity), float(attributes.get('initial_soc') or 0.0))


def _sum(values) -> float:
    return float(math.fsum(float(v) for v in values))


def co2_credits(net, pv, intensity, bess=None) -> Dict[str, float]:
    """CO2 of the step balance with the PV counted as replaced diesel (owner, 2026-12-08, SPEC-015 D-M3-66), through
    ``co2_credits.pv_co2_credit``: PV consumed at once, exported, or stored in the BESS and delivered later; the
    BESS energy charged from the grid earns nothing. ``co2_gross_without_pv_kg`` = sum (net + pv) x CI (all the
    consumption bought from the diesel grid); ``co2_grid_net_kg`` = sum net x CI."""
    from uc3m.application.evaluation.co2_credits import pv_co2_credit
    net, pv, intensity = (np.asarray(x, dtype=np.float64) for x in (net, pv, intensity))
    credit = pv_co2_credit(net, pv, bess, intensity)
    return {'co2_gross_without_pv_kg': _sum((net + pv)*intensity),
            'co2_avoided_pv_self_consumed_kg': credit['co2_avoided_pv_direct_kg'],
            'co2_avoided_pv_via_bess_kg': credit['co2_avoided_pv_via_bess_kg'],
            'co2_avoided_pv_export_kg': credit['co2_avoided_pv_export_kg'],
            'co2_avoided_pv_kg': credit['co2_avoided_pv_kg'], 'co2_grid_net_kg': _sum(net*intensity),
            'co2_bess_grid_shift_kg': credit['co2_bess_grid_shift_kg']}


def trace_balance(trace, schema: Mapping, hours: Mapping[str, Mapping]) -> Dict[str, object]:
    """Balance of one trace (one role of one evaluation), per building and for the district."""
    if int(trace.seconds_per_step) != SECONDS_PER_STEP:
        raise ValueError(f'{trace.candidate}: {trace.seconds_per_step} s per step; C5 needs {SECONDS_PER_STEP} s '
                         '(kWh per step = mean kW)')
    buildings = {}
    # a trace written without the district carbon intensity has no CO2 credits (None, never invented)
    intensity = (trace.district('carbon_intensity').astype(np.float64)
                 if 'district/carbon_intensity' in trace.columns else None)
    for building in trace.buildings:
        net = trace.series(building, 'net_power').astype(np.float64)
        pv = trace.series(building, 'pv_generation').astype(np.float64)
        export = np.maximum(-net, 0.0)
        imported = np.maximum(net, 0.0)
        peak = trace.series(building, 'peak_block').astype(np.float64) == 1
        row = {'grid_import_kwh': _sum(imported), 'grid_export_kwh': _sum(export), 'net_kwh': _sum(net),
               'pv_generation_kwh': _sum(pv), 'pv_self_consumed_kwh': _sum(np.maximum(pv - export, 0.0)),
               'cooling_kwh': _sum(trace.series(building, 'cooling_electricity')),
               'non_shiftable_kwh': _sum(trace.series(building, 'non_shiftable_load')),
               'heating_kwh': _sum(trace.series(building, 'heating_electricity')),
               'dhw_kwh': _sum(trace.series(building, 'dhw_electricity')),
               'washing_machine_kwh': _sum(trace.series(building, 'washing_machine_electricity')),
               'bess_grid_kwh': _sum(trace.series(building, 'bess_electricity')),
               **load_split(trace, building),
               'grid_import_peak_kwh': _sum(imported[peak]), 'grid_import_offpeak_kwh': _sum(imported[~peak]),
               'net_peak_kwh': _sum(net[peak]), 'net_offpeak_kwh': _sum(net[~peak]),
               **(co2_credits(net, pv, intensity, trace.series(building, 'bess_electricity').astype(np.float64))
                  if intensity is not None else dict.fromkeys(CO2_QUANTITIES))}
        # direct CO2 of the EVs; a trace written before the series has no direct credit and no total (None)
        direct = (_sum(trace.series(building, 'ev_direct_co2_avoided'))
                  if f'{building}/ev_direct_co2_avoided' in trace.columns else None)
        row['co2_avoided_ev_direct_kg'] = direct
        row['co2_credits_total_kg'] = (None if direct is None or row['co2_avoided_pv_kg'] is None
                                       else row['co2_avoided_pv_kg'] + direct)
        capacity, initial = _storage(schema, building)
        if capacity is None:
            row.update(bess_charge_kwh=None, bess_discharge_kwh=None, bess_throughput_kwh=None)
        else:
            soc = trace.series(building, 'bess_soc').astype(np.float64)
            delta = np.diff(np.concatenate([[initial], soc]))
            row.update(bess_charge_kwh=_sum(np.maximum(delta, 0.0))*capacity,
                       bess_discharge_kwh=_sum(np.maximum(-delta, 0.0))*capacity,
                       bess_throughput_kwh=_sum(np.abs(delta))*capacity)
        channels = trace.channels(building, 'ev_power')
        powers = [trace.series(building, 'ev_power', c).astype(np.float64) for c in channels]
        row['ev_g2v_kwh'] = _sum(_sum(np.maximum(p, 0.0)) for p in powers)
        row['ev_v2g_kwh'] = _sum(_sum(np.minimum(p, 0.0)) for p in powers)
        mask = (hours.get(building) or {}).get('mask')
        if mask is not None and len(mask) == trace.steps:
            open_ = np.asarray(mask, dtype=bool)
            row.update(grid_import_open_kwh=_sum(imported[open_]), grid_import_closed_kwh=_sum(imported[~open_]),
                       net_open_kwh=_sum(net[open_]), net_closed_kwh=_sum(net[~open_]))
        else:
            row.update({name: None for name in HOURS_SPLIT})
        buildings[building] = row
    district = {}
    for quantity in QUANTITIES:
        values = [buildings[b][quantity] for b in trace.buildings]
        if quantity in BESS_QUANTITIES:
            # Total audit 2026-12-08 (high): a building without a BESS (Building_7 and Building_12 of trial27) has
            # no BESS quantity; the district sums the buildings that have one instead of turning to None.
            present = [v for v in values if v is not None]
            district[quantity] = _sum(present) if present else None
        else:
            district[quantity] = None if any(v is None for v in values) else _sum(values)
    return {'buildings': buildings, 'district': district}


def _difference(control: Mapping, reference: Mapping) -> Dict[str, object]:
    def diff(a, b):
        return {q: (None if a[q] is None or b[q] is None else a[q] - b[q]) for q in QUANTITIES}
    return {'buildings': {b: diff(control['buildings'][b], reference['buildings'][b]) for b in control['buildings']},
            'district': diff(control['district'], reference['district'])}


def evaluation_balance(folder: Path, schema: Mapping, hours: Mapping[str, Mapping]) -> Dict[str, object]:
    """The three roles of one evaluation folder and control - no_control; StepTraceMissing/Corrupt propagate."""
    candidates = recorded_candidates(folder)
    roles = {}
    for role in ROLES:
        if role not in candidates:
            raise StepTraceMissing(f'{folder}: no step trace of the role {role!r} (recorded: {sorted(candidates)})')
        roles[role] = trace_balance(read_step_trace(folder, candidates[role]), schema, hours)
    return {'roles': roles, 'difference_control_minus_no_control': _difference(roles['control'], roles['no_control'])}


def _interval(values: List[float]):
    from uc3m.application.evaluation.fresh_analysis import t_interval
    return list(t_interval(values)) if len(values) >= 2 else None


def public_hours(entry: Optional[Mapping]) -> Optional[Dict[str, object]]:
    """The operating hours of a building as data (opening, closing, open days), never a schedule label."""
    if not entry or entry.get('mask') is None:
        return None
    return {key: entry.get(key) for key in ('opening', 'closing', 'open_days')}


def campaign_energy(attempts, split: str, schema: Mapping, hours: Mapping[str, Mapping], *,
                    expected_attempts: int, bill_reader=None) -> Dict[str, object]:
    """C5 of the accepted confirm attempts: means over seeds per scenario, algorithm, role and building."""
    per_cell = defaultdict(list)
    bills = defaultdict(list)
    missing, used = {}, 0
    for attempt in attempts:
        if attempt.stage != 'confirm' or not attempt.accepted:
            continue
        folder = Path(attempt.attempt_root)/'evaluation'/split
        try:
            balance = evaluation_balance(folder, schema, hours)
        except (StepTraceMissing, StepTraceCorrupt, FileNotFoundError, KeyError, ValueError) as exc:
            missing[attempt.treatment_id] = f'{type(exc).__name__}: {exc}'
            continue
        used += 1
        views = dict(balance['roles'], control_minus_no_control=balance['difference_control_minus_no_control'])
        for role, view in views.items():
            for building, row in list(view['buildings'].items()) + [('district', view['district'])]:
                for quantity, value in row.items():
                    per_cell[(attempt.scenario, attempt.algorithm, role, building, quantity)].append(value)
        if bill_reader is not None:
            for name, value in (bill_reader(attempt, split) or {}).items():
                bills[(attempt.scenario, attempt.algorithm, name)].append(value)
    rows = []
    for (scenario, algorithm, role, building, quantity), values in sorted(per_cell.items()):
        known = [v for v in values if v is not None]
        label = ((schema.get('buildings') or {}).get(building) or {}).get('name')
        rows.append({'scenario': scenario, 'algorithm': algorithm, 'role': role, 'building': building,
                     'name': label, 'quantity': quantity, 'n_seeds': len(known),
                     'mean': _sum(known)/len(known) if known and len(known) == len(values) else None,
                     'ci95': _interval(known) if known and len(known) == len(values) else None,
                     'note': None if len(known) == len(values) else
                     'sin BESS' if quantity in BESS_QUANTITIES and not known else 'sin horario'})
    bill_rows = []
    for (scenario, algorithm, name), values in sorted(bills.items()):
        sides = sorted({k for v in values if isinstance(v, Mapping) for k in v})
        for side in sides:
            known = [v.get(side) for v in values if isinstance(v, Mapping) and v.get(side) is not None]
            if known:
                bill_rows.append({'scenario': scenario, 'algorithm': algorithm, 'kpi': name,
                                  'side': {'value': 'control', 'baseline': 'rbc', 'fixed_value': 'control_fixed',
                                           'fixed_baseline': 'rbc_fixed'}.get(side, side),
                                  'n_seeds': len(known), 'mean_usd': _sum(known)/len(known),
                                  'ci95': _interval(known)})
    buildings = {name: {'name': (spec or {}).get('name'), 'hours': public_hours(hours.get(name)),
                        'hours_status': 'resuelto' if public_hours(hours.get(name)) else
                        ((hours.get(name) or {}).get('reason') or 'sin horario')}
                 for name, spec in sorted((schema.get('buildings') or {}).items())
                 if (spec or {}).get('include', True)}
    complete = not missing and used == expected_attempts
    reason = None if complete else (
        f'{used} de {expected_attempts} evaluaciones confirm/{split} con traza verificada de los tres roles'
        + (f'; {len(missing)} sin traza o no verificadas' if missing else ''))
    return {'decision': DECISION, 'split': split, 'status': 'complete' if complete else 'incomplete',
            'reason': reason, 'evaluations_used': used, 'expected_evaluations': expected_attempts,
            'missing_traces': missing, 'buildings': buildings, 'rows': rows, 'bill': bill_rows,
            'bill_note': 'factura del kpi_report.json verificado: control y RBC (values; bill_energy_cost ya neto '
                         'del crédito de exportación) y, por rol (control, RBC, sin control), la compra de energía, '
                         'el crédito de exportación y la factura (bill_by_role, D-18.19); nada se recalcula',
            'formulas': __doc__.split('Formulas, per building b and step t (sums over the split):')[1].split(
                'District = ')[0].strip()}


def bill_from_report(payload: Mapping) -> Dict[str, Mapping]:
    """Bill of one verified kpi_report.json (control value, RBC baseline, fixed charge), without recomputing it."""
    values = payload.get('values') or {}
    out = {}
    for name in BILL_VALUES:
        entry = values.get(name) or {}
        fixed = entry.get('fixed_charge') or {}
        out[name] = {'value': entry.get('value'), 'baseline': entry.get('baseline'),
                     'fixed_value': fixed.get('value'), 'fixed_baseline': fixed.get('baseline')}
    # D-18.19: purchase, export credit and bill of each role of the same episode, as the report wrote them
    for role, breakdown in (payload.get('bill_by_role') or {}).items():
        for name, value in (breakdown or {}).items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out.setdefault(f'by_role:{name}', {})[role] = float(value)
    return out
