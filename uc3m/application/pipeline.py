"""Post-training pipeline of a fresh campaign: status, freeze, evaluate, analyze, deliver.

    python -m uc3m.application.pipeline status   --manifest outputs/campaigns/<alias>/campaign_manifest.json
    python -m uc3m.application.pipeline promote  --manifest ... --config configs/experiments/iquitos.yaml --workers 4
    python -m uc3m.application.pipeline freeze   --manifest ... --config configs/experiments/iquitos.yaml
    python -m uc3m.application.pipeline evaluate --manifest ... --stage confirm --split validation_2024 --workers 4
    python -m uc3m.application.pipeline analyze  --manifest ... --stage confirm --split validation_2024
    python -m uc3m.application.pipeline select   --manifest ... --stage confirm --split validation_2024
    python -m uc3m.application.pipeline deliver  --manifest ... --destination outputs/deliveries/<name>

Composition only: acceptance is ``fresh_acceptance.treatment_trust_reasons`` (through
the results catalog), evaluation is ``frozen_evaluation.evaluate_frozen``, hyperparameter
selection is ``fresh_tuning.select_hyperparameters``, statistics are
``fresh_analysis.analyze_campaign``, the model candidate is
``model_selection.select_best_model`` and the delivery is
``report_fresh_campaign.build_fresh_delivery``. ``read_verified_analysis`` is the one
reader of a published analysis; ``tools/eval/build_campaign_statistical_report.py``
formats what it returns. Nothing here trains: the only training path is
``uc3m.application.training.cli``. No result is overwritten.
Frozen evaluations of different attempts are independent (each writes inside its own
attempt), so they run in parallel worker processes. The last stdout line is JSON; exit
code 0 means done, 2 means refused with a reason.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
import uuid
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
VALIDATION_SPLIT = 'validation_2024'


def _validate_stage_split(stage, split):
    from uc3m.domain.campaigns import STAGES
    if stage not in STAGES or split not in (
            'train_2023', 'validation_2024', 'test_2025'):
        raise ValueError('unknown stage or split')


def _read(path: Path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _campaign_root(manifest_path: Path, project_root: Path) -> Path:
    """The frozen dataset folder (split manifest, splits, normalizer) the campaign recorded."""
    from uc3m.application.dataset.provenance import contained_path
    record = _read(manifest_path)['inputs']['split_manifest']
    return contained_path(project_root, record['path']).parent


def stage_status(manifest_path: Path) -> List[Dict[str, object]]:
    """Every listed attempt of the campaign with the verdict of the single trust rule."""
    from uc3m.application.evaluation.results_catalog import discover_attempts
    return [{'stage': a.stage, 'treatment_id': a.treatment_id, 'planned_treatment_id': a.planned_treatment_id,
             'algorithm': a.algorithm, 'scenario': a.scenario,
             'seed': a.seed, 'attempt_id': a.attempt_id, 'attempt_root': str(a.attempt_root),
             'accepted': a.accepted, 'reasons': list(a.reasons)}
            for a in discover_attempts(manifest_path, accepted_only=False)]


def default_evaluate(attempt_root, split_id, campaign_root, **kwargs):
    """Module-level (picklable) wrapper: each worker process imports the evaluator and builds
    its own CityLearn adapters (this module is a composition root, like training/cli.py)."""
    from uc3m.adapters.citylearn.frozen_adapters import BILL_TARIFFS, citylearn_frozen_adapters
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.evaluation.frozen_evaluation import evaluate_frozen
    manifest = next((p/'campaign_manifest.json' for p in Path(attempt_root).parents
                     if (p/'campaign_manifest.json').is_file()), None)
    bill_table = (_read(manifest).get('inputs') or {}).get('bill_tariffs') if manifest else None
    path = contained_path(PROJECT_ROOT, bill_table['path']) if bill_table else BILL_TARIFFS
    return evaluate_frozen(attempt_root, split_id, campaign_root, adapters=citylearn_frozen_adapters(path), **kwargs)


def _evaluate_one(evaluate: Callable, attempt_root: str, split: str, campaign_root: str) -> Optional[str]:
    try:
        evaluate(Path(attempt_root), split, Path(campaign_root))
    except Exception as exc:  # noqa: BLE001 - every refusal is reported, never hidden
        return f'{type(exc).__name__}: {exc}'
    return None


def require_selection_before_test(manifest_path: Path) -> None:
    """The model is selected on validation before anyone sees the test results (FR-005.6, design section 8)."""
    from uc3m.application.dataset.provenance import contained_path
    manifest_path = Path(manifest_path)
    record = (_read(manifest_path).get('analyses') or {}).get(f'confirm:{VALIDATION_SPLIT}')
    selection = None if record is None else contained_path(manifest_path.parent, record['path']).parent/'model_selection.json'
    if selection is None or not selection.is_file():
        raise PermissionError(f'test_2025 opens after the selection on {VALIDATION_SPLIT}: analyze and select confirm first')


def evaluate_stage(manifest_path: Path, *, project_root: Path = PROJECT_ROOT, stage: str = 'confirm',
                   split: str = VALIDATION_SPLIT, evaluate: Callable = default_evaluate,
                   workers: int = 1, algorithms: Optional[Sequence[str]] = None) -> Dict[str, object]:
    """Frozen evaluation of every accepted attempt of ``stage`` on ``split``; existing ones are kept.

    SPEC-018 D-18.29: with ``algorithms`` only their attempts (one chain of the campaign).
    """
    from uc3m.application.evaluation.results_catalog import discover_attempts, read_evaluation_report
    from uc3m.application.training.attempt_trust import load_trust_contract
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise ValueError('workers must be a positive integer')
    _validate_stage_split(stage, split)
    if split == 'test_2025':
        # Total audit 2026-12-08 (high, FR-005.6): only confirm is evaluated on the held-out year, and only after the
        # selection on validation; hpo or sensitivity on test_2025 passed the freeze lock alone.
        if stage != 'confirm':
            raise PermissionError(f'test_2025 is evaluated for confirm only, not for {stage}')
        require_selection_before_test(manifest_path)
    manifest_path = Path(manifest_path)
    campaign_root = _campaign_root(manifest_path, Path(project_root))
    contract = load_trust_contract(manifest_path.parent, _read(manifest_path)['campaign_id'])
    if contract.reasons:
        raise PermissionError('campaign contract refused: ' + ', '.join(contract.reasons))
    planned = contract.stages.get(stage)
    if not planned:
        raise ValueError(f'{stage} has no planned treatments in this campaign')
    promoted = promoted_treatment_ids(manifest_path, stage)
    if promoted is not None:
        # factura_v16: only the promoted candidates of a promoted stage are trained, so only they are planned.
        planned = [treatment_id for treatment_id in planned if treatment_id in promoted]
    if algorithms is not None:
        planned = [treatment_id for treatment_id in planned if _algorithm_of(treatment_id) in _lowered(algorithms)]
    attempts = {a.planned_treatment_id: a for a in discover_attempts(manifest_path, accepted_only=False)
                if a.stage == stage}
    pending, existing, failed, infeasible = [], [], [], []
    for treatment_id in planned:
        attempt = attempts.get(treatment_id)
        if attempt is not None and not attempt.accepted and _settled(attempt, stage):
            # SPEC-015 D-M3-23: settled as infeasible by a scientific criterion; nothing to evaluate, and the
            # selection reads it as an infeasible row (fresh_tuning._feasible), never as a missing one.
            infeasible.append(treatment_id)
            continue
        if attempt is None or not attempt.accepted:
            reason = 'training_result_not_available' if attempt is None else ', '.join(attempt.reasons)
            failed.append({'treatment_id': treatment_id, 'reason': reason,
                           'attempt': str(attempt.attempt_root) if attempt else None})
            continue
        try:
            measurement = read_evaluation_report(attempt, split, require_full_split=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failed.append({'attempt': str(attempt.attempt_root), 'treatment_id': treatment_id,
                           'reason': f'existing evaluation artifact failed verification: {exc}'})
            continue
        if measurement is not None:
            existing.append(attempt.treatment_id)
        else:
            pending.append(attempt)
    jobs = [(evaluate, str(a.attempt_root), split, str(campaign_root)) for a in pending]
    if workers == 1 or len(jobs) <= 1:
        errors = [_evaluate_one(*job) for job in jobs]
    else:
        # SPEC-018 D-18.29(8): spawn, never fork. The independent chains run in threads of the CLI; a forked worker
        # copies the locks those threads hold (stdout, logging) and can hang forever on the first print.
        import multiprocessing
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs)),
                                 mp_context=multiprocessing.get_context('spawn')) as pool:
            errors = list(pool.map(_evaluate_one, *zip(*jobs)))
    evaluated = []
    for attempt, error in zip(pending, errors):
        if error is None:
            try:
                if read_evaluation_report(attempt, split, require_full_split=True) is None:
                    raise ValueError('no canonical report was written')
            except (OSError, ValueError, KeyError, TypeError) as exc:
                error = f'new evaluation artifact failed verification: {exc}'
        if error is None:
            evaluated.append(attempt.treatment_id)
        else:
            failed.append({'attempt': str(attempt.attempt_root), 'treatment_id': attempt.treatment_id, 'reason': error})
    return {'stage': stage, 'split': split, 'planned': len(planned),
            'evaluated': evaluated, 'existing': existing, 'infeasible': infeasible, 'failed': failed}


def _lowered(algorithms) -> set:
    return {str(name).lower() for name in algorithms}


def _algorithm_of(treatment_id: str) -> str:
    """The algorithm segment of a planned treatment id (``stage/alg/scenario[/candidate]/seed_k``)."""
    parts = str(treatment_id).split('/')
    return parts[1] if len(parts) > 1 else ''


def _settled(attempt, stage: str) -> bool:
    """Whether the attempt's own completion.json settles its treatment as infeasible (SPEC-015 D-M3-23)."""
    from uc3m.application.training.fresh_campaign import settled_by_criterion
    try:
        decision = _read(Path(attempt.attempt_root)/'completion.json')
    except (OSError, ValueError):
        return False
    return isinstance(decision, dict) and settled_by_criterion(decision, stage)


