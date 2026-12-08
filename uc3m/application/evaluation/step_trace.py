"""Per-step trace of a frozen evaluation (owner decision 2026-12-04; D-18.6 of SPEC-018, provisional).

Each frozen evaluation keeps, beside kpi_report.json, the step trace of its three candidates (the evaluated
policy, the RBC baseline and the no-control reference ``no_storage_reference``):

    <attempt_root>/evaluation/<split>/step_trace_<candidate>.npz          one float32 array per column, compressed
    <attempt_root>/evaluation/<split>/step_trace_<candidate>.schema.json  columns, units, static metadata
    evaluation_manifest.json["step_traces"][role] = {candidate, file, sha256, schema_file, schema_sha256, ...}

Only the stages of ``evaluation.step_trace_stages`` keep the trace (coordination decision 2026-12-04: by default
confirm and sensitivity, the evaluations of the final figures). The list is read from the frozen configuration of
the campaign (``inputs.config`` of campaign_manifest.json, its sha256 checked; ``campaign_trace_stages``), and from
configs/experiments/iquitos.yaml of the repository only as a declared fallback for a manifest that records none.
An explicit list must name stages of the campaign (``validate_trace_stages(..., campaign_stages=...)``); an absent
or empty ``evaluation`` section means the default, restricted to the stages of the campaign
(``resolve_trace_stages``). An attempt of no known stage keeps the trace. The evaluations of the other known stages
write no trace and record ``"step_traces": "not_recorded_for_stage"``.

Size (an estimate still to be measured on the campaign): ~720 B per step compressed was measured on real no-control
runs of 168 and 720 steps (~6.6 MB per candidate, ~20 MB per evaluation of a full split). With confirm and
sensitivity (~270 evaluations) that gives at least ~5.4 GB; policies that move the BESS and the EV sockets every hour
compress worse, so ~7-9 GB is the expected range in Drive.

The trace is read-only evidence for figures: no KPI is computed from it (the KPIs come from the PhysicalTrace of
kpi_contract), and recording it never changes the simulation. ``read_step_trace`` verifies both sha256 against the
manifest before loading; a missing trace raises StepTraceMissing and a altered one StepTraceCorrupt.

The second half of the module reduces verified traces of a campaign stage to the figure data of the tutorial
(section 8.6). It only selects, averages and counts recorded values; every rule is declared in ``FIGURE_RULES``.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

STEP_TRACE_VERSION = 3   # 3: export_price per building (SPEC-016 D-V6-69 / SPEC-018 D-18.9)
NOT_RECORDED = 'not_recorded_for_stage'
DEFAULT_STEP_TRACE_STAGES = ('confirm', 'sensitivity')
REPO = Path(__file__).resolve().parents[3]
EXPERIMENT_CONFIG = REPO/'configs/experiments/iquitos.yaml'   # declared fallback only (campaign_trace_stages)
DECISION = 'SPEC-018 D-18.6 (owner decision 2026-12-04)'
ROLES = ('control', 'baseline', 'no_control')
_CANDIDATE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_\-]*$')

# Vehicle classes of the schema (hardware.vehicle_class) and their Spanish label in the figures.
EV_CLASS_LABELS = {'moto': 'moto', 'mototaxi': 'mototaxi', 'pickup': 'camioneta'}

# quantity -> (unit, description). Building quantities take the building; channel quantities also a channel
# (charger id, action name or reward term).
BUILDING_QUANTITIES = {
    'net_power': ('kW', 'net electricity consumption of the building (import > 0, export < 0)'),
    'bess_soc': ('1', 'state of charge of the BESS at the end of the step (fraction of capacity)'),
    'non_shiftable_load': ('kW', 'non-shiftable load'),
    'pv_generation': ('kW', 'PV generation (CityLearn solar_generation with its sign flipped, >= 0)'),
    'cooling_electricity': ('kW', 'electricity consumption of the air conditioning'),
    # Audit 2026-12-05 (D-18.17, FR-017.6): every term of CityLearn's net consumption, so C5 closes the balance and
    # splits the controlled load from the uncontrolled one (Building.update_variables sums exactly these).
    'heating_electricity': ('kW', 'electricity consumption of the heating device (0 where the building has none)'),
    'dhw_electricity': ('kW', 'electricity consumption of the domestic hot water device'),
    'non_shiftable_electricity': ('kW', 'electricity consumption of the non-shiftable load device'),
    'bess_electricity': ('kW', 'grid-side electricity of the BESS: charge > 0, discharge < 0 (efficiency included)'),
    'washing_machine_electricity': ('kW', 'electricity consumption of the washing machines (0 where none)'),
    'indoor_temperature': ('degC', 'indoor dry-bulb temperature'),
    'cooling_set_point': ('degC', 'indoor dry-bulb cooling set point'),
    'occupant_count': ('people', 'occupant count of the building'),
    'peak_block': ('1', 'bill tariff peak block flag of the step (bill_tariff peak_block)'),
    'price': ('USD/kWh', 'electricity price used by the simulator'),
    'export_price': ('USD/kWh', 'export price of the step: the credit of an exported kWh '
                                '(Building.electricity_export_pricing, citylearn.v3.export_tariff)'),
    # owner, 2026-12-08: the carbon credits add the direct CO2 the EVs avoid to the indirect CO2 the PV avoids
    'ev_direct_co2_avoided': ('kgCO2', 'direct CO2 the EVs of the building avoid in the step: served trip kWh x the '
                                       "tailpipe kg/kWh of their class (SPEC-016 D-V6-97)"),
    # Hourly steps only (seconds_per_step == 3600): the energy of a step in kWh equals its mean power in kW.
}
CHANNEL_QUANTITIES = {
    'ev_power': ('kW', 'charger electricity consumption: G2V > 0, V2G < 0'),
    'ev_soc': ('1', 'state of charge of the connected EV at the end of the step; NaN without a connected EV'),
    'ev_required_soc_departure': ('1', 'required SOC at departure of the connected EV as the KPI reads it '
                                       '(CityLearnKPIService._normalize_soc_target); NaN without one'),
    'ev_charger_state': ('state', 'electric_vehicle_charger_state of the socket (1: an EV is connected)'),
    'ev_departure': ('1', 'departure flag of ev_departure_success_rate: charger state 1 at t and not 1 at t + 1 '
                          '(CityLearnKPIService._compute_ev_metrics)'),
    'action_requested': ('action', 'action requested in the CityLearn action-space units before the D-M3-7 grid: '
                                   'the policy output mapped to the channel bounds, or the RBC action as asked'),
    'action_sent': ('action', 'action sent to CityLearnDecPOMDPEnv.step, read from the adapter '
                              '(_last_sent_actions: after the grid rounding of HAPPO and MATD3)'),
    'action_applied': ('1', 'action the building applied after the SOC, charger, nominal-power and thermostat '
                            'limits, as a fraction of the equipment power in [-1, 1] '
                            '(CityLearnDecPOMDPEnv.applied_actions; NaN for an equipment without scale)'),
    'reward_term': ('reward', 'per-step contribution of the reward term of the building agent '
                              '(decompose_citylearn_v3_breakdown, reconciled with the returned reward)'),
}
DISTRICT_QUANTITIES = {
    'carbon_intensity': ('kgCO2/kWh', 'carbon intensity of the district'),
    'outdoor_temperature': ('degC', 'outdoor dry-bulb temperature of the weather file of the first building'),
}


class StepTraceMissing(FileNotFoundError):
    """The evaluation holds no step trace of the candidate."""


class StepTraceCorrupt(ValueError):
    """A step trace file does not match its recorded sha256 or its schema."""


def domain_stages() -> Tuple[str, ...]:
    """Every stage the domain knows (uc3m.domain.campaigns.STAGES); a campaign may hold only some of them."""
    from uc3m.domain.campaigns import STAGES
    return tuple(STAGES)


def _campaign_stage_list(campaign: Optional[Iterable[str]]) -> Tuple[str, ...]:
    """The stages of one campaign (all known domain stages), or every domain stage when none is given."""
    known = domain_stages()
    if campaign is None:
        return known
    listed = tuple(campaign)
    unknown = [s for s in listed if s not in known]
    if unknown:
        raise ValueError(f'campaign stages {unknown} are unknown stages; the domain stages are {list(known)}')
    return listed


def validate_trace_stages(stages, source: str = 'evaluation.step_trace_stages', *,
                          campaign_stages: Optional[Iterable[str]] = None) -> Tuple[str, ...]:
    """A non-empty list of distinct stages of the campaign; a misspelt name never switches the trace off.

    ``campaign_stages``: the stages of the campaign (the keys of its ``stages``); without it, every known domain
    stage (uc3m.domain.campaigns.STAGES) is accepted (SPEC-018 D-18.6, audit L-1).
    """
    known = domain_stages()
    allowed = _campaign_stage_list(campaign_stages)
    if isinstance(stages, (str, bytes)) or not isinstance(stages, (list, tuple)):
        raise ValueError(f'{source} must be a list of stage names, got {stages!r}')
    if not stages:
        raise ValueError(f'{source} is empty: at least one stage keeps the step trace (SPEC-018 D-18.6)')
    unknown = [s for s in stages if not isinstance(s, str) or s not in known]
    if unknown:
        raise ValueError(f'{source} names unknown stages {unknown}; the domain stages are {list(known)}')
    foreign = [s for s in stages if s not in allowed]
    if foreign:
        raise ValueError(f'{source} names {foreign}, which are not stages of the campaign {list(allowed)}')
    if len(set(stages)) != len(stages):
        raise ValueError(f'{source} repeats a stage: {list(stages)}')
    return tuple(stages)


def resolve_trace_stages(evaluation, source: str = 'evaluation.step_trace_stages', *,
                         campaign_stages: Optional[Iterable[str]] = None) -> Tuple[str, ...]:
    """Stages of the ``evaluation`` section of a campaign configuration (audit L-1: one rule for every reader).

    An absent or empty section (``None``, ``{}``) or an absent ``step_trace_stages`` is the default
    DEFAULT_STEP_TRACE_STAGES restricted to the stages of the campaign; an explicit list is validated by
    ``validate_trace_stages`` against them.
    """
    if evaluation is None:
        evaluation = {}
    if not isinstance(evaluation, Mapping):
        raise ValueError(f'{source}: the evaluation section must be a mapping, got {evaluation!r}')
    stages = evaluation.get('step_trace_stages')
    if stages is None:
        allowed = _campaign_stage_list(campaign_stages)
        return tuple(s for s in DEFAULT_STEP_TRACE_STAGES if s in allowed)
    return validate_trace_stages(stages, source, campaign_stages=campaign_stages)


def step_trace_stages(config_path: Path = EXPERIMENT_CONFIG, *,
                      campaign_stages: Optional[Iterable[str]] = None) -> Tuple[str, ...]:
    """Stages whose frozen evaluations keep the step trace in the configuration file ``config_path``:
    evaluation.step_trace_stages, by default confirm and sensitivity (SPEC-018 D-18.6)."""
    import yaml
    config = yaml.safe_load(Path(config_path).read_text(encoding='utf-8')) or {}
    return resolve_trace_stages(config.get('evaluation'), f'{config_path}: evaluation.step_trace_stages',
                                campaign_stages=campaign_stages)


def campaign_trace_stages(manifest, project_root: Path = REPO) -> Tuple[Tuple[str, ...], str]:
    """(stages, source) of a prepared campaign from its frozen configuration (SPEC-018 D-18.6, audit L-2).

    ``manifest``: campaign_manifest.json (path or mapping). The configuration is the file recorded in
    ``inputs.config`` (path relative to ``project_root``) whose sha256 must equal the recorded one, or
    PermissionError: the stages of a campaign never follow a later edit of the repository. The list is validated
    against the domain stages and then restricted to the stages of the prepared campaign (the keys of
    ``manifest['stages']``): a listed stage the campaign does not hold has no attempt to trace. The strict check
    against the campaign stages belongs to the loader (``validate_trace_stages(..., campaign_stages=...)``),
    before the campaign is prepared. A manifest that records no configuration (prepared before the input record,
    or a test fixture) falls back to EXPERIMENT_CONFIG of the repository, declared in ``source``.
    """
    if not isinstance(manifest, Mapping):
        manifest = _read_manifest(Path(manifest))
    campaign = list(manifest.get('stages') or {}) or None
    record = (manifest.get('inputs') or {}).get('config')
    def held(stages: Tuple[str, ...]) -> Tuple[str, ...]:
        return stages if campaign is None else tuple(s for s in stages if s in campaign)
    if not isinstance(record, Mapping) or not record.get('path') or not record.get('sha256'):
        return held(step_trace_stages(EXPERIMENT_CONFIG)), f'repository_fallback:{EXPERIMENT_CONFIG.name}'
    import yaml
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.training.integrity import _file_sha256
    path = contained_path(Path(project_root), str(record['path']))
    if not path.is_file() or _file_sha256(path) != record['sha256']:
        raise PermissionError(f'{record["path"]} differs from the frozen campaign configuration '
                              '(inputs.config sha256 of campaign_manifest.json); the trace stages are not read '
                              'from a changed file')
    config = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    if campaign is None:
        campaign = list(config.get('stages') or {}) or None
    stages = resolve_trace_stages(config.get('evaluation'), f'{record["path"]}: evaluation.step_trace_stages')
    return held(stages), f'campaign_config:{record["path"]}@{record["sha256"]}'


def stage_keeps_trace(stage: Optional[str], stages: Sequence[str]) -> bool:
    """A listed stage keeps the trace; so does an attempt of no known stage (fail closed, SPEC-018 D-18.6)."""
    return stage not in domain_stages() or stage in stages


def trace_file_name(candidate: str, suffix: str = '.npz') -> str:
    if not isinstance(candidate, str) or not _CANDIDATE.match(candidate):
        raise ValueError(f'step trace candidate {candidate!r} is not a safe file name')
    return f'step_trace_{candidate}{suffix}'


def column_name(building: Optional[str], quantity: str, channel: Optional[str] = None) -> str:
    owner = 'district' if building is None else building
    return f'{owner}/{quantity}' if channel is None else f'{owner}/{quantity}/{channel}'


@dataclass(frozen=True)
class StepTrace:
    candidate: str
    split: str
    start: str
    seconds_per_step: int
    steps: int
    buildings: Tuple[str, ...]
    columns: Mapping[str, np.ndarray]
    meta: Mapping[str, Mapping[str, Any]]
    static: Mapping[str, Any] = field(default_factory=dict)

    def column(self, name: str) -> np.ndarray:
        if name not in self.columns:
            raise KeyError(f'{self.candidate}: the step trace has no column {name!r}')
        return self.columns[name]

    def series(self, building: str, quantity: str, channel: Optional[str] = None) -> np.ndarray:
        return self.column(column_name(building, quantity, channel))

    def district(self, quantity: str) -> np.ndarray:
        return self.column(column_name(None, quantity))

    def channels(self, building: str, quantity: str) -> List[str]:
        prefix = f'{building}/{quantity}/'
        return [name[len(prefix):] for name in self.columns if name.startswith(prefix)]


def build_step_trace(candidate: str, split: str, start: str, seconds_per_step: int, buildings: Sequence[str],
                     values: Mapping[str, Sequence[float]], static: Optional[Mapping[str, Any]] = None) -> StepTrace:
    """Validate column names against the declared vocabulary and store every column as float32."""
    trace_file_name(candidate)
    columns, meta, steps = {}, {}, None
    for name, series in values.items():
        parts = name.split('/')
        owner, quantity = parts[0], parts[1] if len(parts) > 1 else ''
        if owner == 'district':
            declared, unit_desc = len(parts) == 2, DISTRICT_QUANTITIES.get(quantity)
        elif owner in buildings:
            if len(parts) == 2:
                declared, unit_desc = True, BUILDING_QUANTITIES.get(quantity)
            else:
                declared, unit_desc = len(parts) == 3 and bool(parts[2]), CHANNEL_QUANTITIES.get(quantity)
        else:
            declared, unit_desc = False, None
        if not declared or unit_desc is None:
            raise ValueError(f'{candidate}: undeclared step trace column {name!r}')
        array = np.asarray(series, dtype=np.float32).reshape(-1)
        if steps is None:
            steps = array.size
        if array.size != steps:
            raise ValueError(f'{candidate}: column {name} has {array.size} steps, expected {steps}')
        columns[name] = array
        meta[name] = {'building': None if owner == 'district' else owner, 'quantity': quantity,
                      'channel': parts[2] if len(parts) == 3 else None, 'unit': unit_desc[0],
                      'description': unit_desc[1]}
    if not steps:
        raise ValueError(f'{candidate}: empty step trace')
    return StepTrace(candidate, split, start, int(seconds_per_step), int(steps), tuple(buildings), columns, meta,
                     dict(static or {}))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def serialize_step_trace(trace: StepTrace) -> Tuple[bytes, bytes, List[Dict[str, Any]]]:
    """(npz bytes, schema JSON bytes, column rows); keys c00000.. keep member names short and portable."""
    rows = [{'key': f'c{index:05d}', 'name': name,
             **{k: trace.meta[name][k] for k in ('building', 'quantity', 'channel', 'unit')}}
            for index, name in enumerate(trace.columns)]
    used = {row['quantity'] for row in rows}
    quantities = {q: {'unit': unit, 'description': text}
                  for vocabulary in (BUILDING_QUANTITIES, CHANNEL_QUANTITIES, DISTRICT_QUANTITIES)
                  for q, (unit, text) in vocabulary.items() if q in used}
    buffer = io.BytesIO()
    np.savez_compressed(buffer, **{row['key']: trace.columns[row['name']] for row in rows})
    schema = {'step_trace_version': STEP_TRACE_VERSION, 'decision': DECISION, 'candidate': trace.candidate,
              'split': trace.split, 'start': trace.start, 'seconds_per_step': trace.seconds_per_step,
              'steps': trace.steps, 'dtype': 'float32', 'buildings': list(trace.buildings),
              'static': trace.static, 'quantities': quantities, 'columns': rows,
              'note': 'read-only evidence for figures; KPIs come from kpi_report.json, never from this trace'}
    raw = json.dumps(schema, indent=2, ensure_ascii=False, allow_nan=False, default=str).encode('utf-8')
    return buffer.getvalue(), raw, rows


def write_step_trace(folder: Path, trace: StepTrace) -> Dict[str, Any]:
    """Write the npz and its schema in ``folder``; returns the manifest entry (with both sha256)."""
    folder = Path(folder)
    data, schema, rows = serialize_step_trace(trace)
    names = trace_file_name(trace.candidate), trace_file_name(trace.candidate, '.schema.json')
    for name in names:
        if (folder/name).exists():
            raise FileExistsError(f'{folder/name} already exists; a step trace is never overwritten')
    (folder/names[0]).write_bytes(data)
    (folder/names[1]).write_bytes(schema)
    return {'candidate': trace.candidate, 'file': names[0], 'sha256': _sha256(data), 'schema_file': names[1],
            'schema_sha256': _sha256(schema), 'steps': trace.steps, 'columns': len(rows), 'bytes': len(data)}


def _manifest_entry(folder: Path, candidate: str) -> Mapping[str, Any]:
    manifest_path = folder/'evaluation_manifest.json'
    if not manifest_path.is_file():
        raise FileNotFoundError(f'{folder} holds no evaluation_manifest.json: the split was not evaluated')
    traces = _read_manifest(manifest_path).get('step_traces') or {}
    if traces == NOT_RECORDED:
        raise StepTraceMissing(f'{folder}: no step trace of {candidate!r}: its stage does not keep the step trace '
                               '(evaluation.step_trace_stages, SPEC-018 D-18.6)')
    if not isinstance(traces, dict):
        raise StepTraceCorrupt(f'{manifest_path}: step_traces is neither {NOT_RECORDED!r} nor a mapping')
    entry = next((e for e in traces.values() if e.get('candidate') == candidate), None)
    if entry is None:
        recorded = sorted(e.get('candidate') for e in traces.values())
        raise StepTraceMissing(f'{folder}: no step trace of {candidate!r} in evaluation_manifest.json '
                               f'(recorded: {recorded or "none"}); the evaluation predates {DECISION} or '
                               'was run without the trace')
    return entry


def _read_manifest(path: Path) -> Mapping[str, Any]:
    try:
        manifest = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise StepTraceCorrupt(f'{path} cannot be read: {type(exc).__name__}: {exc}') from exc
    if not isinstance(manifest, dict):
        raise StepTraceCorrupt(f'{path} is not a JSON object')
    return manifest


def _verified_bytes(folder: Path, name: str, digest: str) -> bytes:
    if trace_file_name_safe(name) != name:
        raise StepTraceCorrupt(f'{folder}: unsafe step trace file name {name!r}')
    path = folder/name
    if not path.is_file():
        raise StepTraceMissing(f'{path} is missing although evaluation_manifest.json records it')
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise StepTraceCorrupt(f'{path} cannot be read: {exc}') from exc
    if _sha256(data) != digest:
        raise StepTraceCorrupt(f'{path}: sha256 differs from evaluation_manifest.json; the trace was altered')
    return data


def trace_file_name_safe(name: str) -> str:
    return name if re.match(r'^step_trace_[A-Za-z0-9][A-Za-z0-9_\-]*(\.npz|\.schema\.json)$', str(name)) else ''


def read_step_trace(folder: Path, candidate: str, columns: Optional[Iterable[str]] = None) -> StepTrace:
    """Verified step trace of ``candidate`` in an evaluation folder; ``columns`` loads only those columns."""
    folder = Path(folder)
    entry = _manifest_entry(folder, candidate)
    schema_raw = _verified_bytes(folder, entry['schema_file'], entry['schema_sha256'])
    data = _verified_bytes(folder, entry['file'], entry['sha256'])
    try:
        schema = json.loads(schema_raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        raise StepTraceCorrupt(f'{folder}: {entry["schema_file"]} is not JSON: {exc}') from exc
    if not isinstance(schema, dict) or schema.get('candidate') != candidate or schema.get('step_trace_version') != STEP_TRACE_VERSION:
        raise StepTraceCorrupt(f'{folder}: schema of {entry["schema_file"]} is not a version '
                               f'{STEP_TRACE_VERSION} trace of {candidate}')
    wanted = None if columns is None else set(columns)
    loaded, meta = {}, {}
    try:
        with np.load(io.BytesIO(data), allow_pickle=False) as arrays:
            members = set(arrays.files)
            for row in schema['columns']:
                if row['key'] not in members:
                    raise StepTraceCorrupt(f'{folder}: column {row["name"]} missing from {entry["file"]}')
                if wanted is not None and row['name'] not in wanted:
                    continue
                array = arrays[row['key']]
                if array.dtype != np.float32 or array.shape != (int(schema['steps']),):
                    raise StepTraceCorrupt(f'{folder}: column {row["name"]} is {array.dtype}{array.shape}')
                loaded[row['name']] = array
                described = (schema.get('quantities') or {}).get(row['quantity']) or {}
                meta[row['name']] = {**{k: row.get(k) for k in ('building', 'quantity', 'channel', 'unit')},
                                     'description': described.get('description')}
    except (OSError, ValueError, KeyError) as exc:
        if isinstance(exc, StepTraceCorrupt):
            raise
        raise StepTraceCorrupt(f'{folder}: {entry["file"]} cannot be read: {exc}') from exc
    if wanted is not None and wanted - set(loaded):
        raise KeyError(f'{candidate}: the step trace has no columns {sorted(wanted - set(loaded))}')
    return StepTrace(candidate, schema['split'], schema['start'], int(schema['seconds_per_step']),
                     int(schema['steps']), tuple(schema['buildings']), loaded, meta, schema.get('static') or {})


def trace_schema(folder: Path, candidate: str) -> Mapping[str, Any]:
    """Verified schema JSON of a candidate (column names, units, static metadata) without loading the arrays."""
    folder = Path(folder)
    entry = _manifest_entry(folder, candidate)
    return json.loads(_verified_bytes(folder, entry['schema_file'], entry['schema_sha256']).decode('utf-8'))


def recorded_candidates(folder: Path) -> Dict[str, str]:
    """role -> candidate of the traces an evaluation records ({} when it has none)."""
    path = Path(folder)/'evaluation_manifest.json'
    if not path.is_file():
        return {}
    traces = _read_manifest(path).get('step_traces') or {}
    if traces == NOT_RECORDED:            # the stage does not keep the trace
        return {}
    if not isinstance(traces, dict):
        raise StepTraceCorrupt(f'{path}: step_traces is neither {NOT_RECORDED!r} nor a mapping')
    return {role: entry['candidate'] for role, entry in traces.items()}


# --- figure data of the tutorial (section 8.6) ----------------------------------------------------------------

WEEK = 168
QUANTILES = (5, 25, 50, 75, 95)
REFERENCE_LABELS = (('RBC', 'baseline'), ('Sin control', 'no_control'))
FIGURE_RULES = {
    'hourly_steps': 'every trace has seconds_per_step 3600: the energy of a step in kWh equals its mean power in kW',
    'seed_aggregation': 'each algorithm: mean over its seeds with a min-max band between seeds (Fig. 6, 7a, 7b, '
                        '10b); Fig. 9b: mean G2V and V2G energy over the seeds; Fig. 9a and 10a pool the departures '
                        'and the occupied hours of every seed',
    'references': 'RBC and no control: one trace per (scenario, seed, split), the same for every algorithm '
                  'evaluated with that seed; every copy is read, checked equal to the first and counted once',
    'median_seed': 'actions of Fig. 8b: the seed whose district net energy of the episode is the median of the '
                   'algorithm (lower median with an even number of seeds); in the peak week, each equipment class '
                   'is the mean of the action_sent of its channels; an EV socket counts only in hours with a '
                   'connected EV (blank when no socket of the class has one)',
    'weeks': 'calendar weeks (Monday 00:00 to Sunday 23:00) fully inside the split, chosen on the district net '
             'load without control averaged over the seeds. Typical week: the one whose mean is closest to the '
             'median of the weekly means. Peak week: the one holding the highest hourly value. Warm week: the '
             'highest mean outdoor temperature. With no full week, the whole trace is used and marked partial',
    'duration_curve': 'Fig. 7a: district net load of the episode sorted from highest to lowest, per seed',
    'daily_profile': 'Fig. 7b: per building, mean net load of each hour of the day over the full days',
    'representative_buildings': 'largest, median and smallest BESS capacity among the buildings with a BESS',
    'levels': 'Fig. 8a: per equipment class, share of the steps whose action_sent is nearest to each level of the '
              'grid recorded in the trace (citylearn.v3.action_grid), summed over buildings and seeds; EV sockets '
              'only in hours with a connected EV',
    'departures': 'Fig. 9a: the departures of ev_departure_success_rate (CityLearnKPIService._compute_ev_metrics): '
                  'charger state 1 at t and not 1 at t + 1; SOC and required SOC at t; met when '
                  'SOC >= required - 1e-6',
    'comfort': 'Fig. 10: indoor temperature minus cooling set point in hours with occupant_count > 0',
}


def _weeks(start: str, steps: int) -> List[int]:
    first = datetime.fromisoformat(start)
    offset = (7 - first.weekday()) % 7*24 - first.hour
    offset = offset if offset >= 0 else offset + WEEK
    return [s for s in range(offset, steps - WEEK + 1, WEEK)]


def select_weeks(start: str, district_no_control: np.ndarray, outdoor: np.ndarray) -> Dict[str, Any]:
    load = np.asarray(district_no_control, dtype=np.float64)
    starts = _weeks(start, load.size)
    if not starts:
        whole = {'start': 0, 'length': int(load.size), 'partial': True}
        return {'typical': whole, 'peak': whole, 'warm': whole}
    means = np.array([load[s:s + WEEK].mean() for s in starts])
    typical = starts[int(np.argmin(np.abs(means - np.median(means))))]
    peak_hour = int(np.argmax(load))
    peak = next((s for s in starts if s <= peak_hour < s + WEEK), starts[int(np.argmax(
        [load[s:s + WEEK].max() for s in starts]))])
    warm = starts[int(np.argmax([np.nanmean(outdoor[s:s + WEEK]) for s in starts]))]
    return {name: {'start': int(s), 'length': WEEK, 'partial': False}
            for name, s in (('typical', typical), ('peak', peak), ('warm', warm))}


def _stamp(start: str, step: int, seconds: int) -> str:
    return (datetime.fromisoformat(start) + timedelta(seconds=seconds*step)).isoformat()


def _band(arrays: Sequence[np.ndarray]) -> Dict[str, List[Optional[float]]]:
    stack = np.vstack([np.asarray(a, dtype=np.float64) for a in arrays])
    with warnings.catch_warnings():      # an all-NaN column (no value in any seed) stays None
        warnings.simplefilter('ignore', RuntimeWarning)
        out = {'mean': np.nanmean(stack, axis=0), 'min': np.nanmin(stack, axis=0), 'max': np.nanmax(stack, axis=0)}
    return {k: _list(v) for k, v in out.items()}


def _list(values) -> List[Optional[float]]:
    return [None if not math.isfinite(float(v)) else float(v) for v in np.asarray(values, dtype=np.float64)]


def _nanmean_rows(rows: Sequence[np.ndarray]) -> np.ndarray:
    with warnings.catch_warnings():      # a step where no channel has a value stays NaN (None in the figure data)
        warnings.simplefilter('ignore', RuntimeWarning)
        return np.nanmean(np.vstack([np.asarray(r, dtype=np.float64) for r in rows]), axis=0)


def _quantiles(values: np.ndarray) -> Optional[Dict[str, float]]:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None
    q = np.percentile(values, QUANTILES)
    return {'whislo': float(q[0]), 'q1': float(q[1]), 'med': float(q[2]), 'q3': float(q[3]), 'whishi': float(q[4]),
            'mean': float(values.mean()), 'n': int(values.size)}


def _district(trace: StepTrace) -> np.ndarray:
    return np.sum([trace.series(b, 'net_power').astype(np.float64) for b in trace.buildings], axis=0)


def _bess_capacity(static: Mapping[str, Any], building: str) -> float:
    return float((static.get('bess') or {}).get(building, {}).get('capacity_kwh') or 0.0)


def representative_buildings(static: Mapping[str, Any], buildings: Sequence[str]) -> List[str]:
    """Largest, median and smallest BESS among the buildings that have one (SPEC-016 D-V6-120: Building_7 and
    Building_12 of trial27 have none, and a 0 kWh pick drew a flat SOC panel); all buildings when none has a BESS."""
    with_bess = [b for b in buildings if _bess_capacity(static, b) > 0.0] or list(buildings)
    ordered = sorted(with_bess, key=lambda b: (_bess_capacity(static, b), b))
    picks = [ordered[-1], ordered[len(ordered)//2], ordered[0]]
    return list(dict.fromkeys(picks))


EV_ACTION_PREFIX = 'electric_vehicle_storage_'


def _equipment(name: str, chargers: Mapping[str, Mapping[str, Any]]) -> Optional[str]:
    if name == 'electrical_storage':
        return 'BESS'
    if name in ('cooling_device', 'cooling_or_heating_device'):
        return 'aire acondicionado'
    if name.startswith(EV_ACTION_PREFIX):
        info = chargers.get(name[len(EV_ACTION_PREFIX):]) or {}
        return f"VE {info.get('label', '?')}"
    return None


def departures(trace: StepTrace, building: str, charger: str) -> Tuple[np.ndarray, np.ndarray]:
    """(SOC, required SOC) at the departures of ev_departure_success_rate, read from the ev_departure flag."""
    flag = trace.series(building, 'ev_departure', charger) == 1
    return (trace.series(building, 'ev_soc', charger)[flag].astype(np.float64),
            trace.series(building, 'ev_required_soc_departure', charger)[flag].astype(np.float64))


def _content_digest(trace: StepTrace) -> str:
    """sha256 of the columns and static metadata; the npz bytes carry zip time stamps, the content does not."""
    digest = hashlib.sha256(json.dumps([trace.split, trace.start, trace.steps, list(trace.buildings), trace.static],
                                       sort_keys=True, default=str).encode('utf-8'))
    for name in sorted(trace.columns):
        digest.update(name.encode('utf-8'))
        digest.update(np.ascontiguousarray(trace.columns[name]).tobytes())
    return digest.hexdigest()


class _Accumulator:
    """Per-seed reductions of one candidate label (an algorithm, 'RBC' or 'Sin control')."""

    def __init__(self):
        self.soc: Dict[str, Dict[str, List[np.ndarray]]] = {}
        self.district: Dict[str, List[np.ndarray]] = {}
        self.duration: List[np.ndarray] = []
        self.daily: Dict[str, List[np.ndarray]] = {}
        self.levels: Dict[str, np.ndarray] = {}
        self.departures: Dict[str, List[np.ndarray]] = {}
        self.ev_energy: Dict[str, List[Tuple[float, float]]] = {}
        self.comfort: Dict[str, List[np.ndarray]] = {}
        self.warm: Dict[str, List[np.ndarray]] = {}
        self.setpoint: Dict[str, List[np.ndarray]] = {}
        self.seeds: List[int] = []
        self.energy: Dict[int, float] = {}
        self.actions: Dict[int, Dict[str, Dict[str, List[Optional[float]]]]] = {}


def _connected(trace: StepTrace, building: str, action: str) -> np.ndarray:
    return np.isfinite(trace.series(building, 'ev_soc', action[len(EV_ACTION_PREFIX):]))


def _reduce(acc: _Accumulator, trace: StepTrace, seed: int, weeks: Mapping[str, Any], picks: Sequence[str],
            with_actions: bool) -> None:
    acc.seeds.append(seed)
    hours = trace.seconds_per_step/3600.0
    district = _district(trace)
    acc.energy[seed] = float(district.sum()*hours)
    acc.duration.append(np.sort(district)[::-1])
    for name, window in weeks.items():
        sl = slice(window['start'], window['start'] + window['length'])
        acc.district.setdefault(name, []).append(district[sl])
        for building in trace.buildings:
            acc.soc.setdefault(name, {}).setdefault(building, []).append(trace.series(building, 'bess_soc')[sl])
    warm = slice(weeks['warm']['start'], weeks['warm']['start'] + weeks['warm']['length'])
    per_day = int(round(86400/trace.seconds_per_step))
    hour_of_day = np.array([datetime.fromisoformat(_stamp(trace.start, t, trace.seconds_per_step)).hour
                            for t in range(per_day)]) if per_day else np.zeros(0, int)
    for building in trace.buildings:
        power = trace.series(building, 'net_power').astype(np.float64)
        days = power.size//per_day
        if days:
            profile = power[:days*per_day].reshape(days, per_day).mean(axis=0)
            acc.daily.setdefault(building, []).append(profile[np.argsort(hour_of_day)])
        chargers = trace.static.get('chargers', {}).get(building, {})
        g2v = v2g = 0.0
        for charger, info in chargers.items():
            p = trace.series(building, 'ev_power', charger).astype(np.float64)
            g2v += float(np.clip(p, 0, None).sum()*hours)
            v2g += float(np.clip(-p, 0, None).sum()*hours)
            acc.departures.setdefault(info.get('label', '?'), []).append(np.vstack(departures(trace, building,
                                                                                              charger)))
        acc.ev_energy.setdefault(building, []).append((g2v, v2g))
        occupied = trace.series(building, 'occupant_count') > 0
        gap = (trace.series(building, 'indoor_temperature').astype(np.float64)
               - trace.series(building, 'cooling_set_point').astype(np.float64))
        acc.comfort.setdefault(building, []).append(gap[occupied])
        if building in picks:
            acc.warm.setdefault(building, []).append(trace.series(building, 'indoor_temperature')[warm])
            acc.setpoint.setdefault(building, []).append(trace.series(building, 'cooling_set_point')[warm])
        if not with_actions:
            continue
        levels = trace.static.get('action_levels', {}).get(building, {})
        for name in trace.static.get('action_names', {}).get(building, []):
            kind, grid = _equipment(name, chargers), levels.get(name)
            if kind is None or not grid:
                continue
            sent = trace.series(building, 'action_sent', name).astype(np.float64)
            mask = np.isfinite(sent)
            if kind.startswith('VE '):
                mask &= _connected(trace, building, name)
            index = np.abs(sent[mask, None] - np.asarray(grid, dtype=np.float64)[None, :]).argmin(axis=1)
            counts = np.bincount(index, minlength=len(grid)).astype(np.float64)
            acc.levels[kind] = acc.levels.get(kind, np.zeros(len(grid))) + counts
        if building in picks:
            peak = slice(weeks['peak']['start'], weeks['peak']['start'] + weeks['peak']['length'])
            rows: Dict[str, List[np.ndarray]] = {}
            for name in trace.static.get('action_names', {}).get(building, []):
                kind = _equipment(name, chargers)
                if kind is None:
                    continue
                sent = trace.series(building, 'action_sent', name)[peak].astype(np.float64)
                if kind.startswith('VE '):      # an idle socket without an EV is not an action of the policy
                    sent = np.where(_connected(trace, building, name)[peak], sent, np.nan)
                rows.setdefault(kind, []).append(sent)
            acc.actions.setdefault(seed, {})[building] = {k: _list(_nanmean_rows(v)) for k, v in rows.items()}


def _summary(acc: _Accumulator, weeks, with_actions: bool) -> Dict[str, Any]:
    out = {'seeds': sorted(acc.seeds),
           'district_week': {name: _band(series) for name, series in acc.district.items()},
           'bess_soc_week': {name: {b: _band(s) for b, s in by_building.items()}
                             for name, by_building in acc.soc.items()},
           'duration_curve': _band(acc.duration),
           'daily_profile': {b: _band(s) for b, s in acc.daily.items()},
           'ev_departures': {},
           'ev_energy_kwh': {b: {'g2v': float(np.mean([e[0] for e in rows])), 'v2g': float(np.mean([e[1] for e in rows]))}
                             for b, rows in acc.ev_energy.items()},
           'comfort_gap': {b: _quantiles(np.concatenate(rows)) if rows else None for b, rows in acc.comfort.items()},
           'warm_week': {b: {'indoor_temperature': _band(acc.warm[b]), 'cooling_set_point': _band(acc.setpoint[b])}
                         for b in acc.warm}}
    for label, rows in acc.departures.items():
        joined = np.hstack(rows) if rows else np.zeros((2, 0))
        soc, required = joined
        valid = np.isfinite(soc) & np.isfinite(required)
        out['ev_departures'][label] = {
            'departures': int(valid.sum()),
            'soc_at_departure': _quantiles(soc[valid]), 'required_soc': _quantiles(required[valid]),
            'share_meeting_required': float(np.mean(soc[valid] >= required[valid] - 1e-6)) if valid.any() else None}
    if with_actions:
        total = {k: v.sum() for k, v in acc.levels.items()}
        out['level_share'] = {k: _list(v/total[k]) if total[k] else None for k, v in acc.levels.items()}
        ordered = sorted(acc.energy, key=lambda s: (acc.energy[s], s))
        median = ordered[(len(ordered) - 1)//2] if ordered else None
        out['median_seed'] = median
        out['actions_peak_week'] = acc.actions.get(median, {}) if median is not None else {}
    return out


def _hourly(trace: StepTrace, folder) -> StepTrace:
    if trace.seconds_per_step != 3600:
        raise StepTraceCorrupt(f'{folder}: {trace.candidate} has {trace.seconds_per_step} s per step; the figures '
                               'read hourly steps (kWh per step = mean kW)')
    return trace


def figure_data(entries: Sequence[Mapping[str, Any]], *, split: str) -> Dict[str, Any]:
    """Figure data of 8.6 from verified evaluation folders.

    ``entries``: [{'algorithm', 'seed', 'folder', 'variant'}] of one scenario, split and variant (``variant``
    optional: the sensitivity or grid candidate of the treatment, None for confirm). Every folder must hold the
    three traces. The references ('RBC', 'Sin control') depend only on (scenario, variant, seed, split): the copy of
    each seed is reduced once and every other copy must hold the same content (FIGURE_RULES['references']).
    Sensitivity variants share scenario and seed but weight the reward differently (audit M-3), so entries of two
    variants, or one algorithm and seed twice, are refused.
    """
    if not entries:
        return {'status': 'no_trace', 'split': split}
    variants = sorted({str(entry.get('variant')) for entry in entries if entry.get('variant') is not None})
    if len(variants) > 1 or (variants and any(entry.get('variant') is None for entry in entries)):
        raise ValueError(f'figure data mixes the variants {variants}: one variant per figure (audit M-3)')
    variant = variants[0] if variants else None
    controls = [(str(entry['algorithm']), int(entry['seed'])) for entry in entries]
    repeated = sorted({key for key in controls if controls.count(key) > 1})
    if repeated:
        raise ValueError(f'figure data holds the algorithm and seed {repeated} twice; each seed counts once')
    roles = []
    for entry in entries:
        roles.append(recorded_candidates(entry['folder']))
        if set(roles[-1]) != set(ROLES):
            raise StepTraceMissing(f"{entry['folder']}: no step trace of every candidate {ROLES}")
    first = _hourly(read_step_trace(entries[0]['folder'], roles[0]['no_control']), entries[0]['folder'])
    static, start = first.static, first.start
    names = [column_name(b, 'net_power') for b in first.buildings]
    loads: Dict[int, np.ndarray] = {}
    for entry, recorded in zip(entries, roles):
        if int(entry['seed']) not in loads:
            loads[int(entry['seed'])] = _district(read_step_trace(entry['folder'], recorded['no_control'],
                                                                  columns=names))
    outdoor = first.district('outdoor_temperature')
    weeks = select_weeks(start, np.mean(list(loads.values()), axis=0), outdoor)
    picks = representative_buildings(static, first.buildings)
    labels: Dict[str, _Accumulator] = {}
    algorithms: List[str] = []
    references: Dict[Tuple[Optional[str], str, int], str] = {}
    duplicates = 0
    for entry, recorded in zip(entries, roles):
        algorithm, seed = str(entry['algorithm']), int(entry['seed'])
        if algorithm not in algorithms:
            algorithms.append(algorithm)
        for label, role in ((algorithm, 'control'),) + REFERENCE_LABELS:
            trace = _hourly(read_step_trace(entry['folder'], recorded[role]), entry['folder'])
            if trace.start != start or trace.steps != first.steps or trace.buildings != first.buildings:
                raise StepTraceCorrupt(f"{entry['folder']}: {recorded[role]} covers another window or buildings")
            if role != 'control':
                digest = _content_digest(trace)
                key = (variant, role, seed)
                if key in references:      # an equal copy already reduced: counted once
                    if references[key] != digest:
                        raise StepTraceCorrupt(f"{entry['folder']}: the {label} trace of seed {seed} differs from "
                                               'the one of another algorithm evaluated with the same seed, split '
                                               'and variant')
                    duplicates += 1
                    continue
                references[key] = digest
            _reduce(labels.setdefault(label, _Accumulator()), trace, seed, weeks, picks, role == 'control')
            del trace
    week_info = {name: dict(w, first_stamp=_stamp(start, w['start'], first.seconds_per_step),
                            peak_block=_list(first.series(first.buildings[0], 'peak_block')[w['start']:w['start'] + w['length']]))
                 for name, w in weeks.items()}
    return {'status': 'ok', 'split': split, 'variant': variant, 'start': start, 'steps': first.steps,
            'buildings': list(first.buildings),
            'algorithms': algorithms, 'labels': algorithms + [label for label, _ in REFERENCE_LABELS],
            'weeks': week_info, 'representative_buildings': picks, 'bess': static.get('bess', {}),
            'levels': {k: v for k, v in _level_values(static).items()},
            'rules': FIGURE_RULES, 'reference_copies_checked': duplicates,
            'candidates': {label: _summary(acc, weeks, label in algorithms) for label, acc in labels.items()}}


def _level_values(static: Mapping[str, Any]) -> Dict[str, List[float]]:
    out = {}
    for building, levels in (static.get('action_levels') or {}).items():
        chargers = (static.get('chargers') or {}).get(building, {})
        for name, grid in levels.items():
            kind = _equipment(name, chargers)
            if kind is not None and grid:
                out.setdefault(kind, list(grid))
    return out


def attempt_variant(attempt) -> Optional[str]:
    """Candidate segment of the planned treatment id ``stage/algorithm/scenario[/candidate]/seed_N``: the
    sensitivity variant (``p050``) or grid candidate; None for a stage without variants (results_catalog
    ``_of_candidate`` reads the same segment)."""
    planned = getattr(attempt, 'planned_treatment_id', None) or attempt.treatment_id
    parts = str(planned).split('/')
    if len(parts) <= 4:
        return None
    return '/'.join(parts[3:-1])


def _stage_attempts(manifest_path: Path, stage: str, scenario: str, candidate: Optional[str]):
    """(attempts of the stage, scenario and variant, variants found when none was asked and several exist)."""
    from uc3m.application.evaluation import results_catalog
    attempts = [a for a in results_catalog.discover_attempts(manifest_path)
                if a.stage == stage and a.scenario == scenario]
    if candidate is not None:
        return [a for a in attempts if attempt_variant(a) == candidate], []
    variants = sorted({str(attempt_variant(a)) for a in attempts if attempt_variant(a) is not None})
    if len(variants) > 1 or (variants and any(attempt_variant(a) is None for a in attempts)):
        return [], variants
    return attempts, []


def campaign_figure_data(manifest_path: Path, stage: str, split: str, scenario: str,
                         candidate: Optional[str] = None) -> Dict[str, Any]:
    """Accepted attempts of a stage with a verified full-split report; their step traces reduced by figure_data.

    ``candidate``: the variant of the treatment (sensitivity ``p050``...). Sensitivity variants share scenario and
    seed (audit M-3); when the stage holds several variants and none is given, the status is
    ``variant_required`` and nothing is drawn. The trace stages come from the frozen campaign configuration
    (``campaign_trace_stages``; the repository configuration only as a declared fallback).
    """
    manifest_path = Path(manifest_path)
    if manifest_path.is_file():
        try:
            stage_list, source = campaign_trace_stages(manifest_path)
        except (OSError, ValueError) as exc:    # PermissionError included: a changed frozen configuration
            return {'status': 'trace_stages_unverified', 'stage': stage, 'error': f'{type(exc).__name__}: {exc}',
                    'missing': []}
    else:
        stage_list, source = step_trace_stages(), f'repository_fallback:{EXPERIMENT_CONFIG.name}'
    stages = list(stage_list)
    head = {'stage': stage, 'trace_stages': stages, 'trace_stages_source': source, 'missing': []}
    if not stage_keeps_trace(stage, stages):     # SPEC-018 D-18.6: this stage never keeps the trace
        return {'status': 'stage_not_traced', **head}
    if not manifest_path.is_file():
        return {'status': 'campaign_not_prepared', **head}
    from uc3m.application.evaluation import results_catalog
    attempts, variants = _stage_attempts(manifest_path, stage, scenario, candidate)
    if variants:
        return {'status': 'variant_required', 'variants': variants, 'split': split, 'scenario': scenario, **head}
    entries, missing = [], []
    for attempt in attempts:
        folder = Path(attempt.attempt_root)/'evaluation'/split
        read_evaluation_report = results_catalog.read_evaluation_report
        try:
            found = read_evaluation_report(attempt, split, require_full_split=True)
            if found is not None:
                for recorded in recorded_candidates(folder).values():
                    trace_schema(folder, recorded)         # both sha256 verified before any figure
        except (OSError, ValueError, KeyError, TypeError) as exc:   # StepTraceMissing/Corrupt included
            missing.append({'treatment_id': attempt.treatment_id, 'reason': f'{type(exc).__name__}: {exc}'})
            continue
        if found is None:
            missing.append({'treatment_id': attempt.treatment_id, 'reason': f'evaluation_missing:{split}'})
        elif set(recorded_candidates(folder)) != set(ROLES):
            missing.append({'treatment_id': attempt.treatment_id, 'reason': 'step_trace_missing'})
        else:
            entries.append({'algorithm': attempt.algorithm, 'seed': attempt.seed, 'folder': folder,
                            'variant': attempt_variant(attempt)})
    try:
        data = figure_data(entries, split=split)
    except (OSError, ValueError, KeyError) as exc:      # a trace that cannot be read is reported, never drawn
        data = {'status': 'trace_unreadable', 'split': split, 'error': f'{type(exc).__name__}: {exc}'}
    data.update(head, missing=missing, scenario=scenario, variant=data.get('variant', candidate))
    return data


def reference_gain_table(reports: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Axis gain per algorithm, scenario, variant, split, reference and axis from kpi_report.json
    axis_gains_by_reference.

    A report counts once per (algorithm, scenario, variant, split, seed): a second copy must hold the same gains.
    ``variant`` is an optional key of each report mapping given by the caller (the sensitivity variant of its
    attempt, ``attempt_variant``; absent for confirm): sensitivity variants share scenario and seed (audit M-3),
    so without it two variants of one seed are refused as different gains. An undefined gain (None or not finite:
    reference below 1e-12, kpi_contract) is counted in ``undefined`` and kept out of the mean; a row with no
    defined gain has mean, min and max None.
    """
    seen: Dict[Tuple[str, str, Optional[str], str, int], str] = {}
    groups: Dict[Tuple[str, str, Optional[str], str, str, str], Dict[str, Any]] = {}
    for report in reports:
        context = report['context']
        variant = report.get('variant')
        variant = None if variant is None else str(variant)
        key = (str(context['algorithm']), str(context['scenario']), variant, str(context.get('split')),
               int(context['seed']))
        gains = report.get('axis_gains_by_reference') or {}
        canonical = json.dumps(gains, sort_keys=True, default=str)
        if key in seen:
            if seen[key] != canonical:
                raise ValueError(f'{key}: two reports of the same seed, split and variant hold different gains '
                                 '(a sensitivity report needs its variant)')
            continue
        seen[key] = canonical
        for reference, by_axis in gains.items():
            for axis, value in (by_axis or {}).items():
                group = groups.setdefault(key[:4] + (reference, axis), {'values': [], 'undefined': 0})
                if isinstance(value, (int, float)) and math.isfinite(float(value)):
                    group['values'].append(float(value))
                else:
                    group['undefined'] += 1
    rows = []
    for (algorithm, scenario, variant, split, reference, axis), group in sorted(
            groups.items(), key=lambda item: tuple('' if v is None else v for v in item[0])):
        values = group['values']
        rows.append({'algorithm': algorithm, 'scenario': scenario, 'variant': variant, 'split': split,
                     'reference': reference, 'axis': axis, 'seeds': len(values), 'undefined': group['undefined'],
                     'mean_gain': float(np.mean(values)) if values else None,
                     'min_gain': float(np.min(values)) if values else None,
                     'max_gain': float(np.max(values)) if values else None})
    return rows


