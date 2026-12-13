"""The learning gate of the pilot (SPEC-015 D-M3-24(6), robust form decided by the owner on 2026-12-04).

The factura_v21 gate compared the last pilot episode with the first, kept a single attempt per algorithm (every
seed overwrote the previous one) and counted MATD3's random warm-up episodes as learning. Per algorithm, over the
trusted attempt (``attempt_trust.select_trusted_attempt``) of every pilot treatment, i.e. one per (scenario, seed),
the gate now requires both:

1. **trend** on the training episodes only (``training_phase == 'train'`` of ``supervision.episode_kpis``; the
   warm-up and any internal evaluation episode are left out, and the number of episodes must be exactly the
   planned ones plus ``uncounted_warmup_episodes``, otherwise the gate fails closed). The improvement of a seed is
   its last minus its first training-episode mean reward (``reward_terms_mean.total``). Model: reward = trend +
   independent episode noise. The variance of one episode-to-episode difference is estimated across seeds at each
   transition (their common trend cancels) and pooled over the transitions, with ``(T-1)(n-1)`` degrees of freedom
   (T training episodes, n seeds; at least 2 of each, else ``prepare`` refuses the campaign). With ``t`` the
   one-sided Student quantile at ``TREND_CONFIDENCE`` for those degrees of freedom and ``sigma`` that pooled
   standard deviation (the improvement of a seed has the same variance as one difference), a seed learns when its
   improvement exceeds ``t*sigma`` and the algorithm's trend passes when a majority of its seeds learn and the mean
   improvement exceeds ``t*sigma/sqrt(n)``. Both thresholds are at least ``RELATIVE_SCALE_FRACTION`` x |mean
   no-control reward|; a pooled variance of 0 (identical seeds) fails closed;
2. **control**, recorded but not decisive since SPEC-015 D-M3-55 (owner 2026-12-08, option 3): a deterministic
   evaluation of the final checkpoint of every seed (``load_native_policy`` and ``run_frozen_episode`` of the frozen
   evaluator, ``deterministic=True``) on the same split, scenario, seed, horizon and normalization as the no-control
   reference (``NO_CONTROL_SOURCE``), with whether every seed beats its own reference and the mean beats the mean
   reference by ``RELATIVE_SCALE_FRACTION`` x |mean reference|. The factura_v26 pilot showed why it cannot decide
   after 3 episodes: MAAC and MATD3 learned on 3/3 seeds and MAAC already beat the reference on the flexibility
   axis, but the reference never pays battery wear, round-trip losses or discomfort, which an exploring agent does.
   Beating the no-control reference is required where the agents have trained: criterion C1 of the confirmatory
   analysis (``thesis_results._c1``, Wilcoxon against ``no_storage_reference`` with Holm). Without the reference
   the trend has no scale floor and the gate fails closed; without an evaluation the control is only unavailable.

The result is written atomically in ``<artifacts>/stages/pilot_learning_gate.json`` bound to the campaign
(``campaign_id``, ``spec_hash``) and to the sha256 of ``completion.json`` and ``learning_evidence.json`` of every
attempt it used; ``hpo_screen`` and ``hpo`` refuse to run (CLI exit 3, ``fresh_campaign.run_stage``
PermissionError) unless ``verify_pilot_gate`` accepts it.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

PILOT_GATE_FILE = 'pilot_learning_gate.json'
GATED_STAGES = ('hpo_screen', 'hpo')
NO_CONTROL_REFERENCE_FILE = 'pilot_no_control_reference.json'
FINAL_EVALUATION_FILE = 'pilot_final_evaluation.json'
# SPEC-015 D-M3-36 (a, b): the pilot must estimate its noise across seeds and training episodes.
MIN_PILOT_SEEDS = 2              # the noise is estimated across seeds (owner 2026-12-04, M1)
MIN_TRAIN_EPISODES = 2           # a trend needs a first and a last training episode
TREND_CONFIDENCE = 0.95          # one-sided Student-t quantile of the trend thresholds
# Declared, not estimated: a difference below 1 % of the magnitude of the no-control reward per agent and step is
# taken as no material change of the controlled outcome. It floors the trend thresholds (so a tiny but noiseless
# drift never passes) and is the margin the mean evaluated reward must add over the no-control reference. It is
# the same order as the 1 % relative tolerances the project already uses for reconciled totals; the owner may revise
# it before a campaign (it is recorded in the gate result).
# SPEC-015 D-M3-36 (b): tolerance floor relative to |no-control reward| (declared, pending owner confirmation).
RELATIVE_SCALE_FRACTION = 0.01
MIN_TOLERANCE = 1e-6             # absolute floor when the reference is ~0
# SPEC-015 D-M3-55 (owner 2026-12-08, option 3): the pilot gate is decided by the trend; the control is recorded.
CONTROL_DECIDES_PILOT = False
# SPEC-015 D-M3-67 (owner 2026-12-08: «si es piloto, ¿por qué debería detenerse? Es muy pronto»): the pilot measures
# RAM, VRAM and time and records the learning trend of each MADRL; six episodes are too early to judge learning, so
# the gate is informative and never stops the campaign. The result is still computed, written and bound to the pilot
# attempts; the tuning stages still need the pilot finished (a decided, bound gate), not a passed one.
PILOT_GATE_BLOCKS = False
NO_CONTROL_SOURCE = ('no_storage_reference policy (uc3m.adapters.citylearn.policy_inference.NoStorageReferencePolicy: '
                     'the no-control reference of the frozen evaluator, SPEC-015 D-M3-28 I5; EV and machines as the '
                     'CityLearn RBC, battery never dispatched, cooling as billed) run by run_frozen_episode on the '
                     'training split, scenario, seed and horizon of each pilot attempt; its reward per agent and step '
                     'is the sum of the reconciled reward terms / (steps x agents), the quantity reward_terms_mean.total '
                     'averages in training')
EVALUATION_SOURCE = ('deterministic evaluation of the final checkpoint of the attempt (load_native_policy + '
                     'run_frozen_episode, deterministic=True, no optimizer step) with the split, scenario, seed, '
                     'horizon and normalizer of the no-control reference; same reward per agent and step')
_READ = object()


# --- small helpers ------------------------------------------------------------------------------------------------

def _read_json(path: Path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value


def _sha256(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def unit_key(scenario, seed) -> str:
    """The key of one pilot unit: its scenario and its seed (two scenarios may share a seed)."""
    return f'{str(scenario).upper()}/seed_{int(seed)}'


def last_json_line(text: str) -> Optional[dict]:
    """The last line of ``text`` that parses as a JSON object (a warning printed after it is ignored)."""
    for line in reversed((text or '').strip().splitlines()):
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def gate_file(algorithm: Optional[str] = None) -> str:
    """The gate of the campaign, or (SPEC-018 D-18.29) the gate of one algorithm's chain."""
    return PILOT_GATE_FILE if algorithm is None else f'pilot_learning_gate_{str(algorithm).lower()}.json'


