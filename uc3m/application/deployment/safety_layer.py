"""SPEC-019 D-19.4(c) and FR-019.4: per-building safety layer above the frozen MADRL policy.

The learned actor of each building proposes an action; this layer lets it through only when every
input the actor needs is present and inside the range its normalizer saw in training, and when the
building is not violating comfort or EV service. Otherwise the building's rule-based controller (RBC)
acts for that step. Every accepted action is clipped to the device's physical bounds.

Above this per-building guard, the connection-point projection of FR-019.9 (``grid_coordination``)
fits the buildings' sum inside the limits of the distribuidora and the system operator.

The layer never invents a correction: its only alternatives are the policy's own action (clipped)
and the RBC action that the site already declared.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Mapping, Optional, Sequence, Tuple

DECISION = 'D-19.4'
POLICY = 'policy'
RBC = 'rbc'

MISSING_INPUT = 'missing_input'
OUT_OF_RANGE = 'observation_out_of_normalizer_range'
COMFORT = 'comfort_violation'
EV_SERVICE = 'ev_service_violation'
BAD_ACTION = 'non_finite_action'
WRONG_SIZE = 'action_size_mismatch'
NO_NORMALIZER = 'normalizer_ranges_missing'
SIGNAL_UNKNOWN = 'service_signal_unknown'


@dataclass(frozen=True)
class GuardResult:
    """What the building receives this step, who decided it and why."""
    action: Tuple[float, ...]
    source: str
    reasons: Tuple[str, ...] = field(default_factory=tuple)
    clipped: bool = False


def _finite(value) -> bool:
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def guard_building(observations: Mapping[str, Optional[float]],
                   normalizer_ranges: Mapping[str, Tuple[float, float]],
                   action: Sequence[float],
                   action_bounds: Sequence[Tuple[float, float]],
                   rbc_action: Sequence[float], *,
                   comfort_violated: Optional[bool] = False,
                   ev_service_violated: Optional[bool] = False,
                   range_tolerance: float = 0.0) -> GuardResult:
    """Return the policy's clipped action, or the RBC action with the reasons for the fallback.

    ``normalizer_ranges`` maps each observation the actor uses to the (min, max) seen in training;
    ``range_tolerance`` widens it by that fraction of its span (0 by default: no extrapolation).
    """
    # The site's own configuration must be sound: a broken bound, RBC action or tolerance is a commissioning error,
    # raised before any step is sent (audit 2026-12-05: these failed open).
    for low, high in action_bounds:
        if not (_finite(low) and _finite(high) and float(low) <= float(high)):
            raise ValueError(f'action bound ({low}, {high}) must be finite with low <= high')
    if len(rbc_action) != len(action_bounds) or not all(_finite(a) for a in rbc_action):
        raise ValueError('the RBC action must be finite, one value per action bound')
    if not (_finite(range_tolerance) and float(range_tolerance) >= 0):
        raise ValueError('range_tolerance must be a finite fraction >= 0')
    reasons = []
    if not normalizer_ranges:
        reasons.append(NO_NORMALIZER)
    for name, (low, high) in normalizer_ranges.items():
        value = observations.get(name)
        if not _finite(value):
            reasons.append(f'{MISSING_INPUT}:{name}')
            continue
        if not (_finite(low) and _finite(high) and float(low) <= float(high)):
            reasons.append(f'{OUT_OF_RANGE}:{name}')
            continue
        margin = float(range_tolerance)*(float(high) - float(low))
        if not float(low) - margin <= float(value) <= float(high) + margin:
            reasons.append(f'{OUT_OF_RANGE}:{name}')
    # Only an explicit False lets the policy act: a missing (None) or malformed service signal is a missing datum.
    for flag, reason in ((comfort_violated, COMFORT), (ev_service_violated, EV_SERVICE)):
        if not (isinstance(flag, bool) or type(flag).__name__ == 'bool_'):     # Python or NumPy booleans only
            reasons.append(f'{SIGNAL_UNKNOWN}:{reason}')
        elif bool(flag):
            reasons.append(reason)
    if len(action) != len(action_bounds):
        reasons.append(WRONG_SIZE)
    elif not all(_finite(a) for a in action):
        reasons.append(BAD_ACTION)
    if reasons:
        return GuardResult(tuple(_clip(rbc_action, action_bounds)), RBC, tuple(reasons),
                           clipped=False)
    clipped = _clip(action, action_bounds)
    return GuardResult(tuple(clipped), POLICY, (), clipped=any(c != float(a) for c, a in zip(clipped, action)))


def _clip(values: Sequence[float], bounds: Sequence[Tuple[float, float]]):
    return [min(max(float(v), float(lo)), float(hi)) for v, (lo, hi) in zip(values, bounds)]
