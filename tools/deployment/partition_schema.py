# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.6: (d) one MADRL team per connection point
#   FR-019.10: one schema per team from an existing schema, without rebuilding the dataset
"""SPEC-019 FR-019.10: split an existing CityLearn schema into one schema per connection point.

    python tools/deployment/partition_schema.py <schema.json> --out <folder> [--site configs/sites/<site>.yaml]

Without --site (or while the site has not declared its points) every building stays in one pending point. The
team schemas read the original CSVs (root_directory); the dataset is not copied nor rebuilt. --out must be outside
data/ and outputs/ of the campaign.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from uc3m.application.deployment import partition as pt  # noqa: E402
from uc3m.application.deployment import site_template as st  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('schema', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--site', type=Path, help='site configuration with building_connection_points')
    args = parser.parse_args(argv)
    out = args.out.resolve()
    for protected in (REPO/'data', REPO/'outputs'):
        if out == protected.resolve() or protected.resolve() in out.parents:
            parser.error(f'--out {out} is inside {protected}; write the team schemas elsewhere')
    schema = json.loads(args.schema.read_text(encoding='utf-8'))
    assignment = pt.single_point(schema)
    if args.site is not None:
        raw = yaml.safe_load(args.site.read_text(encoding='utf-8')) or {}
        entry = (raw.get('building_connection_points') or {}).get('assignment')
        if entry and not st.is_marker(entry):
            assignment = pt.declared(st.building_assignment(raw))
    teams = pt.partition_schema(schema, assignment, root_directory=args.schema.resolve().parent)
    manifest = pt.write_team_schemas(teams, out, assignment)
    print(f'{len(teams)} team(s), assignment {assignment.status}; manifest {manifest}')
    for team in teams:
        print(f'  {team.point}: {len(team.buildings)} agents {list(team.buildings)}, {len(team.vehicles)} vehicles')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
