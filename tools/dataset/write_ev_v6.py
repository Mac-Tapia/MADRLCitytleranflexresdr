# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-45: unidirectional charging for motos and mototaxis, bidirectional only for pickups
#   D-V6-76: each building's sessions follow its own operation block, never a building type
#   D-V6-87: analytic sockets with FC reported next to the design day
#   D-V6-86: random daily arrivals from a pool, design-day sockets, served share reported
#   D-V6-85: EV pilot by declared use; the installed sockets must fit in its charging points (PC)
#   D-V6-90: online queue in CityLearn: arrivals table, drivers' thresholds, class parameters, sockets all AWAY
#   D-V6-97: kwh_per_km and tailpipe_co2_kg_per_km of each class in the schema (direct CO2 avoided KPI)
#   D-V6-134: departure_soc of a class with a declared rule (pickup: recommended minimum + round trip)
#   D-V6-123: the schema tailpipe factor counts only the fossil volume of the class fuel (Diesel B5 95 %)
"""Chargers and EVs of the FIFO queue into a CityLearn schema (SPEC-016 T1, docs/plans/modulo3b_iquitos_v6.md).

For each building it runs the queue (uc3m.application.dataset.ev_queue.building_charging), writes one
ChargerSimulation CSV per charger, replaces the building's ``chargers`` in the schema and adds every EV to
``electric_vehicles_def``. Parameters come only from configs/dataset/ev_v6.yaml:
- mode, connector, standard and direction of each class (D-V6-33);
- charge power of the class, discharge only for pickups through V2L (D-V6-32);
- battery and charger efficiencies, depth of discharge, minimum current and voltage (D-V6-34);
- power modulated by the agent between the minimum and the maximum (D-V6-35).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Mapping, Sequence

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from uc3m.application.dataset import ev_queue as q  # noqa: E402

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import building_ids as bi  # noqa: E402   SPEC-016 D-V6-74


def _value(entry):
    return entry['value'] if isinstance(entry, Mapping) else entry


def min_charging_power_kw(max_kw: float, rules: Mapping) -> float:
    """D-V6-34: supply voltage x minimum current when the class maximum reaches it, else 0."""
    common = rules['battery_and_charger']
    floor = float(_value(common['supply_voltage_v']))*float(_value(common['min_current_a']))/1000.0
    return round(floor, 6) if max_kw >= floor else 0.0


def charger_entry(name: str, kind: str, csv_name: str, rules: Mapping) -> dict:
    params, common = rules['classes'][kind], rules['battery_and_charger']
    charging = params['charging']
    max_kw = float(_value(params['charge_kw']))
    discharge = float(_value(params['discharge_kw']))
    return {
        'type': 'citylearn.electric_vehicle_charger.Charger',
        'charger_simulation': csv_name,
        'autosize': False,
        'hardware': {'vehicle_class': kind, 'charging_mode': f"{charging['standard'].replace(' ', '_')}_Mode_{charging['mode']}_AC",
                     'standard': charging['standard'], 'current': charging['current'],
                     'connector': charging['connector'], 'category': charging['category'],
                     'direction': charging['direction'], 'voltage_v': float(_value(common['supply_voltage_v'])),
                     'phases': 1, 'source': 'configs/dataset/ev_v6.yaml (D-V6-32 to D-V6-35)'},
        'attributes': {'nominal_power': max_kw, 'efficiency': float(_value(common['charger_efficiency'])),
                       'max_charging_power': max_kw, 'min_charging_power': min_charging_power_kw(max_kw, rules),
                       'max_discharging_power': discharge, 'min_discharging_power': 0.0},
    }


# SPEC-016 D-V6-71 (audit 2026-12-04, found while testing V2G): the EV batteries had no loss_coefficient, so CityLearn drew a
# random self-discharge in (0.001, 0.009) per hour (Battery default; 2-20 % per day), untraceable and seed-dependent.
# The value (0.14/8760, a fixed constant assumed by analogue with the PowerPlus LiFe2433P of the BESS catalogue) and
# its source live in configs/dataset/ev_v6.yaml battery_and_charger.loss_coefficient_per_hour; this reads it.
def ev_loss_coefficient_per_hour(rules: Mapping) -> float:
    """D-V6-71: the EV standby self-discharge per hourly step declared in ev_v6.yaml; refuses a missing value."""
    entry = (rules.get('battery_and_charger') or {}).get('loss_coefficient_per_hour')
    if entry is None:
        raise KeyError('configs/dataset/ev_v6.yaml battery_and_charger.loss_coefficient_per_hour is missing (D-V6-71)')
    value = float(_value(entry))
    if not 0.0 <= value < 1.0:
        raise ValueError(f'loss_coefficient_per_hour must lie in [0, 1), got {value}')
    return value


def ev_entry(kind: str, rules: Mapping, plug_in_threshold_soc: float = None) -> dict:
    params, common = rules['classes'][kind], rules['battery_and_charger']
    entry = {'include': True, 'vehicle_class': kind,
            'battery': {'type': 'citylearn.energy_model.Battery', 'autosize': False,
                        'attributes': {'capacity': float(_value(params['battery_kwh'])),
                                       'nominal_power': float(_value(params['charge_kw'])),
                                       'initial_soc': 1.0,   # full before its first trip (P-V6-15, D-V6-41)
                                       'depth_of_discharge': float(_value(common['battery_depth_of_discharge'])),
                                       'efficiency': float(_value(common['battery_efficiency'])),
                                       'loss_coefficient': ev_loss_coefficient_per_hour(rules),
                                       'capacity_loss_coefficient': float(_value(common['capacity_loss_coefficient'])),
                                       # P-V6-22: flat curves (no taper near full), the assumption of the queue's
                                       # charging time; without them CityLearn draws random curves.
                                       'capacity_power_curve': [[0.0, 1.0], [1.0, 1.0]],
                                       'power_efficiency_curve': [[0.0, float(_value(common['battery_efficiency']))],
                                                                  [1.0, float(_value(common['battery_efficiency']))]]}}}
    if plug_in_threshold_soc is not None:
        # D-V6-84/D-V6-90: the driver's charge level at start of charge; CityLearn's online queue decides the plug
        entry['plug_in_threshold_soc'] = float(plug_in_threshold_soc)
    return entry


ARRIVAL_COLUMNS = ('electric_vehicle_id', 'vehicle_class', 'arrival_step', 'departure_step', 'trip_kwh')


def arrivals_table(sessions: Mapping) -> pd.DataFrame:
    """D-V6-90: every drawn session of a building (plugged or not), sorted by (arrival_step, electric_vehicle_id)."""
    rows = [(ev, kind, arrival, departure, trip) for kind, items in (sessions or {}).items()
            for ev, arrival, departure, trip in items]
    frame = pd.DataFrame(rows, columns=list(ARRIVAL_COLUMNS))
    return frame.sort_values(['arrival_step', 'electric_vehicle_id'], kind='mergesort').reset_index(drop=True)


def away_table(hours: int) -> dict:
    """D-V6-90: a socket with every row AWAY (3, NONE); CityLearn's online queue fills it while the episode runs."""
    return {q.CHARGER_COLUMNS[0]: [q.AWAY]*hours, q.CHARGER_COLUMNS[1]: ['NONE']*hours,
            q.CHARGER_COLUMNS[2]: [-1.0]*hours, q.CHARGER_COLUMNS[3]: [-0.1]*hours,
            q.CHARGER_COLUMNS[4]: [-1.0]*hours, q.CHARGER_COLUMNS[5]: [-0.1]*hours, q.TRIP_COLUMN: [0.0]*hours}


