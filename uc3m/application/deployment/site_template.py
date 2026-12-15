# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.1: the Peruvian site template, every field with its origin and source or a marker the site must fill
#   FR-019.1: validator of configs/sites/_plantilla_peru.yaml and of any site filled from it
#   FR-019.7: connection with the public grid (distribution company, electrical system, connection point, limits)
#   FR-019.10: the site declares the connection point of each building (read by ``partition``)
"""SPEC-019 D-19.1, FR-019.1 and FR-019.7: Peruvian site template and its validator.

Everything that changes between places of Peru is declared in ``configs/sites/<site>.yaml`` with its origin and
its source (SPEC-017 FR-017.1). The template ``configs/sites/_plantilla_peru.yaml`` lists every field; a value the
site has to supply carries the marker ``A_COMPLETAR`` (and a ``to_provide`` text that says what and where from).

Two checks:

* ``check_template`` accepts markers: it verifies that the template still lists every field of D-19.1 and that each
  field is either complete or says what the site must provide.
* ``check_site`` rejects any marker left in place, any field without origin or source, and any cited or measured
  value whose source has neither a link nor an existing repository path.

Sites written before the template (``configs/sites/iquitos.yaml``, SPEC-017) are checked without being modified:
a field the site resolves through one of its declared ``files`` (each file carries its own origin, FR-017.5) is
reported as resolved by file; everything else is reported as a gap with the field and what is missing.

A deployment declaration may ``extends`` such a site (``configs/sites/iquitos_despliegue.yaml``): it adds the
template fields the base does not declare, the base file is read and never modified, and the SPEC-017 contract is
checked on the base. One level only, and both files must name the same site.
No value of any site lives in this module.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Mapping, Optional, Tuple

import yaml

from uc3m.application.dataset import site as site_config
from uc3m.application.deployment.grid_coordination import ConnectionLimits

REPO = Path(__file__).resolve().parents[3]
TEMPLATE = REPO/'configs/sites/_plantilla_peru.yaml'
MARKER = 'A_COMPLETAR'
ORIGINS = site_config.ORIGINS
# An assumption or a design rule may be justified by a note; cited and measured values need a checkable source.
NOTE_ORIGINS = frozenset({'assumption', 'assumption_pending_user_verification', 'design_rule',
                          'implementation_rule'})
ELECTRICAL_SYSTEMS = ('SEIN', 'aislado')
_URL = re.compile(r'https?://\S+')
_PATH = re.compile(r'[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-<>]+)+')


@dataclass(frozen=True)
class FieldSpec:
    """One field of the template: the value keys it needs (any one alternative suffices) and its decision."""
    description: str
    alternatives: Tuple[Tuple[str, ...], ...]
    decision: str
    legacy_file_key: Optional[str] = None   # key of ``files`` that resolves the field in a pre-template site


# D-19.1 (place, electrical system, tariff, export price, climate, EM.110 zone, holidays), FR-019.7 (connection with
# the public grid), FR-019.10 (connection point of each building) and D-19.2 (where the building data live).
FIELDS = {
    'location': FieldSpec('location (latitude, longitude, IANA zone)',
                          (('latitude', 'longitude', 'time_zone_name'),), 'D-19.1'),
    'time_zone': FieldSpec('time zone (UTC offset)', (('utc_offset_hours',),), 'D-19.1'),
    'elevation_m': FieldSpec('site elevation', (('value',),), 'D-19.1'),
    'campaign_years': FieldSpec('campaign years', (('years',),), 'D-19.1'),
    'peak_block': FieldSpec('peak block of the tariff', (('hours',),), 'D-19.1'),
    'electrical_system': FieldSpec('electrical system (SEIN or aislado) and its operator',
                                   (('system', 'operator'),), 'D-19.1'),
    'grid_emission_factor': FieldSpec('grid emission factor', (('file',), ('kg_co2_per_kwh',)), 'D-19.1',
                                      legacy_file_key='grid_emissions'),
    'distribution_company': FieldSpec('distribution company (distribution concessionaire)', (('name',),), 'D-19.1'),
    'tariff_sheet': FieldSpec('Osinergmin tariff sheet', (('file',),), 'D-19.1',
                              legacy_file_key='bill_tariffs'),
    'export_price': FieldSpec('busbar export price (generation component)', (('file',),),
                              'D-19.1'),
    'climate': FieldSpec('weather station or series', (('series',),), 'D-19.1'),
    'bioclimatic_zone': FieldSpec('EM.110 bioclimatic zone and envelope bounds',
                                  (('zone', 'envelope_bounds_file'),), 'D-19.1'),
    'holidays': FieldSpec('national and regional holidays', (('national_file', 'regional'),), 'D-19.1',
                          legacy_file_key='holidays'),
    'grid_connection': FieldSpec('connection points with the public grid and their limits', (('points',),),
                                 'FR-019.7'),
    'building_connection_points': FieldSpec('connection point of each building', (('assignment',),),
                                            'FR-019.10'),
    'building_data': FieldSpec('inventory and bills of the buildings', (('inventory', 'bills_dir'),), 'D-19.2'),
}
POINT_KEYS = ('id', 'distribution_company', 'electrical_system', 'import_limit_kw', 'export_limit_kw')


@dataclass(frozen=True)
class Issue:
    """A field that blocks the site, with what is missing."""
    field: str
    message: str

    def __str__(self):
        return f'{self.field}: {self.message}'


@dataclass(frozen=True)
class SiteReport:
    """Outcome of checking a site: blocking issues, fields resolved through a declared file, SPEC-017 loading."""
    path: str
    issues: Tuple[Issue, ...]
    resolved_by_file: Mapping[str, str] = field(default_factory=dict)
    spec017_loadable: bool = True
    spec017_error: str = ''

    @property
    def ok(self) -> bool:
        return not self.issues and self.spec017_loadable

    def gaps(self) -> Tuple[str, ...]:
        return tuple(sorted({i.field for i in self.issues}))


@dataclass(frozen=True)
class ConnectionPointDecl:
    """FR-019.7: one connection point of the site, as declared (``export_limit_kw`` None = no cap, with its rule)."""
    id: str
    distribution_company: str
    electrical_system: str
    import_limit_kw: float
    export_limit_kw: Optional[float]
    source: str

    def limits(self) -> ConnectionLimits:
        """Contracted limits for ``grid_coordination.decide_point`` (FR-019.8)."""
        if self.export_limit_kw is None:
            raise ValueError(f'{self.id}: the site declares no export cap; grid_coordination needs a contracted '
                             'export limit (declare it, or keep the point without the projection of FR-019.9)')
        return ConnectionLimits(self.id, self.import_limit_kw, self.export_limit_kw, self.source)


def is_marker(value) -> bool:
    return isinstance(value, str) and value.strip().upper().startswith(MARKER)


def _markers(value, path: str) -> List[str]:
    """Dotted paths of the markers left in a value (the ``to_provide`` text counts as one)."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            here = f'{path}.{key}'
            if key == 'to_provide':
                found.append(here)
            else:
                found += _markers(item, here)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += _markers(item, f'{path}.{index}')
    elif is_marker(value):
        found.append(path)
    return found


