"""KPI of the fresh campaign computed from physical traces, with checked units.

The trace (per step, per building) is the only source: aggregated scalars of
native reports and the estimated UC3M evaluator are not inputs. Missing data is
reported as unavailable with its cause, never as zero. Deltas are
``control - baseline``; gains of minimized quantities are
``(baseline - control) / |baseline|`` (of maximized ones ``(control - baseline) / |baseline|``),
positive when the policy improves for any baseline sign, and undefined for a zero baseline.

Conventions (project derivations, not standards):
- district power is the coincident sum of building net power before any peak;
  flexibility treats it as bidirectional: daily peak of |P|, ramp of |dP| and
  load factor 1 - mean(|P|)/max(|P|), so an injection peak counts like an
  import peak (the isolated grid must absorb it);
- cost = imported energy x purchase price + exported energy x export price of the
  step (SPEC-016 D-V6-69, owner 2026-12-04: series 'export_price', the generation
  component); a trace without 'export_price' (trial14 and earlier) keeps the net
  billing of the owner decision of 2026-11-01 (export at the purchase price);
  CO2 = building net consumption x carbon intensity, exported energy displaces
  thermal generation (negative); the same convention as citylearn.v3.reward;
- the cost axis is the bill with capacity charge (owner decision D02, 2026-11-04),
  uc3m.application.evaluation.bill_cost; energy_cost_total stays as a diagnostic;
  its gain is taken on the controllable part, energy + demand charges: the fixed
  monthly charge is reported apart and left out of the denominator (SPEC-015 D-M3-28, m16);
- throughput and export are exposures, without a gain;
- the 26 comparable CityLearn v3 KPIs (12/5/9) stay comparable (owner decision 2026-12-04). A *_delta
  KPI (baseline 0) and a ratio to the baseline take their gain from their own control and baseline
  totals, (baseline - control)/|baseline|, so the gain is defined and keeps its orientation for any
  baseline sign (SPEC-015 D-M3-28, I3/I4 as amended).
"""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import yaml

from uc3m.domain.campaigns import canonical_hash

SENSES = ('minimize', 'maximize', 'exposure')
WINDOWS = ('total', 'daily', 'episode')
AGGREGATIONS = ('sum', 'mean', 'daily_mean')
BASE_UNITS = {'net_power': 'kW', 'carbon_intensity': 'kgCO2/kWh', 'battery_throughput': 'kWh'}


def _check_series(name, values, length):
    values = tuple(values)
    if len(values) != length:
        raise ValueError(f'series {name} has {len(values)} steps, expected {length}')
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f'series {name} contains a non-finite or non-numeric value: {value!r}')
    return tuple(float(v) for v in values)


@dataclass(frozen=True)
class PhysicalTrace:
    timestamps: Tuple[str, ...]
    seconds_per_step: int
    building_ids: Tuple[str, ...]
    series_by_building: Mapping[str, Mapping[str, Sequence[float]]]
    district_series: Mapping[str, Sequence[float]]
    units: Mapping[str, str]
    currency: str
    currency_provenance: str
    exogenous_hash: str
    # SPEC-016 D-V6-74: inventory number of each building whose dataset name does not carry it (trial15 names the
    # buildings Building_0..13); empty when the names are the inventory numbers (trial14 and earlier).
    building_origins: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        length = len(self.timestamps)
        if length == 0 or self.seconds_per_step <= 0:
            raise ValueError('a trace needs steps and a positive step duration')
        if not self.currency or not self.currency_provenance:
            raise ValueError('currency and its provenance are required')
        expected = dict(BASE_UNITS, price=f'{self.currency}/kWh', export_price=f'{self.currency}/kWh')
        for name, unit in self.units.items():
            if name in expected and unit != expected[name]:
                raise ValueError(f'unit of {name} must be {expected[name]}, got {unit}')
        if set(self.series_by_building) != set(self.building_ids):
            raise ValueError('series_by_building must cover exactly building_ids')
        buildings = {}
        for building in self.building_ids:
            buildings[building] = {name: _check_series(f'{building}.{name}', values, length)
                                   for name, values in self.series_by_building[building].items()}
            for name in buildings[building]:
                if name not in self.units:
                    raise ValueError(f'series {name} has no declared unit')
        district = {name: _check_series(name, values, length) for name, values in self.district_series.items()}
        object.__setattr__(self, 'timestamps', tuple(self.timestamps))
        object.__setattr__(self, 'building_ids', tuple(self.building_ids))
        object.__setattr__(self, 'series_by_building', buildings)
        object.__setattr__(self, 'district_series', district)
        unknown = set(self.building_origins) - set(self.building_ids)
        if unknown:
            raise ValueError(f'building_origins names buildings outside the trace: {sorted(unknown)}')
        object.__setattr__(self, 'building_origins', {b: int(n) for b, n in self.building_origins.items()})

    @property
    def hours_per_step(self) -> float:
        return self.seconds_per_step/3600.0

    def as_dict(self):
        return {'timestamps': list(self.timestamps), 'seconds_per_step': self.seconds_per_step,
                'building_ids': list(self.building_ids),
                'series_by_building': {b: {k: list(v) for k, v in s.items()}
                                       for b, s in self.series_by_building.items()},
                'district_series': {k: list(v) for k, v in self.district_series.items()},
                'units': dict(self.units), 'currency': self.currency,
                'currency_provenance': self.currency_provenance,
                'exogenous_hash': self.exogenous_hash,
                # only when present, so a trace whose names are the inventory numbers keeps its hash
                **({'building_origins': dict(sorted(self.building_origins.items()))} if self.building_origins else {})}

    def trace_hash(self) -> str:
        return canonical_hash(self.as_dict())