def write_ev_fleet(dataset_dir: Path, schema: dict, *, plans: Mapping, operations: Mapping, rules: Mapping,
                   days: Sequence, holidays=frozenset(), keep_others: bool = False) -> dict:
    """Write the chargers and EVs of ``plans`` into ``dataset_dir`` and ``schema``; return the report per building.

    ``operations`` maps each building to its own OperatingSchedule (D-V6-76); ``holidays`` are the site's.
    ``keep_others`` keeps the EVs already declared (for buildings not in ``plans``); otherwise the fleet of
    ``plans`` replaces every EV of the schema.
    """
    dataset_dir = Path(dataset_dir)
    evs = dict(schema.get('electric_vehicles_def') or {}) if keep_others else {}
    report = {}
    for building, plan in plans.items():
        charging = q.building_charging(building, plan, operation=operations[building], rules=rules, days=days,
                                       holidays=holidays)
        chargers = {}
        hours = 24*len(days)
        for name, kind, table in charging.chargers:
            csv_name = f'charger_{name}.csv'   # the integrity audit reads charger_*.csv
            # D-V6-90: the online queue of CityLearn decides who connects; the offline FIFO tables of the builder
            # (``table``) only feed the estimate of the report below
            pd.DataFrame(away_table(hours)).to_csv(dataset_dir/csv_name, index=False)
            chargers[name] = charger_entry(name, kind, csv_name, rules)
            unit, socket = name.rsplit('_unit_', 1)[1].split('_socket_')
            chargers[name]['hardware'].update({'physical_charger_id': f'Building_{building}_{kind}_unit_{unit}',
                                               'socket_count_per_physical_unit':
                                                   int(_value(rules['charging_unit']['sockets_per_unit'])),
                                               'outlet_index': int(socket)})
        # the dataset code Building_<k> (D-V6-74, D-V6-118)
        entry = schema['buildings'][bi.dataset_name(schema, building)]
        entry['chargers'] = chargers
        # D-V6-90: the exogenous arrivals of the building, named by its dataset code (D-V6-118)
        arrivals_csv = f'ev_arrivals_Building_{building}.csv'
        arrivals_table(charging.sessions).to_csv(dataset_dir/arrivals_csv, index=False)
        entry['electric_vehicle_arrivals'] = arrivals_csv
        thresholds = charging.plug_thresholds or {}
        for ev, kind in charging.vehicle_class.items():
            evs[ev] = ev_entry(kind, rules, thresholds.get(ev))
        # D-V6-85/88: the installed sockets (analytic formula with FC, D-V6-87) must fit in the pilot's charging points
        if len(chargers) > int(plan.chargers):
            raise SystemExit(f'Building_{building}: {len(chargers)} sockets exceed the {plan.chargers} charging points of '
                             f'the pilot (PC group {plan.charging_point_group!r}, D-V6-85)')
        report[building] = {'chargers': len(chargers), 'vehicles': len(charging.vehicles),
                            'class_chargers': {k: sum(1 for _, c, _ in charging.chargers if c == k) for k in plan.fleet},
                            'epbd_points': charging.epbd_points, 'required_sockets': dict(charging.required_sockets),
                            'physical_chargers': dict(charging.physical_chargers), 'fleet': dict(plan.fleet),
                            # D-V6-90: load factor, unserved, depleted, wait and served share below are the
                            # builder's OFFLINE FIFO estimate (nominal charging); CityLearn's online queue measures
                            # the service of each policy (KPIs of D-V6-92)
                            'queue_estimate': 'offline_fifo_nominal_charging',
                            'load_factor': dict(charging.load_factor), 'unserved': dict(charging.unserved),
                            'depleted': dict(charging.depleted), 'mean_wait_h': dict(charging.mean_wait_h),
                            'parked_without_plugging': dict(charging.skipped or {}),     # D-V6-84
                            # D-V6-86: random daily arrivals from a pool; sockets for the design day; the arrivals
                            # that found no socket are the unserved above (service KPI of the dataset)
                            'socket_sizing': dict(charging.sizing or {}),        # D-V6-87: analytic with FC
                            'daily_arrivals': {'mean_planned': dict(plan.fleet), 'pool': dict(charging.pool or {}),
                                               'sessions': dict(charging.arrivals or {}),
                                               'vehicles_per_open_day': dict(charging.daily_arrivals or {}),
                                               'served_share': {k: (1.0 - charging.unserved[k]/charging.arrivals[k])
                                                                if charging.arrivals and charging.arrivals[k] else None
                                                                for k in plan.fleet}},
                            'ev_pilot': {'declared_use': plan.use, 'penetration_group': plan.penetration_group,  # D-V6-85
                                         'penetration': dict(plan.penetration or {}),
                                         'charging_point_group': plan.charging_point_group,
                                         'charging_points': int(plan.chargers), 'spaces': int(plan.spaces)},
                            'installed_kw': charging.installed_kw,
                            'coincidence_cap_kw': charging.coincidence_cap_kw,
                            'planned_kwh_h': charging.planned_kwh_h}
    schema['electric_vehicles_def'] = evs
    schema['electric_vehicle_arrival_soc'] = 'endogenous'   # D-V6-41: read by CityLearn/citylearn/internal/runtime.py
    # D-V6-63 (owner, 2026-12-04): V2G with export, physical limits only (replaces D-V6-28 building_demand).
    # No traceable export limit of the connection points: electric_vehicle_export_limit_kw is not written.
    schema['electric_vehicle_discharge_limit'] = 'physical'
    # The export tariff (D-V6-69) is declared by the dataset builder next to the pricing it writes.
    schema['electric_vehicle_observation'] = 'class_aggregate'   # D-V6-49: per-class charger observations (v3)
    # D-V6-90 (owner, 2026-12-05): the queue runs online in CityLearn (citylearn/v3/ev_queue.py) with the arrivals
    # tables, the thresholds of electric_vehicles_def, the reserve of D-V6-84 and the class parameters below
    schema['electric_vehicle_queue'] = 'online'
    schema['electric_vehicle_plug_reserve_soc'] = q.PLUG_RESERVE_SOC
    schema['electric_vehicle_queue_rest_steps'] = int(_value(rules['queue_rules']['free_hours_between_sessions']))
    # D-V6-97 (owner, 2026-12-05): energy per km and tailpipe CO2 of the combustion vehicle each class replaces,
    # read by CityLearn's KPI of direct CO2 avoided (internal/kpi.py _ev_co2_avoided_direct)
    schema['electric_vehicle_classes'] = {
        kind: {'battery_kwh': spec.battery_kwh, 'session_kwh': spec.session_kwh,
               'stays_connected': spec.stays_connected,
               'kwh_per_km': float(_value(rules['classes'][kind]['kwh_per_km'])),
               'tailpipe_co2_kg_per_km': fossil_tailpipe_co2_kg_per_km(rules, kind),
               **departure_soc(rules, kind, spec)}
        for kind in rules['classes'] for spec in (q.vehicle_class(kind, rules),)}
    return report