def write_pilot_gate(artifacts: Path, gate: dict, algorithm: Optional[str] = None) -> Path:
    """stages/pilot_learning_gate.json (or one algorithm's), written atomically (a torn gate never reads as passed)."""
    from uc3m.application.training.persistence import write_json_atomic
    path = Path(artifacts)/'stages'/gate_file(algorithm)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, gate)
    return path


def read_pilot_gate(artifacts: Path, algorithm: Optional[str] = None) -> dict:
    """The recorded gate, or ``{'passed': False, 'reason': ...}`` when it is missing, unreadable or not passed.

    SPEC-018 D-18.29: for one algorithm, its own gate when its chain wrote one, else the campaign gate (factura_v28
    decided the three together).
    """
    if algorithm is not None and (Path(artifacts)/'stages'/gate_file(algorithm)).is_file():
        return _read_gate(Path(artifacts)/'stages'/gate_file(algorithm), gate_file(algorithm))
    return _read_gate(Path(artifacts)/'stages'/PILOT_GATE_FILE, PILOT_GATE_FILE)


def _read_gate(path: Path, name: str) -> dict:
    PILOT_GATE_FILE = name   # noqa: N806 - the messages name the file that was read
    try:
        gate = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'passed': False, 'reason': f'{PILOT_GATE_FILE} missing'}
    except (OSError, ValueError) as exc:
        return {'passed': False, 'reason': f'{PILOT_GATE_FILE} unreadable: {type(exc).__name__}'}
    if not isinstance(gate, dict):
        return {'passed': False, 'reason': f'{PILOT_GATE_FILE} is not a mapping'}
    if gate.get('passed') is True:
        return gate
    return dict(gate, passed=False, reason=gate.get('reason') or 'the pilot learning gate did not pass')