def promoted_treatment_ids(manifest_path: Path, stage: str):
    """Treatment ids of the promoted candidates when ``stage`` trains only those, else None."""
    from uc3m.application.training.fresh_campaign import load_hpo_promotion, promoted_rows, promotion_stage
    manifest_path = Path(manifest_path)
    manifest = _read(manifest_path)
    plan = promotion_stage(manifest)
    if plan is None or plan[0] != stage:
        return None
    rows = _read(manifest_path.parent/manifest['stages'][stage]['path'])['treatments']
    return {row['treatment_id'] for row in promoted_rows(rows, load_hpo_promotion(manifest_path.parent, manifest))}


def _validation_rows(manifest_path: Path, campaign_id: str, stage: str = 'hpo') -> Dict[str, List[dict]]:
    """One validation row per listed treatment of ``stage``; unaccepted or unevaluated ones stay infeasible."""
    from uc3m.application.evaluation.results_catalog import discover_attempts, read_evaluation_report
    from uc3m.application.training.fresh_tuning import VALIDATION_SPLIT as SELECTION_SPLIT, validation_row
    rows: Dict[str, List[dict]] = {}
    for attempt in discover_attempts(manifest_path, accepted_only=False):
        if attempt.stage != stage:
            continue
        treatment = _read(attempt.attempt_root/'resolved_treatment.json')
        completion = _read(attempt.attempt_root/'completion.json') if attempt.accepted else {}
        folder = attempt.attempt_root/'evaluation'/SELECTION_SPLIT
        report, digest = {}, ''
        measurement = read_evaluation_report(attempt, SELECTION_SPLIT, require_full_split=True) if attempt.accepted else None
        if measurement is not None:
            report, _ = measurement
            digest = hashlib.sha256((folder/'evaluation_manifest.json').read_bytes()).hexdigest()
        rows.setdefault(attempt.algorithm, []).append(validation_row(
            treatment, completion, report, evaluation_manifest_sha256=digest, split=SELECTION_SPLIT,
            campaign_id=campaign_id))
    return rows