@dataclass(frozen=True)
class KpiDefinition:
    name: str
    quantity: str
    unit: str
    sense: str
    level: str
    window: str
    aggregation: Optional[str] = None
    axis: Optional[str] = None
    primary: bool = False
    provenance: str = 'trace'
    convention: str = 'project_derivation'
    # The CityLearn v3 KPI (configs/evaluation/kpis.yaml citylearn_v3_kpis) this
    # physical-trace value cross-checks; the trace is a verification, not a catalog.
    citylearn_v3_name: Optional[str] = None

    def __post_init__(self) -> None:
        if self.sense not in SENSES or self.window not in WINDOWS:
            raise ValueError(f'{self.name}: invalid sense or window')
        aggregation = self.aggregation or {'total': 'sum', 'daily': 'daily_mean', 'episode': 'mean'}[self.window]
        if aggregation not in AGGREGATIONS:
            raise ValueError(f'{self.name}: invalid aggregation')
        if self.window == 'total' and aggregation != 'sum':
            raise ValueError(f'{self.name}: a total is a sum over the window, never a mean of daily values')
        if self.provenance != 'trace':
            raise ValueError(f'{self.name}: only trace-derived KPI are accepted, not {self.provenance}')
        if self.primary and self.sense == 'exposure':
            raise ValueError(f'{self.name}: an exposure cannot be a primary endpoint')
        object.__setattr__(self, 'aggregation', aggregation)


@dataclass(frozen=True)
class KpiCatalog:
    definitions: Tuple[KpiDefinition, ...]
    primary_endpoints: Tuple[str, ...]
    axes: Mapping[str, Tuple[str, ...]]
    currency: str
    balance_atol: float = 1e-6
    balance_rtol: float = 1e-6

    def __post_init__(self) -> None:
        names = [d.name for d in self.definitions]
        if len(names) != len(set(names)):
            raise ValueError('duplicate KPI names in catalog')
        by_name = {d.name: d for d in self.definitions}
        if set(self.primary_endpoints) != {d.name for d in self.definitions if d.primary}:
            raise ValueError('primary_endpoints must list exactly the primary definitions')
        for axis, members in self.axes.items():
            if any(by_name.get(m) is None or by_name[m].axis != axis or not by_name[m].primary
                   for m in members):
                raise ValueError(f'axis {axis} must group primary definitions declared on it')

    def by_name(self) -> Dict[str, KpiDefinition]:
        return {d.name: d for d in self.definitions}


def load_citylearn_v3_kpis(path: Path) -> Tuple[Mapping[str, object], ...]:
    """The CityLearn v3 KPI list of the catalog (names, axes, senses, ratio_to_baseline)."""
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    return tuple(payload.get('citylearn_v3_kpis') or ())


def load_thesis_indicators(path: Path) -> Tuple[Mapping[str, object], ...]:
    """Layer A of the catalog: the thesis indicators (3 axes x 3 dimensions and pending extras)."""
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    return tuple(payload.get('thesis_indicators') or ())


def _ratio_or_none(value, base):
    if value is None or base is None or base == 0:
        return None
    return value/base


