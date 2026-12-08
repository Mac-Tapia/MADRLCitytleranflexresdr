"""Frozen evaluation of one trained attempt against a fresh RBC on a split (T7 -> T9).

    evaluate_frozen(attempt_root, 'validation_2024', campaign_root)

Writes, once and never over an existing one:
  <attempt_root>/evaluation/<split>/kpi_report.json       KPI contract report (trace-based)
  <attempt_root>/evaluation/<split>/evaluation_manifest.json  {"files": {"kpi_report.json": sha256}}
  <attempt_root>/evaluation/<split>/frozen_runs.json      control, baseline and no-control run records
  <attempt_root>/evaluation/<split>/step_trace_<candidate>.npz (+ .schema.json)  per-step trace of each of the
      three candidates, sha256 in evaluation_manifest.json["step_traces"] (SPEC-018 D-18.6, owner
      2026-12-04); only for the stages of evaluation.step_trace_stages of the frozen campaign configuration
      (step_trace.campaign_trace_stages; default confirm and sensitivity) and for an attempt of no known
      stage. There it is required for a full split and written for a diagnostic when its runs carry one; the
      other known stages write none and record "step_traces": "not_recorded_for_stage". The stages used and
      their source are recorded in evaluation_manifest.json["step_trace_stages"]
The report context is the attempt's identity {campaign_id, treatment_id, algorithm,
scenario, seed, split}; results_catalog.build_seed_table reads exactly this layout.
Explicit short diagnostics are stored under evaluation/diagnostics instead.
The policy, the RBC baseline and the no-control reference (``no_storage_reference``:
RBC EV and machine behaviour, battery never dispatched) share split, scenario, seed and
episode length, so they see the same EV services, initial storage and exogenous signals;
``axis_gains_by_reference`` holds the axis gains against each reference (SPEC-015 D-M3-28, I5).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Dict, Optional

from uc3m.application.evaluation.fresh_analysis import NO_CONTROL_REFERENCE
from uc3m.application.evaluation.kpi_contract import (
    compute_fresh_kpis, load_kpi_catalog, load_thesis_indicators, validate_kpi_report,
)
from uc3m.application.training.attempt_trust import read_trusted_attempt
from uc3m.application.training.integrity import _file_sha256
from uc3m.application.dataset.provenance import contained_path

REPO = Path(__file__).resolve().parents[3]
DEFAULT_CATALOG = REPO/'configs/evaluation/kpis.yaml'
SPLIT_HOURS = {'train_2023': 8760, 'validation_2024': 8784, 'test_2025': 8760}


def _run_record(run) -> Dict[str, object]:
    record = {field.name: getattr(run, field.name) for field in dataclasses.fields(run)
              if field.name not in ('trace', 'citylearn_v3_report', 'step_trace')}
    record['trace_exogenous_hash'] = run.trace.exogenous_hash
    record['trace_hash'] = run.trace.trace_hash()
    return record


def _evaluation_catalog(trusted, campaign_root, catalog_path, adapters):
    inputs = trusted.manifest.get('inputs') or {}
    split = inputs.get('split_manifest')
    if split:
        source = contained_path(REPO, split['path'])
        if source.parent != campaign_root.resolve() or _file_sha256(source) != split['sha256']:
            raise PermissionError('evaluation dataset differs from the frozen campaign split manifest')
    catalog = inputs.get('kpi_catalog')
    if catalog:
        source = contained_path(REPO, catalog['path'])
        if (catalog_path is not None and Path(catalog_path).resolve() != source
                or _file_sha256(source) != catalog['sha256']):
            raise PermissionError('evaluation KPI catalog differs from the frozen campaign input')
        catalog_path = source
    bill = inputs.get('bill_tariffs')
    if bill and getattr(adapters, 'bill_tariffs_sha256', None) != bill['sha256']:
        raise PermissionError('evaluation bill tariffs differ from the frozen campaign input')
    return Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG


def _kpi_unavailability(schema, trace):
    reasons = {}
    if not (schema.get('community_market') or {}).get('enabled', False):
        reasons.update(dict.fromkeys(('community_import_share', 'community_local_traded_daily_average',
                                      'community_local_traded_total'), 'community_market_disabled'))
    prices = trace.district_series.get('price')
    if prices is None:
        reasons['price_signal_deviation'] = 'no_common_district_price'
    elif max(prices) - min(prices) <= 1e-12:
        reasons['price_signal_deviation'] = 'constant_price_signal'
    return reasons


SERVICE_TOLERANCE = 1e-9
ROLE_RUNS = ('control', 'baseline', 'no_control')


def _step_traces(runs, horizon: int, full_split: bool):
    """role -> StepTrace of the three runs, or None for a diagnostic without traces (SPEC-018 D-18.6)."""
    traces = {role: getattr(run, 'step_trace', None) for role, run in zip(ROLE_RUNS, runs)}
    missing = [run.policy for run, trace in zip(runs, traces.values()) if trace is None]
    if missing and (full_split or len(missing) < len(runs)):
        raise RuntimeError(f'{", ".join(missing)}: no step trace; a {"full-split" if full_split else "diagnostic"} '
                           'evaluation keeps the step trace of every candidate (SPEC-018 D-18.6)')
    if missing:
        return None
    for run, trace in zip(runs, traces.values()):
        if trace.steps != horizon or tuple(trace.buildings) != tuple(run.trace.building_ids):
            raise RuntimeError(f'{run.policy}: the step trace does not cover the evaluated steps and buildings')
    if len({trace.candidate for trace in traces.values()}) != len(traces):
        raise RuntimeError('two candidates of the evaluation have the same step trace name')
    return traces


def service_gate(control_report, baseline_report, reference_name: str = NO_CONTROL_REFERENCE) -> Dict[str, object]:
    """Comfort and EV service no worse than the reference of the same episode (SPEC-015 D-M3-23 and D-M3-64).

    SPEC-015 D-M3-64 (owner 2026-12-08): the reference is the no-control run (EVs charging on arrival, no BESS,
    the cooling as billed), not the RBC, whose EV rule discharged the pickups from 10 to 19 h and so demanded
    almost nothing; and the share of served EV sessions of the online queue is checked too.

    Owner decision of 2026-12-02: with the air conditioning an action, a policy could gain CO2 and cost by leaving
    buildings hot or vehicles uncharged; the selection keeps only candidates whose hot discomfort and EV departure
    success are not worse than the RBC's (citylearn.v3.objectives.service_measures). A measure that is not
    applicable in either run (no occupied cooling hour, no departure) does not refuse.
    """
    control = (control_report or {}).get('service') or {}
    baseline = (baseline_report or {}).get('service') or {}
    checks = {}
    pairs = (('discomfort_hot_proportion', 'not_above'), ('ev_departure_success_rate', 'not_below'),
             ('ev_served_ratio', 'not_below'))
    for name, rule in pairs:
        value, reference = control.get(name), baseline.get(name)
        if value is None and reference is None:
            checks[name] = {'value': None, 'reference': None, 'rule': rule, 'passed': True}
            continue
        if value is None or reference is None:
            checks[name] = {'value': value, 'reference': reference, 'rule': rule, 'passed': False}
            continue
        passed = (float(value) <= float(reference) + SERVICE_TOLERANCE if rule == 'not_above'
                  else float(value) >= float(reference) - SERVICE_TOLERANCE)
        checks[name] = {'value': float(value), 'reference': float(reference), 'rule': rule, 'passed': passed}
    return {'reference': reference_name, 'checks': checks, 'passed': all(c['passed'] for c in checks.values())}


def evaluate_frozen(attempt_root: Path, split_id: str, campaign_root: Path, *, adapters,
                    steps: Optional[int] = None, seed: Optional[int] = None,
                    catalog_path: Optional[Path] = None, step_trace_stages=None) -> Dict[str, object]:
    """``adapters`` (uc3m.adapters.citylearn.frozen_adapters.citylearn_frozen_adapters()) is
    injected by a composition root: load_native_policy, run_frozen_episode, rbc_policy,
    no_control_policy (the no_storage_reference of SPEC-015 D-M3-28, I5) and extra_measures
    (CityLearn v3 rules such as price_signal_deviation)."""
    attempt_root, campaign_root = Path(attempt_root), Path(campaign_root)
    if split_id not in SPLIT_HOURS:
        raise ValueError('unknown frozen evaluation split')
    expected_rows = SPLIT_HOURS[split_id]
    horizon = expected_rows if steps is None else steps
    if type(horizon) is not int or not 0 < horizon <= expected_rows:
        raise ValueError(f'{split_id}: evaluation steps must be in [1, {expected_rows}]')
    relative = f'evaluation/{split_id}' if horizon == expected_rows else f'evaluation/diagnostics/{split_id}/steps_{horizon}'
    folder = contained_path(attempt_root, relative)
    if folder.exists():
        raise FileExistsError(f'{folder} already holds an evaluation; it is never overwritten')
    if not (attempt_root/'attempt.json').is_file():
        raise FileNotFoundError(f'{attempt_root} has no attempt.json: not an attempt of a campaign stage')
    if not callable(getattr(adapters, 'no_control_policy', None)):
        raise ValueError('adapters need no_control_policy: the no-control reference of the same episode '
                         '(SPEC-015 D-M3-28, I5)')
    trusted = read_trusted_attempt(attempt_root)
    catalog_path = _evaluation_catalog(trusted, campaign_root, catalog_path, adapters)
    record, treatment, evidence = trusted.record, trusted.resolved, trusted.evidence
    algorithm, scenario = str(treatment['algorithm']), str(treatment['scenario'])
    from uc3m.application.evaluation.step_trace import (NOT_RECORDED, campaign_trace_stages, stage_keeps_trace,
                                                        validate_trace_stages)
    # Audit L-2: the stages of the frozen campaign configuration (inputs.config of campaign_manifest.json, sha256
    # checked); the repository configuration only as the declared fallback of a manifest that records none.
    if step_trace_stages is None:
        stages, stages_source = campaign_trace_stages(trusted.manifest, project_root=REPO)
    else:
        stages = validate_trace_stages(step_trace_stages, 'evaluate_frozen(step_trace_stages=...)',
                                       campaign_stages=list((trusted.manifest or {}).get('stages') or {}) or None)
        stages_source = 'evaluate_frozen(step_trace_stages=...)'
    # SPEC-018 D-18.6: a listed stage requires the trace; an attempt of no known stage keeps it (fail closed).
    record_trace = stage_keeps_trace(treatment.get('stage'), stages)
    if seed is not None and (type(seed) is not int or seed != record['seed']):
        raise PermissionError('evaluation seed must equal the bound attempt seed')
    run_seed = record['seed']
    split_dir = campaign_root/'splits'/split_id
    access = {}
    if split_id == 'test_2025':
        from uc3m.application.evaluation.test_access import verify_test_unlock
        verify_test_unlock(trusted.manifest_path)
        access['manifest_path'] = trusted.manifest_path

    policy = adapters.load_native_policy(algorithm, attempt_root)   # fails closed on unverified or tampered models
    catalog = getattr(policy, 'scenario_catalog_path', None)
    if catalog is not None:
        access['scenario_catalog'] = catalog
    access['record_step_trace'] = record_trace
    control = adapters.run_frozen_episode(split_dir, policy, campaign_root, steps=horizon, seed=run_seed,
                                          scenario=scenario, **access)
    baseline = adapters.run_frozen_episode(split_dir, adapters.rbc_policy(), campaign_root, steps=horizon, seed=run_seed,
                                  scenario=scenario, **access)
    no_control = adapters.run_frozen_episode(split_dir, adapters.no_control_policy(), campaign_root, steps=horizon,
                                             seed=run_seed, scenario=scenario, **access)
    schema = json.loads((split_dir/'schema.json').read_text(encoding='utf-8'))
    expected_buildings = {name for name, attributes in schema['buildings'].items() if attributes.get('include', True)}
    for run in (control, baseline, no_control):
        if run.completed_steps != horizon or len(run.trace.timestamps) != horizon:
            raise RuntimeError(f'{run.policy}: evaluation does not cover the requested {horizon} steps')
        if set(run.trace.building_ids) != expected_buildings or len(run.trace.building_ids) != len(expected_buildings):
            raise RuntimeError(f'{run.policy}: evaluation does not cover every enabled building in the split')
        if (run.training_updates or run.contract.get('grad_enabled_during_act')
                or run.contract.get('parameter_hash_before') != run.contract.get('parameter_hash_after')):
            raise RuntimeError(f'{run.policy}: policy was not frozen during evaluation')
    for reference in (baseline, no_control):
        # SPEC-016 D-V6-90: with an online EV queue the hash covers the arrivals offered, not the connections
        # each policy realized (policy_inference._hash_online_arrivals)
        if (control.ev_connection_hash != reference.ev_connection_hash
                or control.initial_storage_kwh != reference.initial_storage_kwh
                or control.trace.exogenous_hash != reference.trace.exogenous_hash):
            raise RuntimeError(f'policy and {reference.policy} did not see the same EV services, storage and signals')
    step_traces = (_step_traces((control, baseline, no_control), horizon, horizon == expected_rows)
                   if record_trace else NOT_RECORDED)
    context = {'campaign_id': evidence['campaign_id'], 'treatment_id': record['treatment_id'],
               'algorithm': algorithm, 'scenario': scenario, 'seed': int(record['seed']), 'split': split_id}
    kpi_catalog = load_kpi_catalog(catalog_path)
    report = compute_fresh_kpis(control.trace, baseline.trace, kpi_catalog, context=context,
                                thesis_indicators=load_thesis_indicators(catalog_path),
                                citylearn_v3_report=control.citylearn_v3_report,
                                citylearn_v3_catalog_path=catalog_path,
                                citylearn_v3_unavailable=_kpi_unavailability(schema, control.trace),
                                extra_measures=adapters.extra_measures)
    validation = validate_kpi_report(report, kpi_catalog)
    if not validation.passed:
        raise ValueError('invalid KPI report: ' + ', '.join(validation.reasons))
    # SPEC-015 D-M3-28 (I5): the same trace KPIs against the no-control reference of the same episode.
    reference_report = compute_fresh_kpis(control.trace, no_control.trace, kpi_catalog, context=context,
                                          citylearn_v3_catalog_path=catalog_path,
                                          extra_measures=adapters.extra_measures)
    reference_validation = validate_kpi_report(reference_report, kpi_catalog)
    if not reference_validation.passed:
        raise ValueError('invalid KPI report against the no-control reference: '
                         + ', '.join(reference_validation.reasons))
    unavailable = [row['name'] for row in report.citylearn_v3_kpis if row['availability'] == 'unavailable']
    if horizon == expected_rows and unavailable:
        raise ValueError('full evaluation has undefined CityLearn v3 KPIs: ' + ', '.join(unavailable))
    payload = report.as_dict()
    payload['bill_tariffs_sha256'] = getattr(adapters, 'bill_tariffs_sha256', None)
    payload['citylearn_v3_building_kpis'] = control.citylearn_v3_report.get('building_objective_kpis') or []
    payload['axis_gains_by_reference'] = {'rbc': dict(report.axis_gains),
                                          NO_CONTROL_REFERENCE: dict(reference_report.axis_gains)}
    payload['reference_trace_hashes'] = {'rbc': report.baseline_trace_hash,
                                         NO_CONTROL_REFERENCE: reference_report.baseline_trace_hash}
    payload['comparison_references'] = {'trace': 'rbc', 'trace_second_reference': NO_CONTROL_REFERENCE,
                                        'citylearn_v3': 'citylearn_native_baseline'}
    payload['service_gate'] = service_gate(control.citylearn_v3_report, no_control.citylearn_v3_report)
    # SPEC-016 D-V6-100 (owner 2026-12-05, 'recortar y declarar'): steps each building's normalized observation was
    # clipped to the frozen train bounds, by observation name, so the shift between years is declared per run.
    payload['observation_out_of_range'] = {'control': dict(control.contract.get('observation_out_of_range') or {}),
                                           'rbc': dict(baseline.contract.get('observation_out_of_range') or {}),
                                           NO_CONTROL_REFERENCE: dict(no_control.contract.get('observation_out_of_range')
                                                                      or {})}
    # SPEC-018 D-18.19: the bill of the policy, the RBC and the no-control reference of the same episode, with the
    # energy purchase and the export credit apart (USD, without IGV; None when a rate is missing).
    breakdown = getattr(adapters, 'bill_breakdown', None)
    if breakdown is not None:
        payload['bill_by_role'] = {'control': breakdown(control.trace), 'rbc': breakdown(baseline.trace),
                                   NO_CONTROL_REFERENCE: breakdown(no_control.trace)}
    raw = json.dumps(payload, indent=2, default=str, allow_nan=False).encode('utf-8')
    digest = hashlib.sha256(raw).hexdigest()
    folder.parent.mkdir(parents=True, exist_ok=True)
    # Drive sync ignores .partial_ directories until the complete report is renamed.
    with tempfile.TemporaryDirectory(prefix='.partial_evaluation_', dir=folder.parent) as scratch:
        staging = Path(scratch)
        (staging/'kpi_report.json').write_bytes(raw)
        runs = json.dumps({'control': _run_record(control), 'baseline': _run_record(baseline),
                           'no_control': _run_record(no_control)},
                          indent=2, default=str, allow_nan=False).encode('utf-8')
        (staging/'frozen_runs.json').write_bytes(runs)
        manifest = {'schema_version': 2, 'split': split_id, 'expected_full_split_rows': expected_rows,
                    'files': {'kpi_report.json': digest, 'frozen_runs.json': hashlib.sha256(runs).hexdigest()},
                    'step_trace_stages': {'stages': list(stages), 'source': stages_source}}
        if step_traces == NOT_RECORDED:
            manifest['step_traces'] = NOT_RECORDED
        elif step_traces is not None:
            from uc3m.application.evaluation.step_trace import write_step_trace
            manifest['step_traces'] = {role: write_step_trace(staging, trace) for role, trace in step_traces.items()}
        (staging/'evaluation_manifest.json').write_bytes(json.dumps(manifest, indent=2).encode('utf-8'))
        staging.rename(folder)
    return {'folder': str(folder), 'kpi_report_sha256': digest, 'axis_gains': dict(report.axis_gains)}