# --- shape of the pilot (checked by prepare_campaign) ---------------------------------------------------------------

# SPEC-015 D-M3-36 (a): a pilot shape that cannot decide the gate is refused at prepare time.
def pilot_shape_reasons(rows) -> List[str]:
    """Why a planned pilot cannot decide the gate (empty when it can).

    ``rows``: the planned pilot treatments (``algorithm``, ``scenario``, ``seed``, ``episodes``). The noise needs at
    least ``MIN_PILOT_SEEDS`` units per algorithm and the trend at least ``MIN_TRAIN_EPISODES`` training episodes.
    """
    rows = [dict(row) for row in rows]
    if not rows:
        return ['pilot_without_treatments']
    reasons = []
    units: Dict[str, set] = {}
    for row in rows:
        units.setdefault(str(row['algorithm']).upper(), set()).add(unit_key(row['scenario'], row['seed']))
        if int(row['episodes']) < MIN_TRAIN_EPISODES:
            reasons.append(f"pilot_training_episodes_below_{MIN_TRAIN_EPISODES}:{row['treatment_id']}"
                           if 'treatment_id' in row else f'pilot_training_episodes_below_{MIN_TRAIN_EPISODES}')
    for algorithm, found in sorted(units.items()):
        if len(found) < MIN_PILOT_SEEDS:
            reasons.append(f'pilot_seeds_below_{MIN_PILOT_SEEDS}:{algorithm}:{len(found)}')
    return sorted(set(reasons))


# --- the trusted pilot attempts -----------------------------------------------------------------------------------

def pilot_attempts(artifacts: Path, manifest: Optional[Mapping] = None) -> Tuple[Dict[tuple, dict], List[str]]:
    """The trusted attempt of every pilot treatment, keyed by (ALGORITHM, SCENARIO, seed), and the refusals.

    The treatments and their attempts are those of ``stages/pilot_result.json``; the attempt of each is chosen by
    ``attempt_trust.select_trusted_attempt`` (the campaign's single trust rule), never by a completion flag.
    """
    from uc3m.application.training.attempt_trust import load_trust_contract, select_trusted_attempt
    artifacts = Path(artifacts)
    manifest = manifest if manifest is not None else (_read_json(artifacts/'campaign_manifest.json') or {})
    campaign_id = manifest.get('campaign_id')
    result = _read_json(artifacts/'stages'/'pilot_result.json')
    if not isinstance(result, dict) or not isinstance(result.get('treatments'), list):
        return {}, ['pilot_result_missing']
    contract = load_trust_contract(artifacts, campaign_id)
    chosen, refused = {}, []
    for treatment in result['treatments']:
        attempt, reasons = select_trusted_attempt(artifacts, campaign_id, treatment, contract=contract)
        if attempt is None:
            refused.append(f"untrusted_pilot_treatment:{treatment.get('treatment_id')}:{','.join(reasons)}")
            continue
        root = artifacts/attempt['path']
        resolved = _read_json(root/'resolved_treatment.json') or {}
        evidence = _read_json(root/'learning_evidence.json') or {}
        key = (str(resolved.get('algorithm')).upper(), str(resolved.get('scenario')).upper(), int(resolved['seed']))
        chosen[key] = {'attempt': root, 'path': attempt['path'], 'evidence': evidence, 'resolved': resolved}
    return chosen, refused


# SPEC-015 D-M3-36 (c): the gate is bound to the sha256 of each attempt it used.
def attempt_binding(artifacts: Path, attempts: Mapping[tuple, dict]) -> List[dict]:
    """The files the gate decided on: per attempt, the sha256 of completion.json and learning_evidence.json."""
    rows = []
    for (algorithm, scenario, seed), entry in sorted(attempts.items()):
        root = Path(entry['attempt'])
        rows.append({'algorithm': algorithm, 'unit': unit_key(scenario, seed), 'path': entry['path'],
                     'completion_sha256': _sha256(root/'completion.json'),
                     'learning_evidence_sha256': _sha256(root/'learning_evidence.json')})
    return rows


# --- training episodes ----------------------------------------------------------------------------------------------