def _has_reference(text: str, repo: Path) -> bool:
    """A checkable source: a link, or a repository path that exists (``<dataset>`` style placeholders allowed)."""
    if _URL.search(text or ''):
        return True
    for token in _PATH.findall(text or ''):
        token = token.rstrip('.,;:')
        if '<' in token:
            token = token.split('<', 1)[0].rstrip('/')
        if token and (repo/token).exists():
            return True
    return False


def _source_issues(name: str, entry: Mapping, repo: Path, require_links: bool) -> List[Issue]:
    out = []
    origin = site_config.declared_origin(entry)
    if origin not in ORIGINS:
        out.append(Issue(name, f'origin {entry.get("origin")!r} is missing or outside {sorted(ORIGINS)}'))
        return out
    source = str(entry.get('source') or '').strip()
    note = str(entry.get('note') or entry.get('reason') or '').strip()
    if not source and not (origin in NOTE_ORIGINS and note):
        out.append(Issue(name, f'origin {origin} without its source'))
    elif require_links and origin not in NOTE_ORIGINS and not _has_reference(source, repo):
        out.append(Issue(name, f'source of a {origin} value has no link and no existing repository path: '
                               f'{source[:80]!r}'))
    return out


def _value_issues(name: str, entry: Mapping, repo: Path) -> List[Issue]:
    """Field-specific checks of a complete entry."""
    out = []
    try:
        if name == 'location':
            lat, lon = float(entry['latitude']), float(entry['longitude'])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                out.append(Issue(name, f'latitude/longitude out of range ({lat}, {lon})'))
        elif name == 'time_zone':
            if not math.isfinite(float(entry['utc_offset_hours'])):
                out.append(Issue(name, 'utc_offset_hours is not finite'))
        elif name == 'peak_block':
            hours = [int(h) for h in entry['hours']]
            if not hours or not set(hours) <= set(range(24)):
                out.append(Issue(name, f'hours must be within 0-23, got {hours}'))
        elif name == 'electrical_system':
            if entry['system'] not in ELECTRICAL_SYSTEMS:
                out.append(Issue(name, f'system must be one of {ELECTRICAL_SYSTEMS}, got {entry["system"]!r}'))
        elif name == 'campaign_years':
            if not [int(y) for y in entry['years']]:
                out.append(Issue(name, 'no campaign year'))
        elif name == 'holidays':
            if not isinstance(entry['regional'], list):
                out.append(Issue(name, 'regional must be a list (empty when the region declares none)'))
    except (KeyError, TypeError, ValueError) as error:
        out.append(Issue(name, f'invalid value: {error}'))
    for key in ('file', 'national_file', 'envelope_bounds_file', 'inventory', 'bills_dir'):
        value = entry.get(key)
        if isinstance(value, str) and not is_marker(value) and not _URL.match(value) and not (repo/value).exists():
            out.append(Issue(name, f'{key} {value!r} does not exist in the repository'))
    return out


