"""Frozen-policy evaluation on CityLearn with per-step physical traces (T7).

A frozen policy only acts: no optimizer step, no exploration, no replay. Every
policy, baseline or native, runs on the same environment stack the native
trainers use (``CityLearnV3BackendAdapter`` of
``CityLearn/scripts/citylearn_v3_training_common.py``) built with the same
split schema, scenario, seed and episode length, with the training-split
observation bounds frozen for the whole episode. One extraction turns the
underlying CityLearnEnv into a PhysicalTrace for the T4 KPI contract
(per-building net power, battery throughput, district price and carbon);
env.evaluate() aggregates are not used. The test split is locked until a
configuration freeze unlocks it.

Baselines are fresh policies: the CityLearn EV-aware RBC and a reference that
never dispatches the battery but serves the same EV sessions.

Native policies are reloaded only from a verified fresh attempt of this
campaign: learning_evidence.json must be verified, its checkpoint bundle
complete and hashing to the recorded bundle hash. Each backend is rebuilt with
its original classes and its trainer's own environment adapter, with
hyperparameters recovered from the attempt (the trainer's ``parse_args`` over
the recorded native arguments plus the job's data/results.json). There is no
random, substitute or partially loaded policy.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from uc3m.adapters.citylearn.fresh_observations import frozen_observation_limits, load_normalizer
from uc3m.adapters.citylearn.tariff import recorded_tariff
from uc3m.application.evaluation.kpi_contract import PhysicalTrace

REPO_ROOT = Path(__file__).resolve().parents[3]
# export_price: SPEC-016 D-V6-69 / SPEC-018 D-18.9, Building.electricity_export_pricing (citylearn.v3.export_tariff).
UNITS = {'net_power': 'kW', 'carbon_intensity': 'kgCO2/kWh', 'price': 'USD/kWh', 'export_price': 'USD/kWh',
         'battery_throughput': 'kWh', 'import_limit': 'kW', 'export_limit': 'kW',
         'ev_direct_co2_avoided': 'kgCO2', 'pv_generation': 'kW',
         'bess_electricity': 'kW'}   # SPEC-015 D-M3-65
NATIVE_ALGORITHMS = ('HAPPO', 'MATD3', 'MAAC')   # SPEC-015 D-M3-26
ADAPTER_PADDING = ('CityLearnV3BackendAdapter.padded_observations: CityLearn observations of the agent, '
                   'then its EV-type codes, then trailing zeros up to max_observation_dim')
# Optimizer-only HARL keys: they never change the acting network.
_HARL_OPTIMIZER_KEYS = frozenset({'lr', 'critic_lr', 'opti_eps', 'weight_decay'})


class FrozenPolicyRejected(PermissionError):
    """The attempt cannot provide a trustworthy frozen policy."""


# SPEC-015 D-M3-44 (WP-ALG audit M5, D-M3-33(6)): the evaluation maps policy outputs to simulator actions with these
# semantics; it equals citylearn_v3_training_common.ACTION_SEMANTICS_VERSION, which the trainers write in results.json.
ACTION_SEMANTICS_VERSION = 'madrl.action_semantics.v2'


def check_action_semantics(results: Mapping[str, Any], algorithm: str) -> None:
    """Refuse a model trained under other action semantics, or one that does not declare them."""
    found = (results.get('hyperparameters') or {}).get('action_semantics_version')
    if found != ACTION_SEMANTICS_VERSION:
        raise FrozenPolicyRejected(f'{algorithm}: action semantics {found!r} in results.json, the evaluation applies '
                                   f'{ACTION_SEMANTICS_VERSION!r}; the model is not evaluated under other semantics')


@contextlib.contextmanager
def _scenario_catalog_context(path):
    """Frozen evaluations are serial in a worker; restore its previous catalog."""
    if path is None:
        yield
        return
    previous = os.environ.get('UC3M_SCENARIO_CATALOG')
    os.environ['UC3M_SCENARIO_CATALOG'] = str(path)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop('UC3M_SCENARIO_CATALOG', None)
        else:
            os.environ['UC3M_SCENARIO_CATALOG'] = previous


@dataclass(frozen=True)
class FrozenRun:
    policy: str
    split: str
    trace: PhysicalTrace
    completed_steps: int
    training_updates: int
    ev_connection_hash: str
    initial_storage_kwh: float
    final_storage_kwh: float
    battery_throughput_kwh: float
    contract: Mapping[str, Any] = field(default_factory=dict)
    # citylearn.v3.objectives.evaluate_objectives of the run's own environment (Layer B KPIs).
    citylearn_v3_report: Mapping[str, Any] = field(default_factory=dict)
    # SPEC-002 FR-002.5: the reward of every evaluated step split by term, reconciled with the returned reward.
    reward_terms: Mapping[str, Any] = field(default_factory=dict)
    # SPEC-018 D-18.6 (owner 2026-12-04): uc3m.application.evaluation.step_trace.StepTrace of the episode,
    # None only when run_frozen_episode(record_step_trace=False). It never enters a KPI.
    step_trace: Optional[Any] = None


# --- shared environment helpers -------------------------------------------------------------------

def _common():
    from uc3m.adapters.algorithms.native_entrypoint import load_native_common
    return load_native_common(REPO_ROOT)


def _split_record(campaign_root: Path, split_id: str):
    manifest = json.loads((campaign_root/'split_manifest.json').read_text(encoding='utf-8'))
    return next(s for s in manifest['splits'] if s['split_id'] == split_id)


def _storage_kwh(building, step=None) -> float:
    storage = building.electrical_storage
    soc = storage.initial_soc if step is None else storage.soc[step]
    return float(soc or 0.0)*float(storage.capacity or 0.0)


def _citylearn_env(adapter):
    """The CityLearnEnv under the adapter's wrappers (raw observations, buildings, physics)."""
    core = adapter._core_env()
    return getattr(core, 'unwrapped', core)


def _out_of_range_record(adapter) -> Dict[str, Dict[str, int]]:
    """SPEC-016 D-V6-100 (owner 2026-12-05, 'recortar y declarar'): steps each building's normalized observation was
    clipped to its space in the run, by observation name (CityLearnDecPOMDPEnv.out_of_range_record)."""
    env = getattr(adapter, 'env', None)
    for _ in range(8):
        if env is None:
            break
        if hasattr(env, 'out_of_range_record'):
            return env.out_of_range_record()
        env = getattr(env, 'env', None)
    return {}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _adapter_contract(adapter) -> Dict[str, Any]:
    names = json.dumps(adapter.observation_names_by_agent, sort_keys=True).encode('utf-8')
    return {'agents': list(adapter.agents),
            'citylearn_observation_dims': dict(adapter._citylearn_observation_dims),
            'ev_type_code_dims': {a: int(len(adapter._ev_type_codes_per_agent.get(a, ()))) for a in adapter.agents},
            'observation_dims': dict(adapter.observation_dims),
            'max_observation_dim': int(adapter.max_observation_dim),
            'observation_padding': ADAPTER_PADDING,
            'observation_names_sha256': hashlib.sha256(names).hexdigest(),
            'normalize_observations': bool(adapter.normalize_observations),
            'state_dim': int(adapter.state_dim),
            'action_dims': dict(adapter.action_dims),
            'max_action_dim': int(adapter.max_action_dim),
            'action_names_by_agent': {a: list(n) for a, n in adapter.action_names_by_agent.items()},
            'action_transform': ('per agent: first action_dims[agent] entries, clipped to the CityLearn '
                                 'action space (CityLearnV3BackendAdapter._continuous_action_for_agent)')}