# SPEC-015 D-M3-60 (owner 2026-12-08, «sí, con margen 0»): rule registered before the HPO, applied at the freeze.
STOP_RULE_FILE = 'stop_rule_before_confirm.json'
STOP_RULE_MARGIN = 0.0
STOP_RULE = ('SPEC-015 D-M3-60: confirm and sensitivity train only if at least one frozen configuration beats the '
             'no-control reference (no_storage_reference) on validation_2024: the mean over its hpo validation rows '
             'of the mean of the three axis gains against that reference (weights 1/3, as the HPO selection score) '
             'must exceed the margin 0')


def stop_rule_before_confirm(manifest_path: Path, freezes) -> Dict[str, object]:
    """SPEC-015 D-M3-60: whether any frozen configuration beats the no-control reference on validation_2024.

    Reads the hpo validation reports of each algorithm's chosen candidate (``reason.chosen`` of its freeze) and
    writes ``stages/stop_rule_before_confirm.json``. A candidate without a complete, finite set of reference gains
    counts as not beating it, so the rule fails closed.
    """
    from uc3m.application.evaluation.fresh_analysis import NO_CONTROL_REFERENCE
    from uc3m.application.evaluation.results_catalog import discover_attempts, read_evaluation_report
    from uc3m.application.training.fresh_tuning import AXES, VALIDATION_SPLIT as SELECTION_SPLIT
    from uc3m.application.training.persistence import write_json_atomic
    manifest_path = Path(manifest_path)
    chosen = {f.algorithm: json.loads(f.reason or '{}').get('chosen') for f in freezes}
    values: Dict[str, List[Optional[float]]] = {name: [] for name in chosen}
    for attempt in discover_attempts(manifest_path, accepted_only=True):
        if attempt.stage != 'hpo' or attempt.algorithm not in chosen:
            continue
        treatment = _read(attempt.attempt_root/'resolved_treatment.json')
        if treatment.get('candidate') != chosen[attempt.algorithm]:
            continue
        measurement = read_evaluation_report(attempt, SELECTION_SPLIT, require_full_split=True)
        gains = ((measurement[0].get('axis_gains_by_reference') or {}).get(NO_CONTROL_REFERENCE) or {}
                 if measurement is not None else {})
        axis = [gains.get(a) for a in AXES]
        ok = all(g is not None and np.isfinite(float(g)) for g in axis)
        values[attempt.algorithm].append(float(np.mean([float(g) for g in axis])) if ok else None)
    by_algorithm = {}
    for name, rows in values.items():
        complete = bool(rows) and None not in rows
        mean = float(np.mean(rows)) if complete else None
        by_algorithm[name] = {'candidate': chosen[name], 'rows': len(rows), 'mean_gain_vs_no_control': mean,
                              'beats_no_control': bool(complete and mean > STOP_RULE_MARGIN)}
    # SPEC-018 D-18.29: each algorithm decides its rule when its own freeze is published; the others stay as recorded.
    path = manifest_path.parent/'stages'/STOP_RULE_FILE
    try:
        recorded = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except (OSError, ValueError):
        recorded = {}
    merged = {**dict(recorded.get('algorithms') or {}), **by_algorithm} if isinstance(recorded, dict) else by_algorithm
    result = {'rule': STOP_RULE, 'margin': STOP_RULE_MARGIN, 'split': SELECTION_SPLIT,
              'algorithms': dict(sorted(merged.items())),
              'passed': any(v['beats_no_control'] for v in merged.values())}
    write_json_atomic(path, result)
    return result