# SPEC-015 D-M3-37: training episodes only, by declared phase; evaluations excluded; counts fail closed.
def train_rewards(evidence: Mapping, episodes, warmup: int):
    """The mean rewards of the training episodes of an attempt and the reasons it cannot be read (fail closed).

    Every episode row must carry ``training_phase`` (``warmup`` or ``train``; the native entrypoint records it from
    the supervised environment, WP-ALG ``set_training_phase``). Rows of an internal evaluation (``evaluation: true``)
    are excluded explicitly; the rest must be exactly ``episodes`` training plus ``warmup`` warm-up episodes.
    """
    rows = [e for e in (evidence.get('supervision') or {}).get('episode_kpis') or [] if isinstance(e, dict)]
    reasons = []
    rows = [e for e in rows if e.get('evaluation') is not True]
    if any('training_phase' not in e for e in rows):
        return [], ['episode_training_phase_missing']
    unknown = sorted({str(e['training_phase']) for e in rows} - {'warmup', 'train'})
    if unknown:
        reasons.append(f'unknown_training_phase:{",".join(unknown)}')
    if not isinstance(episodes, int) or len(rows) != episodes + int(warmup):
        reasons.append(f'episode_count_mismatch:{len(rows)}!={episodes}+{int(warmup)}')
    train = [e for e in rows if e['training_phase'] == 'train']
    if sum(1 for e in rows if e['training_phase'] == 'warmup') != int(warmup) or len(train) != episodes:
        reasons.append('warmup_or_train_count_mismatch')
    totals = [(e.get('reward_terms_mean') or {}).get('total') for e in train]
    if any(t is None or not math.isfinite(float(t)) for t in totals):
        reasons.append('train_reward_missing')
        totals = [t for t in totals if t is not None and math.isfinite(float(t))]
    return [float(t) for t in totals], reasons


# SPEC-015 D-M3-36 (b): pooled sigma across seeds with dof (T-1)(n-1); zero variance fails.
def pooled_noise(series) -> Tuple[Optional[float], int]:
    """(standard deviation of one episode difference pooled across seeds, degrees of freedom); (None, 0) if n<2 or T<2.

    At each transition the differences of the n seeds share the trend, so their sample variance (n-1 degrees of
    freedom) estimates the variance of one difference; the T-1 transitions are pooled: (T-1)(n-1) degrees of freedom.
    """
    import statistics
    length = min((len(s) for s in series), default=0)
    if len(series) < MIN_PILOT_SEEDS or length < MIN_TRAIN_EPISODES:
        return None, 0
    variances = [statistics.variance([s[t + 1] - s[t] for s in series]) for t in range(length - 1)]
    return (sum(variances)/len(variances)) ** 0.5, (length - 1)*(len(series) - 1)


def t_quantile(degrees_of_freedom: int, confidence: float = TREND_CONFIDENCE) -> float:
    from scipy import stats
    return float(stats.t.ppf(confidence, degrees_of_freedom))


# --- the gate -----------------------------------------------------------------------------------------------------

def _reference_row(reference, scenario, seed):
    for row in (reference or {}).get('rows') or []:
        if isinstance(row, dict) and unit_key(row.get('scenario', ''), row.get('seed', -1)) == unit_key(scenario, seed):
            return row
    return None


def _evaluation_row(evaluation, path):
    for row in (evaluation or {}).get('rows') or []:
        if isinstance(row, dict) and row.get('path') == path:
            return row
    return None


def _value(row, key='reward_mean'):
    value = (row or {}).get(key)
    return float(value) if isinstance(value, (int, float)) and math.isfinite(float(value)) else None