def thesis_indicator_values(values: Mapping[str, Mapping[str, object]],
                            indicators: Sequence[Mapping[str, object]],
                            citylearn_v3_report: Optional[Mapping[str, object]] = None) -> List[Dict[str, object]]:
    """Layer A values from the trace cross-check entries; pending indicators stay None with their status.

    ``citylearn_v3:<objective>:<control KPI>:<baseline KPI>`` reads an indicator the physical trace does not carry
    from ``citylearn.v3.objectives.evaluate_objectives`` (SPEC-016 D-V6-97: the direct CO2 the EVs avoid, measured
    on the trips their batteries served); without that report the indicator is unavailable, never dropped."""
    rows, ratios = [], {}
    for indicator in indicators:
        source = indicator.get('value_from') or ''
        value = baseline = None
        if source.startswith('trace:'):
            name = source[len('trace:'):]
            delta = name.endswith('.delta')
            entry = values.get(name[:-len('.delta')] if delta else name) or {}
            control, base = entry.get('value'), entry.get('baseline')
            if delta:
                value, baseline = entry.get('delta'), 0.0 if entry.get('delta') is not None else None
            elif indicator['axis'] == 'flexibility':
                value, baseline = _ratio_or_none(control, base), 1.0      # CityLearn ratio to baseline
                ratios[indicator['name']] = value
            else:
                value, baseline = control, base
        elif source.startswith('citylearn_v3:'):
            _, objective, control_name, baseline_name = source.split(':')
            kpis = (((citylearn_v3_report or {}).get('axes') or {}).get(objective) or {}).get('kpis') or {}
            control, base = (kpis.get(control_name) or {}).get('value'), (kpis.get(baseline_name) or {}).get('value')
            value = float(control) if _finite_kpi(control) else None
            baseline = float(base) if _finite_kpi(base) else None
        elif source == 'derived:layer_a_ratios':
            parts = [ratios.get(n) for n in ('peak_average', 'ramping_average', 'one_minus_load_factor_average')]
            value, baseline = (None, None) if any(v is None for v in parts) else (sum(parts)/3.0, 1.0)
        rows.append({'name': indicator['name'], 'axis': indicator['axis'], 'dimension': indicator.get('dimension'),
                     'value': value, 'baseline': baseline, 'available': value is not None,
                     'definition_status': indicator.get('definition_status'), 'source': indicator.get('source')})
    return rows


DEFAULT_CATALOG = Path(__file__).resolve().parents[3]/'configs/evaluation/kpis.yaml'
AXIS_OF_OBJECTIVE = {'OE1': 'flexibility', 'OE2': 'co2_emissions', 'OE3': 'energy_cost'}


def _paired_baseline_name(name: str) -> Optional[str]:
    for control, baseline in (('_daily_average_control', '_daily_average_baseline'), ('_control', '_baseline')):
        if name.endswith(control):
            return name[:-len(control)] + baseline
    return None


# SPEC-015 D-M3-28 (I4, amended by the owner 2026-12-04): the ratio control/baseline flips its orientation when
# the baseline is negative (net exporter, net billing). The ratio KPI stays among the 26 comparable KPIs, and its
# gain is taken from the control and baseline totals of its twin, with |baseline| in the denominator.
RATIO_TWINS = {'grid_import': 'grid_import_control', 'zero_net_energy': 'net_exchange_control',
               'grid_export_ratio': 'grid_export_control', 'carbon_emissions': 'carbon_emissions_control',
               'electricity_cost': 'electricity_cost_control'}


def _catalog_rows(catalog_path: Path):
    payload = yaml.safe_load(Path(catalog_path).read_text(encoding='utf-8'))
    return payload, tuple(payload.get('citylearn_v3_kpis') or ())