def _physical_trace(core, taken: int, campaign_root: Path, split_id: str):
    """One trace extraction for every policy: (trace, EV connection hash, battery throughput)."""
    start = datetime.fromisoformat(_split_record(campaign_root, split_id)['start'])
    stamps = tuple((start + timedelta(hours=t)).isoformat() for t in range(taken))
    series, throughput = {}, 0.0
    connection = hashlib.sha256()
    # SPEC-016 D-V6-90: with CityLearn's online EV queue the realized connections depend on the policy (who is
    # served is its decision); the hash then covers the exogenous EV services offered, the arrivals of the window
    queue = getattr(core, '_online_ev_queue', None)
    for building in core.buildings:
        power = [float(v) for v in building.net_electricity_consumption[:taken]]
        balance = [abs(float(v)) for v in building.electrical_storage.energy_balance[:taken]]
        throughput += sum(balance)
        series[building.name] = {
            'net_power': power, 'battery_throughput': balance,
            'price': [float(v) for v in building.pricing.electricity_pricing[:taken]],
            # SPEC-016 D-V6-69 / SPEC-018 D-18.9: the exported kWh of the step is credited at this price by
            # kpi_contract energy_cost and bill_cost (a dataset without export_tariff gives the purchase price).
            'export_price': [float(v) for v in building.electricity_export_pricing[:taken]]}
        # SPEC-015 D-M3-66: the PV replaces diesel generation and the PV share of the BESS discharge too; kpi_contract
        # co2_credits counts them at the step CI (a building object without the series gives no PV credit)
        if getattr(building, 'solar_generation', None) is not None:
            series[building.name]['pv_generation'] = [-float(v) for v in building.solar_generation[:taken]]
        if getattr(building, 'electrical_storage_electricity_consumption', None) is not None:
            series[building.name]['bess_electricity'] = [
                float(v) for v in building.electrical_storage_electricity_consumption[:taken]]
        if queue is not None:
            continue
        for charger in building.electric_vehicle_chargers or []:
            states = charger.charger_simulation.electric_vehicle_charger_state[:taken]
            connection.update((charger.charger_id + ':' + ','.join(str(s) for s in states)).encode('utf-8'))
    if queue is not None:
        _hash_online_arrivals(connection, core, queue, taken)
    first = core.buildings[0]
    carbon = [float(v) for v in first.carbon_intensity.carbon_intensity[:taken]]
    if any([float(v) for v in b.carbon_intensity.carbon_intensity[:taken]] != carbon for b in core.buildings):
        raise ValueError('buildings differ in carbon intensity; the trace has one district carbon series')
    district = {'carbon_intensity': carbon}
    prices = [s['price'] for s in series.values()]
    if all(price == prices[0] for price in prices):
        district['price'] = prices[0]  # with several tariffs no single district price exists
    # SPEC-016 D-V6-103: the connection-point limits the reward learned (train-fitted, the same for every policy of a
    # split), so the evaluation measures the energy over them (kpi_contract quantity dso_excess).
    limits = getattr(getattr(core, 'reward_function', None), '_grid_limits', None) or {}
    for key, name in (('import_kw', 'import_limit'), ('export_kw', 'export_limit')):
        if limits.get(key) is not None:
            district[name] = [float(limits[key])]*taken
    provenance = json.loads((campaign_root/'provenance.json').read_text(encoding='utf-8'))
    # SPEC-016 D-V6-107: the BCRP monthly rate PN01210PM of each billing month (provenance keys 'YYYY-MM')
    currency_note = (f"bills {provenance['billing_currency']} converted with the BCRP monthly PEN per USD "
                     f"(PN01210PM, promedio del periodo, bancario) of each month: {provenance['pen_per_usd']}")
    signals = {'district': district, 'building_prices': {b: s['price'] for b, s in series.items()},
               'building_export_prices': {b: s['export_price'] for b, s in series.items()}}
    exogenous = hashlib.sha256(json.dumps(signals, sort_keys=True).encode('utf-8')).hexdigest()
    # SPEC-015 D-M3-65 (owner 2026-12-08, «sí, las tres»): the CO2 axis counts the direct CO2 the EVs avoid (SPEC-016
    # D-V6-97: served trip kWh x the class's tailpipe kg/kWh, the factors the reward uses). It depends on the policy,
    # so it is added after the exogenous hash; kpi_contract co2_emissions subtracts it from the grid emissions.
    avoided = [0.0]*taken
    for building_avoided in ev_direct_co2_by_building(core, taken).values():
        for t, value in enumerate(building_avoided):
            avoided[t] += value
    district['ev_direct_co2_avoided'] = avoided
    # SPEC-016 D-V6-74: the bill table is keyed by the inventory number; recorded only when a name does not carry it.
    from uc3m.application.evaluation.bill_cost import schema_building_numbers
    numbers = schema_building_numbers({name: (core.schema.get('buildings') or {}).get(name) or {} for name in series})
    origins = {name: number for name, number in numbers.items() if name != f'Building_{number}'}
    trace = PhysicalTrace(stamps, 3600, tuple(series), series, district, UNITS, 'USD', currency_note, exogenous,
                          building_origins=origins)
    return trace, connection.hexdigest(), throughput


def _hash_online_arrivals(connection, core, queue, taken: int) -> None:
    """SPEC-016 D-V6-90: the sockets and the arrivals (vehicle, class, arrival, departure, trip) of the evaluated
    window, the same for every policy of a split; the realized connections are an outcome, not an input."""
    start = int(core.episode_tracker.episode_start_time_step)
    end = start + int(taken)
    for building, charger, kind, bidirectional in queue.chargers:
        connection.update(f'{building.name}:{charger.charger_id}:{kind}:{int(bidirectional)}'.encode('utf-8'))
    for s in sorted(queue.arrivals, key=lambda s: (s.arrival, s.building, s.vehicle)):
        if s.arrival < end and s.departure > start:
            connection.update(f'{s.building}:{s.vehicle}:{s.kind}:{s.arrival}:{s.departure}:{s.trip_kwh!r}'
                              .encode('utf-8'))


@contextlib.contextmanager
def _optimizer_step_counter():
    """Count every torch optimizer step taken anywhere in the process during the block."""
    from torch.optim.optimizer import register_optimizer_step_pre_hook
    count = [0]

    def hook(optimizer, args, kwargs):
        count[0] += 1
    handle = register_optimizer_step_pre_hook(hook)
    try:
        yield count
    finally:
        handle.remove()


# --- policy protocol ------------------------------------------------------------------------------

class FrozenController:
    """reset(seed) -> observations; act(observations, deterministic=True) -> actions; step(actions)."""
    name = 'policy'
    algorithm: Optional[str] = None
    recurrent = False

    def __init__(self):
        self.adapter = None
        self.history: List[Dict[str, Any]] = []

    def resolve_scenario(self, requested: Optional[str]) -> Optional[str]:
        return requested

    def recurrent_state_is_initial(self) -> bool:
        return True

    def recurrent_state_nonzero(self) -> bool:
        return False

    def parameter_hash(self) -> Optional[str]:
        return None

    def contract(self) -> Dict[str, Any]:
        return {'policy': self.name, 'algorithm': self.algorithm, 'deterministic': True,
                'recurrent': self.recurrent, 'discrete_action_table': None, 'discrete_action_metadata': None,
                **_adapter_contract(self.adapter)}