def pilot_learning_gate(artifacts: Path, algorithms, *, warmup=None, manifest=None, reference=_READ,
                        evaluation=_READ) -> dict:
    """The gate of the module docstring for ``algorithms``; ``reference``/``evaluation`` default to the recorded.

    The gate binds the attempts of ``algorithms`` only (SPEC-018 D-18.29: a chain's gate never names the attempts of
    another chain, which may still be training).
    """
    artifacts = Path(artifacts)
    manifest = manifest if manifest is not None else (_read_json(artifacts/'campaign_manifest.json') or {})
    if reference is _READ:
        reference = _read_json(artifacts/'stages'/NO_CONTROL_REFERENCE_FILE)
    if evaluation is _READ:
        evaluation = _read_json(artifacts/'stages'/FINAL_EVALUATION_FILE)
    warmup = dict(warmup or {})
    attempts, refused = pilot_attempts(artifacts, manifest)
    result = {}
    for name in algorithms:
        units, reasons = {}, [r for r in refused if f'/{name.lower()}/' in r or 'pilot_result' in r]
        for (algorithm, scenario, seed), entry in sorted(attempts.items()):
            if algorithm != name:
                continue
            rewards, read_reasons = train_rewards(entry['evidence'], entry['resolved'].get('episodes'),
                                                  int(warmup.get(name, 0)))
            reasons += [f'{unit_key(scenario, seed)}:{r}' for r in read_reasons]
            units[unit_key(scenario, seed)] = {
                'attempt': entry['path'], 'scenario': scenario, 'seed': seed, 'train_rewards': rewards,
                'improvement': (rewards[-1] - rewards[0]) if len(rewards) >= MIN_TRAIN_EPISODES else None,
                'no_control_reward': _value(_reference_row(reference, scenario, seed)),
                'final_evaluation_reward': _value(_evaluation_row(evaluation, entry['path'])),
                # SPEC-015 D-M3-58: the same comparison term by term (recorded, not decisive).
                'no_control_terms': (_reference_row(reference, scenario, seed) or {}).get('reward_terms_mean'),
                'final_evaluation_terms': (_evaluation_row(evaluation, entry['path']) or {}).get('reward_terms_mean')}
        if not units:
            reasons.append('no_trusted_pilot_attempt')
        usable = [row for row in units.values() if row['improvement'] is not None]
        if len(usable) < len(units):
            reasons.append('unit_with_fewer_than_two_training_episodes')
        sigma, dof = pooled_noise([row['train_rewards'] for row in usable])
        references = [row['no_control_reward'] for row in units.values()]
        evaluations = [row['final_evaluation_reward'] for row in units.values()]
        mean_reference = (sum(references)/len(references)) if units and None not in references else None
        scale_floor = (max(RELATIVE_SCALE_FRACTION*abs(mean_reference), MIN_TOLERANCE)
                       if mean_reference is not None else None)
        t_value = seed_tolerance = mean_tolerance = None
        if sigma is None:
            reasons.append('episode_noise_unavailable')
        elif sigma <= 0.0:
            reasons.append('episode_noise_zero')
        if sigma is not None and sigma > 0.0 and scale_floor is not None:
            t_value = t_quantile(dof)
            seed_tolerance = max(t_value*sigma, scale_floor)
            mean_tolerance = max(t_value*sigma/math.sqrt(len(usable)), scale_floor)
        mean_improvement = (sum(r['improvement'] for r in usable)/len(usable)) if usable else None
        for row in units.values():
            row['learns'] = bool(seed_tolerance is not None and row['improvement'] is not None
                                 and row['improvement'] > seed_tolerance)
        learning = sum(1 for row in units.values() if row['learns'])
        trend = bool(seed_tolerance is not None and units and learning*2 > len(units)
                     and mean_improvement is not None and mean_improvement > mean_tolerance)
        if mean_reference is None:
            reasons.append('no_control_reference_unavailable')
        control_reasons = ['final_evaluation_unavailable'] if units and None in evaluations else []
        mean_evaluation = every = majority = beats_mean = None
        if mean_reference is not None and units and None not in evaluations:
            mean_evaluation = sum(evaluations)/len(evaluations)
            for row in units.values():
                row['beats_no_control'] = row['final_evaluation_reward'] > row['no_control_reward']
            beating = sum(1 for row in units.values() if row['beats_no_control'])
            every, majority = beating == len(units), beating*2 > len(units)
            beats_mean = mean_evaluation - mean_reference > scale_floor
        control = bool(every and beats_mean)
        if CONTROL_DECIDES_PILOT:
            reasons += control_reasons
        decided = bool(trend and (control or not CONTROL_DECIDES_PILOT) and not reasons)
        result[name] = {'units': units, 'episode_noise': sigma, 'degrees_of_freedom': dof, 't_quantile': t_value,
                        'scale_floor': scale_floor, 'seed_tolerance': seed_tolerance,
                        'mean_tolerance': mean_tolerance, 'mean_improvement': mean_improvement,
                        'learning_units': learning, 'trend_passed': trend,
                        'mean_final_evaluation_reward': mean_evaluation, 'mean_no_control_reward': mean_reference,
                        'every_unit_beats_no_control': every, 'majority_beats_no_control': majority,
                        'mean_beats_no_control_by_margin': beats_mean, 'control_passed': control,
                        'control_decides': CONTROL_DECIDES_PILOT, 'control_reasons': control_reasons,
                        'reasons': sorted(set(reasons)), 'passed': decided}
    return {'rule': ('SPEC-015 D-M3-24(6), owner 2026-12-04, and D-M3-55, owner 2026-12-08: per algorithm, the '
                     'trend on training episodes only (warm-up and internal evaluations excluded; episode count must '
                     'match the plan) decides: a majority of units improve last-first by more than '
                     'max(t*sigma, scale_floor) and the mean improvement exceeds max(t*sigma/sqrt(n), scale_floor). '
                     'The control (deterministic evaluation of the final checkpoint against the no-control reference, '
                     'on every unit and on the mean by scale_floor) is recorded, not decisive; beating the no-control '
                     'reference is criterion C1 of the confirmatory analysis'),
            'control_decides': CONTROL_DECIDES_PILOT,
            'trend_confidence': TREND_CONFIDENCE, 'relative_scale_fraction': RELATIVE_SCALE_FRACTION,
            'min_tolerance': MIN_TOLERANCE, 'min_pilot_seeds': MIN_PILOT_SEEDS,
            'noise_model': ('reward = trend + independent episode noise; variance of one episode difference across '
                            'units at each transition, pooled over transitions, (T-1)(n-1) degrees of freedom'),
            'no_control_source': NO_CONTROL_SOURCE, 'evaluation_source': EVALUATION_SOURCE,
            'campaign_id': manifest.get('campaign_id'), 'spec_hash': manifest.get('spec_hash'),
            'attempts': [row for row in attempt_binding(artifacts, attempts)
                         if row['algorithm'] in {str(name).upper() for name in algorithms}],
            'no_control_reference_sha256': _sha256(artifacts/'stages'/NO_CONTROL_REFERENCE_FILE),
            'final_evaluation_sha256': _sha256(artifacts/'stages'/FINAL_EVALUATION_FILE),
            'passed': bool(algorithms) and all(result[name]['passed'] for name in algorithms),
            'algorithms': result}


