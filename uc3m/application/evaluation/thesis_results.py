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
    energy = rule.get('energy_balance') or {}
    if energy.get('split') != 'test_2025' or energy.get('stage') != 'confirm' or energy.get('seconds_per_step') != 3600:
        problems.append('C5 is the energy balance of confirm/test_2025 with hourly steps')
    if (rule.get('general') or {}).get('rule') != 'closed_testing' or len(rule.get('owner_decisions') or []) != 4:
        problems.append('H0G/H1G by closed testing and the owner decisions P-18.1..P-18.4 are required')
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


def _check_holm(rows: List[Mapping], family: str = 'confirmatory omnibus') -> None:
    """The p_holm of the report equal Holm recomputed over the whole family (fresh_analysis.holm)."""
    from uc3m.application.evaluation.fresh_analysis import holm
    expected = holm([row.get('p_value') for row in rows])
    for row, adjusted in zip(rows, expected):
        recorded = row.get('p_holm')
        if (adjusted is None) != (recorded is None) or (
                adjusted is not None and abs(float(recorded) - adjusted) > HOLM_TOLERANCE):
            raise ValueError(f"Holm not applied to the {family} of {row.get('scenario')}/"
                             f"{row.get('endpoint')}: p_holm {recorded} != {adjusted}")


def _c1(rows: List[Mapping], alpha: float) -> Dict[str, object]:
    """C1: an algorithm improves the axis against the no-control reference (one-sample paired Wilcoxon of the seed
    gain, fresh_analysis versus_no_storage_reference): p_holm < alpha and rank_biserial > 0 (positive favours the
    algorithm against its reference, fresh_analysis module docstring)."""
    # SPEC-015 D-M3-63: the direction is that of the test the assumptions chose (mean difference for the t test,
    # rank-biserial for Wilcoxon); rows written before D-M3-63 carry only the rank-biserial.
    def direction(row):
        if row.get('favourable') is not None:
            return 1 if row['favourable'] else -1
        rb = row.get('rank_biserial')
        return None if rb is None else (1 if rb > 0 else -1 if rb < 0 else 0)

    def significant(row):
        return row.get('p_holm') is not None and row['p_holm'] < alpha and direction(row) is not None
    favourable = sorted(r['algorithm'] for r in rows if significant(r) and direction(r) > 0)
    unfavourable = sorted(r['algorithm'] for r in rows if significant(r) and direction(r) < 0)
    return {'criterion': 'C1', 'reference': 'no_storage_reference', 'met': bool(favourable),
            'algorithms': favourable, 'significant_unfavourable': unfavourable,
            'rows': [{k: r.get(k) for k in ('algorithm', 'test', 'p_value', 'p_holm', 'rank_biserial', 'median_difference',
                                            'mean_difference', 'cohen_dz')}
                     for r in rows]}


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
            reference_rows = list(families.get('versus_no_storage_reference') or [])
            if reference_rows:
                _check_holm(reference_rows, 'no-control reference family (C1)')
    by_axis = {(r.get('scenario'), r.get('endpoint')): r for r in omnibus}
    specific = []
    for item in rule['specific']:
        scenario, axis, null, alternative = item['scenario'], item['axis'], item['h0'], item['h1']
        row = by_axis.get((scenario, axis))
        entry = {'objective': item['objective'], 'section': item['section'], 'null': null, 'alternative': alternative,
                 'scenario': scenario, 'axis': axis, 'test': item['test'], 'criterion': item['criterion'],
                 'status': 'incomplete', 'decision': None}
        reference = [r for r in families.get('versus_no_storage_reference') or []
                     if r.get('scenario') == scenario and r.get('axis') == axis]
        if not complete_report or row is None or row.get('p_holm') is None or not reference:
            reason = ('the report is not complete' if not complete_report
                      else f'C2: no confirmatory omnibus with p_holm for {scenario}/{axis}' if row is None
                      or row.get('p_holm') is None
                      else f'C1: no contrast against the no-control reference for {scenario}/{axis}')
            if complete_report:
                missing.append(reason)
            entry['wording'] = f'Incompleto: no se decide {null}/{alternative} ({reason}).'
            specific.append(entry)
            continue
        p_holm = float(row['p_holm'])
        omnibus_test = ('repeated-measures ANOVA (Greenhouse-Geisser), normality checked (D-M3-63)'
                        if row.get('test') == 'rm_anova_greenhouse_geisser' else
                        'Friedman omnibus (within-block permutation)')
        c2 = {'criterion': 'C2', 'test': f'{omnibus_test}, Holm over the 3 omnibus',
              'met': p_holm < alpha, 'p_value': row.get('p_value'), 'p_holm': p_holm,
              'kendall_w': row.get('kendall_w')}
        c1 = _c1(reference, alpha)
        supported = c2['met'] and c1['met']
        entry.update({'c1': c1, 'c2': c2})
        entry.update({
            'status': 'decided', 'decision': 'alternative_supported' if supported else 'null_not_rejected',
            'p_value': row.get('p_value'), 'p_value_asymptotic': row.get('p_value_asymptotic'), 'p_holm': p_holm,
            'p_method': row.get('p_method'), 'kendall_w': row.get('kendall_w'),
            'posthoc': [r for r in families.get('pairwise') or []
                        if r.get('scenario') == scenario and r.get('endpoint') == axis],
            'versus_baseline': [r for r in families.get('versus_baseline') or []
                                if r.get('scenario') == scenario and r.get('endpoint') == axis],
            'versus_no_storage_reference': reference,
            'versus_baseline_role': 'relevancia práctica frente al RBC; no decide',
            'descriptive_leader': _descriptive_leader(report, scenario, axis),
            'inferential_best': _inferential_best(families, scenario, axis, algorithms),
            'kpi_support': _kpi_support(report, item['kpi_family'], alpha)})
        c2_text = (f"C2 {'se cumple' if c2['met'] else 'no se cumple'} ({'ANOVA de medidas repetidas' if row.get('test') == 'rm_anova_greenhouse_geisser' else 'Friedman'} confirmatorio, p_Holm = "
                   f"{_fmt(p_holm)} {'<' if c2['met'] else '≥'} α = {_fmt(alpha)})")
        c1_text = (f"C1 se cumple ({', '.join(c1['algorithms'])} mejora el eje frente a la referencia sin control, "
                   f"p_Holm < α, dirección favorable)" if c1['met'] else
                   'C1 no se cumple (ningún algoritmo mejora el eje frente a la referencia sin control con p_Holm < α '
                   'en la dirección favorable'
                   + (f"; desfavorable y significativo: {', '.join(c1['significant_unfavourable'])})"
                      if c1['significant_unfavourable'] else ')'))
        entry['wording'] = (
            f'Se rechaza {null}; se respalda {alternative}: {c2_text} y {c1_text}.' if supported else
            f'No se rechaza {null}; {alternative} no se respalda: {c2_text}; {c1_text}. '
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
        closed = ('Prueba cerrada: H0G es la intersección de HE10, HE20 y HE30; Holm sobre los tres ómnibus controla '
                  'el error de familia (Holm, 1979; Marcus et al., 1976).')
        general['wording'] = (
            f"Se rechaza {general['null']}; se respalda {general['alternative']} por "
            f"{', '.join(supported_by)}. {closed}" if supported_by else
            f"No se rechaza {general['null']}; {general['alternative']} no se respalda: ningún HE alternativo "
            f"se respalda con C1 y C2. {closed}")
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
    """C4 (every building of the test_2025 schema, FR-019.6) and C5 (service gate) from the verified kpi_report.json of the confirm attempts."""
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


def _split_schema(manifest_path: Path, split: str, dataset_root: Path):
    """(split folder, schema) of the split the campaign recorded (campaign_manifest inputs 'split:<split>')."""
    manifest = _read(manifest_path)
    entry = (manifest.get('inputs') or {}).get(f'split:{split}') or {}
    if not entry.get('path'):
        raise ValueError(f'the campaign manifest records no input split:{split}')
    folder = Path(dataset_root)/entry['path']
    schema_path = folder/'schema.json'
    if not schema_path.is_file():
        raise FileNotFoundError(f'{schema_path} is not available locally (dataset of the campaign)')
    return folder, _read(schema_path)


def _expected_buildings(mirror: Path, rule: Mapping, dataset_root: Path) -> Optional[int]:
    """Buildings included in the decision split of the campaign's own dataset (SPEC-019 D-19.5, FR-019.6: N buildings, no fixed
    count in the rule); None when the manifest or the schema is not available."""
    manifest_path = mirror/'campaign_manifest.json'
    if not manifest_path.is_file():
        return None
    try:
        _, schema = _split_schema(manifest_path, rule['decision_analysis']['split'], dataset_root)
    except (OSError, ValueError):
        return None
    return sum(1 for spec in (schema.get('buildings') or {}).values() if (spec or {}).get('include', True))


def _energy(mirror: Path, attempts, rule: Mapping, hours_resolver, dataset_root: Path) -> Dict[str, object]:
    """C5 (owner 2026-12-05): energy balance of the trained policies on test_2025 from the verified step traces."""
    from uc3m.application.evaluation import thesis_energy as te
    from uc3m.application.evaluation.results_catalog import read_evaluation_report
    split = rule['energy_balance']['split']
    expected = len(rule['algorithms'])*len(rule['specific'])*len(rule['seeds'])
    base = {'decision': DECISION, 'split': split, 'status': 'incomplete', 'rows': [], 'bill': [], 'buildings': {},
            'expected_evaluations': expected}
    manifest_path = mirror/'campaign_manifest.json'
    if not manifest_path.is_file():
        return dict(base, reason='sin campaign_manifest.json en el espejo')
    try:
        folder, schema = _split_schema(manifest_path, split, dataset_root)
    except (OSError, ValueError) as exc:
        return dict(base, reason=f'{type(exc).__name__}: {exc}')
    if int(schema.get('seconds_per_time_step') or 0) != te.SECONDS_PER_STEP:
        return dict(base, reason=f"seconds_per_time_step {schema.get('seconds_per_time_step')} != 3600 en el schema")
    names = [b for b, spec in (schema.get('buildings') or {}).items() if (spec or {}).get('include', True)]
    source = None
    if hours_resolver is None:
        hours = {b: {'mask': None, 'reason': 'sin horario: no se suministró el resolvedor de horarios'} for b in names}
    else:
        hours = dict(hours_resolver(folder, schema))
    source = hours.pop('_source', None)

    def bill(attempt, split_name):
        found = read_evaluation_report(attempt, split_name, require_full_split=True)
        return None if found is None else te.bill_from_report(found[0])
    energy = te.campaign_energy(attempts, split, schema, hours, expected_attempts=expected, bill_reader=bill)
    energy['schema'] = {'path': (folder/'schema.json').as_posix(), 'sha256': _sha256(folder/'schema.json')}
    energy['hours_source'] = source if hours_resolver is not None else None
    return energy


def interpret_mirror(mirror_root: Path, output_dir: Path, rule: Mapping, *, verifier: Callable = None,
                     code_commit: Optional[str] = None, hours_resolver: Callable = None,
                     dataset_root: Optional[Path] = None) -> Dict[str, object]:
    """Check the mirror, decide the hypotheses on test_2025 and write the JSON and Markdown outside the mirror.

    ``hours_resolver(split_folder, schema)`` gives each building's operating hours (mask, opening, closing, open
    days); without it C5 marks every building "sin horario". ``dataset_root`` is where the repo-relative dataset
    paths of the campaign manifest are read (the repository by default).
    """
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
    energy = _energy(mirror, attempts, rule, hours_resolver, Path(dataset_root or REPO))
    missing = list(check['missing'])
    if energy['status'] != 'complete':
        missing.append(f"C5: {energy.get('reason')}")
    expected_buildings = _expected_buildings(mirror, rule, Path(dataset_root or REPO))
    if expected_buildings is None:
        missing.append(f"C4: número de edificios desconocido (sin el schema de {physical['split']} de la campaña)")
    elif len(physical['buildings_found']) != expected_buildings:
        missing.append(f"C4: {len(physical['buildings_found'])} edificios con KPI verificados en "
                       f"{physical['split']}, se esperan {expected_buildings}")
    missing += [m for m in hypotheses['missing'] if m not in missing]
    decision_report = decision_entry['_verified'].report if decision_entry.get('status') == 'verified' else {}
    results = {
        'decision': DECISION, 'schema': 'madrl.thesis_results.v1',
        'status': 'complete' if not missing and hypotheses['status'] == 'complete' else 'incomplete',
        'missing': missing, 'rule': {k: rule[k] for k in ('alpha', 'decision_analysis', 'robustness_analyses',
                                                          'descriptive_stages', 'owner_decisions',
                                                          'energy_balance')},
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
        'physical': physical, 'energy': energy, 'selection': check.get('selection'),
        'buildings_expected': expected_buildings}
    output.mkdir(parents=True, exist_ok=True)
    # The text is rendered before anything is written, and the JSON (written last) names the sha256 of its text, so a
    # failed render never leaves a new JSON beside an old text (audit 2026-12-05; thesis_chapters checks the pair).
    text = render_markdown(results, rule)
    _write_atomic(output/RESULTS_MD, text)
    results['markdown_sha256'] = hashlib.sha256((output/RESULTS_MD).read_bytes()).hexdigest()
    _write_atomic(output/RESULTS_JSON, json.dumps(results, indent=2, ensure_ascii=False, default=str))
    return results


def _write_atomic(path: Path, text: str) -> None:
    staging = path.with_name(path.name + '.tmp')
    staging.write_bytes(text.encode('utf-8'))   # LF on every platform: the markdown is hashed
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
    c1, c2 = decided.get('c1') or {}, decided.get('c2') or {}
    met = {True: 'se cumple', False: 'no se cumple', None: 'incompleto'}
    lines += [f'### {number}.4 Prueba inferencial frente a la referencia sin control (C1, decide junto con C2)', '',
              f"C1 {met[c1.get('met')]}: Wilcoxon de rangos con signo pareado por semilla de la ganancia del eje "
              'frente a la referencia sin control, Holm en su familia; cuenta solo un p_Holm < α con rank-biserial '
              f"> 0. Algoritmos que lo cumplen: {', '.join(c1.get('algorithms') or []) or 'ninguno'}.", '']
    lines += _table(['Algoritmo', 'p', 'p Holm', 'Rank-biserial', 'Mediana de la diferencia'],
                    [[r['algorithm'], r.get('p_value'), r.get('p_holm'), r.get('rank_biserial'),
                      r.get('median_difference')] for r in reference])
    lines += ['Frente al RBC (relevancia práctica; no decide):', '']
    lines += _table(['Algoritmo', 'p', 'p Holm', 'Rank-biserial'],
                    [[r['algorithm'], r.get('p_value'), r.get('p_holm'), r.get('rank_biserial')] for r in versus])
    lines += [f'### {number}.5 Comparación entre HAPPO, MATD3 y MAAC (C2, decide junto con C1)', '',
              f"C2 {met[c2.get('met')]}.", '']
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
    total = results.get('buildings_expected') or '—'
    lines += [f"### {number}.9 Resultados por edificio (C4, descriptivo)", '',
              f"{count} de {total} edificios con KPI por edificio verificados en {scenario}; la tabla "
              'completa (mediana entre semillas por algoritmo, edificio y KPI) está en `thesis_results.json` '
              '(`physical.building_kpis`).', '',
              f'### {number}.10 Balance energético: FV, BESS, red, VE/V2G y cargas (C5, atribuibilidad)', '']
    lines += _energy_section(results.get('energy') or {}, scenario, axis)
    lines += ['Compuerta de servicio frente al RBC (confort y salida de VE):', '']
    lines += _table(['Algoritmo', 'Semillas', 'Compuerta superada', 'Disconfort cálido (mediana)',
                     'Éxito de salida EV (mediana)'],
                    [[r['algorithm'], r['n_seeds'], r['passed'], r.get('discomfort_hot_proportion_median'),
                      r.get('ev_departure_success_rate_median')]
                     for r in physical.get('service') or [] if r['scenario'] == scenario])
    lines += [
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
              f"- C1: {met[c1.get('met')]}; C2: {met[c2.get('met')]}.", f"- {decided['wording']}", '']
    return lines


def _hours_text(info: Mapping) -> str:
    hours = info.get('hours')
    if not hours:
        return info.get('hours_status') or 'sin horario'
    return f"{hours['opening']:02d}:00–{hours['closing']:02d}:00; días abiertos: {hours['open_days']}"


ENERGY_ES = {'grid_import_kwh': 'Importación de la red', 'grid_export_kwh': 'Exportación a la red',
             'pv_generation_kwh': 'FV generada', 'pv_self_consumed_kwh': 'FV autoconsumida (límite inferior)',
             'bess_charge_kwh': 'BESS carga', 'bess_discharge_kwh': 'BESS descarga',
             'bess_throughput_kwh': 'BESS energía que lo atraviesa', 'ev_g2v_kwh': 'VE G2V',
             'ev_v2g_kwh': 'VE V2B (≤ 0)', 'cooling_kwh': 'Climatización', 'non_shiftable_kwh': 'Carga no desplazable',
             'grid_import_peak_kwh': 'Importación en punta (18–23 h)',
             'grid_import_offpeak_kwh': 'Importación fuera de punta',
             'grid_import_open_kwh': 'Importación dentro del horario de atención',
             'grid_import_closed_kwh': 'Importación fuera del horario de atención',
             # owner, 2026-12-08: the PV replaces diesel generation, on site and exported (kg CO2, not kWh)
             'co2_gross_without_pv_kg': 'CO₂ de todo el consumo con diésel, sin FV (kg CO₂)',
             'co2_avoided_pv_self_consumed_kg': 'CO₂ evitado: FV autoconsumida reemplaza diésel (kg CO₂)',
             'co2_avoided_pv_via_bess_kg': 'CO₂ evitado: FV guardada en el BESS y entregada (kg CO₂)',
             'co2_avoided_pv_export_kg': 'CO₂ evitado: FV exportada reemplaza diésel (kg CO₂)',
             'co2_avoided_pv_kg': 'CO₂ evitado por la FV, total (kg CO₂)',
             'co2_grid_net_kg': 'CO₂ neto de la red (kg CO₂)',
             'co2_bess_grid_shift_kg': 'CO₂ del BESS cargado de la red y descargado en punta (kg CO₂, no es crédito)',
             'co2_avoided_ev_direct_kg': 'CO₂ directo evitado por los VE (kg CO₂)',
             'co2_credits_total_kg': 'Créditos de CO₂: indirecto FV + directo VE (kg CO₂)'}


def _energy_section(energy: Mapping, scenario: str, axis: str) -> List[str]:
    if energy.get('status') != 'complete':
        lines = [f"C5 incompleto: {energy.get('reason') or 'sin evaluaciones con traza verificada'}.", '']
        if not energy.get('rows'):
            return lines
    else:
        lines = []
    rows = [r for r in energy.get('rows') or [] if r['scenario'] == scenario and r['building'] == 'district']
    index = {(r['algorithm'], r['role'], r['quantity']): r for r in rows}
    algorithms = sorted({r['algorithm'] for r in rows})
    lines += ['Distrito, kWh, media de las semillas (IC 95 % t en `thesis_results.json`); diferencia = control − '
              'sin control:', '']
    table = []
    for algorithm in algorithms:
        for quantity, label in ENERGY_ES.items():
            cells = [index.get((algorithm, role, quantity), {}).get('mean')
                     for role in ('control', 'baseline', 'no_control', 'control_minus_no_control')]
            table.append([algorithm, label] + cells)
    lines += _table(['Algoritmo', 'Magnitud', 'Política', 'RBC', 'Sin control', 'Política − sin control'], table)
    if axis == 'flexibility':
        lines += ['Lectura de la flexibilidad (E1) frente a la referencia sin control: la energía desplazada se lee '
                  'en las diferencias de importación en punta y fuera de punta, y dentro y fuera del horario de '
                  'atención de cada edificio (tabla anterior y `energy.rows` por edificio).', '']
    bills = [r for r in energy.get('bill') or [] if r['scenario'] == scenario]
    lines += ['Factura (USD, del kpi_report.json verificado, sin recalcular):', '']
    lines += _table(['Algoritmo', 'KPI', 'Lado', 'Semillas', 'Media USD'],
                    [[r['algorithm'], r['kpi'], r['side'], r['n_seeds'], r['mean_usd']] for r in bills])
    if energy.get('bill_note'):
        lines += [energy['bill_note'] + '.', '']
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
              f"({rule['seeds'][0]}–{rule['seeds'][-1]}); {results.get('buildings_expected') or '—'} edificios "
              "(los del dataset de la campaña); "
              f"{rule['kpis']['total']} KPI comparables ({rule['kpis']['OE1']}/{rule['kpis']['OE2']}/"
              f"{rule['kpis']['OE3']}).", '']
    lines += _table(['Etapa', 'Tratamientos planificados', 'Intentos listados', 'Aceptados'],
                    [[s, v.get('planned_treatments'), v.get('attempts_listed'), v.get('accepted')]
                     for s, v in inventory.items()])
    buildings = (results.get('energy') or {}).get('buildings') or {}
    lines += ['Edificios del sitio, identificados por su código en el dataset (D-V6-118) y su nombre, con su horario '
              'de operación (D-V6-60):', '']
    lines += _table(['Edificio', 'Nombre', 'Horario de operación'],
                    [[name, info.get('name') or '—', _hours_text(info)] for name, info in buildings.items()])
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
    lines += _table(['Id', 'Medida', 'Rol'], [[k, v, 'decide (C1 ∧ C2)' if k in ('C1', 'C2') else 'apoyo']
                                             for k, v in rule['supporting'].items()])
    lines += ['**Decisiones del propietario (2026-12-05):**', ''] + [f'- {q}' for q in rule['owner_decisions']] + ['']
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