class RbcPolicy(FrozenController):
    """CityLearn BasicElectricVehicleRBC_ReferenceController, unchanged, on the trainers' env stack."""
    name = 'rbc'

    def build_env(self, common, schema_path: Path, scenario, seed, episode_time_steps: int):
        self.adapter = common.CityLearnV3BackendAdapter(
            schema_path=str(schema_path), scenario=scenario, seed=seed, episode_time_steps=episode_time_steps,
            algorithm='MADRL', live_progress_path=None, trace_record_interval=0)
        return self.adapter

    def reset(self, seed):
        from citylearn.agents.rbc import BasicElectricVehicleRBC_ReferenceController
        if seed is not None:
            self.adapter.seed(seed)
        self.adapter.reset()
        self._core = _citylearn_env(self.adapter)
        if [b.name for b in self._core.buildings] != list(self.adapter.agents):
            raise RuntimeError('CityLearn building order differs from the Dec-POMDP agent order')
        self._agent = BasicElectricVehicleRBC_ReferenceController(self._core)
        self.history = []
        return self._core.observations

    def act(self, observations, deterministic: bool = True):
        actions = [list(a) for a in self._agent.predict(observations)]
        # SPEC-016 D-V6-53: the reference keeps the air conditioning as billed (the data's uncontrolled cooling).
        # SPEC-016 D-V6-108: the DHW tank stays idle, so the heater serves the billed hot water as it came (CityLearn's
        # reference controller would charge it every hour, rbc.py dhw_storage = 1).
        from citylearn.v3.thermal import as_billed_cooling_action
        for index, (building, names) in enumerate(zip(self._core.buildings, self._core.action_names)):
            for position, name in enumerate(names):
                if name == 'cooling_device':
                    actions[index][position] = as_billed_cooling_action(building)
                elif name == 'dhw_storage':
                    actions[index][position] = 0.0
        return actions

    def step(self, actions):
        # SPEC-018 D-18.6 audit C1: the RBC acts in the channel units (air conditioning as billed, an EV socket at 0
        # stays idle). step_continuous maps a [-1, 1] policy output onto each channel's bounds (WP-ALG D-M3-33(1)),
        # which would move every reference action; step_env_units (WP-ALG) sends them unchanged, as HEAD did.
        step_env_units = getattr(self.adapter, 'step_env_units', None)
        if not callable(step_env_units):
            raise RuntimeError(f'{self.name}: the CityLearn v3 adapter has no step_env_units; the reference actions '
                               'are already in the channel units and step_continuous would rescale them '
                               '(WP-ALG interface, SPEC-018 D-18.6 audit C1)')
        self.history.append({'actions': [list(a) for a in actions]})
        self.last_requested_actions = {agent: np.asarray(action, dtype=np.float64).reshape(-1).copy()
                                       for agent, action in zip(self.adapter.agents, actions)}
        _, _, dones, _ = step_env_units(actions)
        return self._core.observations, bool(dones) and all(dones.values())


class NoStorageReferencePolicy(RbcPolicy):
    """The no-control reference: the battery is never dispatched, the air conditioning runs as billed and every EV
    charges unmanaged (SPEC-018 D-18.10, SPEC-016 D-V6-70).

    Each ``electric_vehicle_storage_*`` action is +1, the nominal power of its socket in the channel units: a
    connected vehicle charges at once from its arrival until it is full or leaves (CityLearn stops a full battery),
    never discharges (no V2G) and an empty socket draws nothing. This is the controller form of
    ``citylearn.v3.baseline.uncontrolled_ev_charging``, the reference of the reward and of the CityLearn KPIs.
    """
    name = 'no_storage_reference'
    EV_ACTION_PREFIX = 'electric_vehicle_storage'
    EV_UNMANAGED_ACTION = 1.0

    def act(self, observations, deterministic: bool = True):
        actions = super().act(observations)
        for index, names in enumerate(self._core.action_names):
            for position, name in enumerate(names):
                if name == 'electrical_storage':
                    actions[index][position] = 0.0
                elif name.startswith(self.EV_ACTION_PREFIX):
                    actions[index][position] = self.EV_UNMANAGED_ACTION
        return actions


class _RewardTermLedger:
    """FR-002.5: sums the reward terms of each evaluated step and checks they add up to the reward returned."""
    TOLERANCE = 1e-12

    def __init__(self, core):
        self.core = core
        self.steps = 0
        self.totals: Dict[str, float] = {}
        self.max_error = 0.0

    def record(self):
        """Checks and sums the terms of the last step; returns its per-agent rows (for the step trace)."""
        from uc3m.reward.term_telemetry import decompose_citylearn_v3_breakdown
        reward = self.core.reward_function
        rows = decompose_citylearn_v3_breakdown(reward._last_component_breakdown, profile=reward.profile)
        returned = self.core.rewards[-1]
        if len(rows) != len(returned):
            raise RuntimeError(f'reward terms of {len(rows)} agents for {len(returned)} rewards at step {self.steps + 1}')
        for row, value in zip(rows, returned):
            error = abs(row.total - float(value))
            if not error <= self.TOLERANCE:             # also refuses NaN
                raise RuntimeError(f'reward terms do not reconcile: error {error} at step {self.steps + 1}')
            self.max_error = max(self.max_error, error)
            for name, part in {**row.axis_contributions, **row.service_terms}.items():
                self.totals[name] = self.totals.get(name, 0.0) + float(part)
        self.steps += 1
        return rows

    def summary(self) -> Dict[str, Any]:
        return {'steps': self.steps, 'totals': dict(self.totals), 'max_reconciliation_error': self.max_error,
                'tolerance': self.TOLERANCE}


# --- per-step trace (SPEC-018 D-18.6, owner decision 2026-12-04) ------------------------------------------

def _dec_pomdp_env(adapter):
    """The CityLearnDecPOMDPEnv under the adapter (it reports the action each building really applied)."""
    env = getattr(adapter, 'env', None)
    while env is not None and not callable(getattr(env, 'applied_actions', None)):
        env = getattr(env, 'env', None)
    if env is None:
        raise RuntimeError('the evaluation env exposes no CityLearnDecPOMDPEnv.applied_actions: the step trace '
                           'cannot record the applied action')
    return env


class _StepTraceRecorder:
    """Reads, after every step, the requested, sent and applied actions and the reward terms of each agent.

    Read-only: it calls CityLearnDecPOMDPEnv.applied_actions and reads the last requested and sent actions, so
    the simulation and the KPIs are the same with or without it (tests/fresh_training/test_step_trace.py).
    Requested: what the policy asked for. A reference (RBC, no control) keeps it in ``last_requested_actions``
    (its own actions in the channel units); a native policy through the adapter's ``_last_requested_actions``.
    Sent: the adapter's ``_last_sent_actions`` (WP-ALG), the action handed to CityLearnDecPOMDPEnv.step; the
    recorder never recomputes the grid rounding.
    """

    def __init__(self, adapter, core, horizon: int, policy=None):
        self.adapter, self.dec, self.policy = adapter, _dec_pomdp_env(adapter), policy
        self.agents = list(adapter.agents)
        self.names = {a: list(adapter.action_names_by_agent[a]) for a in self.agents}
        for index, agent in enumerate(self.agents):
            active = list(getattr(core.buildings[index], 'active_actions', []))
            if active != self.names[agent]:
                raise RuntimeError(f'{agent}: applied actions {active} are not in the order of the actions '
                                   f'{self.names[agent]}')
        self.horizon = horizon
        blank = {a: np.full((horizon, len(self.names[a])), np.nan) for a in self.agents}
        self.requested = {a: v.copy() for a, v in blank.items()}
        self.sent = {a: v.copy() for a, v in blank.items()}
        self.applied = {a: v.copy() for a, v in blank.items()}
        self.terms: Dict[str, Dict[str, np.ndarray]] = {a: {} for a in self.agents}

    def _last(self, owner, attribute: str, what: str):
        last = getattr(owner, attribute, None)
        if not last or not all(agent in last for agent in self.agents):
            raise RuntimeError(f'{type(owner).__name__}.{attribute} holds no {what} action of every agent at this '
                               'step; the step trace cannot record it (SPEC-018 D-18.6)')
        return last

    def record(self, t: int, reward_rows) -> None:
        source = self.policy if getattr(self.policy, 'last_requested_actions', None) is not None else self.adapter
        requested_by_agent = self._last(source, 'last_requested_actions' if source is self.policy
                                        else '_last_requested_actions', 'requested')
        sent_by_agent = self._last(self.adapter, '_last_sent_actions', 'sent')
        for index, agent in enumerate(self.agents):
            size = len(self.names[agent])
            requested = np.asarray(requested_by_agent[agent], dtype=np.float64).reshape(-1)
            sent = np.asarray(sent_by_agent[agent], dtype=np.float64).reshape(-1)
            if requested.size != size or sent.size != size:
                raise RuntimeError(f'{agent}: {requested.size} requested and {sent.size} sent actions for {size} '
                                   'action names')
            self.requested[agent][t] = requested
            self.sent[agent][t] = sent
            applied = np.asarray(self.dec.applied_actions(agent), dtype=np.float64).reshape(-1)
            if applied.size != size:
                raise RuntimeError(f'{agent}: {applied.size} applied actions for {size} action names')
            self.applied[agent][t] = applied
            row = reward_rows[index]
            for name, part in {**row.axis_contributions, **row.service_terms}.items():
                self.terms[agent].setdefault(name, np.full(self.horizon, np.nan))[t] = float(part)


