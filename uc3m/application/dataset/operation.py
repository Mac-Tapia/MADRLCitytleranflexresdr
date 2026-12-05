# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-76: no building type; each building runs on its own schedule, inferred from its own bills
#   D-V6-5: outside its open hours the base load keeps a floor share (0.05) of its open-hour level
#   D-V6-77: a schedule published by a public source is used as written; a partial one narrows the bill fit
#   D-V6-79: closed periods of a building's own public calendar (e.g. school vacations) close it on those days
"""Operating schedule of a building and its inference from the monthly bills (SPEC-016 D-V6-76).

No building is classified. A schedule is ``open_h``-``close_h`` (local clock, ``close_h`` in 1..24; a close at or
before the opening wraps midnight; 0-24 is round the clock) on its ``open_days``, and on holidays only when
``holidays_open``. A holiday that falls on a closed weekday stays closed. The rule of the days is applied per
calendar day: the hours after midnight of an overnight schedule belong to the calendar day they fall on.

Inference (owner decision 1 of D-V6-76): no schedule of any building was measured or declared, so each one is chosen
inside a declared hypothesis space (every opening hour, every duration, the declared patterns of open days, open or
closed on holidays) as the one whose hourly profile, 1 in open hours and ``floor`` outside (D-V6-5), best
reproduces the building's own monthly bills: the energy of the peak block and the bill-implied maximum demand
E / (load factor x hours). Errors are the monthly calibration statistics CV(RMSE) and NMBE; the criteria are an
argument (configs/dataset/dataset_gates.yaml). Nothing here is specific to a site: the peak block, the holidays and
the months are arguments read from the site configuration (SPEC-017 FR-017.1).
"""
from __future__ import annotations

import calendar
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, Mapping, Sequence

import numpy as np

WEEKDAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
# D-V6-77 (owner 2026-12-05): who declares a schedule that is used as written, never refit on the bills
DECLARED_BY = ('owner', 'public_source')
CONSTRAINT_KEYS = ('open_h', 'close_h', 'open_days', 'holidays_open', 'must_include_hours')
REQUIRED = ('open_h', 'close_h', 'open_days', 'holidays_open', 'origin')
METRICS = ('peak_block_energy', 'maximum_demand')
# D-V6-80 (owner 2026-12-05): the cited FEMP monthly criterion is for energy, so the gate applies it to the peak-block
# energy only; the bill-implied maximum demand is reported and ranks the schedules, and the dataset's demand is judged
# by the peak contrast (D-V6-47/48)
GATE_METRICS = ('peak_block_energy',)


@dataclass(frozen=True)
class OperatingSchedule:
    open_h: int
    close_h: int
    open_days: tuple
    holidays_open: bool
    closed_periods: tuple = ()      # D-V6-79: ((from, to), ...) inclusive dates the building's own calendar closes

    def __post_init__(self):
        if not 0 <= int(self.open_h) <= 23 or not 1 <= int(self.close_h) <= 24:
            raise ValueError(f'open_h must be 0..23 and close_h 1..24, got {self.open_h}-{self.close_h}')
        unknown = set(self.open_days) - set(WEEKDAYS)
        if unknown or not self.open_days:
            raise ValueError(f'open_days must be a non-empty subset of {WEEKDAYS}, got {self.open_days}')
        object.__setattr__(self, 'open_days', tuple(d for d in WEEKDAYS if d in set(self.open_days)))
        periods = []
        for start, end in self.closed_periods:
            start, end = (s if isinstance(s, date) else date.fromisoformat(str(s)) for s in (start, end))
            if end < start:
                raise ValueError(f'closed period {start}..{end} ends before it starts')
            periods.append((start, end))
        object.__setattr__(self, 'closed_periods', tuple(sorted(periods)))

    def closed_days(self) -> frozenset:
        """Every date inside a closed period (D-V6-79)."""
        out = set()
        for start, end in self.closed_periods:
            out.update(start + timedelta(days=k) for k in range((end - start).days + 1))
        return frozenset(out)

    def hours(self) -> frozenset:
        o, c = int(self.open_h), int(self.close_h)
        if c > o:
            return frozenset(range(o, c))
        return frozenset(range(o, 24)) | frozenset(range(0, c))

    def weekday_indices(self) -> frozenset:
        return frozenset(WEEKDAYS.index(d) for d in self.open_days)

    def key(self) -> tuple:
        return (int(self.open_h), int(self.close_h), self.open_days, bool(self.holidays_open))

    def as_dict(self) -> dict:
        out = {'open_h': int(self.open_h), 'close_h': int(self.close_h), 'open_days': list(self.open_days),
               'holidays_open': bool(self.holidays_open)}
        if self.closed_periods:
            out['closed_periods'] = [{'from': a.isoformat(), 'to': b.isoformat()} for a, b in self.closed_periods]
        return out

    @classmethod
    def from_block(cls, block: Mapping) -> 'OperatingSchedule':
        missing = [k for k in REQUIRED if k not in (block or {})]
        if missing:
            raise ValueError(f'operation block needs {missing} (D-V6-76: every schedule declares its origin)')
        return cls(int(block['open_h']), int(block['close_h']), tuple(block['open_days']),
                   bool(block['holidays_open']),
                   tuple((p['from'], p['to']) for p in block.get('closed_periods') or ()))


