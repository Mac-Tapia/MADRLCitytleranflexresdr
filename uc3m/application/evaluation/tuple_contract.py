"""Contract of the CityLearn v3 tuple M_e = <N, S, {A_i}, P, r_e, {O_i}, Z, rho_0, gamma, H> (SPEC-016 FR-016.11).

Each check returns a list of violations (empty = the link holds), so a test can also feed a falsified input and see
the contract fail:

- ``term_violations``: every reward term belongs to an axis and to a thesis indicator of the KPI catalog that names
  it back; a defined term carries weight, a pending one carries 0;
- ``axis_violations``: every scenario axis has a primary KPI that the evaluation measures, and the E1/E2/E3 weights
  cover exactly those axes;
- ``action_violations``: every action of an agent is a piece of equipment of its building, and every controllable
  piece of equipment (D-V6-1: air conditioning, chargers and BESS; D-V6-108: the DHW tank where the schema declares
  one) has its action, except the ones an owner decision defers in ``DEFERRED_ACTIONS`` (none since D-V6-53); no
  washing machine (D-V6-1);
- ``observation_violations``: every observation the reward reads is in the agent's observation O_i (D-V6-125: the
  pending direct CO2 credit too, where the direct term applies).
"""
from __future__ import annotations

from typing import Iterable, List, Mapping, Sequence

REWARD_AXIS_TO_CATALOG = {'flex': 'flexibility', 'carbon': 'co2_emissions', 'cost': 'energy_cost'}
# Observations the v3 reward reads (citylearn/v3/reward.py) that must be in O_i for a Markovian reward.
REWARD_OBSERVATIONS = ('hour', 'net_electricity_consumption', 'electricity_pricing', 'carbon_intensity',
                       'electrical_storage_soc')
# SPEC-016 D-V6-75: the pending demand charge of the spread reward is observed, so the reward stays Markovian.
# D-V6-98: the export price of the public grid, which settles an exported kWh in the cost terms, is observed too.
BILL_OBSERVATIONS = ('bill_month_block_peak_kw', 'bill_in_peak_block', 'bill_demand_usd_kw_month',
                     'bill_export_usd_kwh', 'bill_demand_charge_debt')
# D-V6-99: the public grid connection point the shared flexibility terms read (CityLearnDecPOMDPEnv.GRID_FIELDS).
# D-V6-103: and the headroom to the connection-point import limit that the dso_excess term reads (D-V6-135: no
# export limit, so no export headroom).
GRID_OBSERVATIONS = ('grid_district_net_power', 'grid_day_max_abs_power', 'grid_day_mean_abs_power',
                     'grid_import_headroom')
CHARGER_PREFIX = 'electric_vehicle_storage_'
# SPEC-016 D-V6-108: the action of the controllable DHW tank (CityLearn StorageTank) of a building with a DHW heater.
DHW_STORAGE_ACTION = 'dhw_storage'
# Controllable equipment whose action is deferred by an owner decision, with that decision. Empty since D-V6-53:
# the air conditioning (deferred by D-V6-51) is an action with the ISO 13790 5R1C dynamics of citylearn.v3.thermal.
DEFERRED_ACTIONS = {}
# D-V6-53: what the comfort term of the reward reads, required in O_i when the buildings have thermal dynamics.
THERMAL_OBSERVATIONS = ('indoor_dry_bulb_temperature', 'indoor_dry_bulb_temperature_cooling_set_point',
                        'occupant_count')
# SPEC-016 D-V6-125: the pending credit of the spread direct CO2 term, required when the direct term applies.
DIRECT_OBSERVATIONS = ('ev_direct_co2_credit',)


def term_violations(terms: Mapping[str, tuple], subweights: Mapping[str, float], catalog: Mapping) -> List[str]:
    out = []
    indicators = {row['name']: row for row in catalog.get('thesis_indicators') or ()}
    named_back = {row.get('reward_term'): row['name'] for row in indicators.values() if row.get('reward_term')}
    for term, (axis, kpi, _source, status) in terms.items():
        if axis not in REWARD_AXIS_TO_CATALOG:
            out.append(f'{term}: axis {axis!r} is not a scenario axis')
            continue
        row = indicators.get(kpi)
        if row is None:
            out.append(f'{term}: KPI {kpi!r} is not a thesis indicator of the catalog')
        elif row.get('axis') != REWARD_AXIS_TO_CATALOG[axis]:
            out.append(f'{term}: KPI {kpi!r} is on axis {row.get("axis")!r}, the term on {axis!r}')
        elif row.get('reward_term') != term:
            out.append(f'{term}: KPI {kpi!r} names reward term {row.get("reward_term")!r}')
        weight = float(subweights.get(term, 0.0))
        if status == 'defined' and weight <= 0.0:
            out.append(f'{term}: defined but carries no weight')
        if status != 'defined' and weight != 0.0:
            out.append(f'{term}: {status} but weighted {weight}')
    for term, kpi in named_back.items():
        if term not in terms:
            out.append(f'KPI {kpi!r} names reward term {term!r}, which the reward does not have')
    return out