def _bill_peak_block(split_dir: Path, building: str, declared: Mapping[str, Any], first: int,
                     taken: int) -> np.ndarray:
    """peak_block of the episode's rows of the building's bill tariff file; rows [first, first + taken)."""
    name = declared.get('bill_tariff')
    if not name:
        raise ValueError(f'{building}: the schema declares no bill_tariff; the step trace needs its peak_block '
                         '(SPEC-018 D-18.6)')
    import csv
    with (split_dir/name).open(encoding='utf-8', newline='') as handle:
        rows = csv.DictReader(handle)
        values = [float(row['peak_block']) for index, row in zip(range(first + taken), rows) if index >= first]
    if len(values) != taken:
        raise ValueError(f'{name}: {len(values)} bill tariff rows from row {first} for a {taken}-step episode')
    return np.asarray(values)


def _charger_series(charger, taken: int, t_final: int):
    """Per step of a socket: power kW, charger state, SOC of the connected EV, its required SOC at departure
    (NaN without a connected EV) and the departure flag.

    The departure flag and the SOC target follow CityLearnKPIService._compute_ev_metrics, the source of
    ev_departure_success_rate (CityLearn/citylearn/internal/kpi.py): a departure at t is a charger state 1 at t
    and not 1 at t + 1 with a connected EV, a valid target (_normalize_soc_target) and a finite SOC at t, for
    t <= min(t_final, len(states) - 2, len(required) - 1, len(past_connected_evs) - 1).
    """
    from citylearn.internal.kpi import CityLearnKPIService
    power = np.asarray(charger.electricity_consumption[:taken], dtype=np.float64)
    soc, required = np.full(taken, np.nan), np.full(taken, np.nan)
    simulation = charger.charger_simulation
    states = np.asarray(simulation.electric_vehicle_charger_state, dtype=np.float64)
    targets = np.asarray(simulation.electric_vehicle_required_soc_departure, dtype=np.float64)
    past = list(charger.past_connected_evs)
    for t, vehicle in enumerate(past[:taken]):
        if vehicle is None or t >= len(vehicle.battery.soc):
            continue
        soc[t] = float(vehicle.battery.soc[t])
        target = CityLearnKPIService._normalize_soc_target(targets[t]) if t < targets.size else None
        if target is not None:
            required[t] = target
    state = np.full(taken, np.nan)
    state[:min(taken, states.size)] = states[:taken]
    departure = np.zeros(taken)
    limit = min(t_final, states.size - 2, targets.size - 1, len(past) - 1, taken - 1)
    for t in range(limit + 1):
        if states[t] == 1 and states[t + 1] != 1 and past[t] is not None and np.isfinite(soc[t]) \
                and np.isfinite(required[t]):
            departure[t] = 1.0
    return power, state, soc, required, departure


def _step_trace(core, adapter, recorder: _StepTraceRecorder, taken: int, policy_name: str, split_dir: Path,
                campaign_root: Path, seconds_per_step: int):
    from uc3m.application.evaluation.step_trace import EV_CLASS_LABELS, build_step_trace, column_name
    if int(seconds_per_step) != 3600:
        # The trace stores power in kW; with one-hour steps the energy of a step in kWh equals its mean kW.
        raise ValueError(f'{split_dir.name}: {seconds_per_step} s per step; the step trace and its figures assume '
                         'hourly steps (SPEC-018 D-18.6)')
    schema = json.loads((split_dir/'schema.json').read_text(encoding='utf-8'))
    tracker = core.episode_tracker
    first = int(tracker.episode_start_time_step)
    if first != 0:
        # The split's files start at its first hour; the step trace has its start stamp at row 0.
        raise RuntimeError(f'{split_dir.name}: the episode starts at row {first}, not at the start of the split')
    start = _split_record(campaign_root, split_dir.name)['start']
    values: Dict[str, Any] = {}
    static: Dict[str, Any] = {'chargers': {}, 'action_names': {}, 'action_levels': {}, 'bess': {},
                              'reward_terms': {}, 'agents': list(recorder.agents)}
    direct = ev_direct_co2_by_building(core, taken)
    for index, building in enumerate(core.buildings):
        name, agent = building.name, recorder.agents[index]
        declared = schema['buildings'][name]
        storage = building.electrical_storage

        def put(quantity, series, channel=None):
            values[column_name(name, quantity, channel)] = np.asarray(series, dtype=np.float64)[:taken]
        put('net_power', building.net_electricity_consumption[:taken])
        put('bess_soc', storage.soc[:taken])
        put('non_shiftable_load', building.non_shiftable_load[:taken])
        put('pv_generation', -np.asarray(building.solar_generation[:taken], dtype=np.float64))
        put('cooling_electricity', building.cooling_electricity_consumption[:taken])
        put('heating_electricity', building.heating_electricity_consumption[:taken])
        put('dhw_electricity', building.dhw_electricity_consumption[:taken])
        put('non_shiftable_electricity', building.non_shiftable_load_electricity_consumption[:taken])
        put('bess_electricity', building.electrical_storage_electricity_consumption[:taken])
        put('washing_machine_electricity', building.washing_machines_electricity_consumption[:taken])
        put('indoor_temperature', building.indoor_dry_bulb_temperature[:taken])
        put('cooling_set_point', building.indoor_dry_bulb_temperature_cooling_set_point[:taken])
        put('occupant_count', building.occupant_count[:taken])
        put('peak_block', _bill_peak_block(split_dir, name, declared, first, taken))
        put('price', building.pricing.electricity_pricing[:taken])
        put('export_price', building.electricity_export_pricing[:taken])
        put('ev_direct_co2_avoided', direct[name])
        static['bess'][name] = {'capacity_kwh': float(storage.capacity or 0.0),
                                'nominal_power_kw': float(storage.nominal_power or 0.0),
                                'efficiency': float(getattr(storage, 'efficiency', float('nan'))),
                                'initial_soc': float(storage.initial_soc or 0.0)}
        chargers = {}
        for charger in building.electric_vehicle_chargers or []:
            hardware = ((declared.get('chargers') or {}).get(charger.charger_id) or {}).get('hardware') or {}
            vehicle_class = hardware.get('vehicle_class')
            if vehicle_class not in EV_CLASS_LABELS:
                raise ValueError(f'{name}/{charger.charger_id}: vehicle class {vehicle_class!r} is not declared')
            power, state, soc, required, departure = _charger_series(charger, taken,
                                                                      int(max(building.time_step, 0)))
            put('ev_power', power, charger.charger_id)
            put('ev_charger_state', state, charger.charger_id)
            put('ev_soc', soc, charger.charger_id)
            put('ev_required_soc_departure', required, charger.charger_id)
            put('ev_departure', departure, charger.charger_id)
            chargers[charger.charger_id] = {
                'vehicle_class': vehicle_class, 'label': EV_CLASS_LABELS[vehicle_class],
                'max_charging_power_kw': float(charger.max_charging_power or 0.0),
                'max_discharging_power_kw': float(charger.max_discharging_power or 0.0)}
        static['chargers'][name] = chargers
        names = recorder.names[agent]
        static['action_names'][name] = names
        static['action_levels'][name] = {n: [float(v) for v in adapter.action_grid.levels(index, k)]
                                         for k, n in enumerate(names)}
        for k, action in enumerate(names):
            put('action_requested', recorder.requested[agent][:taken, k], action)
            put('action_sent', recorder.sent[agent][:taken, k], action)
            put('action_applied', recorder.applied[agent][:taken, k], action)
        static['reward_terms'][name] = sorted(recorder.terms[agent])
        for term, series in recorder.terms[agent].items():
            put('reward_term', series[:taken], term)
    values[column_name(None, 'carbon_intensity')] = np.asarray(
        core.buildings[0].carbon_intensity.carbon_intensity[:taken], dtype=np.float64)
    values[column_name(None, 'outdoor_temperature')] = np.asarray(
        core.buildings[0].weather.outdoor_dry_bulb_temperature[:taken], dtype=np.float64)
    static['action_grid'] = {'grid_rounding': bool(getattr(adapter, 'action_grid_round', False)),
                             'discrete_action_mode': getattr(adapter, 'discrete_action_mode', None)}
    return build_step_trace(policy_name, split_dir.name, start, seconds_per_step,
                            [b.name for b in core.buildings], values, static)