def is_open(schedule: OperatingSchedule, weekday: int, hour: int, holiday: bool, day: date = None) -> bool:
    """Whether the building is open at ``hour`` of a day (``weekday`` 0 = Monday); ``day`` checks its closed
    periods (D-V6-79)."""
    if day is not None and schedule.closed_periods and day in schedule.closed_days():
        return False
    if int(weekday) not in schedule.weekday_indices():
        return False
    if holiday and not schedule.holidays_open:
        return False
    return int(hour) in schedule.hours()


def open_mask(schedule: OperatingSchedule, *, weekday, hour, holiday, dates=None) -> np.ndarray:
    """Hourly open flags of a calendar given as arrays (weekday 0 = Monday, local hour, holiday flag; ``dates``, the
    calendar date of every row, applies the closed periods of D-V6-79 and is required when the schedule has any)."""
    weekday, hour = np.asarray(weekday, dtype=int), np.asarray(hour, dtype=int)
    holiday = np.asarray(holiday, dtype=bool)
    day_open = np.isin(weekday, sorted(schedule.weekday_indices())) & (~holiday | bool(schedule.holidays_open))
    if schedule.closed_periods:
        if dates is None:
            raise ValueError('the schedule has closed periods (D-V6-79): pass the date of every row')
        closed = schedule.closed_days()
        day_open = day_open & ~np.array([d in closed for d in dates], dtype=bool)
    return day_open & np.isin(hour, sorted(schedule.hours()))


def base_shape(mask, floor: float) -> np.ndarray:
    """D-V6-5: 1 in open hours and the floor outside."""
    return np.where(np.asarray(mask, dtype=bool), 1.0, float(floor))


# ── inference from the bills ──────────────────────────────────────────────────

@dataclass(frozen=True)
class BillMonth:
    year: int
    month: int
    energy_kwh: float
    peak_kwh: float
    load_factor: float

    @property
    def hours(self) -> int:
        return 24*calendar.monthrange(int(self.year), int(self.month))[1]

    @property
    def maximum_demand_kw(self) -> float:
        return self.energy_kwh/(self.load_factor*self.hours)


@dataclass(frozen=True)
class FitResult:
    chosen: OperatingSchedule
    metrics: Mapping
    passed: bool
    criteria: Mapping
    alternatives: tuple = ()            # other schedules that also meet the criteria
    indistinguishable: tuple = ()       # schedules with the same errors as the chosen one (same bills, same fit)
    hypotheses: int = 0
    months: int = 0
    passing: int = 0
    notes: tuple = field(default_factory=tuple)


def hypothesis_space(space: Mapping, closed_periods: tuple = ()) -> list:
    """Every opening hour 0..23 with every duration 1..23, plus 0-24, on each declared pattern of open days, open
    or closed on holidays (D-V6-76 (1))."""
    out = []
    for days in space['open_day_patterns'].values():
        for holidays_open in space['holidays_open']:
            out.append(OperatingSchedule(0, 24, tuple(days), bool(holidays_open), closed_periods))
            for opening in range(24):
                for duration in range(1, 24):
                    end = opening + duration
                    out.append(OperatingSchedule(opening, end if end <= 24 else end - 24, tuple(days),
                                                 bool(holidays_open), closed_periods))
    return out