SUPERVISION_SHA256_KEY = 'supervision_sha256'
SUPERVISION_VERIFIED = 'sha256_verified'
SUPERVISION_UNVERIFIED = 'not_verified_no_sha256'
TRAINING_PHASE = 'train'


def _episode_exclusion(episode: Mapping[str, Any]) -> Optional[str]:
    """Why an episode of supervision.json is not a training episode, or None (SPEC-015 D-M3-34 and D-M3-37).

    Only ``training_phase == 'train'`` with ``evaluation is False`` is a training episode: an internal
    evaluation, a warm-up, a ``mixed`` episode and an episode without both tags are left out of the panel.
    """
    if episode.get('evaluation') is True:
        return 'evaluation'
    phase = episode.get('training_phase')
    if phase is None or episode.get('evaluation') is not False:
        return 'untagged'
    return None if phase == TRAINING_PHASE else str(phase)


def _supervision_episodes(root: Path) -> Tuple[List[Mapping[str, Any]], int, Dict[str, int], str]:
    """Training episodes of supervision.json, repeated episodes dropped after a resume, the excluded episodes per
    reason and the integrity of supervision.json.

    supervision.json is accepted when learning_evidence.json of the attempt is verified and records exactly its
    per-episode step counts (trajectory_episode_steps). When learning_evidence.json records
    ``supervision_sha256`` the bytes of supervision.json must have it (``sha256_verified``); without it the file
    is only bound by the step counts and reported ``not_verified_no_sha256`` (audit M-4). When a resumed run
    (SPEC-015 D-M3-14) records an episode twice, the last record is kept: it is the one the training continued
    from. Then only the training episodes are kept (``_episode_exclusion``), in their order.
    """
    def load(name):
        try:
            raw = (root/name).read_bytes()
            data = json.loads(raw.decode('utf-8'))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise ValueError(f'{root/name} cannot be read: {type(exc).__name__}: {exc}') from exc
        if not isinstance(data, dict):
            raise ValueError(f'{root/name} is not a JSON object')
        return data, raw
    (evidence, _), (supervision, raw) = load('learning_evidence.json'), load('supervision.json')
    if evidence.get('verified') is not True:
        raise ValueError(f'{root}: learning_evidence.json is not verified')
    recorded = evidence.get(SUPERVISION_SHA256_KEY)
    if recorded is not None and recorded != _sha256(raw):
        raise ValueError(f'{root}: supervision.json sha256 differs from {SUPERVISION_SHA256_KEY} of '
                         'learning_evidence.json')
    integrity = SUPERVISION_UNVERIFIED if recorded is None else SUPERVISION_VERIFIED
    detail = list((supervision.get('supervision') or {}).get('episodes_detail') or [])
    if evidence.get('trajectory_episode_steps') != [e.get('steps') for e in detail]:
        raise ValueError(f'{root}: supervision.json does not match the episodes of learning_evidence.json')
    by_episode: Dict[int, Mapping[str, Any]] = {}
    for episode in detail:
        by_episode[int(episode['episode'])] = episode
    kept, excluded = [], {}
    for index in sorted(by_episode):
        reason = _episode_exclusion(by_episode[index])
        if reason is None:
            kept.append(by_episode[index])
        else:
            excluded[reason] = excluded.get(reason, 0) + 1
    return kept, len(detail) - len(by_episode), excluded, integrity


