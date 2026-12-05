"""SPEC-019 D-19.6 and FR-019.8/FR-019.9: coordination of the MADRL teams with the public grid.

A concession groups its buildings by connection point to the distribution network (one MADRL team
per connection point, D-19.6(d)). Above the learned policies, this module enforces what the grid
operators allow at each point:

* the distribution company (distribuidora) declares the contracted limits of each connection point
  (static, from the site configuration, FR-019.7) and may send an operating envelope that tightens
  them for a time window;
* the system operator (COES in the SEIN, or the coordinator of an isolated system) sends the system
  condition; any condition other than ``normal`` hands the point to the RBC that the site agreed
  with the operators, and so does a condition that is missing or out of date.

The projection only scales controllable power towards zero (idle), never adds new actions, and
splits the reduction across buildings in proportion to their contribution. Power that the
buildings' flexibility cannot absorb is reported to the distribuidora, never hidden.

Sign convention: kW > 0 is import from the grid (or charging), kW < 0 is export (or discharging).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import math
from typing import Dict, Iterable, Mapping, Optional, Sequence, Tuple

DECISION = 'D-19.6'
NORMAL = 'normal'
MADRL = 'madrl'
RBC = 'rbc'

ENVELOPE_APPLIED = 'distribuidora_envelope_applied'
ENVELOPE_MISSING = 'no_valid_envelope_contract_limits_used'
CONDITION_MISSING = 'system_condition_missing_or_stale'
CONDITION_NOT_NORMAL = 'system_condition_not_normal'


def _limit(name: str, value) -> float:
    """A limit is a finite magnitude in kW; NaN, infinity or a negative sign never pass (audit 2026-12-05)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{name}: not a number ({value!r})') from None
    if not math.isfinite(number) or number < 0:
        raise ValueError(f'{name}: a limit is a finite magnitude >= 0 kW, got {value!r}')
    return number


def _aware_time(name: str, value) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError(f'{name}: grid signals carry aware datetimes (with time zone)')
    return value


@dataclass(frozen=True)
class ConnectionLimits:
    """Contracted limits of a connection point (site configuration, FR-019.7), with their source."""
    connection_point: str
    import_limit_kw: float
    export_limit_kw: float
    source: str

    def __post_init__(self):
        if not self.source:
            raise ValueError(f'{self.connection_point}: connection limits need their source (FR-019.7)')
        _limit(f'{self.connection_point} import', self.import_limit_kw)
        _limit(f'{self.connection_point} export', self.export_limit_kw)


@dataclass(frozen=True)
class OperatingEnvelope:
    """Time-bounded limits sent by the distribuidora for one connection point."""
    connection_point: str
    import_limit_kw: float
    export_limit_kw: float
    valid_from: datetime
    valid_until: datetime
    issued_by: str

    def __post_init__(self):
        _limit(f'{self.connection_point} envelope import', self.import_limit_kw)
        _limit(f'{self.connection_point} envelope export', self.export_limit_kw)
        _aware_time('envelope valid_from', self.valid_from)
        _aware_time('envelope valid_until', self.valid_until)
        if not self.valid_from < self.valid_until:
            raise ValueError(f'{self.connection_point}: envelope window must start before it ends')

    def valid_at(self, now: datetime) -> bool:
        return self.valid_from <= now < self.valid_until


@dataclass(frozen=True)
class SystemCondition:
    """System condition sent by the system operator (COES, or the isolated system's coordinator)."""
    state: str
    valid_until: datetime
    issued_by: str

    def __post_init__(self):
        _aware_time('system condition valid_until', self.valid_until)


@dataclass(frozen=True)
class PointDecision:
    """Who controls a connection point this step, under which limits and why."""
    connection_point: str
    mode: str
    import_limit_kw: float
    export_limit_kw: float
    reasons: Tuple[str, ...]


@dataclass(frozen=True)
class BuildingDispatch:
    """One building's planned power at its connection point: fixed part plus controllable devices."""
    building: str
    connection_point: str
    base_kw: float
    controllable_kw: Tuple[float, ...]


@dataclass(frozen=True)
class PointProjection:
    """Result of fitting one connection point's buildings inside its limits."""
    connection_point: str
    scale_import: float
    scale_export: float
    controllable_kw: Dict[str, Tuple[float, ...]]
    planned_kw: float
    projected_kw: float
    residual_import_kw: float
    residual_export_kw: float
    reasons: Tuple[str, ...] = field(default_factory=tuple)


