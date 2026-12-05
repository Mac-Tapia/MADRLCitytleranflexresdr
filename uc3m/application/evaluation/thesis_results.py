"""Results of a mirrored campaign in the structure of chapter 5 and the decisions of the hypotheses (SPEC-018 D-18.17).

Input: a local read-only mirror of the campaign outputs (``drive_sync.mirror_campaign_readonly``,
``outputs/drive_mirror/<alias>/<campaign_id>/``) and the rule ``configs/thesis/hypotheses.yaml``.
Output: ``thesis_results.json`` and ``resultados_cap5.md`` (Spanish) in a folder outside the mirror.

Single statistical truth: nothing here computes a test. Every figure is a value of a ``scientific_report.json``
re-verified by ``uc3m.application.pipeline.read_verified_analysis`` (digests of the chain, seed table rebuilt
from the attempts through the trust rule, statistics recomputed), which writes nothing. The rule only reads:
HEk1 is supported iff the confirmatory Friedman omnibus of (Ek, axis) is significant after Holm over the three
omnibus tests; H1G iff at least one HEk1 is supported. Decisions use only ``confirm``/``test_2025``; validation and
sensitivity are robustness; pilot, hpo_screen and hpo are descriptive. A missing or unverified piece makes the
result ``incomplete`` and names it; nothing is invented and no decision is forced.
"""
from __future__ import annotations

import hashlib
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional

import yaml

REPO = Path(__file__).resolve().parents[3]
RULE_PATH = REPO/'configs/thesis/hypotheses.yaml'
RESULTS_JSON = 'thesis_results.json'
RESULTS_MD = 'resultados_cap5.md'
DECISION = 'D-18.17'
THESIS_ALGORITHMS = ('HAPPO', 'MATD3', 'MAAC')     # SPEC-015 D-M3-26
HOLM_TOLERANCE = 1e-9


# --------------------------------------------------------------------------------------------- rule
def load_rule(path: Optional[Path] = None) -> Dict[str, object]:
    """The hypothesis rule, refused when it departs from the fixed design (3 MADRL, 26 KPI, test_2025)."""
    rule = yaml.safe_load(Path(path or RULE_PATH).read_text(encoding='utf-8'))
    problems = []
    if not isinstance(rule, dict) or rule.get('decision') != DECISION:
        raise ValueError(f'hypothesis rule without decision {DECISION}')
    if tuple(rule.get('algorithms') or ()) != THESIS_ALGORITHMS:
        problems.append(f"algorithms {rule.get('algorithms')} are not {list(THESIS_ALGORITHMS)}")
    kpis = rule.get('kpis') or {}
    if kpis.get('total') != 26 or kpis.get('OE1', 0) + kpis.get('OE2', 0) + kpis.get('OE3', 0) != 26:
        problems.append('the rule must keep the 26 comparable KPI (12/5/9)')
    if rule.get('decision_analysis') != {'stage': 'confirm', 'split': 'test_2025'}:
        problems.append('decisions are taken only on confirm/test_2025')
    if any((a or {}).get('split') == 'test_2025' for a in rule.get('robustness_analyses') or []):
        problems.append('test_2025 is never a robustness analysis')
    ids = {h[key] for h in rule.get('specific') or [] for key in ('h0', 'h1')}
    general = rule.get('general') or {}
    ids |= {general.get('h0'), general.get('h1')}
    if ids != set(rule.get('hypotheses') or {}) or len(rule.get('specific') or []) != 3:
        problems.append('every hypothesis of the rule needs its literal text and the three OE need a rule')
    if problems:
        raise ValueError('invalid hypothesis rule: ' + '; '.join(problems))
    return rule


def analysis_key(entry: Mapping) -> str:
    return f"{entry['stage']}:{entry['split']}" + (f":{entry['candidate']}" if entry.get('candidate') else '')


# --------------------------------------------------------------------------------------------- decision
def _fmt(value, digits=4) -> str:
    if value is None:
        return '—'
    if isinstance(value, float):
        return f'{value:.{digits}g}'.replace('.', ',')
    return str(value)


def _check_holm(omnibus: List[Mapping]) -> None:
    from uc3m.application.evaluation.fresh_analysis import holm
    expected = holm([row.get('p_value') for row in omnibus])
    for row, adjusted in zip(omnibus, expected):
        recorded = row.get('p_holm')
        if (adjusted is None) != (recorded is None) or (
                adjusted is not None and abs(float(recorded) - adjusted) > HOLM_TOLERANCE):
            raise ValueError(f"Holm not applied to the confirmatory omnibus of {row.get('scenario')}/"
                             f"{row.get('endpoint')}: p_holm {recorded} != {adjusted}")


def _descriptive_leader(report: Mapping, scenario: str, axis: str) -> Optional[str]:
    rows = [r for r in report.get('seed_statistics') or [] if r.get('family') == 'confirmatory'
            and r.get('scenario') == scenario and r.get('endpoint') == axis and r.get('iqm') is not None]
    if not rows:
        return None
    best = max(r['iqm'] for r in rows)
    leaders = [r['algorithm'] for r in rows if r['iqm'] == best]
    return leaders[0] if len(leaders) == 1 else None