def freeze_hpo(manifest_path: Path, config_path: Path, project_root: Path = PROJECT_ROOT, *,
               algorithms: Optional[Sequence[str]] = None) -> Dict[str, object]:
    """Select and freeze one configuration per algorithm on validation; any blocked algorithm blocks all.

    SPEC-018 D-18.29: with ``algorithms`` only those are selected and frozen (one chain); the test split opens when
    every algorithm of the campaign is frozen.
    """
    from uc3m.application.training.fresh_campaign import (build_dag, load_campaign_config, load_hpo_promotion,
                                                          promotion_stage, write_configuration_freezes)
    from uc3m.application.training.fresh_tuning import SelectionBlocked, protocol_from_dag, select_hyperparameters
    manifest_path = Path(manifest_path)
    campaign_id = _read(manifest_path)['campaign_id']
    config = load_campaign_config(Path(config_path), Path(project_root))
    if config['campaign_id'] != campaign_id:
        raise PermissionError(f"config {config['campaign_id']} is not the campaign {campaign_id}")
    manifest = _read(manifest_path)
    promoted = None
    if promotion_stage(manifest) is not None:
        # SPEC-015 D-M3-12: the configuration is selected among the candidates the screening promoted.
        if not manifest.get('hpo_promotion'):
            return {'status': 'refused', 'reason': 'hpo_promotion_missing',
                    'action': 'train hpo_screen and hpo (the hpo launch promotes first), then freeze'}
        promoted = load_hpo_promotion(manifest_path.parent, manifest)
    scope = None if algorithms is None else {str(a) for a in algorithms}
    if scope is not None and promoted is not None and scope - set(promoted):
        return {'status': 'refused', 'reason': 'hpo_promotion_missing', 'algorithms': sorted(scope - set(promoted)),
                'action': 'train hpo_screen and hpo of these algorithms (the hpo launch promotes first), then freeze'}
    protocol = protocol_from_dag(build_dag(config, Path(project_root)), campaign_id, promoted=promoted)
    rows = _validation_rows(manifest_path, campaign_id)
    if scope is not None:
        rows = {name: value for name, value in rows.items() if name in scope}
    # Total audit 2026-12-08 (high): a trained attempt without its validation evaluation (a worker lost to memory, a
    # cut) counted silently as infeasible and the freeze chose among the rest; the freeze now refuses until every
    # trained attempt of the stage is evaluated.
    unevaluated = sorted(f"{r['algorithm']}/{r['candidate']}/{r['scenario']}/seed_{r['seed']}"
                         for algorithm_rows in rows.values() for r in algorithm_rows
                         if r['training_complete'] and not r['evaluation_manifest_sha256'])
    if unevaluated:
        return {'status': 'refused', 'reason': 'hpo_evaluation_incomplete', 'unevaluated': unevaluated,
                'action': 'evaluate the hpo stage on validation_2024 (pipeline evaluate --stage hpo), then freeze'}
    freezes, blocked = [], {}
    for algorithm in sorted(protocol.expected):
        if scope is not None and algorithm not in scope:
            continue
        try:
            freezes.append(select_hyperparameters(rows.get(algorithm, []), protocol))
        except (SelectionBlocked, ValueError) as refused:
            blocked[algorithm] = str(refused)
    if blocked:
        return {'status': 'refused', 'reason': 'hpo_selection_blocked', 'blocked': blocked}
    from uc3m.application.training.fresh_campaign import _PUBLICATION_LOCK
    with _PUBLICATION_LOCK:   # SPEC-018 D-18.29: the chains of one process publish freezes and the rule in turn
        written = write_configuration_freezes(manifest_path, freezes)
        stop_rule = stop_rule_before_confirm(manifest_path, freezes)     # SPEC-015 D-M3-60
        # SPEC-018 D-18.29: the held-out year opens only when every algorithm of the campaign is frozen, not every
        # algorithm promoted so far (a chain may freeze while a slower one still screens).
        if set(written['freeze_hashes']) >= set(_read(manifest_path).get('optimizer_owners') or protocol.expected):
            from uc3m.application.evaluation.test_access import write_test_unlock
            write_test_unlock(manifest_path)
    return {'status': 'ok', 'frozen': {f.algorithm: f.freeze_hash() for f in freezes}, 'manifest': written,
            'stop_rule': stop_rule}


def promote_hpo(manifest_path: Path, config_path: Path, project_root: Path = PROJECT_ROOT, *,
                workers: int = 1, evaluate: Callable = default_evaluate,
                algorithms: Optional[Sequence[str]] = None) -> Dict[str, object]:
    """Evaluate the screening stage on validation and publish the promoted candidates (SPEC-015 D-M3-12).

    Successive halving with one rung (Jamieson and Talwalkar 2016; Li et al. 2018; Li et al. 2020): the
    selection score ranks the hpo_screen candidates of each algorithm and the best ceil(n/eta) feasible
    ones train the hpo stage. An existing promotion is verified and returned, never recomputed. Any
    algorithm without a feasible candidate, or an incomplete evaluation, refuses the promotion.
    """
    from uc3m.application.training.fresh_campaign import (build_dag, load_campaign_config, load_hpo_promotion,
                                                          promotion_stage, write_hpo_promotion)
    from uc3m.application.training.fresh_tuning import (VALIDATION_SPLIT as SELECTION_SPLIT, SelectionBlocked,
                                                        promote_candidates, protocol_from_dag)
    manifest_path = Path(manifest_path)
    manifest = _read(manifest_path)
    plan = promotion_stage(manifest)
    if plan is None:
        raise PermissionError('this campaign declares no promotion')
    stage, source, eta = plan
    scope = None if algorithms is None else {str(a) for a in algorithms}
    if manifest.get('hpo_promotion'):
        published = load_hpo_promotion(manifest_path.parent, manifest)
        # SPEC-018 D-18.29: an algorithm already promoted is reused; another one is promoted now.
        if scope is None or scope <= set(published):
            return {'status': 'ok', 'stage': stage, 'from': source, 'eta': eta, 'reused': True,
                    'promoted': published if scope is None else {n: published[n] for n in sorted(scope)}}
        scope = scope - set(published)
    config = load_campaign_config(Path(config_path), Path(project_root))
    if config['campaign_id'] != manifest['campaign_id']:
        raise PermissionError(f"config {config['campaign_id']} is not the campaign {manifest['campaign_id']}")
    evaluated = evaluate_stage(manifest_path, project_root=project_root, stage=source, split=SELECTION_SPLIT,
                               evaluate=evaluate, workers=workers, algorithms=scope)
    if evaluated['failed']:
        return {'status': 'refused', 'reason': f'{source}_evaluation_incomplete', 'evaluation': evaluated}
    protocol = protocol_from_dag(build_dag(config, Path(project_root)), manifest['campaign_id'], stage=source)
    rows = _validation_rows(manifest_path, manifest['campaign_id'], stage=source)
    entries, blocked = [], {}
    for algorithm in sorted(protocol.expected):
        if scope is not None and algorithm not in scope:
            continue
        try:
            entries.append(promote_candidates(rows.get(algorithm, []), protocol, eta))
        except (SelectionBlocked, ValueError) as refused:
            blocked[algorithm] = str(refused)
    if blocked:
        return {'status': 'refused', 'reason': 'promotion_blocked', 'blocked': blocked}
    record = write_hpo_promotion(manifest_path, entries)
    return {'status': 'ok', 'stage': stage, 'from': source, 'eta': eta, 'reused': False, 'manifest': record,
            'promoted': {entry['algorithm']: entry['promoted'] for entry in entries},
            'evaluated': len(evaluated['evaluated']), 'existing': len(evaluated['existing'])}