def allowed(schedule: OperatingSchedule, constraints: Mapping = None) -> bool:
    """D-V6-77: whether ``schedule`` agrees with what a public source states of the building (partial data).

    ``open_h``/``close_h``/``open_days``/``holidays_open`` fix that part of the schedule; ``must_include_hours`` are
    hours the source says the building is open (e.g. a morning and an afternoon shift). Anything else is refused.
    """
    c = dict(constraints or {})
    unknown = set(c) - set(CONSTRAINT_KEYS)
    if unknown:
        raise ValueError(f'unknown schedule constraints {sorted(unknown)}; allowed {CONSTRAINT_KEYS}')
    if 'open_h' in c and int(schedule.open_h) != int(c['open_h']):
        return False
    if 'close_h' in c and int(schedule.close_h) != int(c['close_h']):
        return False
    if 'open_days' in c and schedule.open_days != tuple(d for d in WEEKDAYS if d in set(c['open_days'])):
        return False
    if 'holidays_open' in c and bool(schedule.holidays_open) != bool(c['holidays_open']):
        return False
    return {int(h) for h in c.get('must_include_hours') or ()} <= schedule.hours()


def _open_days(year: int, month: int, weekdays: frozenset, holidays_open: bool, holidays,
               closed: frozenset = frozenset()) -> tuple:
    days = calendar.monthrange(year, month)[1]
    opened = 0
    for day in range(1, days + 1):
        d = date(year, month, day)
        opened += d.weekday() in weekdays and (holidays_open or d not in holidays) and d not in closed
    return opened, days - opened


def _statistics(predicted: np.ndarray, measured: np.ndarray) -> dict:
    mean = float(measured.mean())
    return {'cv_rmse': float(math.sqrt(float(np.mean((predicted - measured)**2))))/mean if mean else math.inf,
            'nmbe': float((measured - predicted).sum()/measured.sum()) if measured.sum() else math.inf}


def schedule_metrics(schedule: OperatingSchedule, months: Sequence[BillMonth], *, holidays, peak_hours,
                     floor: float) -> dict:
    """Monthly peak-block energy and maximum demand of the 1/floor profile of ``schedule``, against the bills."""
    return _metrics_for(len(schedule.hours()), len(schedule.hours() & frozenset(peak_hours)),
                        schedule.weekday_indices(), schedule.holidays_open, months, holidays, len(peak_hours), floor,
                        schedule.closed_days())


def _metrics_for(n_open, n_peak, weekdays, holidays_open, months, holidays, block, floor,
                 closed: frozenset = frozenset()) -> dict:
    day_total, day_peak = n_open + floor*(24 - n_open), n_peak + floor*(block - n_peak)
    closed_total, closed_peak = 24*floor, block*floor
    energy = np.array([m.energy_kwh for m in months])
    peak_kwh = np.array([m.peak_kwh for m in months])
    demand = np.array([m.maximum_demand_kw for m in months])
    counts = np.array([_open_days(m.year, m.month, weekdays, holidays_open, holidays, closed) for m in months],
                      dtype=float)
    opened, closed = counts[:, 0], counts[:, 1]
    total = opened*day_total + closed*closed_total
    share = (opened*day_peak + closed*closed_peak)/total
    highest = np.where(opened > 0, 1.0, floor)
    load_factor = total/(24*(opened + closed))/highest
    hours = np.array([m.hours for m in months], dtype=float)
    return {'peak_block_energy': _statistics(share*energy, peak_kwh),
            'maximum_demand': _statistics(energy/(load_factor*hours), demand),
            'months': len(months)}


def meets(metrics: Mapping, criteria: Mapping) -> bool:
    """D-V6-80: the FEMP monthly criteria on the gate metrics (the peak-block energy)."""
    return all(metrics[name]['cv_rmse'] <= float(criteria['cv_rmse_max']) + 1e-12
               and abs(metrics[name]['nmbe']) <= float(criteria['nmbe_abs_max']) + 1e-12 for name in GATE_METRICS)


def _objective(metrics: Mapping) -> float:
    return sum(metrics[name]['cv_rmse'] for name in METRICS)