def axis_violations(catalog: Mapping, policies: Mapping) -> List[str]:
    out = []
    definitions = {row['name']: row for row in catalog.get('definitions') or ()}
    primaries = set(catalog.get('primary_endpoints') or ())
    axes = catalog.get('axes') or {}
    for axis in REWARD_AXIS_TO_CATALOG.values():
        measured = [k for k in axes.get(axis) or () if k in primaries and k in definitions]
        if not measured:
            out.append(f'axis {axis!r} has no primary KPI that the evaluation measures')
    for name in primaries - set(definitions):
        out.append(f'primary endpoint {name!r} has no definition')
    for scenario, policy in (policies.get('policies') or {}).items():
        weights = policy.get('weights') or {}
        if set(weights) != set(REWARD_AXIS_TO_CATALOG.values()):
            out.append(f'{scenario}: weights on {sorted(weights)}, the reward axes are '
                       f'{sorted(REWARD_AXIS_TO_CATALOG.values())}')
        elif abs(sum(float(v) for v in weights.values()) - 1.0) > 1e-9:
            out.append(f'{scenario}: weights sum {sum(weights.values())}')
    return out


def action_violations(agent: str, action_names: Sequence[str], *, chargers: Iterable[str], has_storage: bool,
                      has_cooling: bool, deferred: Mapping[str, str] = None,
                      has_dhw_storage: bool = False) -> List[str]:
    """Violations of the action set of one agent. ``has_dhw_storage`` (SPEC-016 D-V6-108): the schema declares a DHW
    tank for the building, so its 'dhw_storage' action is required; without one the action is refused."""
    out = []
    deferred = DEFERRED_ACTIONS if deferred is None else deferred
    chargers = set(chargers)
    seen_chargers = set()
    for name in action_names:
        if name == 'electrical_storage':
            if not has_storage:
                out.append(f'{agent}: action {name} without a BESS')
        elif name == 'cooling_device':
            if not has_cooling:
                out.append(f'{agent}: action {name} without air conditioning')
        elif name == DHW_STORAGE_ACTION:
            if not has_dhw_storage:
                out.append(f'{agent}: action {name} without a DHW tank (D-V6-108)')
        elif name.startswith(CHARGER_PREFIX):
            charger = name[len(CHARGER_PREFIX):]
            if charger not in chargers:
                out.append(f'{agent}: action {name} is not a charger of the building')
            seen_chargers.add(charger)
        else:
            out.append(f'{agent}: action {name} is not air conditioning, a charger, the BESS or the DHW tank '
                       '(D-V6-1, D-V6-108)')
    if has_storage and 'electrical_storage' not in action_names:
        out.append(f'{agent}: the BESS has no action')
    if has_dhw_storage and DHW_STORAGE_ACTION not in action_names and DHW_STORAGE_ACTION not in deferred:
        out.append(f'{agent}: the DHW tank has no action (D-V6-108)')
    if has_cooling and 'cooling_device' not in action_names and 'cooling_device' not in deferred:
        out.append(f'{agent}: the air conditioning has no action (D-V6-1, FR-016.4)')
    for charger in sorted(chargers - seen_chargers):
        out.append(f'{agent}: charger {charger} has no action')
    return out


def observation_violations(agent: str, observation_names: Sequence[str], *, billed: bool,
                           thermal: bool = False, grid: bool = False, direct: bool = False,
                           storage: bool = True) -> List[str]:
    """``storage`` (SPEC-016 D-V6-120): the building has a BESS; without one the reward's BESS cycling term does not
    apply and its SOC is not observed, so it is not required."""
    reward = REWARD_OBSERVATIONS if storage else tuple(n for n in REWARD_OBSERVATIONS if n != 'electrical_storage_soc')
    required = (reward + (BILL_OBSERVATIONS if billed else ()) + (THERMAL_OBSERVATIONS if thermal else ())
                + (GRID_OBSERVATIONS if grid else ()) + (DIRECT_OBSERVATIONS if direct else ()))
    # Audit 2026-12-05 (I4): with normalized observations a periodic one is observed as its cosine and sine.
    present = set(observation_names)
    return [f'{agent}: the reward reads {name!r}, which is not in O_i' for name in required
            if name not in present and not {f'{name}_cos', f'{name}_sin'} <= present]
