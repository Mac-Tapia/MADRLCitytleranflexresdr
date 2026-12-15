# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.6: (d) one MADRL CTDE team per connection point, each with its own district critic
#   FR-019.10: the site declares the connection point of each building; one schema per team from an existing schema
"""SPEC-019 D-19.6(d) and FR-019.10: partition of a concession by connection point.

The site declares the connection point of each building (``building_connection_points.assignment`` of the site
configuration, ``site_template.building_assignment``). ``partition_schema`` takes a schema that already exists (the
dataset is never rebuilt) and returns one CityLearn schema per connection point: the same simulation settings, only
that point's buildings and only the electric vehicles that arrive at them. Each team schema points its
``root_directory`` at the original dataset folder, so every CSV is read where it is.

While the real connection points are unknown, ``single_point`` keeps every building of the schema in one point and
marks the assignment as pending (FR-019.10: never invented). For Iquitos that is its 14 buildings in one team, the
same team the campaign trains.

Electric vehicles belong to the building whose arrivals table names them (``electric_vehicle_arrivals``, SPEC-016
D-V6-90). A vehicle named by buildings of two different points cannot be split and is rejected.
"""
from __future__ import annotations

import copy
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Mapping, Optional, Sequence, Tuple

DECISION = 'D-19.6'
PENDING_POINT = 'single_point_pending_assignment'
ASSIGNMENT_DECLARED = 'declared_by_site'
ASSIGNMENT_PENDING = 'pending: every building in one point until the site declares its connection points'


@dataclass(frozen=True)
class Assignment:
    """Building -> connection point, and whether the site declared it or it is the pending single point."""
    points: Mapping[str, str]
    status: str

    def buildings_of(self, point: str) -> Tuple[str, ...]:
        return tuple(b for b, p in self.points.items() if p == point)

    @property
    def point_ids(self) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(self.points.values()))


@dataclass(frozen=True)
class Team:
    """One MADRL team: its connection point, its buildings (agents), its vehicles and its schema."""
    point: str
    buildings: Tuple[str, ...]
    vehicles: Tuple[str, ...]
    schema: Mapping


def included_buildings(schema: Mapping) -> Tuple[str, ...]:
    """Buildings that are agents of the schema (``include`` true or absent), in schema order."""
    return tuple(name for name, b in (schema.get('buildings') or {}).items() if (b or {}).get('include', True))


def single_point(schema: Mapping, point: str = PENDING_POINT) -> Assignment:
    """FR-019.10 while the connection points are unknown: every building of the schema in one pending point."""
    buildings = included_buildings(schema)
    if not buildings:
        raise ValueError('the schema has no included building')
    return Assignment({b: point for b in buildings}, ASSIGNMENT_PENDING)


def declared(assignment: Mapping[str, str]) -> Assignment:
    """An assignment the site declared (``site_template.building_assignment``)."""
    if not assignment:
        raise ValueError('the site assigns no building to a connection point (FR-019.10)')
    return Assignment({str(b): str(p) for b, p in assignment.items()}, ASSIGNMENT_DECLARED)