def analyze_stage(manifest_path: Path, *, stage: str = 'confirm', split: str = VALIDATION_SPLIT,
                  protocol=None, candidate: Optional[str] = None, publish_incomplete: bool = True) -> Path:
    """Seed table and scientific report of ``stage`` on ``split``, hashed in analysis_manifest.json.

    Sensitivity variants share scenario and seed, so each one is analyzed apart (``candidate``, e.g. p055). An analysis
    is never overwritten: without ``publish_incomplete`` an incomplete one is refused, so it cannot block the complete
    analysis that follows once the missing attempts or evaluations exist.
    """
    from uc3m.application.training.lock import run_lock
    from uc3m.application.dataset.provenance import contained_path
    _validate_stage_split(stage, split)
    with run_lock(contained_path(Path(manifest_path).parent, '.analysis.lock')):
        return _analyze_stage(manifest_path, stage=stage, split=split, protocol=protocol, candidate=candidate,
                              publish_incomplete=publish_incomplete)


def _analyze_stage(manifest_path, *, stage, split, protocol, candidate=None, publish_incomplete=True):
    from uc3m.application.evaluation.fresh_analysis import analyze_campaign
    from uc3m.application.evaluation.analysis_acceptance import protocol_for_stage
    from uc3m.application.evaluation.results_catalog import build_seed_table
    from uc3m.application.training.persistence import write_json_atomic
    from uc3m.application.evaluation.results_catalog import audit_stage_evaluations
    manifest_path = Path(manifest_path)
    if stage == 'sensitivity' and not candidate:
        raise ValueError('sensitivity variants share scenario and seed: analyze one with --candidate (e.g. p055)')
    suffix = f'_{candidate}' if candidate else ''
    folder = manifest_path.parent/'analysis'/f'{stage}_{split}{suffix}'
    if folder.exists():
        raise FileExistsError(f'{folder} exists; an analysis is never overwritten')
    full_split = requires_full_split(stage, split)
    audit = audit_stage_evaluations(manifest_path, stage=stage, split=split, require_full_split=full_split,
                                    candidate=candidate)
    # A changed evaluation stops the analysis while the evidence can still be restored: an
    # analysis is never overwritten, so publishing it as incomplete could not be undone.
    changed = [a for a in audit if a.evaluation_unverified]
    if changed:
        raise ValueError('evaluation evidence does not verify, nothing was analyzed: ' + describe_exclusions(changed))
    table = build_seed_table(manifest_path, stage=stage, split=split, require_full_split=full_split,
                             candidate=candidate)
    protocol = protocol or protocol_for_stage(manifest_path, stage, split)
    report = analyze_campaign(table, protocol)
    if report.decisions.get('scientifically_complete') is not True and not publish_incomplete:
        excluded = [a for a in audit if not a.included]
        raise ValueError(f'analysis incomplete, nothing was published; {len(excluded)} attempts do not count: '
                         + describe_exclusions(excluded))
    staging = folder.with_name(folder.name + '.partial_' + uuid.uuid4().hex)
    staging.mkdir(parents=True)
    manifest = _read(manifest_path)
    complete = report.decisions.get('scientifically_complete') is True
    scientific = complete and stage == 'confirm' and split == 'test_2025'
    payloads = {'seed_table.json': {'campaign_id': manifest['campaign_id'], 'stage': stage, 'split': split,
                                    'rows': [dict(r) for r in table.rows]},
                'scientific_report.json': {**report.as_dict(), 'campaign_id': manifest['campaign_id'],
                                           'excluded_attempts': [a.as_dict() for a in audit if not a.included],
                                           'status': ('scientifically_complete' if scientific else
                                                      'analysis_complete' if complete else 'incomplete')}}
    digests = {}
    for name, payload in payloads.items():
        path = staging/name
        path.write_bytes((json.dumps(payload, indent=2, default=str)).encode('utf-8'))
        digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (staging/'analysis_manifest.json').write_bytes((json.dumps(
        {'campaign_id': manifest['campaign_id'], 'spec_hash': manifest['spec_hash'],
         'stage': stage, 'split': split, 'protocol': dataclasses.asdict(protocol), 'files': digests},
        indent=2)).encode('utf-8'))
    manifest.setdefault('analyses', {})[f'{stage}:{split}' + (f':{candidate}' if candidate else '')] = {
        'path': (folder/'analysis_manifest.json').relative_to(manifest_path.parent).as_posix(),
        'sha256': hashlib.sha256((staging/'analysis_manifest.json').read_bytes()).hexdigest()}
    # Register before publication: a cut leaves a missing, rejected reference;
    # a fresh staging can be produced without overwriting a published analysis.
    write_json_atomic(manifest_path, manifest)
    staging.rename(folder)
    return folder


def requires_full_split(stage: str, split: str) -> bool:
    return stage == 'confirm' and split == 'test_2025'


def describe_exclusions(audit) -> str:
    return '; '.join(f"{a.treatment_id}: {', '.join(a.reasons)}" for a in audit)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclasses.dataclass(frozen=True)
class VerifiedAnalysis:
    """A published analysis that still equals what its attempts and the statistics engine give."""
    stage: str
    split: str
    folder: Path
    manifest_sha256: str
    protocol: object
    table: object
    report: Dict[str, object]