def ev_direct_co2_by_building(core, taken: int) -> Dict[str, List[float]]:
    """kg CO2 per step the EVs of each building avoid (SPEC-016 D-V6-97: served trip kWh x the class's tailpipe
    kg/kWh, the factors the reward uses); the direct CO2 credit of the carbon credits (owner, 2026-12-08)."""
    factors = getattr(getattr(core, 'reward_function', None), '_ev_direct', None) or []
    out = {}
    for building, by_class in zip(core.buildings, list(factors) + [None]*len(core.buildings)):
        avoided = [0.0]*taken
        served = getattr(building, '_ev_served_trip_kwh_by_class', None) or {}
        for kind, kg_per_kwh in (by_class or {}).items():
            kwh = served.get(kind)
            if kwh is not None:
                for t in range(min(taken, len(kwh))):
                    avoided[t] += float(kwh[t])*float(kg_per_kwh)
        out[building.name] = avoided
    return out


def run_frozen_episode(split_dir: Path, policy, campaign_root: Path, *, steps: Optional[int] = None,
                       seed: Optional[int] = None, scenario: Optional[str] = None,
                       manifest_path: Optional[Path] = None, scenario_catalog: Optional[Path] = None,
                       record_step_trace: bool = True) -> FrozenRun:
    """Run one frozen episode of ``policy`` on a split; ``steps`` actions (default: the whole split).

    ``record_step_trace`` (default) also returns the per-step trace of SPEC-018 D-18.6 in
    ``FrozenRun.step_trace``; it only reads the environment, so the KPIs are the same without it.
    """
    split_dir, campaign_root = Path(split_dir), Path(campaign_root)
    if split_dir.name == 'test_2025':
        from uc3m.application.evaluation.test_access import verify_test_unlock
        from uc3m.application.training.integrity import verify_campaign_inputs
        from uc3m.application.dataset.provenance import contained_path
        if manifest_path is None:
            raise PermissionError('test split requires an explicit frozen campaign manifest')
        verify_test_unlock(manifest_path)
        integrity = verify_campaign_inputs(manifest_path, REPO_ROOT)
        manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
        recorded = contained_path(REPO_ROOT, manifest['inputs']['split_manifest']['path']).parent
        if not integrity.accepted or recorded != campaign_root.resolve():
            raise PermissionError('test dataset differs from the frozen campaign inputs')
    from uc3m.application.training.integrity import verify_split_input
    split_sha256 = verify_split_input(campaign_root, split_dir)  # before any environment is built
    rows =int(_split_record(campaign_root, split_dir.name)['rows'])
    horizon = rows if steps is None else steps
    if type(horizon) is not int or not 0 < horizon <= rows:
        raise ValueError(f'{split_dir.name}: steps must be an integer in [1, {rows}], got {horizon}')
    scenario = policy.resolve_scenario(scenario)
    catalog = scenario_catalog or getattr(policy, 'scenario_catalog_path', None)
    if scenario is not None and catalog is None:
        # CityLearn would apply its legacy composite tariff instead of the declared policy.
        raise ValueError(f'{policy.name}: scenario {scenario} requires its scenario catalog')
    normalizer = campaign_root/'normalizer.json'
    spec = load_normalizer(normalizer)
    common = _common()
    from uc3m.adapters.algorithms.native_entrypoint import attempt_isolation
    import torch
    with tempfile.TemporaryDirectory(prefix='frozen_eval_') as scratch, \
            attempt_isolation(common, Path(scratch)), frozen_observation_limits(spec), \
            _scenario_catalog_context(catalog), recorded_tariff(catalog, scenario), \
            _optimizer_step_counter() as optimizer_steps:
        policy.build_env(common, split_dir/'schema.json', scenario, seed, horizon)
        core = _citylearn_env(policy.adapter)
        observations = policy.reset(seed)
        tracker = core.episode_tracker
        if tracker.episode_start_time_step != tracker.simulation_start_time_step:
            raise RuntimeError(f'{policy.name}: the episode does not start at the beginning of {split_dir.name}')
        initial = sum(_storage_kwh(b) for b in core.buildings)
        before = policy.parameter_hash()
        grad_seen, taken = False, 0
        terms = _RewardTermLedger(core)
        recorder = _StepTraceRecorder(policy.adapter, core, horizon, policy) if record_step_trace else None
        while taken < horizon:
            actions = policy.act(observations, deterministic=True)
            grad_seen = grad_seen or bool(getattr(policy, 'grad_enabled_during_act', False))
            observations, done = policy.step(actions)
            rows = terms.record()
            if recorder is not None:
                recorder.record(taken, rows)
            taken += 1
            if done:
                break
        after = policy.parameter_hash()
        trace, connection, throughput = _physical_trace(core, taken, campaign_root, split_dir.name)
        step_trace = (_step_trace(core, policy.adapter, recorder, taken, policy.name, split_dir, campaign_root,
                                  trace.seconds_per_step) if recorder is not None else None)
        final = sum(_storage_kwh(b, taken - 1) for b in core.buildings)
        from citylearn.v3.objectives import evaluate_objectives
        citylearn_v3_report = evaluate_objectives(core)
        updates = int(optimizer_steps[0])
        out_of_range = _out_of_range_record(policy.adapter)
    contract = {**policy.contract(), 'split': split_dir.name, 'split_sha256': split_sha256, 'scenario': scenario, 'seed': seed,
                'episode_time_steps': horizon, 'normalizer_sha256': _sha256_file(normalizer),
                'parameter_hash_before': before, 'parameter_hash_after': after,
                'grad_enabled_during_act': grad_seen, 'torch_grad_enabled_after': torch.is_grad_enabled(),
                'trace_record_interval': 0, 'observation_out_of_range': out_of_range}
    return FrozenRun(policy.name, split_dir.name, trace, taken, updates, connection, initial, final, throughput,
                     contract, citylearn_v3_report, terms.summary(), step_trace)


# --- native policies ------------------------------------------------------------------------------

def _relative_path(text: str) -> Path:
    return Path(str(text).replace('\\', '/'))


def _module_hash(modules: Sequence) -> str:
    digest = hashlib.sha256()
    for label, module in modules:
        for key, tensor in sorted(module.state_dict().items()):
            digest.update(f'{label}.{key}'.encode('utf-8'))
            digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def _training_agents(native_arguments: Sequence[str]) -> int:
    from uc3m.adapters.algorithms.native_entrypoint import _option
    schema_path = _option(list(native_arguments), '--schema-path')
    if not schema_path or not Path(schema_path).is_file():
        raise FrozenPolicyRejected(f'training schema of the attempt is not available: {schema_path}')
    schema = json.loads(Path(schema_path).read_text(encoding='utf-8'))
    return sum(1 for b in schema['buildings'].values() if b.get('include', True))