def arrival_vehicles(path: Path) -> Tuple[str, ...]:
    """Vehicle ids named by one arrivals table (column ``electric_vehicle_id``)."""
    with Path(path).open('r', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if 'electric_vehicle_id' not in (reader.fieldnames or []):
            raise ValueError(f'{path}: arrivals table without electric_vehicle_id')
        return tuple(dict.fromkeys(row['electric_vehicle_id'] for row in reader if row.get('electric_vehicle_id')))


def _vehicle_owners(schema: Mapping, root: Path,
                    read_vehicles: Callable[[Path], Sequence[str]]) -> Dict[str, set]:
    owners: Dict[str, set] = {}
    for name in included_buildings(schema):
        table = (schema['buildings'][name] or {}).get('electric_vehicle_arrivals')
        if table:
            for vehicle in read_vehicles(root/table):
                owners.setdefault(vehicle, set()).add(name)
    return owners


def partition_schema(schema: Mapping, assignment: Assignment, *, root_directory: Path,
                     read_vehicles: Callable[[Path], Sequence[str]] = arrival_vehicles) -> Tuple[Team, ...]:
    """FR-019.10: one schema per connection point, built from ``schema`` without rebuilding the dataset.

    ``root_directory`` is the folder of the original schema; every team schema reads its CSVs from there.
    """
    root = Path(root_directory).resolve()
    buildings = included_buildings(schema)
    if not buildings:
        raise ValueError('the schema has no included building')
    unassigned = [b for b in buildings if b not in assignment.points]
    if unassigned:
        raise ValueError(f'buildings without a connection point: {unassigned} (FR-019.10)')
    unknown = sorted(set(assignment.points) - set(buildings))
    if unknown:
        raise ValueError(f'the assignment names buildings that are not agents of the schema: {unknown}')
    vehicle_defs = schema.get('electric_vehicles_def') or {}
    owners = _vehicle_owners(schema, root, read_vehicles) if vehicle_defs else {}
    if vehicle_defs:
        with_chargers = [b for b in buildings if (schema['buildings'][b] or {}).get('chargers')
                         and not (schema['buildings'][b] or {}).get('electric_vehicle_arrivals')]
        if with_chargers:
            raise ValueError(f'{with_chargers}: chargers without an arrivals table; the vehicles of each team '
                             'cannot be told apart')
        undefined = sorted(set(owners) - set(vehicle_defs))
        if undefined:
            raise ValueError(f'arrivals name vehicles absent from electric_vehicles_def: {undefined[:5]}')
        orphans = sorted(set(vehicle_defs) - set(owners))
        if orphans:
            raise ValueError(f'{len(orphans)} vehicles of electric_vehicles_def arrive at no building (first '
                             f'{orphans[:5]}); a team cannot claim them and they would be lost')
        for vehicle, names in owners.items():
            points = {assignment.points[n] for n in names}
            if len(points) > 1:
                raise ValueError(f'vehicle {vehicle} arrives at buildings of points {sorted(points)}; a vehicle '
                                 'belongs to one connection point')
    teams = []
    for point in assignment.point_ids:
        members = tuple(b for b in buildings if assignment.points[b] == point)
        if not members:
            continue
        team = copy.deepcopy(dict(schema))
        team['root_directory'] = str(root)
        team['buildings'] = {name: copy.deepcopy(schema['buildings'][name]) for name in members}
        vehicles = tuple(v for v in vehicle_defs if owners.get(v, set()) & set(members))
        if vehicle_defs:
            team['electric_vehicles_def'] = {v: copy.deepcopy(vehicle_defs[v]) for v in vehicles}
        teams.append(Team(point, members, vehicles, team))
    return tuple(teams)


def write_team_schemas(teams: Iterable[Team], out_dir: Path, assignment: Optional[Assignment] = None) -> Path:
    """Write ``<out_dir>/<point>/schema.json`` per team and a ``partition.json`` manifest; returns the manifest."""
    out = Path(out_dir)
    manifest = {'decision': 'SPEC-019 D-19.6(d), FR-019.10',
                'assignment_status': None if assignment is None else assignment.status, 'teams': []}
    for team in teams:
        folder = out/_safe(team.point)
        folder.mkdir(parents=True, exist_ok=True)
        (folder/'schema.json').write_text(json.dumps(team.schema, indent=2), encoding='utf-8')
        manifest['teams'].append({'connection_point': team.point, 'agents': list(team.buildings),
                                  'vehicles': len(team.vehicles), 'schema': str(folder/'schema.json')})
    out.mkdir(parents=True, exist_ok=True)
    path = out/'partition.json'
    path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return path


def _safe(point: str) -> str:
    return ''.join(ch if ch.isalnum() or ch in '-_.' else '_' for ch in point) or 'point'