def read_verified_analysis(manifest_path: Path, stage: str, split: str) -> VerifiedAnalysis:
    """The registered analysis of ``stage`` on ``split``, or ValueError naming the broken link.

    Checks the digests of the chain, then rebuilds the seed table from the attempts through
    the trust rule and recomputes the statistics, so a change made after the analysis, or a
    figure rewritten together with its digests, is refused.
    """
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.evaluation.analysis_acceptance import protocol_for_stage, verify_scientific_analysis
    from uc3m.application.evaluation.fresh_analysis import analyze_campaign
    from uc3m.application.evaluation.results_catalog import build_seed_table
    from uc3m.domain.campaigns import canonical_hash
    _validate_stage_split(stage, split)
    manifest_path = Path(manifest_path)
    manifest = _read(manifest_path)
    record = (manifest.get('analyses') or {}).get(f'{stage}:{split}')
    if not isinstance(record, dict) or not {'path', 'sha256'} <= set(record):
        raise ValueError(f'no registered analysis of {stage}:{split}; run pipeline analyze first')
    path = contained_path(manifest_path.parent, record['path'])
    if not path.is_file() or _sha256(path) != record['sha256']:
        raise ValueError(f'{path.name} is missing or differs from the digest registered in the campaign')
    analysis = _read(path)
    if (analysis.get('campaign_id') != manifest.get('campaign_id') or analysis.get('spec_hash') != manifest.get('spec_hash')
            or analysis.get('stage') != stage or analysis.get('split') != split):
        raise ValueError(f'{path.name} belongs to another campaign, stage or split')
    files = analysis.get('files') or {}
    if set(files) != {'scientific_report.json', 'seed_table.json'}:
        raise ValueError(f'{path.name} does not record exactly scientific_report.json and seed_table.json')
    for name, digest in sorted(files.items()):
        file = contained_path(path.parent, name)
        if not file.is_file() or _sha256(file) != digest:
            raise ValueError(f'{name} is missing or differs from {path.name}')
    report, stored = _read(path.parent/'scientific_report.json'), _read(path.parent/'seed_table.json')
    table = build_seed_table(manifest_path, stage=stage, split=split,
                             require_full_split=requires_full_split(stage, split))
    if canonical_hash([dict(r) for r in table.rows]) != canonical_hash(stored.get('rows')):
        raise ValueError('seed_table.json differs from the seed table of the verified attempts')
    protocol = protocol_for_stage(manifest_path, stage, split)
    if analysis.get('protocol') != json.loads(json.dumps(dataclasses.asdict(protocol))):
        raise ValueError(f'{path.name} used another protocol than the one the campaign fixes')
    expected = analyze_campaign(table, protocol).as_dict()
    if canonical_hash({key: report.get(key) for key in expected}) != canonical_hash(expected):
        raise ValueError('scientific_report.json differs from the statistics recomputed from the seed table')
    if report.get('status') == 'scientifically_complete' and not verify_scientific_analysis(
            manifest_path, analysis_manifest=path):
        raise ValueError('scientifically_complete analysis refused by verify_scientific_analysis')
    return VerifiedAnalysis(stage, split, path.parent, record['sha256'], protocol, table, report)


def dominates(family: Dict[str, List[dict]], scenario: str, endpoint: str, algorithm: str,
              others: Sequence[str]) -> bool:
    """``algorithm`` beats each of ``others`` on one endpoint: a confirmatory pair (Holm, with its
    omnibus also significant after Holm, design section 8) whose paired rank-biserial favours it.

    The direction is the one the paired Wilcoxon tested (SPEC-015 D-M3-28, I2): the rank-biserial of the
    signed-rank sums of first - second, positive when the first algorithm of ``pair`` is better. Cliff's
    delta compares the marginal distributions and stays descriptive.
    """
    pairs = {r['pair']: r for r in family.get('pairwise') or []
             if r['scenario'] == scenario and r['endpoint'] == endpoint}
    if not others:
        return False
    for other in others:
        row, sign = pairs.get(f'{algorithm}-{other}'), 1
        if row is None:
            row, sign = pairs.get(f'{other}-{algorithm}'), -1
        if row is None or row.get('confirmatory') is not True or row.get('rank_biserial') is None:
            return False
        if sign*row['rank_biserial'] <= 0:
            return False
    return True


def selection_inference(report: Dict[str, object], protocol) -> Dict[str, object]:
    """The input of select_best_model: a winner only if it dominates on all three axes.

    Every algorithm is checked (not only a descriptive leader). Per-axis decisions stay in the
    statistical report. Design section 8 forbids a universal winner when results are not
    distinguishable; requiring every axis is that reading.
    """
    family = report.get('test_families') or {}
    endpoints = tuple(protocol.confirmatory_endpoints)
    p_values = [r['p_holm'] for r in family.get('omnibus') or [] if (r['scenario'], r['endpoint']) in endpoints]
    if len(p_values) != len(endpoints) or not endpoints:
        raise ValueError('selection needs the omnibus test of every confirmatory axis')
    winners = [a for a in protocol.algorithms
               if all(dominates(family, scenario, endpoint, a, [o for o in protocol.algorithms if o != a])
                      for scenario, endpoint in endpoints)]
    return {'omnibus_p_holm': max(p_values), 'posthoc_significant': len(winners) == 1,
            'winner': winners[0] if len(winners) == 1 else None,
            'rule': 'confirmatory and favourable (paired rank-biserial) against every other algorithm on all '
                    'three axes'}