def reward_term_episodes(manifest_path: Path, stage: str, scenario: str,
                         candidate: Optional[str] = None) -> Dict[str, Any]:
    """Mean reward term per training episode and algorithm (mean over seeds) from each accepted attempt's
    supervision.json (RewardTelemetryRecorder.summary: episodes_detail[*].reward_terms_mean).

    Only training episodes count (``_episode_exclusion``: no internal evaluation, warm-up or mixed episode,
    SPEC-015 D-M3-34/D-M3-37); the x axis is the ordinal of the training episode. ``candidate`` selects one
    variant (sensitivity ``p050``...); with several variants and none given the status is ``variant_required``.
    ``supervision_integrity`` tells, per attempt, whether supervision.json was checked by sha256.
    """
    manifest_path = Path(manifest_path)
    if not manifest_path.is_file():
        return {'status': 'campaign_not_prepared', 'algorithms': {}}
    attempts, variants = _stage_attempts(manifest_path, stage, scenario, candidate)
    if variants:
        return {'status': 'variant_required', 'variants': variants, 'algorithms': {}, 'stage': stage,
                'scenario': scenario}
    per_algorithm: Dict[str, Dict[str, List[List[float]]]] = {}
    seeds: Dict[str, List[int]] = {}
    rejected, repeated, excluded, integrity = [], 0, {}, {}
    for attempt in attempts:
        root = Path(attempt.attempt_root)
        if not (root/'supervision.json').is_file():
            continue
        if int(attempt.seed) in seeds.get(attempt.algorithm, []):
            rejected.append({'treatment_id': attempt.treatment_id,
                             'reason': f'{attempt.algorithm} seed {attempt.seed} counted twice'})
            continue
        try:
            detail, dropped, left_out, checked = _supervision_episodes(root)
        except (KeyError, TypeError, ValueError) as exc:
            rejected.append({'treatment_id': attempt.treatment_id, 'reason': str(exc)})
            continue
        repeated += dropped
        for reason, count in left_out.items():
            excluded[reason] = excluded.get(reason, 0) + count
        integrity[attempt.treatment_id] = checked
        seeds.setdefault(attempt.algorithm, []).append(int(attempt.seed))
        for ordinal, episode in enumerate(detail):
            for term, value in (episode.get('reward_terms_mean') or {}).items():
                rows = per_algorithm.setdefault(attempt.algorithm, {}).setdefault(term, [])
                while len(rows) <= ordinal:
                    rows.append([])
                rows[ordinal].append(float(value))
    out = {algorithm: {term: [float(np.mean(v)) if v else None for v in rows] for term, rows in terms.items()}
           for algorithm, terms in per_algorithm.items()}
    return {'status': 'ok' if out else 'no_supervision', 'algorithms': out, 'seeds': seeds, 'stage': stage,
            'scenario': scenario, 'variant': candidate, 'episode_axis': 'ordinal of the training episode',
            'rejected': rejected, 'repeated_episodes_dropped': repeated, 'excluded_episodes': excluded,
            'supervision_integrity': integrity,
            'unverified_supervision': sorted(k for k, v in integrity.items() if v != SUPERVISION_VERIFIED)}