def _aware(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError('grid signals are compared in aware datetimes (with time zone)')
    return now


def decide_point(limits: ConnectionLimits, now: datetime, *,
                 envelopes: Iterable[OperatingEnvelope] = (),
                 condition: Optional[SystemCondition] = None) -> PointDecision:
    """Effective limits and control mode of one connection point at ``now``.

    The tighter of the contracted limits and every envelope valid now applies. The MADRL team keeps
    the point only while the system condition is ``normal`` and current.
    """
    now = _aware(now)
    import_kw, export_kw = float(limits.import_limit_kw), float(limits.export_limit_kw)
    reasons = []
    valid = [e for e in envelopes if e.connection_point == limits.connection_point and e.valid_at(now)]
    if valid:
        import_kw = min([import_kw] + [float(e.import_limit_kw) for e in valid])
        export_kw = min([export_kw] + [float(e.export_limit_kw) for e in valid])
        reasons.append(ENVELOPE_APPLIED)
    else:
        reasons.append(ENVELOPE_MISSING)
    mode = MADRL
    if condition is None or not now < condition.valid_until:
        mode = RBC
        reasons.append(CONDITION_MISSING)
    elif condition.state != NORMAL:
        mode = RBC
        reasons.append(f'{CONDITION_NOT_NORMAL}:{condition.state}')
    return PointDecision(limits.connection_point, mode, import_kw, export_kw, tuple(reasons))


def project_point(dispatches: Sequence[BuildingDispatch], decision: PointDecision) -> PointProjection:
    """Scale the controllable power of a point's buildings so their sum respects its limits.

    Import above the limit scales down every positive controllable term by the same factor; export
    beyond the limit scales down every negative one. Whatever the controllable terms cannot absorb is
    returned as a residual for the distribuidora.
    """
    own = [d for d in dispatches if d.connection_point == decision.connection_point]
    if len(own) != len(dispatches):
        raise ValueError('every dispatch must belong to the decided connection point')
    if decision.mode != MADRL:
        raise ValueError(f'{decision.connection_point}: the point is under {decision.mode}; '
                         'the RBC agreed with the operators acts, nothing is projected')
    for d in own:
        values = [d.base_kw, *d.controllable_kw]
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ValueError(f'{d.building}: dispatch values must be finite kW (NaN or infinity hands the point '
                             'to the RBC)')
    _limit('decided import', decision.import_limit_kw)
    _limit('decided export', decision.export_limit_kw)
    base = sum(float(d.base_kw) for d in own)
    positive = sum(max(0.0, float(k)) for d in own for k in d.controllable_kw)
    negative = sum(max(0.0, -float(k)) for d in own for k in d.controllable_kw)
    planned = base + positive - negative
    scale_import = scale_export = 1.0
    residual_import = residual_export = 0.0
    reasons = []
    if planned > decision.import_limit_kw:
        excess = planned - decision.import_limit_kw
        scale_import = max(0.0, 1.0 - excess/positive) if positive > 0 else 1.0
        residual_import = max(0.0, excess - positive)
        reasons.append('import_limit_enforced')
    elif planned < -decision.export_limit_kw:
        excess = -decision.export_limit_kw - planned
        scale_export = max(0.0, 1.0 - excess/negative) if negative > 0 else 1.0
        residual_export = max(0.0, excess - negative)
        reasons.append('export_limit_enforced')
    if residual_import or residual_export:
        reasons.append('limit_unmet_by_flexibility_reported_to_distribuidora')
    controllable = {d.building: tuple(float(k)*(scale_import if k > 0 else scale_export) for k in d.controllable_kw)
                    for d in own}
    projected = base + sum(sum(v) for v in controllable.values())
    return PointProjection(decision.connection_point, scale_import, scale_export, controllable, planned,
                           projected, residual_import, residual_export, tuple(reasons))


def group_by_point(dispatches: Iterable[BuildingDispatch]) -> Mapping[str, Tuple[BuildingDispatch, ...]]:
    """Dispatches of a concession grouped by connection point (one MADRL team each, D-19.6(d))."""
    grouped: Dict[str, list] = {}
    for d in dispatches:
        grouped.setdefault(d.connection_point, []).append(d)
    return {point: tuple(items) for point, items in grouped.items()}