def _hypervolume_of_means(vectors, protocol) -> Dict[str, object]:
    """Hypervolume of the point of per-axis seed means and its BCa bootstrap (SPEC-015 D-M3-28, I1).

    The three axes come from three independent trainings (E1, E2 and E3), so a seed id pairs nothing
    across them: the estimate is the hypervolume of [mean E1, mean E2, mean E3] (oriented gains, the
    common reference HV_REFERENCE) and the bootstrap resamples each axis's seed vector independently
    (paired=False), with the protocol's seed and number of resamples.
    """
    import warnings
    from scipy import stats
    from uc3m.application.evaluation.fresh_analysis import AXES, HV_REFERENCE, clip_gains, hypervolume
    means = [float(np.mean(v)) for v in vectors]
    estimate = hypervolume([means])

    def statistic(*samples, axis=-1):
        volume = 1.0
        for sample, reference in zip(samples, HV_REFERENCE):
            volume = volume*(np.clip(np.mean(sample, axis=axis), -1.0, 1.0) - reference)
        return volume

    result = {'axis_means': dict(zip(AXES, means)), 'hypervolume_of_means': estimate,
              'saturated_axes': list(clip_gains(means)[1]), 'n_seeds': len(vectors[0])}
    if all(np.all(v == v[0]) for v in vectors):
        return {**result, 'hypervolume_ci95': [estimate, estimate], 'hypervolume_ci95_method': 'degenerate_constant',
                'hypervolume_bootstrap_se': 0.0}
    for method in ('BCa', 'percentile'):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            boot = stats.bootstrap(tuple(vectors), statistic, paired=False, vectorized=True, method=method,
                                   n_resamples=protocol.resamples, random_state=protocol.bootstrap_seed)
        low, high = float(boot.confidence_interval.low), float(boot.confidence_interval.high)
        if np.isfinite(low) and np.isfinite(high):
            return {**result, 'hypervolume_ci95': [low, high], 'hypervolume_ci95_method': method,
                    'hypervolume_bootstrap_se': float(boot.standard_error),
                    'bootstrap': {'resamples': protocol.resamples, 'seed': protocol.bootstrap_seed,
                                  'resampling': 'each axis seed vector independently'}}
    raise ValueError('hypervolume bootstrap undefined')


def selection_evaluation(table, report: Dict[str, object], protocol,
                         service_gates: Optional[Dict[tuple, bool]] = None,
                         criteria: Optional[Dict[str, Dict[str, object]]] = None) -> Dict[str, object]:
    """Hypervolume of the per-axis means with its bootstrap interval, per eligible algorithm (design section 8).

    ``service_gates`` maps (algorithm, scenario, seed) -> kpi_report ``service_gate.passed``. An algorithm
    with a failed or missing gate in any of its confirmatory evaluations is excluded before ranking and
    recorded in ``excluded_by_service_gate`` (SPEC-015 D-M3-23/D-M3-28, I7). Without gates the evaluation
    states ``service_gate_status: not_checked``.

    ``criteria`` (SPEC-015 D-M3-50) maps each algorithm to its convergence, compute and service criteria
    (``selection_criteria.attempt_criteria``); the stability criterion comes from this table. Without it the
    algorithms carry no criteria and the selection keeps the hypervolume rule.
    """
    from uc3m.application.evaluation.fresh_analysis import AXES
    axis_scenario = {endpoint: scenario for scenario, endpoint in protocol.confirmatory_endpoints}
    complete = (report.get('coverage', {}).get('complete') is True and set(axis_scenario) == set(AXES)
                and report.get('decisions', {}).get('scientifically_complete') is True)
    if not complete:
        return {'campaign_complete': False, 'algorithms': {}}
    excluded: Dict[str, List[dict]] = {}
    if service_gates is not None:
        for algorithm in protocol.algorithms:
            failed = [{'scenario': axis_scenario[axis], 'seed': seed} for axis in AXES for seed in protocol.seeds
                      if service_gates.get((algorithm, axis_scenario[axis], seed)) is not True]
            if failed:
                excluded[algorithm] = failed
    algorithms = {}
    for algorithm in protocol.algorithms:
        if algorithm in excluded:
            continue
        vectors = [np.asarray([table.values(algorithm, axis_scenario[axis], axis, protocol.split)[seed]
                               for seed in protocol.seeds], dtype=float) for axis in AXES]
        algorithms[algorithm] = _hypervolume_of_means(vectors, protocol)
    if criteria is not None:
        from uc3m.application.evaluation.selection_criteria import stability_from_table
        stability = stability_from_table(table, protocol)
        for algorithm, stats in algorithms.items():
            stats['criteria'] = {**(criteria.get(algorithm) or {}), 'stability_dispersion': stability[algorithm]}
    return {'campaign_complete': True, 'algorithms': algorithms, 'excluded_by_service_gate': excluded,
            'service_gate_status': 'checked' if service_gates is not None else 'not_checked',
            'inference': selection_inference(report, protocol)}


def service_gates_of_stage(manifest_path: Path, stage: str, split: str) -> Dict[tuple, bool]:
    """(algorithm, scenario, seed) -> service_gate.passed of each verified kpi_report.json of the stage."""
    from uc3m.application.evaluation.results_catalog import discover_attempts, read_evaluation_report
    gates = {}
    for attempt in discover_attempts(manifest_path):
        if attempt.stage != stage:
            continue
        measurement = read_evaluation_report(attempt, split, require_full_split=requires_full_split(stage, split))
        if measurement is not None:
            gate = (measurement[0].get('service_gate') or {}).get('passed')
            gates[(attempt.algorithm, attempt.scenario, int(attempt.seed))] = gate is True
    return gates