def connection_points(raw: Mapping, repo: Path = REPO) -> Tuple[ConnectionPointDecl, ...]:
    """FR-019.7: the site's connection points, validated (ids unique, limits finite magnitudes, a no-cap rule)."""
    entry = raw.get('grid_connection') or {}
    points = entry.get('points')
    if not isinstance(points, list) or not points:
        raise ValueError('grid_connection.points: the site declares no connection point (FR-019.7)')
    out, seen = [], set()
    for index, point in enumerate(points):
        where = f'grid_connection.points.{index}'
        if not isinstance(point, dict):
            raise ValueError(f'{where}: a point is a mapping with {POINT_KEYS}')
        missing = [k for k in POINT_KEYS if k not in point or is_marker(point[k]) or point[k] == '']
        if missing:
            raise ValueError(f'{where}: missing {missing} (FR-019.7)')
        if point['id'] in seen:
            raise ValueError(f'{where}: repeated connection point {point["id"]!r}')
        seen.add(point['id'])
        if point['electrical_system'] not in ELECTRICAL_SYSTEMS:
            raise ValueError(f'{where}: electrical_system must be one of {ELECTRICAL_SYSTEMS}')
        source = str(point.get('source') or entry.get('source') or '').strip()
        origin = site_config.declared_origin(point) or site_config.declared_origin(entry)
        if origin not in ORIGINS:
            raise ValueError(f'{where}: the limits need their origin (FR-019.7)')
        if source and origin not in NOTE_ORIGINS and not _has_reference(source, repo):
            raise ValueError(f'{where}: the source of {origin} limits has no link and no repository path')
        export = point['export_limit_kw']
        if export is None and not str(point.get('export_limit_rule') or '').strip():
            raise ValueError(f'{where}: export_limit_kw null needs export_limit_rule with its source')
        decl = ConnectionPointDecl(str(point['id']), str(point['distribution_company']),
                                   str(point['electrical_system']), float(point['import_limit_kw']),
                                   None if export is None else float(export), source)
        # ConnectionLimits rejects a limit without source, NaN, infinity or a negative sign (FR-019.8).
        ConnectionLimits(decl.id, decl.import_limit_kw, 0.0 if export is None else decl.export_limit_kw,
                         decl.source)
        out.append(decl)
    return tuple(out)


def building_assignment(raw: Mapping, repo: Path = REPO) -> Mapping[str, str]:
    """FR-019.10: building -> connection point id as declared, checked against the declared points."""
    entry = raw.get('building_connection_points') or {}
    assignment = entry.get('assignment')
    if not isinstance(assignment, dict) or not assignment:
        raise ValueError('building_connection_points.assignment: no building assigned (FR-019.10)')
    known = {p.id for p in connection_points(raw, repo)}
    unknown = sorted({str(p) for p in assignment.values()} - known)
    if unknown:
        raise ValueError(f'building_connection_points: points {unknown} are not declared in grid_connection')
    return {str(b): str(p) for b, p in assignment.items()}


def load_declaration(path: Path, *, repo: Path = REPO) -> Tuple[Mapping, Path]:
    """The site as declared, with ``extends`` resolved; returns it and the SPEC-017 file to load (the base)."""
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(raw, dict) or 'extends' not in raw:
        return raw, path
    base_path = repo/str(raw['extends'])
    if not base_path.is_file():
        raise ValueError(f'{path}: extends {raw["extends"]!r} does not exist in the repository')
    base = yaml.safe_load(base_path.read_text(encoding='utf-8'))
    if not isinstance(base, dict):
        raise ValueError(f'{base_path}: the extended site is not a mapping')
    if 'extends' in base:
        raise ValueError(f'{path}: {base_path} extends another site; one level only')
    if raw.get('name') != base.get('name'):
        raise ValueError(f'{path}: name {raw.get("name")!r} differs from the extended site {base.get("name")!r}')
    merged = dict(base)
    merged.update({k: v for k, v in raw.items() if k != 'extends'})
    merged['files'] = {**(base.get('files') or {}), **(raw.get('files') or {})}
    return merged, base_path