def _trainer_arguments(algorithm: str, native_arguments: Sequence[str]):
    """The trainer's own parse_args over the recorded native arguments."""
    from uc3m.adapters.algorithms.native_entrypoint import TRAINERS
    _common()  # puts CityLearn/scripts on sys.path
    trainer = importlib.import_module(Path(TRAINERS[algorithm]).stem)
    saved = sys.argv
    sys.argv = [str(trainer.__file__)] + list(native_arguments)
    try:
        return trainer.parse_args()
    except SystemExit as exc:
        raise FrozenPolicyRejected(f'{algorithm}: recorded native arguments do not parse: {exc}') from exc
    finally:
        sys.argv = saved


@contextlib.contextmanager
def _backend_import_scope(path: Path, top_level_names: Sequence[str], drop_uc3m_paths: bool = False):
    """Import a backend whose packages have generic top-level names, then restore sys.path/modules."""
    names = set(top_level_names)
    saved_path = list(sys.path)
    saved = {k: sys.modules.pop(k) for k in list(sys.modules) if k.split('.')[0] in names}
    if drop_uc3m_paths:
        sys.path[:] = [p for p in sys.path if not p.replace('\\', '/').rstrip('/').endswith('/uc3m')]
    sys.path.insert(0, str(path))
    try:
        yield
    finally:
        for key in [k for k in sys.modules if k.split('.')[0] in names]:
            sys.modules.pop(key)
        sys.modules.update(saved)
        sys.path[:] = saved_path


class NativeFrozenPolicy(FrozenController):
    """A verified fresh native policy; subclasses rebuild the backend's own networks."""
    env_class = ''
    discrete = False

    def __init__(self, algorithm, attempt_root, evidence, files, args, results, job_dir, common):
        super().__init__()
        self.name = self.algorithm = algorithm
        self.attempt_root = Path(attempt_root)
        self.evidence = evidence
        self.checkpoint_files = tuple(files)
        self.native_arguments = list(evidence['native_arguments'])
        self.args = args
        self.results = results
        self.hyperparameters = dict(results.get('hyperparameters') or {})
        self.job_dir = Path(job_dir)
        self.scenario = args.scenario
        self.common = common
        self.agents: List[str] = []
        self.backend: Dict[str, Any] = {}
        self._built = False
        self.grad_enabled_during_act = False

    def resolve_scenario(self, requested):
        if requested is not None and requested != self.scenario:
            raise ValueError(f'{self.algorithm} was trained in scenario {self.scenario}, not {requested}')
        return self.scenario

    def _env_kwargs(self, schema_path, seed, episode_time_steps):
        kwargs = dict(schema_path=str(schema_path), scenario=self.scenario, seed=seed,
                      episode_time_steps=episode_time_steps, algorithm=self.algorithm, live_progress_path=None,
                      trace_record_interval=0, trace_detail=self.args.trace_detail,
                      normalize_observations=self.args.normalize_observations)
        if self.discrete:
            kwargs.update(action_bins=self.args.action_bins, discrete_action_mode=self.args.discrete_action_mode)
        else:   # SPEC-015 D-M3-10: the same rounding to the common grid the policy was trained with
            kwargs.update(action_grid=int(getattr(self.args, 'action_grid_levels', 0) or 0))
        return kwargs

    def build_env(self, common, schema_path, scenario, seed, episode_time_steps):
        self.env = getattr(common, self.env_class)(**self._env_kwargs(schema_path, seed, episode_time_steps))
        self.adapter = self.env.adapter
        signature = self._signature()
        if not self._built:
            self.agents = list(self.adapter.agents)
            self._build_networks()
            self._built, self._built_signature = True, signature
        elif signature != self._built_signature:
            raise FrozenPolicyRejected(f'{self.algorithm}: split spaces {signature} differ from the policy '
                                       f'{self._built_signature}')
        return self.env

    def _signature(self):
        a = self.adapter
        return (tuple(a.agents), int(a.max_observation_dim), int(a.max_action_dim), int(a.n_discrete_actions),
                int(a.state_dim))

    def _no_grad_act(self, function):
        import torch
        with torch.no_grad():
            self.grad_enabled_during_act = torch.is_grad_enabled()
            return function()

    def _record(self, observations, actions):
        self.history.append({'observations': np.array(observations, dtype=np.float32, copy=True),
                             'actions': np.array(actions, copy=True)})

    def contract(self):
        payload = super().contract()
        if self.discrete and self.adapter.discrete_action_mode == 'grid':   # D-M3-9: the grid, not a table
            payload['discrete_action_table'] = None
            payload['discrete_action_metadata'] = dict(self.adapter.discrete_action_metadata)
            payload['grid_action_map'] = self.adapter.grid_action_map()
        elif self.discrete:
            payload['discrete_action_table'] = np.asarray(self.adapter.discrete_action_table).tolist()
            payload['discrete_action_metadata'] = dict(self.adapter.discrete_action_metadata)
        payload.update({
            'backend_env_class': self.env_class,
            'network_classes': {k: f'{v.__module__}.{v.__qualname__}' for k, v in self.backend.items()},
            'checkpoint_files': [str(Path(p).relative_to(self.attempt_root)) for p in self.checkpoint_files],
            'checkpoint_bundle_hash': self.evidence['checkpoint_bundle_hash'],
            'campaign_id': self.evidence.get('campaign_id'), 'attempt_id': self.evidence.get('attempt_id'),
            'native_arguments': self.native_arguments,
            'hyperparameter_source': ['trainer parse_args(learning_evidence.native_arguments)',
                                      'data/results.json hyperparameters'],
            'device': 'cpu'})
        return payload


class HappoFrozenPolicy(NativeFrozenPolicy):
    env_class = 'CityLearnHARLEnv'

    def _build_networks(self):
        import torch
        self.common.add_external_path('HARL')
        from harl.algorithms.actors import ALGO_REGISTRY
        from harl.models.policy_models.stochastic_policy import StochasticPolicy
        from harl.utils.configs_tools import get_defaults_yaml_args
        algo_args, _ = get_defaults_yaml_args('happo', 'gym')
        model, algo = dict(algo_args['model']), dict(algo_args['algo'])
        for section in (model, algo):
            for key in section:
                if key in self.hyperparameters:
                    section[key] = self.hyperparameters[key]
        directory = Path(self.checkpoint_files[0]).parent
        config_file = directory.parent/'config.json'  # HARL's save_config of this run
        if config_file.is_file():
            saved = json.loads(config_file.read_text(encoding='utf-8'))['algo_args']
            for name, section in (('model', model), ('algo', algo)):
                differing = sorted(k for k, v in saved.get(name, {}).items()
                                   if k in section and k not in _HARL_OPTIMIZER_KEYS and section[k] != v)
                if differing:
                    raise FrozenPolicyRejected(f'HAPPO {name} args {differing} differ from {config_file}')
        if algo.get('share_param'):
            raise FrozenPolicyRejected('HAPPO with shared parameters is not the trained configuration')
        self.model_args = {**model, **algo}
        self.backend = {'StochasticPolicy': StochasticPolicy, 'HAPPO': ALGO_REGISTRY['happo']}
        self.observation_spaces = list(self.env.observation_space)
        self.action_spaces = list(self.env.action_space)
        if len(self.observation_spaces) != len(self.agents):
            raise FrozenPolicyRejected('HAPPO observation spaces do not match the agents')
        self.actors = []
        for index in range(len(self.agents)):
            actor = ALGO_REGISTRY['happo'](self.model_args, self.observation_spaces[index], self.action_spaces[index],
                                           device=torch.device('cpu'))
            path = directory/f'actor_agent{index}.pt'
            actor.actor.load_state_dict(torch.load(str(path), map_location='cpu'))
            actor.prep_rollout()
            self.actors.append(actor)
        self.recurrent = bool(model.get('use_recurrent_policy') or model.get('use_naive_recurrent_policy'))
        self._rnn_shape = (1, len(self.agents), int(model['recurrent_n']), int(model['hidden_sizes'][-1]))

    def reset(self, seed):
        if seed is not None:
            self.env.seed(seed)
        observations, _, _ = self.env.reset()
        self._rnn = np.zeros(self._rnn_shape, dtype=np.float32)
        self._masks = np.ones((1, len(self.agents), 1), dtype=np.float32)
        self.history = []
        return observations

    def act(self, observations, deterministic: bool = True):
        obs = np.asarray(observations, dtype=np.float32)[None]

        def compute():
            actions = []
            for index, actor in enumerate(self.actors):
                action, state = actor.act(obs[:, index], self._rnn[:, index], self._masks[:, index], None,
                                          deterministic=deterministic)
                self._rnn[:, index] = state.cpu().numpy()
                actions.append(action.cpu().numpy()[0])
            return np.asarray(actions)
        actions = self._no_grad_act(compute)
        self._record(observations, actions)
        return actions

    def step(self, actions):
        observations, _, _, dones, _, _ = self.env.step(actions)
        return observations, all(dones)

    def recurrent_state_is_initial(self):
        return not np.any(self._rnn)

    def recurrent_state_nonzero(self):
        return bool(np.any(self._rnn))

    def parameter_hash(self):
        return _module_hash([(f'actor_agent{i}', a.actor) for i, a in enumerate(self.actors)])

    def contract(self):
        return {**super().contract(), 'actor_files': [f'actor_agent{i}.pt' for i in range(len(self.agents))],
                'action_selection': 'HARL actor.act(deterministic=True)', 'masks': 'ones'}