def comparable_kpi_names(catalog_path: Path = DEFAULT_CATALOG) -> Dict[str, Tuple[str, Tuple[str, ...]]]:
    """axis -> (scenario, names) of the structurally comparable CityLearn v3 KPIs.

    Read from the catalog (citylearn_v3_kpis, objective_scenarios), which copies
    citylearn/v3/objectives.py 1:1; the rule mirrors objectives._baseline_for: a *_control twin
    with its *_baseline, a *_delta (baseline 0), a ratio to the baseline (baseline 1) or
    price_signal_deviation (its baseline); *_baseline (the reference itself) excluded: 12/5/9 = 26.
    The gain of a *_delta or ratio KPI comes from its control and baseline totals (gain_source).
    """
    payload, rows = _catalog_rows(catalog_path)
    scenarios = payload['objective_scenarios']
    names = {row['name'] for row in rows} | {'price_signal_deviation_baseline'}
    for ratio, control in RATIO_TWINS.items():
        if ratio not in names or control not in names:
            raise ValueError(f'ratio twin {ratio}/{control} is not in the KPI catalog')
    out = {}
    for objective, axis in AXIS_OF_OBJECTIVE.items():
        kept = []
        for row in rows:
            name = row['name']
            if row['objective'] != objective or name.endswith('_baseline'):
                continue
            paired = _paired_baseline_name(name)
            if ((paired is not None and paired in names) or name.endswith('_delta') or row.get('ratio_to_baseline')
                    or name == 'price_signal_deviation'):
                kept.append(name)
        out[axis] = (scenarios[objective], tuple(kept))
    return out


def gain_source(name: str, catalog_names) -> Optional[Tuple[str, str]]:
    """(control, baseline) totals whose oriented gain is the gain of a *_delta or ratio KPI, else None.

    A *_delta KPI has baseline 0 and a ratio KPI baseline 1, so neither has a relative gain of its own;
    both describe control against baseline, whose gain (baseline - control)/|baseline| is defined and
    oriented for any baseline sign (SPEC-015 D-M3-28, I3/I4 as amended by the owner 2026-12-04).
    """
    if name.endswith('_delta'):
        stem = name[:-len('_delta')]
        pair = (stem + '_control', stem + '_baseline')
    elif name in RATIO_TWINS:
        pair = (RATIO_TWINS[name], _paired_baseline_name(RATIO_TWINS[name]))
    else:
        return None
    if not set(pair) <= set(catalog_names):
        raise ValueError(f'{name}: its control and baseline totals {pair} are not in the KPI catalog')
    return pair


def lower_is_better(name: str, catalog_path: Path = DEFAULT_CATALOG) -> bool:
    payload = yaml.safe_load(Path(catalog_path).read_text(encoding='utf-8'))
    sense = {row['name']: row.get('sense') for row in payload.get('citylearn_v3_kpis') or ()}
    return sense.get(name) != 'maximize'


ZERO_BASELINE = 1.0e-12


def oriented_gain(value, baseline, lower_is_better) -> Optional[float]:
    """Oriented relative gain: positive when the policy improves on the baseline, for any baseline sign.

    (baseline - value)/|baseline| for a minimized KPI and (value - baseline)/|baseline| for a
    maximized one (SPEC-015 D-M3-28, I4: with b = -100 and c = -150 a minimized KPI gains +0.5).
    A baseline with |b| < 1e-12 has no relative gain: None (undefined), never a substitute scale.
    """
    if abs(baseline) < ZERO_BASELINE:
        return None
    delta = value - baseline
    signed = -delta if lower_is_better else delta
    return signed/abs(baseline)


def comparable_kpi_gain_rows(objectives_report: Optional[Mapping[str, object]],
                             catalog_path: Path = DEFAULT_CATALOG) -> List[Dict[str, object]]:
    """kpi_report.json ``comparable_kpi_gains``: one row per comparable CityLearn v3 KPI.

    Row format: {name, axis, value, baseline, lower_is_better, gain, available}, values from
    ``citylearn.v3.objectives.evaluate_objectives(env)``; a KPI without a value in the run
    stays in the list with available false and gain None.
    """
    axis_code = {axis: objective for objective, axis in AXIS_OF_OBJECTIVE.items()}
    axes = (objectives_report or {}).get('axes') or {}
    directions = {row['name']: row['sense'] != 'maximize' for row in load_citylearn_v3_kpis(catalog_path)}
    catalog_names = set(directions)

    def finite(*values):
        return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)

    rows = []
    for axis, (_, names) in comparable_kpi_names(catalog_path).items():
        kpis = (axes.get(axis_code[axis]) or {}).get('kpis') or {}
        for name in names:
            item = kpis.get(name) or {}
            comparison = item.get('comparison') or {}
            value, baseline = item.get('value'), comparison.get('baseline')
            own = finite(value, baseline)
            lower = directions[name]
            source = gain_source(name, catalog_names)
            if source is None:
                gain = oriented_gain(float(value), float(baseline), lower) if own else None
                basis = 'value_vs_baseline'
            else:
                control_value, baseline_value = ((kpis.get(n) or {}).get('value') for n in source)
                gain = (oriented_gain(float(control_value), float(baseline_value), lower)
                        if own and finite(control_value, baseline_value) else None)
                basis = f'{source[0]}_vs_{source[1]}'
            available = bool(comparison.get('available')) and own and gain is not None
            rows.append({'name': name, 'axis': axis, 'value': value if own else None,
                         'baseline': baseline if own else None, 'lower_is_better': lower,
                         'gain': gain if available else None, 'available': available, 'gain_basis': basis})
    return rows