def _check(raw: Mapping, *, template: bool, repo: Path, require_links: bool,
           legacy_files: bool) -> Tuple[List[Issue], dict]:
    issues, resolved = [], {}
    if not isinstance(raw, dict):
        return [Issue('<file>', 'the site configuration is not a mapping')], resolved
    name = raw.get('name')
    if not template and (not name or is_marker(name)):
        issues.append(Issue('name', 'the site has no name'))
    files = raw.get('files') or {}
    for name_, spec in FIELDS.items():
        entry = raw.get(name_)
        if entry is None:
            path = files.get(spec.legacy_file_key) if (legacy_files and spec.legacy_file_key) else None
            if path and (repo/path).exists():
                resolved[name_] = path
                continue
            issues.append(Issue(name_, f'missing: {spec.description} ({spec.decision})'))
            continue
        if not isinstance(entry, dict):
            issues.append(Issue(name_, 'a field is a mapping with its values, origin and source'))
            continue
        pending = _markers(entry, name_)
        if pending:
            if template:
                if not str(entry.get('to_provide') or '').strip():
                    issues.append(Issue(name_, 'a marked field must say what the site provides (to_provide)'))
                continue
            issues.append(Issue(name_, f'data the site must provide is still marked {MARKER}: {pending}'))
            continue
        if not any(all(k in entry for k in alt) for alt in spec.alternatives):
            issues.append(Issue(name_, f'needs the values {" or ".join(map(str, spec.alternatives))}'))
            continue
        if name_ != 'grid_connection':        # each point carries its own origin and source (connection_points)
            issues += _source_issues(name_, entry, repo, require_links)
        issues += _value_issues(name_, entry, repo)
    if not template:
        for name_, check in (('grid_connection', connection_points), ('building_connection_points',
                                                                          building_assignment)):
            if raw.get(name_) is not None and not _markers(raw.get(name_), name_):
                try:
                    check(raw, repo)
                except ValueError as error:
                    issues.append(Issue(name_, str(error)))
    for path in site_config.undeclared_values(raw):
        issues.append(Issue(path.split('.', 1)[0], f'number without origin at {path} (FR-017.5)'))
    for item in site_config.unknown_origins(raw):
        issues.append(Issue(item.split('.', 1)[0].split(':', 1)[0], f'unknown origin {item}'))
    return issues, resolved


def check_template(raw: Mapping, *, repo: Path = REPO) -> Tuple[Issue, ...]:
    """FR-019.1: the template lists every field; each one is complete or says what the site must provide."""
    issues, _ = _check(raw, template=True, repo=repo, require_links=True, legacy_files=False)
    return tuple(issues)


def check_site(path: Path, *, repo: Path = REPO, require_links: bool = True) -> SiteReport:
    """FR-019.1/FR-019.7: a filled site, every marker rejected; pre-template sites resolved through their files."""
    path = Path(path)
    try:
        raw, spec017_path = load_declaration(path, repo=repo)
    except ValueError as exc:
        return SiteReport(str(path), (Issue('extends', str(exc)),), {}, False, str(exc))
    issues, resolved = _check(raw, template=False, repo=repo, require_links=require_links, legacy_files=True)
    loadable, error = True, ''
    try:
        site_config.load_site(spec017_path)
    except (KeyError, TypeError, ValueError) as exc:
        loadable, error = False, f'{type(exc).__name__}: {exc}'
    return SiteReport(str(path), tuple(issues), resolved, loadable, error)


def format_report(report: SiteReport) -> str:
    lines = [f'Site {report.path}: {"valid" if report.ok else "incomplete"}']
    if not report.spec017_loadable:
        lines.append(f'  SPEC-017 load_site rejects the file: {report.spec017_error}')
    for name_, path in sorted(report.resolved_by_file.items()):
        lines.append(f'  [resolved by file] {name_}: {path}')
    for issue in report.issues:
        lines.append(f'  [missing] {issue}')
    return '\n'.join(lines)


def load_template(path: Path = TEMPLATE) -> Mapping:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def iter_fields() -> Iterable[str]:
    return iter(FIELDS)