def require_trained_action_map(hyperparameters, adapter):
    """D03: a discrete policy is evaluated only with the action map it was trained with.

    An attempt trained before the per-building masks has no map; one trained on other equipment
    has a different map. Both are rejected instead of being evaluated under a mask they never saw.
    """
    trained = hyperparameters.get('discrete_action_map')
    if not trained:
        raise FrozenPolicyRejected('trained action map missing: the attempt predates the D03 masks')
    if json.loads(json.dumps(trained)) != json.loads(json.dumps(adapter.discrete_action_map())):
        raise FrozenPolicyRejected('trained action map differs from the equipment of the evaluation env')


class Matd3FrozenPolicy(NativeFrozenPolicy):
    env_class = 'CityLearnOffPolicyVecEnv'

    def _build_networks(self):
        import torch
        common = self.common
        common.install_noop_wandb()
        common.add_external_path('off-policy')
        from offpolicy.config import get_config
        from offpolicy.utils.util import get_cent_act_dim, get_dim_from_space
        from offpolicy.algorithms.matd3.algorithm.MATD3Policy import MATD3Policy
        from offpolicy.algorithms.matd3.algorithm.actor_critic import MATD3_Actor
        args = get_config().parse_args([])
        args.algorithm_name, args.env_name = 'matd3', 'CityLearnV3'
        args.scenario_name, args.seed = self.scenario, self.args.seed
        args.hidden_size = self.args.hidden_size
        for key, value in self.hyperparameters.items():
            if hasattr(args, key) and not isinstance(value, (dict, list)):
                setattr(args, key, value)
        args.cuda, args.use_wandb, args.use_eval = False, False, False
        env = self.env
        policy_info = {f'policy_{i}': {'cent_obs_dim': get_dim_from_space(env.share_observation_space[i]),
                                       'cent_act_dim': get_cent_act_dim(env.action_space),
                                       'obs_space': env.observation_space[i],
                                       'share_obs_space': env.share_observation_space[i],
                                       'act_space': env.action_space[i]} for i in range(env.num_agents)}
        model_dir = common.find_offpolicy_model_dir(self.job_dir/'checkpoints')
        if model_dir is None:
            raise FrozenPolicyRejected('MATD3: no off-policy model directory in the attempt')
        expected = {(Path(model_dir)/f'policy_{i}'/name).resolve() for i in range(env.num_agents)
                    for name in ('actor.pt', 'critic.pt')}
        if expected != {Path(p).resolve() for p in self.checkpoint_files}:
            raise FrozenPolicyRejected('MATD3: the trainer model directory disagrees with the verified files')
        config = {'args': args, 'device': torch.device('cpu'), 'policy_info': policy_info,
                  'num_agents': env.num_agents, 'use_same_share_obs': True}
        # The off-policy runner pairs agent i with sorted(policy_ids)[i]; the same pairing is kept.
        self.policy_ids = sorted(policy_info)
        self.policies = {}
        for policy_id in self.policy_ids:
            policy = MATD3Policy(config, policy_info[policy_id], train=False)
            policy.actor.load_state_dict(torch.load(str(Path(model_dir)/policy_id/'actor.pt'), map_location='cpu'))
            policy.critic.load_state_dict(torch.load(str(Path(model_dir)/policy_id/'critic.pt'), map_location='cpu'))
            policy.actor.eval()
            self.policies[policy_id] = policy
        self.backend_args = args
        self.model_dir = str(model_dir)
        self.backend = {'MATD3_Actor': MATD3_Actor, 'MATD3Policy': MATD3Policy}
        self.observation_dims_by_policy = {p: get_dim_from_space(policy_info[p]['obs_space']) for p in policy_info}
        self.action_dims_by_policy = {p: get_dim_from_space(policy_info[p]['act_space']) for p in policy_info}

    def reset(self, seed):
        if seed is not None:
            self.env.adapter.seed(seed)
        observations = self.env.reset()[0]
        self.history = []
        return observations

    def act(self, observations, deterministic: bool = True):
        if not deterministic:
            raise ValueError('frozen MATD3 evaluation uses no exploration noise')
        obs = np.asarray(observations, dtype=np.float32)

        def compute():
            actions = []
            for agent_id, policy_id in enumerate(self.policy_ids):
                action, _ = self.policies[policy_id].get_actions(obs[agent_id][None], explore=False)
                actions.append(np.asarray(action.cpu().numpy() if hasattr(action, 'cpu') else action)[0])
            return np.asarray(actions)
        actions = self._no_grad_act(compute)
        self._record(observations, actions)
        return actions

    def step(self, actions):
        observations, _, dones, _ = self.env.step([list(actions)])
        return observations[0], bool(np.all(dones[0]))

    def parameter_hash(self):
        return _module_hash([(f'{p}.actor', self.policies[p].actor) for p in self.policy_ids])

    def contract(self):
        return {**super().contract(),
                'agent_policy_map': {agent: pid for agent, pid in zip(self.agents, self.policy_ids)},
                'action_selection': 'MATD3Policy.get_actions(explore=False): actor output, no Gaussian noise'}


MAAC_TOP_LEVEL = ('utils', 'algorithms')