def _finite_kpi(value):
    return type(value) in (int, float) and math.isfinite(value)


def _citylearn_kpi_rows(report, definitions, unavailable, catalog_path: Path = DEFAULT_CATALOG):
    axes = (report or {}).get('axes') or {}
    comparable = {n for _, names in comparable_kpi_names(catalog_path).values() for n in names}
    rows = []
    for definition in definitions:
        name = definition['name']
        item = ((axes.get(definition['objective']) or {}).get('kpis') or {}).get(name)
        comparison = ((item or {}).get('comparison') or {})
        value, baseline = (item or {}).get('value'), comparison.get('baseline')
        available = _finite_kpi(value)
        if available:
            status, cause = 'available', None
        elif value is not None:
            status, cause = 'unavailable', 'invalid_value'
        elif name in unavailable:
            status, cause = 'not_applicable', unavailable[name]
        else:
            status, cause = 'unavailable', 'citylearn_value_undefined' if item is not None else 'citylearn_metric_missing'
        rows.append({'name': name, 'objective': definition['objective'], 'axis': definition['axis'],
                     'sense': definition['sense'], 'source': definition.get('source'),
                     'value': value if available else None, 'baseline': baseline if _finite_kpi(baseline) else None,
                     'available': available, 'availability': status, 'cause': cause,
                     'role': ('comparable_gain' if name in comparable
                              else 'baseline_reference' if name.endswith('_baseline') else 'descriptive')})
    return tuple(rows)


def load_kpi_catalog(path: Path) -> KpiCatalog:
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if payload.get('schema_version') != 1:
        raise ValueError('unsupported KPI catalog schema_version')
    tolerances = payload.get('tolerances', {})
    return KpiCatalog(tuple(KpiDefinition(**item) for item in payload['definitions']),
                      tuple(payload['primary_endpoints']),
                      {axis: tuple(members) for axis, members in payload['axes'].items()},
                      payload['currency'], float(tolerances.get('balance_atol', 1e-6)),
                      float(tolerances.get('balance_rtol', 1e-6)))


@dataclass(frozen=True)
class KpiReport:
    context: Mapping[str, object]
    values: Mapping[str, Mapping[str, object]]
    trace_hash: str
    baseline_trace_hash: str
    balance_checks: Mapping[str, Mapping[str, object]]
    axis_gains: Mapping[str, Optional[float]] = field(default_factory=dict)
    thesis_indicators: Tuple[Mapping[str, object], ...] = ()
    comparable_kpi_gains: Tuple[Mapping[str, object], ...] = ()
    citylearn_v3_kpis: Tuple[Mapping[str, object], ...] = ()

    def as_dict(self):
        return {'schema_version': 1, 'context': dict(self.context),
                'thesis_indicators': [dict(row) for row in self.thesis_indicators],
                'comparable_kpi_gains': [dict(row) for row in self.comparable_kpi_gains],
                'citylearn_v3_kpis': [dict(row) for row in self.citylearn_v3_kpis],
                'values': {k: dict(v) for k, v in self.values.items()},
                'trace_hash': self.trace_hash, 'baseline_trace_hash': self.baseline_trace_hash,
                'balance_checks': {k: dict(v) for k, v in self.balance_checks.items()},
                'axis_gains': dict(self.axis_gains)}


@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    checks: Tuple[str, ...]
    reasons: Tuple[str, ...]


class _Unavailable(Exception):
    def __init__(self, cause):
        super().__init__(cause)
        self.cause = cause


def _district_power(trace: PhysicalTrace) -> List[float]:
    return [sum(trace.series_by_building[b]['net_power'][t] for b in trace.building_ids)
            for t in range(len(trace.timestamps))]


def _require(trace: PhysicalTrace, name: str, district=False):
    if district:
        if name not in trace.district_series:
            raise _Unavailable(f'missing_series:{name}')
        return trace.district_series[name]
    if any(name not in trace.series_by_building[b] for b in trace.building_ids):
        raise _Unavailable(f'missing_series:{name}')
    return {b: trace.series_by_building[b][name] for b in trace.building_ids}