def _inferential_best(family: Mapping, scenario: str, axis: str, algorithms) -> Optional[str]:
    from uc3m.application.pipeline import dominates
    winners = [a for a in algorithms
               if dominates(family, scenario, axis, a, [b for b in algorithms if b != a])]
    return winners[0] if len(winners) == 1 else None


def _kpi_support(report: Mapping, family_name: str, alpha: float) -> Dict[str, object]:
    family = (report.get('kpi_families') or {}).get(family_name) or {}
    omnibus = family.get('omnibus') or []
    return {'family': family_name, 'kpis_analysed': len({r.get('endpoint') for r in omnibus}),
            'omnibus_significant_after_holm': sorted(r['endpoint'] for r in omnibus
                                                     if r.get('p_holm') is not None and r['p_holm'] < alpha),
            'role': 'C3 apoyo descriptivo; no decide'}


def decide_hypotheses(report: Mapping, rule: Mapping, *, algorithms=THESIS_ALGORITHMS) -> Dict[str, object]:
    """Decisions of HE10..HE31 and H0G/H1G from one scientific report, by the rule of D-18.17."""
    alpha = float(rule['alpha'])
    coverage = report.get('coverage') or {}
    decisions = report.get('decisions') or {}
    families = report.get('test_families') or {}
    omnibus = list(families.get('omnibus') or [])
    missing: List[str] = []
    complete_report = coverage.get('complete') is True and decisions.get('scientifically_complete') is True
    if not complete_report:
        missing.append('coverage incomplete: ' + ', '.join(coverage.get('missing') or [decisions.get('reason') or
                                                                                      'not scientifically complete']))
    else:
        axes = sorted((item['scenario'], item['axis']) for item in rule['specific'])
        found = sorted((r.get('scenario'), r.get('endpoint')) for r in omnibus)
        if found != axes:
            # Holm is defined over the three confirmatory omnibus tests: another family cannot be read by this rule.
            complete_report = False
            missing.append(f'confirmatory omnibus family {found} is not the three axes {axes}')
        else:
            _check_holm(omnibus)
    by_axis = {(r.get('scenario'), r.get('endpoint')): r for r in omnibus}
    specific = []
    for item in rule['specific']:
        scenario, axis, null, alternative = item['scenario'], item['axis'], item['h0'], item['h1']
        row = by_axis.get((scenario, axis))
        entry = {'objective': item['objective'], 'section': item['section'], 'null': null, 'alternative': alternative,
                 'scenario': scenario, 'axis': axis, 'test': item['test'], 'criterion': item['criterion'],
                 'status': 'incomplete', 'decision': None}
        if not complete_report or row is None or row.get('p_holm') is None:
            reason = ('the report is not complete' if not complete_report
                      else f'no confirmatory omnibus with p_holm for {scenario}/{axis}')
            if complete_report:
                missing.append(reason)
            entry['wording'] = f'Incompleto: no se decide {null}/{alternative} ({reason}).'
            specific.append(entry)
            continue
        p_holm = float(row['p_holm'])
        supported = p_holm < alpha
        entry.update({
            'status': 'decided', 'decision': 'alternative_supported' if supported else 'null_not_rejected',
            'p_value': row.get('p_value'), 'p_value_asymptotic': row.get('p_value_asymptotic'), 'p_holm': p_holm,
            'p_method': row.get('p_method'), 'kendall_w': row.get('kendall_w'),
            'posthoc': [r for r in families.get('pairwise') or []
                        if r.get('scenario') == scenario and r.get('endpoint') == axis],
            'versus_baseline': [r for r in families.get('versus_baseline') or []
                                if r.get('scenario') == scenario and r.get('endpoint') == axis],
            'versus_no_storage_reference': [r for r in families.get('versus_no_storage_reference') or []
                                            if r.get('scenario') == scenario and r.get('axis') == axis],
            'descriptive_leader': _descriptive_leader(report, scenario, axis),
            'inferential_best': _inferential_best(families, scenario, axis, algorithms),
            'kpi_support': _kpi_support(report, item['kpi_family'], alpha)})
        entry['wording'] = (
            f'Se rechaza {null}; se respalda {alternative} (Friedman confirmatorio, p_Holm = {_fmt(p_holm)} < '
            f'α = {_fmt(alpha)}).' if supported else
            f'No se rechaza {null}; {alternative} no se respalda (p_Holm = {_fmt(p_holm)} ≥ α = {_fmt(alpha)}). '
            'La ausencia de significancia no prueba equivalencia (n = 12 semillas, potencia limitada).')
        specific.append(entry)
    general_rule = rule['general']
    general = {'objective': general_rule['objective'], 'section': general_rule['section'],
               'null': general_rule['h0'], 'alternative': general_rule['h1'],
               'criterion': general_rule['criterion'], 'decision': None, 'status': 'incomplete', 'supported_by': []}
    if all(e['status'] == 'decided' for e in specific):
        supported_by = [e['alternative'] for e in specific if e['decision'] == 'alternative_supported']
        general.update({'status': 'decided', 'supported_by': supported_by,
                        'decision': 'alternative_supported' if supported_by else 'null_not_rejected'})
        general['wording'] = (
            f"Se rechaza {general['null']}; se respalda {general['alternative']} por "
            f"{', '.join(supported_by)} (Holm ya aplicado a los tres ómnibus)." if supported_by else
            f"No se rechaza {general['null']}; {general['alternative']} no se respalda: ningún HE alternativo "
            'se respalda tras Holm.')
    else:
        general['wording'] = (f"Incompleto: no se decide {general['null']}/{general['alternative']} mientras "
                              'falte alguna decisión específica.')
    return {'decision': DECISION, 'alpha': alpha,
            'status': 'complete' if general['status'] == 'decided' else 'incomplete',
            'missing': missing, 'specific': specific, 'general': general,
            'limitations': list(report.get('limitations') or [])}