class MaacFrozenPolicy(NativeFrozenPolicy):
    env_class = 'CityLearnMAACVecEnv'
    discrete = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if len(self.checkpoint_files) != 1:
            raise FrozenPolicyRejected('MAAC bundle must be exactly one saved model')
        with _backend_import_scope(self.common.EXTERNAL_ROOT/'MAAC', MAAC_TOP_LEVEL, drop_uc3m_paths=True):
            from algorithms.attention_sac import AttentionSAC
            from utils.policies import DiscretePolicy
            self.model = AttentionSAC.init_from_save(str(self.checkpoint_files[0]), load_critic=True)
        self.backend = {'AttentionSAC': AttentionSAC, 'DiscretePolicy': DiscretePolicy}
        init, hyper = self.model.init_dict, self.hyperparameters
        expected = {'pol_hidden_dim': hyper.get('hidden_size'), 'critic_hidden_dim': hyper.get('hidden_size'),
                    'attend_heads': hyper.get('attend_heads'), 'gamma': hyper.get('gamma'), 'tau': hyper.get('tau'),
                    'reward_scale': hyper.get('reward_scale'), 'pi_lr': hyper.get('pi_lr'), 'q_lr': hyper.get('q_lr')}
        differing = sorted(k for k, v in expected.items() if init.get(k) != v)
        if differing:
            raise FrozenPolicyRejected(f'MAAC saved init_dict differs from the trainer results in {differing}')
        self.model.prep_rollouts(device='cpu')

    def _build_networks(self):
        sizes = [(int(p['num_in_pol']), int(p['num_out_pol'])) for p in self.model.init_dict['agent_init_params']]
        # D03: each MAAC agent has the actions of its real equipment only.
        if self.adapter.discrete_action_mode == 'grid':   # D-M3-9: one branch of levels per real equipment
            from citylearn.v3.action_grid import LEVELS
            expected = [(int(self.adapter.max_observation_dim), k*LEVELS) for k in self.adapter.action_grid.branches]
        else:
            expected = [(int(self.adapter.max_observation_dim), len(self.adapter.discrete_action_rows_by_agent[agent]))
                        for agent in self.adapter.agents]
        if sizes != expected:
            raise FrozenPolicyRejected(f'MAAC agent sizes {sizes[:1]}x{len(sizes)} differ from the env {expected[:1]}'
                                       f'x{len(expected)}')
        require_trained_action_map(self.hyperparameters, self.adapter)

    def reset(self, seed):
        if seed is not None:
            self.env.adapter.seed(seed)
        observations = self.env.reset()
        self.history = []
        return observations

    def act(self, observations, deterministic: bool = True):
        import torch
        obs = np.asarray(observations, dtype=np.float32)

        def compute():
            torch_obs = [torch.Tensor(np.vstack(obs[:, i])) for i in range(self.model.nagents)]
            return [a.data.cpu().numpy() for a in self.model.step(torch_obs, explore=not deterministic)]
        agent_actions = self._no_grad_act(compute)
        # D03: agents have action spaces of their own size; the history records each agent's row of
        # the shared table (the equipment it moved), which is uniform across agents.
        if self.env.adapter.discrete_action_mode == 'grid':   # D-M3-9: level of every equipment of every agent
            self._record(obs[0], [self.env.grid_indices(i, a[0]).tolist() for i, a in enumerate(agent_actions)])
        else:
            self._record(obs[0], np.asarray([self.env.global_discrete_index(i, a[0])
                                             for i, a in enumerate(agent_actions)]))
        return [[a[i] for a in agent_actions] for i in range(self.env.num_envs)]

    def step(self, actions):
        observations, _, dones, _ = self.env.step(actions)
        return observations, bool(np.all(dones[0]))

    def parameter_hash(self):
        return _module_hash([(f'agent{i}.policy', a.policy) for i, a in enumerate(self.model.agents)]
                            + [('critic', self.model.critic)])

    def contract(self):
        return {**super().contract(),
                'action_selection': 'AttentionSAC.step(explore=False): one-hot argmax of each DiscretePolicy'}


NATIVE_POLICIES = {'HAPPO': HappoFrozenPolicy, 'MATD3': Matd3FrozenPolicy, 'MAAC': MaacFrozenPolicy}


def load_native_policy(algorithm: str, attempt_root: Path) -> NativeFrozenPolicy:
    """Load a verified checkpoint of this campaign; there is no fallback policy.

    FileNotFoundError: no attempt/evidence; FrozenPolicyRejected (PermissionError): unverified
    learning, another algorithm, incomplete bundle, bundle hash mismatch or inconsistent hyperparameters.
    """
    if algorithm not in NATIVE_POLICIES:
        raise ValueError(f'no native policy loader for {algorithm!r}; random or placeholder policies are refused')
    if not Path(attempt_root).is_dir():
        raise FileNotFoundError(f'no native attempt at {attempt_root}')
    from uc3m.application.training.attempt_trust import read_trusted_attempt
    from uc3m.application.training.integrity import verify_campaign_inputs
    context = read_trusted_attempt(attempt_root, algorithm=algorithm)
    integrity = verify_campaign_inputs(context.manifest_path, REPO_ROOT)
    if not integrity.accepted:
        raise FrozenPolicyRejected(f'campaign inputs changed: {integrity.reasons}')
    attempt_root = Path(attempt_root).resolve()
    native = attempt_root/'native'
    evidence_file = attempt_root/'learning_evidence.json'
    if not native.is_dir() or not evidence_file.is_file():
        raise FileNotFoundError(f'no verified native model in {attempt_root}')
    evidence = context.evidence
    if evidence.get('verified') is not True:
        raise FrozenPolicyRejected(f'{attempt_root}: learning not verified; the policy is not loadable')
    if evidence.get('algorithm') != algorithm:
        raise FrozenPolicyRejected(f'{attempt_root}: evidence is for {evidence.get("algorithm")}, not {algorithm}')
    files = [(attempt_root/_relative_path(p)).resolve() for p in evidence.get('checkpoint_files') or []]
    missing = [str(p) for p in files if not p.is_file()]
    if not files or missing:
        raise FrozenPolicyRejected(f'{algorithm}: checkpoint bundle incomplete; missing {missing or "all files"}')
    if any(attempt_root not in p.parents for p in files):
        raise FrozenPolicyRejected(f'{algorithm}: checkpoint files outside the attempt')
    from uc3m.adapters.algorithms.native_entrypoint import _bundle_hash, job_directory
    recorded = evidence.get('checkpoint_bundle_hash')
    if not recorded or _bundle_hash(files) != recorded:
        raise FrozenPolicyRejected(f'{algorithm}: checkpoint bundle hash differs from learning_evidence.json')
    native_arguments = list(evidence.get('native_arguments') or [])
    from uc3m.adapters.algorithms.evidence import checkpoint_bundle
    complete = checkpoint_bundle(native, algorithm, _training_agents(native_arguments))
    if {Path(p).resolve() for p in complete} != set(files):
        raise FrozenPolicyRejected(f'{algorithm}: checkpoint bundle incomplete or not the one the trainer selects')
    args = _trainer_arguments(algorithm, native_arguments)
    job = job_directory(native, native_arguments)
    common = _common()
    results = common.read_job_results_json(job)
    if not results or not results.get('hyperparameters'):
        raise FrozenPolicyRejected(f'{algorithm}: data/results.json with hyperparameters missing in {job}')
    if str(results.get('algorithm', algorithm)).upper() != algorithm:
        raise FrozenPolicyRejected(f'{algorithm}: results.json is for {results.get("algorithm")}')
    check_action_semantics(results, algorithm)   # SPEC-015 D-M3-44
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.configuration import load_scenario_catalog
    from uc3m.application.training.fresh_campaign import catalog_sha256
    import yaml
    derived = 'derived_scenario_catalog' in context.resolved.get('requires', [])
    base = context.manifest_path.parent if derived else REPO_ROOT
    catalog = contained_path(base, context.resolved['scenario_catalog'])
    definition = yaml.safe_load(catalog.read_text(encoding='utf-8'))
    contained_path(catalog.parent, definition['objective_policies_file'])  # before following the reference
    if catalog_sha256(catalog) != context.resolved['scenario_catalog_sha256']:
        raise FrozenPolicyRejected('resolved reward catalog changed')
    loaded_weights = load_scenario_catalog(catalog)[context.resolved['scenario']].objective_policy.weights
    from uc3m.domain.objectives import CANONICAL_AXES
    if any(abs(float(loaded_weights[a])-v) > 1e-12 for a, v in zip(CANONICAL_AXES, context.resolved['weights'])):
        raise FrozenPolicyRejected('resolved reward weights differ from the native attempt')
    policy = NATIVE_POLICIES[algorithm](algorithm, attempt_root, evidence, files, args, results, job, common)
    policy.scenario_catalog_path = catalog
    return policy