# SPEC-015 D-M3-36 (c): recompute the trusted selection and compare it with the recorded binding.
def verify_pilot_gate(artifacts: Path, manifest: Mapping, algorithm: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    """Whether the recorded gate passed AND still binds this campaign and its trusted pilot attempts.

    SPEC-018 D-18.29: with ``algorithm``, only that algorithm's binding and attempts are compared, so a chain enters
    its screening when its own pilot is decided, whatever the other chains are doing.
    """
    artifacts = Path(artifacts)
    gate = read_pilot_gate(artifacts, algorithm)
    # SPEC-015 D-M3-67: an informative gate admits a decided result that did not pass; a missing or unreadable gate
    # (the pilot has not finished) never admits a tuning stage
    decided = isinstance(gate.get('attempts'), list) and bool(gate.get('campaign_id'))
    if gate.get('passed') is not True and (PILOT_GATE_BLOCKS or not decided):
        return False, gate.get('reason') or 'the pilot learning gate did not pass'
    if gate.get('campaign_id') != manifest.get('campaign_id') or gate.get('spec_hash') != manifest.get('spec_hash'):
        return False, 'the pilot learning gate belongs to another campaign identity'
    recorded = gate.get('attempts')
    if not isinstance(recorded, list) or not recorded:
        return False, 'the pilot learning gate names no attempt'
    attempts, refused = pilot_attempts(artifacts, manifest)
    if algorithm is not None:
        name = str(algorithm).upper()
        refused = [r for r in refused if f'/{name.lower()}/' in r or 'pilot_result' in r]
        attempts = {key: entry for key, entry in attempts.items() if key[0] == name}
        recorded = [row for row in recorded if isinstance(row, dict) and row.get('algorithm') == name]
        if not recorded:
            return False, f'the pilot learning gate names no attempt of {name}'
    if refused:
        return False, 'pilot attempts no longer trusted: ' + '; '.join(refused)
    if attempt_binding(artifacts, attempts) != recorded:
        return False, 'the pilot attempts or their completion/evidence changed after the gate was decided'
    return True, None


# --- reference and final evaluations (child processes) ----------------------------------------------------------

def _option(arguments, flag):
    arguments = [str(a) for a in arguments or []]
    return arguments[arguments.index(flag) + 1] if flag in arguments[:-1] else None


def _request(entry: dict) -> dict:
    resolved = entry['resolved']
    arguments = resolved.get('native_arguments') or []
    steps = _option(arguments, '--episode-time-steps')
    schema = _option(arguments, '--schema-path')
    catalog = resolved.get('scenario_catalog_path')
    if not schema or not catalog:
        raise ValueError(f"{entry['path']}: resolved treatment lacks the schema or the scenario catalog")
    return {'schema_path': schema, 'schema_sha256': _sha256(schema), 'scenario_catalog': catalog,
            'scenario': str(_option(arguments, '--scenario') or resolved.get('scenario')).upper(),
            'seed': int(_option(arguments, '--seed') or resolved['seed']),
            'steps': int(steps) if steps else int(resolved.get('episode_time_steps') or 0) or None}


def _matches(row, request, keys=('scenario', 'seed', 'steps', 'schema_path', 'schema_sha256')) -> bool:
    return isinstance(row, dict) and all(row.get(k) == request[k] for k in keys)


# SPEC-015 D-M3-36 (d): a stored row is reused only if scenario, seed, horizon and schema match.
# SPEC-015 D-M3-58: each row also keeps the reward per term, the scalar KPIs and the evaluator's provenance.
ROW_VALUE_KEYS = ('reward_mean', 'steps_taken', 'agents', 'split', 'reward_terms_mean', 'kpis', 'normalizer_sha256',
                  'split_sha256')


def _reference_order(row):
    return (str(row.get('scenario', '')), int(row.get('seed', -1)))


def _evaluation_order(row):
    return str(row.get('path', ''))


# SPEC-015 D-M3-54: the reference and evaluation children are independent; they run in parallel.
_EVALUATIONS_LOCK = __import__('threading').Lock()   # SPEC-018 D-18.29: chains share the two pilot files


def ensure_pilot_evaluations(artifacts: Path, project_root: Path, manifest=None, *, run,
                             workers: int = 1, algorithms=None) -> Tuple[dict, dict]:
    """The pilot references and evaluations; with ``algorithms`` (SPEC-018 D-18.29) only those attempts."""
    with _EVALUATIONS_LOCK:
        return _ensure_pilot_evaluations(artifacts, project_root, manifest, run=run, workers=workers,
                                         algorithms=algorithms)


def _ensure_pilot_evaluations(artifacts: Path, project_root: Path, manifest=None, *, run,
                              workers: int = 1, algorithms=None) -> Tuple[dict, dict]:
    """stages/pilot_no_control_reference.json and stages/pilot_final_evaluation.json for the trusted pilot.

    One child process per missing value, started by ``run`` (the composition root's ``run_pilot_child``): the
    no-control reference of each (scenario, seed), and the deterministic evaluation of the final checkpoint of each
    attempt. A recorded value is reused only for the same scenario, seed, horizon and schema (path and sha256), and
    an evaluation only for the same attempt and learning_evidence.json sha256.

    SPEC-015 D-M3-54: up to ``workers`` children run at once (the factura_v26 pilot ran its 12 one after another
    with the H100 idle). Each value is computed once, every child reads only its own inputs, and each file is
    rewritten atomically after each row, sorted by unit (references) or attempt path (evaluations), so the files
    equal the serial ones and a cut keeps the rows already computed. A failed child stops new launches; the
    running ones finish and are recorded, and the first error is raised (the gate then fails closed).
    """
    import threading
    from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
    from uc3m.application.training.persistence import write_json_atomic
    artifacts = Path(artifacts)
    stages = artifacts/'stages'
    attempts, _ = pilot_attempts(artifacts, manifest)
    if algorithms is not None:
        wanted = {str(name).upper() for name in algorithms}
        attempts = {key: entry for key, entry in attempts.items() if key[0] in wanted}
    reference_path, evaluation_path = stages/NO_CONTROL_REFERENCE_FILE, stages/FINAL_EVALUATION_FILE
    previous = _read_json(reference_path) or {}
    reference = {'policy': 'no_storage_reference', 'source': NO_CONTROL_SOURCE,
                 'rows': [r for r in previous.get('rows') or [] if isinstance(r, dict)]}
    previous = _read_json(evaluation_path) or {}
    evaluation = {'source': EVALUATION_SOURCE,
                  'rows': [r for r in previous.get('rows') or [] if isinstance(r, dict)]}
    # The missing values, references first (one per unit, not per algorithm), in the serial order.
    references, evaluations, units = [], [], set()
    for (algorithm, scenario, seed), entry in sorted(attempts.items()):
        request = _request(entry)
        unit = unit_key(request['scenario'], request['seed'])
        if unit not in units and not any(_matches(row, request) for row in reference['rows']):
            units.add(unit)
            references.append(request)
        evidence_sha256 = _sha256(Path(entry['attempt'])/'learning_evidence.json')
        if not any(_matches(row, request) and row.get('path') == entry['path']
                   and row.get('learning_evidence_sha256') == evidence_sha256 for row in evaluation['rows']):
            evaluations.append((algorithm, entry, request, evidence_sha256))
    lock = threading.Lock()

    def record_reference(request, value):
        with lock:
            key = unit_key(request['scenario'], request['seed'])
            reference['rows'] = [r for r in reference['rows']
                                 if unit_key(r.get('scenario', ''), r.get('seed', -1)) != key]
            reference['rows'].append({**request, **{k: value[k] for k in ROW_VALUE_KEYS if k in value}})
            reference['rows'].sort(key=_reference_order)
            write_json_atomic(reference_path, reference)

    def record_evaluation(algorithm, entry, request, evidence_sha256, value):
        with lock:
            evaluation['rows'] = [r for r in evaluation['rows'] if r.get('path') != entry['path']]
            evaluation['rows'].append({**request, 'algorithm': algorithm, 'path': entry['path'],
                                       'learning_evidence_sha256': evidence_sha256,
                                       **{k: value[k] for k in ROW_VALUE_KEYS + ('deterministic',) if k in value}})
            evaluation['rows'].sort(key=_evaluation_order)
            write_json_atomic(evaluation_path, evaluation)

    def reference_job(request):
        record_reference(request, run(Path(project_root), dict(request, policy='no_control')))

    def evaluation_job(algorithm, entry, request, evidence_sha256):
        value = run(Path(project_root), dict(request, policy='final_checkpoint', algorithm=algorithm,
                                             attempt_root=str(entry['attempt'])))
        record_evaluation(algorithm, entry, request, evidence_sha256, value)

    stop = threading.Event()

    def guarded(job, *args):
        if stop.is_set():
            return                                  # a value already failed: nothing new is launched
        try:
            job(*args)
        except BaseException:
            stop.set()
            raise

    jobs = [(reference_job, (r,)) for r in references] + [(evaluation_job, e) for e in evaluations]
    if jobs:
        with ThreadPoolExecutor(max_workers=max(1, min(int(workers), len(jobs)))) as pool:
            futures = [pool.submit(guarded, job, *args) for job, args in jobs]
            wait(futures, return_when=FIRST_EXCEPTION)
            wait(futures)                           # the running ones finish and are recorded
            failed = [f.exception() for f in futures if f.exception() is not None]
            if failed:
                raise failed[0]
    return reference, evaluation


# SPEC-015 D-M3-36 (d): launched through process_tree.run_child (M10) by the composition root
# (uc3m.application.training.cli.run_pilot_child, SPEC-015 D-M3-47); this layer only builds and reads the child.
def pilot_child_command(project_root: Path, request: dict) -> Tuple[List[str], Dict[str, str]]:
    """Command and environment of one reference or evaluation child process."""
    command = [sys.executable, '-B', '-m', 'uc3m.adapters.citylearn.no_control_reward',
               '--policy', request['policy'], '--schema-path', str(request['schema_path']),
               '--scenario', str(request['scenario']), '--seed', str(request['seed']),
               '--scenario-catalog', str(request['scenario_catalog'])]
    if request.get('steps'):
        command += ['--steps', str(request['steps'])]
    if request['policy'] == 'final_checkpoint':
        command += ['--algorithm', str(request['algorithm']), '--attempt-root', str(request['attempt_root'])]
    env = dict(os.environ, UC3M_SCENARIO_CATALOG=str(request['scenario_catalog']),
               PYTHONPATH=os.pathsep.join([str(project_root), str(Path(project_root)/'CityLearn'),
                                           os.environ.get('PYTHONPATH', '')]))
    return command, env


def pilot_child_value(request: dict, code: int, text: str) -> dict:
    """The JSON value of a finished child; raises when it failed or printed no value."""
    value = last_json_line(text)
    if code != 0 or not isinstance(value, dict) or _value(value) is None:
        raise ValueError(f"pilot {request['policy']} evaluation failed (exit {code}): {text[-500:]}")
    return value