def _days(trace: PhysicalTrace) -> List[List[int]]:
    per_day = 86400/trace.seconds_per_step
    if per_day != int(per_day):
        raise _Unavailable('step_does_not_divide_day')
    groups: 'OrderedDict[str, List[int]]' = OrderedDict()
    for index, stamp in enumerate(trace.timestamps):
        groups.setdefault(datetime.fromisoformat(stamp).date().isoformat(), []).append(index)
    days = list(groups.values())
    if any(len(day) != int(per_day) for day in days):
        raise _Unavailable('incomplete_days')
    return days


def _quantity(trace: PhysicalTrace, quantity: str) -> float:
    _require(trace, 'net_power')
    dt = trace.hours_per_step
    power = {b: trace.series_by_building[b]['net_power'] for b in trace.building_ids}
    if quantity == 'district_daily_peak':
        district = _district_power(trace)
        days = _days(trace)
        return sum(max(abs(district[i]) for i in day) for day in days)/len(days)
    if quantity == 'district_ramping':
        district = _district_power(trace)
        if len(district) < 2:
            raise _Unavailable('single_step')
        return sum(abs(b - a) for a, b in zip(district, district[1:]))/(len(district) - 1)/dt
    if quantity == 'one_minus_load_factor':
        district = _district_power(trace)
        values = []
        for day in _days(trace):
            peak = max(abs(district[i]) for i in day)
            if peak <= 0:
                raise _Unavailable('non_positive_daily_peak')
            values.append(1 - (sum(abs(district[i]) for i in day)/len(day))/peak)
        return sum(values)/len(values)
    if quantity == 'co2_emissions':
        intensity = _require(trace, 'carbon_intensity', district=True)
        grid = sum(p[t]*intensity[t]*dt for p in power.values() for t in range(len(intensity)))
        # SPEC-015 D-M3-65: net of the direct CO2 the EVs avoid (D-V6-97), the CO2 axis the reward defines; a trace
        # without the series (written before D-M3-65) keeps the grid emissions alone.
        return grid - sum(trace.district_series.get('ev_direct_co2_avoided') or [])
    if quantity in ('co2_credits', 'co2_credits_pv', 'co2_credits_ev_direct'):
        # SPEC-015 D-M3-66 (owner, 2026-12-08): the carbon credits are the indirect CO2 the PV avoids (every kWh it supplies, consumed
        # on site, exported or delivered by the BESS, replaces diesel generation of the isolated grid at the step's
        # carbon intensity; uc3m.application.evaluation.co2_credits) plus the direct CO2 the EVs avoid (D-V6-97).
        # Reported, never added to the reward: the CO2 axis already falls with every kWh the PV supplies.
        intensity = _require(trace, 'carbon_intensity', district=True)
        pv_credit = 0.0
        if quantity != 'co2_credits_ev_direct':
            from uc3m.application.evaluation.co2_credits import pv_co2_credit
            for building in trace.building_ids:
                series = trace.series_by_building[building]
                if series.get('pv_generation') is None:
                    raise _Unavailable('missing_pv_generation')
                # PV consumed at once, exported, or stored in the BESS and delivered later; grid-charged BESS
                # energy earns nothing (owner 2026-12-08)
                pv_credit += pv_co2_credit(series['net_power'], series['pv_generation'],
                                           series.get('bess_electricity'), intensity, dt)['co2_avoided_pv_kg']
        direct = trace.district_series.get('ev_direct_co2_avoided')
        if quantity != 'co2_credits_pv' and direct is None:
            raise _Unavailable('missing_ev_direct_co2_avoided')
        direct_credit = 0.0 if quantity == 'co2_credits_pv' else sum(direct)
        return pv_credit + direct_credit
    if quantity == 'energy_cost':
        shared_price = trace.district_series.get('price')
        cost = 0.0
        for building, p in power.items():
            price = trace.series_by_building[building].get('price', shared_price)
            if price is None:
                raise _Unavailable('missing_price')
            # SPEC-016 D-V6-69 / SPEC-018 D-18.9: an exported kWh is credited at the export tariff of the step
            # (series 'export_price' of the trace, CityLearn electricity_export_pricing); a trace without it
            # (datasets without export_tariff, trial14 and earlier) keeps net billing at the purchase price.
            export = trace.series_by_building[building].get('export_price', price)
            cost += sum(value*(price[t] if value >= 0.0 else export[t])*dt for t, value in enumerate(p))
        return cost
    if quantity == 'ci_weighted_import':
        intensity = _require(trace, 'carbon_intensity', district=True)
        return sum(max(p[t], 0.0)*intensity[t]*dt for p in power.values() for t in range(len(intensity)))
    if quantity == 'dso_excess':
        # SPEC-016 D-V6-103: kWh of district net power over the connection-point import limit plus kWh of export over
        # the export limit (district series import_limit / export_limit of the trace); a site without limits has none.
        limits = [trace.district_series.get(n) for n in ('import_limit', 'export_limit')]
        if all(series is None for series in limits):
            raise _Unavailable('no_connection_limits')
        district = _district_power(trace)
        imp, exp = limits
        return sum((max(0.0, p - imp[t]) if imp is not None else 0.0)
                   + (max(0.0, -p - exp[t]) if exp is not None else 0.0) for t, p in enumerate(district))*dt
    if quantity == 'price_signal_deviation':   # CityLearn v3 formula: injected as an extra measure
        raise _Unavailable('requires_injected_citylearn_rule')
    if quantity in ('bill_cost', 'bill_energy_cost', 'bill_demand_charge'):   # bill_cost.bill_measures
        raise _Unavailable('requires_injected_bill_tariffs')
    if quantity == 'import_energy':
        return sum(max(v, 0.0)*dt for p in power.values() for v in p)
    if quantity == 'export_energy':
        return sum(max(-v, 0.0)*dt for p in power.values() for v in p)
    if quantity == 'battery_throughput':
        return sum(sum(series) for series in _require(trace, 'battery_throughput').values())
    raise ValueError(f'unknown KPI quantity: {quantity}')