# --------------------------------------------------------------------------------------------- mirror
def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(path: Path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _candidate_analysis(manifest_path: Path, stage: str, split: str, candidate: str):
    """A sensitivity analysis: read_verified_analysis takes no candidate, so only its digest chain is checked."""
    from types import SimpleNamespace
    from uc3m.application.dataset.provenance import contained_path
    manifest = _read(manifest_path)
    key = f'{stage}:{split}:{candidate}'
    record = (manifest.get('analyses') or {}).get(key)
    if not isinstance(record, dict) or not {'path', 'sha256'} <= set(record):
        raise ValueError(f'no registered analysis of {key}')
    path = contained_path(Path(manifest_path).parent, record['path'])
    if not path.is_file() or _sha256(path) != record['sha256']:
        raise ValueError(f'{path.name} of {key} is missing or differs from its registered digest')
    analysis = _read(path)
    for name, digest in sorted((analysis.get('files') or {}).items()):
        file = contained_path(path.parent, name)
        if not file.is_file() or _sha256(file) != digest:
            raise ValueError(f'{name} of {key} is missing or differs from {path.name}')
    protocol = SimpleNamespace(**(analysis.get('protocol') or {}))
    return SimpleNamespace(stage=stage, split=split, folder=path.parent, manifest_sha256=record['sha256'],
                           protocol=protocol, report=_read(path.parent/'scientific_report.json'),
                           verification='digest_chain_only')


def default_verifier(manifest_path: Path, stage: str, split: str, candidate: Optional[str] = None):
    if candidate:
        return _candidate_analysis(manifest_path, stage, split, candidate)
    from uc3m.application.pipeline import read_verified_analysis
    return read_verified_analysis(manifest_path, stage, split)


def _protocol_problems(verified, rule) -> List[str]:
    problems = []
    algorithms = tuple(getattr(verified.protocol, 'algorithms', ()) or ())
    if algorithms != THESIS_ALGORITHMS:
        problems.append(f'protocol algorithms {list(algorithms)} are not {list(THESIS_ALGORITHMS)}')
    report = verified.report or {}
    if verified.stage == 'confirm':
        seeds = tuple(getattr(verified.protocol, 'seeds', ()) or ())
        if seeds and list(seeds) != list(rule['seeds']):
            problems.append(f'protocol seeds {list(seeds)} are not the 12 seeds of the rule')
        if (report.get('coverage') or {}).get('complete') is True:
            na = len((report.get('coverage') or {}).get('not_applicable_endpoints') or [])
            counted = sum(len({r.get('endpoint') for r in (fam.get('omnibus') or [])})
                          for fam in (report.get('kpi_families') or {}).values())
            if counted + na != rule['kpis']['total']:
                problems.append(f"{counted} analysed + {na} not applicable KPI, not the {rule['kpis']['total']} KPI")
    return problems


def _stage_inventory(manifest_path: Path, manifest: Mapping) -> Dict[str, object]:
    """Planned treatments and trusted attempts by stage (descriptive; the trust rule of results_catalog)."""
    out = {}
    try:
        from uc3m.application.evaluation.results_catalog import discover_attempts
        attempts = discover_attempts(manifest_path, accepted_only=False)
        error = None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        attempts, error = [], f'{type(exc).__name__}: {exc}'
    for stage, record in (manifest.get('stages') or {}).items():
        rows = [a for a in attempts if a.stage == stage]
        cells = defaultdict(int)
        for attempt in rows:
            if attempt.accepted:
                cells[f'{attempt.algorithm}/{attempt.scenario}'] += 1
        out[stage] = {'planned_treatments': (record or {}).get('treatments'),
                      'attempts_listed': len(rows), 'accepted': sum(1 for a in rows if a.accepted),
                      'accepted_by_cell': dict(sorted(cells.items())),
                      'rejected': {a.treatment_id: list(a.reasons) for a in rows if not a.accepted}}
    return {'stages': out, 'error': error, 'attempts': attempts}


def _physical_evidence(attempts, split: str) -> Dict[str, object]:
    """C4 (14 buildings) and C5 (service gate) from the verified kpi_report.json of the confirm attempts."""
    from uc3m.application.evaluation.results_catalog import read_evaluation_report
    buildings = defaultdict(list)
    service = defaultdict(list)
    errors = {}
    names = set()
    for attempt in attempts:
        if attempt.stage != 'confirm' or not attempt.accepted:
            continue
        try:
            found = read_evaluation_report(attempt, split, require_full_split=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors[attempt.treatment_id] = f'{type(exc).__name__}: {exc}'
            continue
        if found is None:
            continue
        payload, _ = found
        for row in payload.get('citylearn_v3_building_kpis') or []:
            if isinstance(row.get('value'), (int, float)):
                names.add(row.get('building'))
                buildings[(attempt.scenario, attempt.algorithm, row.get('axis'), row.get('building'),
                           row.get('kpi'))].append(float(row['value']))
        gate = payload.get('service_gate') or {}
        service[(attempt.scenario, attempt.algorithm)].append(gate)
    building_rows = [{'scenario': s, 'algorithm': a, 'axis': x, 'building': b, 'kpi': k, 'n_seeds': len(v),
                      'median': statistics.median(v)} for (s, a, x, b, k), v in sorted(buildings.items())]
    service_rows = []
    for (scenario, algorithm), gates in sorted(service.items()):
        row = {'scenario': scenario, 'algorithm': algorithm, 'n_seeds': len(gates),
               'passed': sum(1 for g in gates if g.get('passed') is True)}
        for check in ('discomfort_hot_proportion', 'ev_departure_success_rate'):
            values = [((g.get('checks') or {}).get(check) or {}).get('value') for g in gates]
            values = [v for v in values if isinstance(v, (int, float))]
            row[check + '_median'] = statistics.median(values) if values else None
        service_rows.append(row)
    return {'split': split, 'buildings_found': sorted(n for n in names if n), 'building_kpis': building_rows,
            'service': service_rows, 'errors': errors}


def check_mirror(mirror_root: Path, rule: Mapping, *, verifier: Callable = None) -> Dict[str, object]:
    """Completeness of the mirror: campaign, stages, verified decision and robustness analyses. Writes nothing."""
    mirror = Path(mirror_root)
    verifier = verifier or default_verifier
    manifest_path = mirror/'campaign_manifest.json'
    out = {'decision': DECISION, 'mirror': str(mirror), 'status': 'incomplete', 'missing': [], 'analyses': {},
           'campaign': {}, 'inventory': {}, 'mirror_record': None}
    if not manifest_path.is_file():
        out['missing'].append('campaign_manifest.json (pull the campaign first; v22 may not have been launched)')
        return out
    manifest = _read(manifest_path)
    identity = manifest.get('identity') or {}
    out['campaign'] = {'campaign_id': manifest.get('campaign_id'), 'storage_alias': manifest.get('storage_alias'),
                       'spec_hash': manifest.get('spec_hash'), 'source_git_head': identity.get('source_git_head'),
                       'dataset_hash': identity.get('dataset_hash'),
                       'campaign_manifest_sha256': _sha256(manifest_path)}
    record = mirror/'drive_mirror_record.json'
    if record.is_file():
        data = _read(record)
        out['mirror_record'] = {k: data.get(k) for k in ('status', 'drive_manifest_sha256', 'mirrored_at', 'source',
                                                         'counts')}
        if data.get('status') != 'complete':
            out['missing'].append('the last pull did not mirror every entry (drive_mirror_record.json)')
    inventory = _stage_inventory(manifest_path, manifest)
    out['inventory'] = {'stages': inventory['stages'], 'error': inventory['error']}
    out['_attempts'] = inventory['attempts']
    for stage in rule['descriptive_stages'] + ['confirm']:
        if stage not in (manifest.get('stages') or {}):
            out['missing'].append(f'stage {stage} not in the campaign manifest')
    wanted = [dict(rule['decision_analysis'], role='decision')] + [dict(a, role='robustness')
                                                                  for a in rule['robustness_analyses']]
    for entry in wanted:
        key = analysis_key(entry)
        try:
            verified = verifier(manifest_path, entry['stage'], entry['split'], entry.get('candidate'))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            out['analyses'][key] = {'role': entry['role'], 'status': 'missing_or_unverified',
                                    'reason': f'{type(exc).__name__}: {exc}'}
            out['missing'].append(f'{key}: {type(exc).__name__}: {exc}')
            continue
        problems = _protocol_problems(verified, rule)
        coverage = (verified.report or {}).get('coverage') or {}
        files = {}
        manifest_file = Path(verified.folder)/'analysis_manifest.json'
        if manifest_file.is_file():
            try:
                files = dict((_read(manifest_file).get('files') or {}))
            except (OSError, ValueError):
                files = {}
        out['analyses'][key] = {
            'role': entry['role'], 'status': 'verified' if not problems else 'protocol_mismatch',
            'verification': getattr(verified, 'verification', 'read_verified_analysis'),
            'folder': Path(verified.folder).relative_to(mirror).as_posix() if Path(verified.folder).is_relative_to(mirror)
            else str(verified.folder),
            'analysis_manifest_sha256': verified.manifest_sha256, 'files_sha256': files,
            'coverage_complete': coverage.get('complete') is True, 'coverage_missing': coverage.get('missing') or [],
            'problems': problems, '_verified': verified}
        out['missing'] += [f'{key}: {p}' for p in problems]
        if coverage.get('complete') is not True:
            out['missing'].append(f'{key}: coverage incomplete ({len(coverage.get("missing") or [])} cells)')
    selection = mirror/rule['selection']
    out['selection'] = _read(selection) if selection.is_file() else None
    if out['selection'] is None:
        out['missing'].append(f"{rule['selection']} (selection on validation_2024)")
    out['status'] = 'complete' if not out['missing'] else 'incomplete'
    return out


def public_view(check: Mapping) -> Dict[str, object]:
    clean = {k: v for k, v in check.items() if not k.startswith('_')}
    clean['analyses'] = {k: {kk: vv for kk, vv in v.items() if not kk.startswith('_')}
                         for k, v in (check.get('analyses') or {}).items()}
    return clean


def interpret_mirror(mirror_root: Path, output_dir: Path, rule: Mapping, *, verifier: Callable = None,
                     code_commit: Optional[str] = None) -> Dict[str, object]:
    """Check the mirror, decide the hypotheses on test_2025 and write the JSON and Markdown outside the mirror."""
    mirror, output = Path(mirror_root).resolve(), Path(output_dir).resolve()
    if output == mirror or output.is_relative_to(mirror):
        raise ValueError('the results are written outside the read-only mirror')
    check = check_mirror(mirror, rule, verifier=verifier)
    decision_key = analysis_key(rule['decision_analysis'])
    decision_entry = (check.get('analyses') or {}).get(decision_key) or {}
    empty = {'decision': DECISION, 'alpha': rule['alpha'], 'status': 'incomplete', 'missing': [decision_key],
             'specific': [dict(objective=i['objective'], section=i['section'], null=i['h0'],
                               alternative=i['h1'], scenario=i['scenario'], axis=i['axis'], test=i['test'],
                               criterion=i['criterion'], status='incomplete', decision=None,
                               wording=f"Incompleto: falta el análisis verificado {decision_key}.")
                          for i in rule['specific']],
             'general': dict(objective='OG', section='5.6', null=rule['general']['h0'],
                             alternative=rule['general']['h1'], criterion=rule['general']['criterion'],
                             status='incomplete', decision=None, supported_by=[],
                             wording=f"Incompleto: no se decide {rule['general']['h0']}/"
                                     f"{rule['general']['h1']} sin {decision_key}."),
             'limitations': []}
    if decision_entry.get('status') == 'verified':
        hypotheses = decide_hypotheses(decision_entry['_verified'].report, rule)
    else:
        hypotheses = empty
        if decision_entry.get('status') == 'protocol_mismatch':
            hypotheses['missing'] = [decision_key + ': ' + p for p in decision_entry.get('problems') or []]
    robustness = []
    for entry in rule['robustness_analyses']:
        key = analysis_key(entry)
        found = (check.get('analyses') or {}).get(key) or {}
        item = {'key': key, 'role': 'robustez (no decide)', 'status': found.get('status', 'missing_or_unverified')}
        if found.get('status') == 'verified':
            try:
                item['hypotheses'] = decide_hypotheses(found['_verified'].report, rule)
            except ValueError as exc:
                item['status'], item['reason'] = 'refused', str(exc)
        robustness.append(item)
    attempts = check.pop('_attempts', [])
    physical = _physical_evidence(attempts, rule['decision_analysis']['split']) if attempts else {
        'split': rule['decision_analysis']['split'], 'buildings_found': [], 'building_kpis': [], 'service': [],
        'errors': {}}
    missing = list(check['missing'])
    if len(physical['buildings_found']) != rule['buildings']:
        missing.append(f"C4: {len(physical['buildings_found'])} edificios con KPI verificados en "
                       f"{physical['split']}, se esperan {rule['buildings']}")
    missing += [m for m in hypotheses['missing'] if m not in missing]
    decision_report = decision_entry['_verified'].report if decision_entry.get('status') == 'verified' else {}
    results = {
        'decision': DECISION, 'schema': 'madrl.thesis_results.v1',
        'status': 'complete' if not missing and hypotheses['status'] == 'complete' else 'incomplete',
        'missing': missing, 'rule': {k: rule[k] for k in ('alpha', 'decision_analysis', 'robustness_analyses',
                                                          'descriptive_stages', 'open_questions')},
        'provenance': {'campaign_id': check['campaign'].get('campaign_id'),
                       'storage_alias': check['campaign'].get('storage_alias'),
                       'campaign_source_git_head': check['campaign'].get('source_git_head'),
                       'campaign_manifest_sha256': check['campaign'].get('campaign_manifest_sha256'),
                       'spec_hash': check['campaign'].get('spec_hash'),
                       'dataset_hash': check['campaign'].get('dataset_hash'),
                       'interpreter_commit': code_commit, 'rule_sha256': _sha256(RULE_PATH)
                       if RULE_PATH.is_file() else None, 'mirror_record': check.get('mirror_record'),
                       'analyses': {k: {kk: v.get(kk) for kk in ('role', 'status', 'verification', 'folder',
                                                                 'analysis_manifest_sha256', 'files_sha256')}
                                    for k, v in (check.get('analyses') or {}).items()}},
        'check': public_view(check), 'hypotheses': hypotheses, 'robustness': robustness,
        'decision_report': {k: decision_report.get(k) for k in ('coverage', 'seed_statistics', 'test_families',
                                                                'kpi_families', 'decisions', 'limitations')}
        if decision_report else None,
        'physical': physical, 'selection': check.get('selection')}
    output.mkdir(parents=True, exist_ok=True)
    _write_atomic(output/RESULTS_JSON, json.dumps(results, indent=2, ensure_ascii=False, default=str))
    _write_atomic(output/RESULTS_MD, render_markdown(results, rule))
    return results


def _write_atomic(path: Path, text: str) -> None:
    staging = path.with_name(path.name + '.tmp')
    staging.write_text(text, encoding='utf-8')
    os.replace(staging, path)


# --------------------------------------------------------------------------------------------- Markdown
ES_DECISION = {'alternative_supported': 'se respalda la alternativa', 'null_not_rejected': 'no se rechaza la nula',
               None: 'INCOMPLETO'}
AXIS_ES = {'flexibility': 'flexibilidad energética', 'co2_emissions': 'emisiones de CO₂',
           'energy_cost': 'costos energéticos'}


def _table(header: List[str], rows: List[List[object]]) -> List[str]:
    if not rows:
        return ['_Sin datos verificados._', '']
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|'*len(header)]
    lines += ['| ' + ' | '.join(_fmt(c) if not isinstance(c, str) else c for c in row) + ' |' for row in rows]
    return lines + ['']


def _section(results: Mapping, item: Mapping, rule: Mapping) -> List[str]:
    report = results.get('decision_report') or {}
    scenario, axis, number = item['scenario'], item['axis'], item['section']
    decided = next(d for d in results['hypotheses']['specific'] if d['null'] == item['h0'])
    stats = [r for r in report.get('seed_statistics') or [] if r.get('family') == 'confirmatory'
             and r.get('scenario') == scenario and r.get('endpoint') == axis]
    families = report.get('test_families') or {}
    omnibus = [r for r in families.get('omnibus') or [] if r.get('scenario') == scenario and r.get('endpoint') == axis]
    pairs = [r for r in families.get('pairwise') or [] if r.get('scenario') == scenario and r.get('endpoint') == axis]
    versus = [r for r in families.get('versus_baseline') or [] if r.get('scenario') == scenario
              and r.get('endpoint') == axis]
    reference = [r for r in families.get('versus_no_storage_reference') or [] if r.get('scenario') == scenario
                 and r.get('axis') == axis]
    physical = results.get('physical') or {}
    lines = [f"## {number} {item['objective']} — {AXIS_ES[axis].capitalize()} ({scenario})", '',
             f'Unidad de réplica: semilla de entrenamiento independiente (n = {len(rule["seeds"])}); endpoint: '
             f'ganancia orientada del eje `{axis}` frente al RBC en el escenario {scenario}; split '
             f"`{rule['decision_analysis']['split']}`.", '',
             f'### {number}.1 Descriptivos', '']
    lines += _table(['Algoritmo', 'n', 'Media', 'Mediana', 'DE', 'IQM', 'IC95 % media (bootstrap)'],
                    [[r['algorithm'], r.get('n'), r.get('mean'), r.get('median'), r.get('std'), r.get('iqm'),
                      ' – '.join(_fmt(v) for v in r.get('ci95_mean') or [])] for r in stats])
    lines += [f'### {number}.2 Shapiro–Wilk', '']
    lines += _table(['Algoritmo', 'W', 'p'], [[r['algorithm'],
                                               ((r.get('normality') or {}).get('shapiro_wilk') or {}).get('statistic'),
                                               ((r.get('normality') or {}).get('shapiro_wilk') or {}).get('p_value')]
                                              for r in stats])
    lines += ['La normalidad es informativa: la inferencia es no paramétrica.', '',
              f'### {number}.3 Cambio frente a baseline', '']
    lines += _table(['Algoritmo', 'Mediana de la ganancia vs RBC'], [[r['algorithm'], r.get('median')] for r in stats])
    lines += [f'### {number}.4 Prueba inferencial frente a baseline (C1, apoyo)', '']
    lines += _table(['Algoritmo', 'Referencia', 'p', 'p Holm', 'Rank-biserial'],
                    [[r['algorithm'], r.get('reference'), r.get('p_value'), r.get('p_holm'), r.get('rank_biserial')]
                     for r in versus + reference])
    lines += [f'### {number}.5 Comparación entre HAPPO, MATD3 y MAAC (C2, decide)', '']
    lines += _table(['Prueba', 'p (permutación)', 'p asintótica', 'p Holm', 'W de Kendall'],
                    [['Friedman ómnibus', r.get('p_value'), r.get('p_value_asymptotic'), r.get('p_holm'),
                      r.get('kendall_w')] for r in omnibus])
    lines += [f'### {number}.6 Tamaño del efecto', '']
    lines += _table(['Par', 'Rank-biserial pareado', 'Delta de Cliff (descriptivo)'],
                    [[r['pair'], r.get('rank_biserial'), r.get('cliffs_delta')] for r in pairs])
    lines += [f'### {number}.7 Post hoc (Wilcoxon pareado, Holm)', '']
    lines += _table(['Par', 'p', 'p Holm', 'Confirmatorio'],
                    [[r['pair'], r.get('p_value'), r.get('p_holm'), 'sí' if r.get('confirmatory') else 'no']
                     for r in pairs])
    support = decided.get('kpi_support') or {}
    lines += [f'### {number}.8 KPI distritales (C3, apoyo)', '',
              f"Familia `{item['kpi_family']}`: {support.get('kpis_analysed', '—')} KPI analizados de "
              f"{rule['kpis'][item['objective'].replace('.', '')]}; ómnibus significativos tras Holm: "
              f"{', '.join(support.get('omnibus_significant_after_holm') or []) or 'ninguno'}.", '']
    count = len({r['building'] for r in physical.get('building_kpis') or [] if r['scenario'] == scenario})
    lines += [f"### {number}.9 Resultados de los {rule['buildings']} edificios (C4, descriptivo)", '',
              f"{count} de {rule['buildings']} edificios con KPI por edificio verificados en {scenario}; la tabla "
              'completa (mediana entre semillas por algoritmo, edificio y KPI) está en `thesis_results.json` '
              '(`physical.building_kpis`).', '',
              f'### {number}.10 BESS, EV/V2G y cargas desplazables (C5, atribuibilidad)', '']
    lines += _table(['Algoritmo', 'Semillas', 'Compuerta de servicio superada', 'Disconfort cálido (mediana)',
                     'Éxito de salida EV (mediana)'],
                    [[r['algorithm'], r['n_seeds'], r['passed'], r.get('discomfort_hot_proportion_median'),
                      r.get('ev_departure_success_rate_median')]
                     for r in physical.get('service') or [] if r['scenario'] == scenario])
    lines += ['El desglose de throughput BESS y energía V2G no tiene aún un agregador acordado: pendiente.', '',
              f'### {number}.11 Identificación del MADRL de mejor desempeño', '',
              f"- Descriptivo (mayor IQM): {decided.get('descriptive_leader') or 'sin líder único / sin datos'}.",
              f"- Inferencial (domina a los otros dos en post hoc confirmatorio): "
              f"{decided.get('inferential_best') or 'sin superioridad estadística'}.", '',
              f"### {number}.12 Respuesta {item['objective']}", '',
              ('Pendiente: sin análisis verificado completo.' if decided['decision'] is None else
               f"El efecto diferencial entre HAPPO, MATD3 y MAAC sobre {AXIS_ES[axis]} "
               f"{'es' if decided['decision'] == 'alternative_supported' else 'no es'} estadísticamente "
               'significativo tras Holm.'), '',
              f"### {number}.13 Decisión {item['h0']} / {item['h1']}", '',
              f"- {decided['wording']}", '']
    return lines


def render_markdown(results: Mapping, rule: Mapping) -> str:
    prov = results['provenance']
    hyp = results['hypotheses']
    status = 'COMPLETO' if results['status'] == 'complete' else 'INCOMPLETO'
    lines = [f"# Resultados de la campaña {prov.get('campaign_id') or '—'} (estructura del Capítulo 5)", '',
             f'> Estado: **{status}**. Generado por `uc3m/application/evaluation/thesis_results.py` (SPEC-018 '
             f'{DECISION}) desde el espejo de solo lectura. Ninguna cifra se calcula aquí: todas son de '
             '`scientific_report.json` reverificado. Las decisiones se toman solo sobre `confirm/test_2025`; '
             'validación y sensibilidad son robustez; pilot, hpo_screen y hpo son descriptivos.', '']
    if results['missing']:
        lines += ['**Falta:**', ''] + [f'- {m}' for m in results['missing']] + ['']
    lines += ['## Procedencia', '',
              f"- Campaña `{prov.get('campaign_id')}` (alias `{prov.get('storage_alias')}`), commit de la campaña "
              f"`{prov.get('campaign_source_git_head')}`, spec_hash `{prov.get('spec_hash')}`, dataset "
              f"`{prov.get('dataset_hash')}`.",
              f"- campaign_manifest.json sha256 `{prov.get('campaign_manifest_sha256')}`; regla sha256 "
              f"`{prov.get('rule_sha256')}`; commit del intérprete `{prov.get('interpreter_commit')}`.",
              f"- Espejo: {json.dumps(prov.get('mirror_record'), ensure_ascii=False)}", '']
    lines += _table(['Análisis', 'Rol', 'Estado', 'Verificación', 'analysis_manifest sha256'],
                    [[k, v.get('role'), v.get('status'), v.get('verification') or '—',
                      v.get('analysis_manifest_sha256') or '—'] for k, v in prov['analyses'].items()])
    inventory = (results['check'].get('inventory') or {}).get('stages') or {}
    lines += ['## 5.1 Auditoría inicial de resultados', '',
              f"Diseño: {', '.join(rule['algorithms'])} × E1, E2, E3 × {len(rule['seeds'])} semillas "
              f"({rule['seeds'][0]}–{rule['seeds'][-1]}); {rule['buildings']} edificios; "
              f"{rule['kpis']['total']} KPI comparables ({rule['kpis']['OE1']}/{rule['kpis']['OE2']}/"
              f"{rule['kpis']['OE3']}).", '']
    lines += _table(['Etapa', 'Tratamientos planificados', 'Intentos listados', 'Aceptados'],
                    [[s, v.get('planned_treatments'), v.get('attempts_listed'), v.get('accepted')]
                     for s, v in inventory.items()])
    lines += ['## 5.1-bis Entrenamiento (pilot, hpo_screen, hpo: descriptivo)', '']
    lines += _table(['Etapa', 'Aceptados por algoritmo/escenario'],
                    [[s, ', '.join(f'{c}: {n}' for c, n in (inventory.get(s) or {}).get('accepted_by_cell', {}).items())
                      or '—'] for s in rule['descriptive_stages']])
    lines += ['Las curvas de aprendizaje y el consumo de RAM/VRAM se insertan desde los artefactos de cada intento '
              '(learning_evidence.json, stages/*_gpu_memory.json); no deciden hipótesis.', '',
              '## 5.2 Criterio cuantitativo de efecto', '']
    for item in rule['specific']:
        lines.append(f"- **{item['h0']}/{item['h1']}**: {item['test']}. Criterio: {item['criterion']}.")
    lines += [f"- **{rule['general']['h0']}/{rule['general']['h1']}**: {rule['general']['criterion']}.", '']
    lines += _table(['Id', 'Medida', 'Rol'], [[k, v, 'decide' if k == 'C2' else 'apoyo']
                                             for k, v in rule['supporting'].items()])
    lines += ['**Preguntas abiertas para el dueño:**', ''] + [f'- {q}' for q in rule['open_questions']] + ['']
    for item in rule['specific']:
        lines += _section(results, item, rule)
    general = hyp['general']
    selection = results.get('selection') or {}
    lines += ['## 5.6 OG — Coordinación energética multiobjetivo', '',
              '### 5.6.1 Integración descriptiva, trade-offs y Pareto', '',
              f"Selección en validación (`model_selection.json`): ganador `{selection.get('winner', '—')}`, base "
              f"`{selection.get('winner_basis', '—')}`, superioridad estadística "
              f"`{selection.get('superiority_claim', '—')}`." if selection else
              'Pendiente: no hay `model_selection.json` verificado en el espejo.', '',
              '### 5.6.2 TOPSIS (complementario; no es prueba de hipótesis)', '',
              'TOPSIS e hipervolumen son descriptivos y no deciden H0G/H1G; este módulo no los recalcula.', '',
              '### 5.6.3 Inferencia global', '']
    lines += _table(['Hipótesis', 'p Holm del ómnibus', 'Decisión'],
                    [[d['alternative'], d.get('p_holm'), ES_DECISION[d['decision']]] for d in hyp['specific']])
    lines += ['### 5.6.4 Decisión H0G / H1G', '', f"- {general['wording']}", '',
              '## 5.7 Contrastación consolidada de hipótesis', '']
    rows = [[f"{general['null']} / {general['alternative']}", 'regla de los HE alternativos', '—',
             ES_DECISION[general['decision']], '—']]
    rows += [[f"{d['null']} / {d['alternative']}", 'Friedman ómnibus (permutación) + Holm', d.get('p_holm'),
              ES_DECISION[d['decision']], d.get('inferential_best') or d.get('descriptive_leader') or '—']
             for d in hyp['specific']]
    lines += _table(['Hipótesis', 'Prueba', 'p Holm', 'Decisión', 'Mejor algoritmo'], rows)
    lines += ['### Robustez (no decide)', '']
    robust_rows = []
    for item in results['robustness']:
        decided = item.get('hypotheses') or {}
        robust_rows.append([item['key'], item['status'],
                            ', '.join(f"{d['alternative']}: {ES_DECISION[d['decision']]}"
                                      for d in decided.get('specific') or []) or '—'])
    lines += _table(['Análisis', 'Estado', 'Lectura con la misma regla'], robust_rows)
    lines += ['## 5.8 Discusión', '', '### 5.8.1 Triangulación con la literatura', '',
              'Redacción manual pendiente sobre las cifras de este informe.', '', '### 5.8.2 Limitaciones verificadas', '']
    lines += [f'- {text}' for text in hyp.get('limitations') or []] or ['- Pendiente: sin informe verificado.']
    lines += ['']
    return '\n'.join(lines)