def select_model(manifest_path: Path, *, stage: str = 'confirm', split: str = VALIDATION_SPLIT) -> Dict[str, object]:
    """The winner of a verified analysis (SPEC-015 D-M3-24/D-M3-28), written once next to it.

    Candidates whose confirmatory evaluations fail the service gate are excluded first (I7). The
    candidate is chosen on validation and nothing returns from test (design section 8,
    FR-005.6), so any other split is refused before reading it.
    """
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.evaluation.model_selection import select_best_model
    from uc3m.application.training.lock import run_lock
    from uc3m.application.training.persistence import write_json_atomic
    _validate_stage_split(stage, split)
    if split != VALIDATION_SPLIT:
        raise PermissionError(f'the candidate is chosen on {VALIDATION_SPLIT}; {split} never feeds a selection')
    manifest_path = Path(manifest_path)
    with run_lock(contained_path(manifest_path.parent, '.analysis.lock')):
        verified = read_verified_analysis(manifest_path, stage, split)
        target = verified.folder/'model_selection.json'
        if target.exists():
            raise FileExistsError(f'{target} exists; a selection is never overwritten')
        from uc3m.application.evaluation.results_catalog import discover_attempts
        from uc3m.application.evaluation.selection_criteria import attempt_criteria
        criteria = attempt_criteria([a for a in discover_attempts(manifest_path) if a.stage == stage], split,
                                    require_full_split=requires_full_split(stage, split))
        evaluation = selection_evaluation(verified.table, verified.report, verified.protocol,
                                          service_gates=service_gates_of_stage(manifest_path, stage, split),
                                          criteria=criteria)
        selection = select_best_model(evaluation)
        payload = {**selection, 'campaign_id': _read(manifest_path)['campaign_id'], 'stage': stage, 'split': split,
                   'analysis_manifest_sha256': verified.manifest_sha256, 'inference': evaluation['inference'],
                   'scientific_acceptance': False}
        write_json_atomic(target, payload)
    return payload


def deliver(manifest_path: Path, destination: Path, *, stage: str = 'confirm',
            split: str = VALIDATION_SPLIT, gate_report: Optional[Path] = None,
            analysis_manifest: Optional[Path] = None) -> Dict[str, object]:
    from uc3m.application.evaluation.fresh_delivery import build_fresh_delivery
    _validate_stage_split(stage, split)
    from uc3m.application.evaluation.results_catalog import build_seed_table
    if analysis_manifest is None:
        record = (_read(manifest_path).get('analyses') or {}).get(f'{stage}:{split}')
        if record:
            from uc3m.application.dataset.provenance import contained_path
            analysis_manifest = contained_path(manifest_path.parent, record['path'])
    # SPEC-015 D-M3-28 (m13): statistics travel only with their registered analysis; the seed rows are
    # passed to be checked against it, never analysed again with a default protocol.
    rows = ([dict(r) for r in build_seed_table(manifest_path, stage=stage, split=split).rows]
            if analysis_manifest is not None else None)
    return build_fresh_delivery(Path(manifest_path), Path(destination), seed_rows=rows,
                                gate_report=gate_report, analysis_manifest=analysis_manifest)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('status', 'promote', 'freeze', 'evaluate', 'analyze', 'select', 'deliver'))
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--stage', default='confirm')
    parser.add_argument('--split', default=VALIDATION_SPLIT)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--destination', type=Path)
    parser.add_argument('--gate-report', type=Path)
    parser.add_argument('--analysis-manifest', type=Path)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--candidate', help='sensitivity variant to analyze, e.g. p055')
    parser.add_argument('--publish-incomplete', action='store_true',
                        help='publish an incomplete analysis; it can never be replaced by a complete one')
    parser.add_argument('--project-root', type=Path, default=PROJECT_ROOT)
    parser.add_argument('--algorithm', action='append', default=None,
                        help='SPEC-018 D-18.29: promote, freeze or evaluate only this algorithm (repeatable)')
    return parser


def _run(args) -> Dict[str, object]:
    if not args.manifest.is_file():
        raise FileNotFoundError(f'no campaign manifest at {args.manifest}')
    if args.command == 'status':
        return {'status': 'ok', 'treatments': stage_status(args.manifest)}
    if args.command == 'promote':
        if args.config is None:
            raise ValueError('promote needs --config')
        return promote_hpo(args.manifest, args.config, args.project_root, workers=args.workers,
                           algorithms=args.algorithm)
    if args.command == 'freeze':
        if args.config is None:
            raise ValueError('freeze needs --config')
        return freeze_hpo(args.manifest, args.config, args.project_root, algorithms=args.algorithm)
    if args.command == 'evaluate':
        result = evaluate_stage(args.manifest, project_root=args.project_root, stage=args.stage,
                                split=args.split, workers=args.workers, algorithms=args.algorithm)
        return {'status': 'ok' if not result['failed'] else 'incomplete', **result}
    if args.command == 'analyze':
        folder = analyze_stage(args.manifest, stage=args.stage, split=args.split, candidate=args.candidate,
                               publish_incomplete=args.publish_incomplete)
        report = _read(folder/'scientific_report.json')
        return {'status': 'ok', 'analysis': str(folder), 'decisions': report.get('decisions'),
                'excluded_attempts': report.get('excluded_attempts')}
    if args.command == 'select':
        return {'status': 'ok', 'selection': select_model(args.manifest, stage=args.stage, split=args.split)}
    if args.destination is None:
        raise ValueError('deliver needs --destination')
    delivery = deliver(args.manifest, args.destination, stage=args.stage, split=args.split,
                       gate_report=args.gate_report, analysis_manifest=args.analysis_manifest)
    return {'status': 'refused' if delivery['state'] == 'rejected' else 'ok', 'delivery': delivery}


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = _run(args)
    except BrokenProcessPool as refused:     # a worker killed by the system, usually out of memory
        report = {'status': 'refused', 'reason': f'evaluation worker died: {refused}',
                  'action': 'relaunch with fewer --workers; finished evaluations are kept'}
    except (FileNotFoundError, FileExistsError, PermissionError, ValueError, KeyError) as refused:
        report = {'status': 'refused', 'reason': f'{type(refused).__name__}: {refused}'}
    print(json.dumps(report, default=str))
    return 0 if report['status'] == 'ok' else 2


if __name__ == '__main__':
    sys.exit(main())