def _measure(trace, definition, extra_measures=None):
    measure = (extra_measures or {}).get(definition.quantity)
    if measure is not None:
        value = measure(trace)
        if value is None:
            return None, f'{definition.quantity}_undefined'
    else:
        try:
            value = _quantity(trace, definition.quantity)
        except _Unavailable as missing:
            return None, missing.cause
    numeric = float(value)
    if isinstance(value, bool) or not math.isfinite(numeric):
        return None, 'non_finite_measure'
    return numeric, None


def _energy_balance(trace: PhysicalTrace, catalog: KpiCatalog):
    dt = trace.hours_per_step
    values = [v for b in trace.building_ids for v in trace.series_by_building[b]['net_power']]
    imported = sum(max(v, 0.0) for v in values)*dt
    exported = sum(max(-v, 0.0) for v in values)*dt
    net = sum(values)*dt
    magnitude = max(abs(imported), abs(exported), abs(net))
    passed = abs((imported - exported) - net) <= catalog.balance_atol + catalog.balance_rtol*magnitude
    return {'import_minus_export_kwh': imported - exported, 'net_kwh': net, 'passed': passed}


# SPEC-015 D-M3-28 (m16): quantity -> the extra measure of its fixed, non-controllable part. The value stays the
# full quantity; the gain is (baseline - value)/|baseline - fixed|, the fixed part reported apart.
FIXED_PART_OF = {'bill_cost': 'bill_fixed_charge'}