def fit_schedule(months: Iterable[BillMonth], *, space: Mapping, holidays, peak_hours, floor: float,
                 criteria: Mapping, constraints: Mapping = None, closed_periods: tuple = ()) -> FitResult:
    """The schedule of the hypothesis space that best reproduces the bills (D-V6-76 (1)).

    Selection: among the schedules that meet ``criteria`` (CV(RMSE) and |NMBE| of both metrics), the smallest sum
    of the two CV(RMSE); when none meets them, the smallest sum overall and ``passed`` is false (the criteria are
    never relaxed). Ties (identical errors) are broken by the earliest opening hour, then the declared order of the
    day patterns, then closed on holidays first; every tied schedule is reported as ``indistinguishable``.
    ``constraints`` (D-V6-77) keep only the schedules that agree with a public source of the building.
    """
    months = [m for m in months]
    if not months:
        raise ValueError('no measured month with a load factor: the schedule cannot be inferred (D-V6-76)')
    holidays = frozenset(holidays)
    block = len(frozenset(peak_hours))
    pattern_order = {tuple(d for d in WEEKDAYS if d in set(days)): i
                     for i, days in enumerate(space['open_day_patterns'].values())}
    cache, scored = {}, []
    candidates = [s for s in hypothesis_space(space, tuple(closed_periods)) if allowed(s, constraints)]
    closed = candidates[0].closed_days() if candidates else frozenset()
    if not candidates:
        raise ValueError(f'no schedule of the hypothesis space agrees with the constraints {dict(constraints)}')
    for schedule in candidates:
        key = (len(schedule.hours()), len(schedule.hours() & frozenset(peak_hours)), schedule.weekday_indices(),
               schedule.holidays_open)
        if key not in cache:
            cache[key] = _metrics_for(key[0], key[1], key[2], key[3], months, holidays, block, float(floor), closed)
        metrics = cache[key]
        scored.append((schedule, metrics, meets(metrics, criteria)))
    passing = [row for row in scored if row[2]]
    pool = passing or scored

    def rank(row):
        schedule, metrics, _ = row
        return (round(_objective(metrics), 12), schedule.open_h, pattern_order.get(schedule.open_days, 99),
                schedule.holidays_open, schedule.close_h)
    best = min(pool, key=rank)
    chosen, metrics, passed = best

    def same(m):
        return all(abs(m[n][s] - metrics[n][s]) <= 1e-12 for n in METRICS for s in ('cv_rmse', 'nmbe'))
    tied = tuple(s for s, m, _ in sorted(scored, key=rank) if s.key() != chosen.key() and same(m))
    tied_keys = {s.key() for s in tied}
    alternatives = tuple(s for s, m, ok in sorted(passing, key=rank) if ok and s.key() != chosen.key()
                         and s.key() not in tied_keys)
    return FitResult(chosen=chosen, metrics=metrics, passed=passed, criteria=dict(criteria),
                     alternatives=alternatives, indistinguishable=tied, hypotheses=len(scored), months=len(months),
                     passing=len(passing))


def fit_record(fit: FitResult, *, error_of=None) -> dict:
    """JSON-ready audit of one fit: chosen schedule, its errors, the alternatives and the ambiguity."""
    def row(s):
        out = s.as_dict()
        if error_of is not None:
            out['fit_error'] = error_of(s)
        return out
    return {'chosen': fit.chosen.as_dict(), 'fit_error': rounded_metrics(fit.metrics), 'passed': bool(fit.passed),
            'criteria': dict(fit.criteria), 'months': fit.months, 'hypotheses': fit.hypotheses,
            'hypotheses_meeting_criteria': fit.passing,
            'indistinguishable': [s.as_dict() for s in fit.indistinguishable],
            'alternatives_meeting_criteria': [row(s) for s in fit.alternatives]}


def rounded_metrics(metrics: Mapping) -> dict:
    return {name: ({k: round(float(v), 6) for k, v in value.items()} if isinstance(value, Mapping) else value)
            for name, value in metrics.items()}


# ── the site's registry ───────────────────────────────────────────────────────

def registry_path(site=None):
    """The operation registry the site configuration names (files.building_operation, SPEC-017 FR-017.1)."""
    from pathlib import Path

    from uc3m.application.dataset.site import REPO, load_default_site
    site = site or load_default_site()
    relative = (site.files or {}).get('building_operation')
    if not relative:
        raise ValueError(f'site {site.name!r} declares no operation registry (files.building_operation)')
    return Path(REPO)/relative


def load_registry(path=None) -> dict:
    import yaml
    from pathlib import Path
    return yaml.safe_load(Path(path or registry_path()).read_text(encoding='utf-8'))


def site_operations(registry: Mapping = None) -> dict:
    """Each building's own schedule from the operation registry (D-V6-76); the same for every module (loads, cooling,
    EV queue, BESS windows)."""
    registry = registry if registry is not None else load_registry()
    return {int(b): OperatingSchedule.from_block(row['operation']) for b, row in registry['buildings'].items()}


def daily_window(schedule: OperatingSchedule) -> tuple:
    """(open hours, CityLearn day types 1..7 of the open days, label) of a schedule, for tools that work by hour and
    day type; the label is built from the schedule itself, never from a building name or type."""
    hours = tuple(sorted(schedule.hours()))
    days = tuple(sorted(i + 1 for i in schedule.weekday_indices()))
    label = f"own_schedule_{schedule.open_h:02d}_{schedule.close_h:02d}_{'_'.join(schedule.open_days)}"
    return hours, days, label