def departure_soc(rules: dict, kind: str, spec) -> dict:
    """D-V6-134 (owner 2026-12-15): the class required SOC at departure when ev_v6.yaml declares its rule, the
    recommended minimum (1 - battery_depth_of_discharge) plus the energy of the daily round trip (session energy of
    the class), read by citylearn.v3.ev_queue (``departure_soc``); {} for a class without it (full, D-V6-90)."""
    declared = rules['classes'][kind].get('departure_soc')
    if not declared:
        return {}
    if declared.get('rule') != 'recommended_minimum_plus_round_trip':
        raise ValueError(f"{kind}: unknown departure_soc rule {declared.get('rule')!r} (SPEC-016 D-V6-134)")
    minimum = 1.0 - float(_value(rules['battery_and_charger']['battery_depth_of_discharge']))
    value = minimum + float(spec.session_kwh)/float(spec.battery_kwh)
    if not 0.0 < value <= 1.0:
        raise ValueError(f'{kind}: departure SOC {value} outside (0, 1] (SPEC-016 D-V6-134)')
    return {'departure_soc': value}


def fossil_tailpipe_co2_kg_per_km(rules: dict, kind: str) -> float:
    """D-V6-123: tailpipe CO2 per km of the class x the fossil volume share of its fuel (Diesel B5 0.95, gasoline
    1.0), the same criterion as the grid factor (uc3m.application.dataset.grid_carbon.fossil_volume_fraction)."""
    fuel = rules['class_fuel'][kind]
    share = float(_value(rules['fuel_fossil_share'][fuel]))
    if not 0.0 < share <= 1.0:
        raise ValueError(f'fossil share of {fuel} {share} outside (0, 1]')
    return float(_value(rules['classes'][kind]['tailpipe_co2_kg_per_km']))*share