def compute_fresh_kpis(trace: PhysicalTrace, baseline: PhysicalTrace, catalog: KpiCatalog,
                       context: Optional[Mapping[str, object]] = None, *,
                       thesis_indicators: Optional[Sequence[Mapping[str, object]]] = None,
                       citylearn_v3_report: Optional[Mapping[str, object]] = None,
                       citylearn_v3_kpis: Optional[Sequence[Mapping[str, object]]] = None,
                       citylearn_v3_unavailable: Optional[Mapping[str, str]] = None,
                       citylearn_v3_catalog_path: Path = DEFAULT_CATALOG,
                       extra_measures: Optional[Mapping[str, object]] = None) -> KpiReport:
    """Trace cross-check, Layer A thesis indicators and Layer B CityLearn v3 KPI-gains.

    ``citylearn_v3_report`` is ``citylearn.v3.objectives.evaluate_objectives(env)`` of the
    control run; without it every Layer B row is reported unavailable, never dropped.
    """
    for item in (trace, baseline):
        if item.currency != catalog.currency:
            raise ValueError(f'trace currency {item.currency} differs from catalog {catalog.currency}; '
                             'convert with a documented source instead of relabelling')
    if trace.seconds_per_step != baseline.seconds_per_step or trace.timestamps != baseline.timestamps:
        raise ValueError('control and baseline must cover the same window and step')
    if trace.building_ids != baseline.building_ids:
        raise ValueError('control and baseline must cover the same buildings')
    values = {}
    for definition in catalog.definitions:
        value, cause = _measure(trace, definition, extra_measures)
        base, base_cause = _measure(baseline, definition, extra_measures)
        entry = {'name': definition.name, 'value': value, 'baseline': base, 'delta': None, 'gain': None,
                 'unit': definition.unit, 'sense': definition.sense, 'level': definition.level,
                 'window': definition.window, 'aggregation': definition.aggregation,
                 'axis': definition.axis, 'primary': definition.primary,
                 'citylearn_v3_name': definition.citylearn_v3_name,
                 'provenance': 'trace', 'convention': definition.convention,
                 'availability': 'available', 'cause': None}
        if value is None:
            entry.update(availability='unavailable', cause=cause)
        elif base is None:
            entry.update(availability='undefined', cause=f'baseline_{base_cause}')
        else:
            entry['delta'] = value - base
            denominator = abs(base)
            fixed_name = FIXED_PART_OF.get(definition.quantity)
            if fixed_name is not None and fixed_name in (extra_measures or {}):
                fixed = (extra_measures[fixed_name](trace), extra_measures[fixed_name](baseline))
                if any(f is None for f in fixed):
                    entry.update(availability='undefined', cause=f'{fixed_name}_undefined')
                    values[definition.name] = entry
                    continue
                entry['fixed_charge'] = {'value': float(fixed[0]), 'baseline': float(fixed[1])}
                entry['gain_basis'] = 'controllable_energy_plus_demand'
                denominator = abs(base - float(fixed[1]))
            if definition.sense != 'exposure':
                if denominator < ZERO_BASELINE:
                    entry.update(availability='undefined', cause='baseline_zero')
                else:
                    sign = 1.0 if definition.sense == 'minimize' else -1.0
                    entry['gain'] = sign*(base - value)/denominator
        values[definition.name] = entry
    axis_gains = {}
    for axis, members in catalog.axes.items():
        gains = [values[m]['gain'] for m in members]
        axis_gains[axis] = None if any(g is None for g in gains) else sum(gains)/len(gains)
    indicators = tuple(thesis_indicator_values(values, thesis_indicators or (), citylearn_v3_report))
    citylearn_definitions = (load_citylearn_v3_kpis(citylearn_v3_catalog_path)
                            if citylearn_v3_kpis is None else citylearn_v3_kpis)
    return KpiReport(dict(context or {}), values, trace.trace_hash(), baseline.trace_hash(),
                     {'energy': _energy_balance(trace, catalog),
                      'baseline_energy': _energy_balance(baseline, catalog)}, axis_gains,
                     indicators, tuple(comparable_kpi_gain_rows(citylearn_v3_report, citylearn_v3_catalog_path)),
                     _citylearn_kpi_rows(citylearn_v3_report, citylearn_definitions, citylearn_v3_unavailable or {},
                                         citylearn_v3_catalog_path))


def validate_kpi_report(report: KpiReport, catalog: KpiCatalog) -> ValidationResult:
    checks, reasons = [], []
    definitions = catalog.by_name()
    for name in catalog.primary_endpoints:
        entry = report.values.get(name)
        checks.append(f'primary:{name}')
        if entry is None:
            reasons.append(f'{name}: missing from report')
            continue
        if entry.get('provenance') != 'trace':
            reasons.append(f'{name}: provenance {entry.get("provenance")} is not a trace')
        if entry.get('unit') != definitions[name].unit:
            reasons.append(f'{name}: unit {entry.get("unit")} differs from {definitions[name].unit}')
        if entry.get('availability') == 'unavailable':
            reasons.append(f'{name}: unavailable ({entry.get("cause")})')
        if entry.get('availability') != 'unavailable' and not _finite_kpi(entry.get('value')):
            reasons.append(f'{name}: missing or non-finite value')
        if not _finite_kpi(entry.get('baseline')):
            reasons.append(f'{name}: missing or non-finite baseline')
    for label, balance in report.balance_checks.items():
        checks.append(f'balance:{label}')
        if not balance.get('passed'):
            reasons.append(f'{label}: energy balance does not close')
    return ValidationResult(not reasons, tuple(checks), tuple(reasons))
