# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.2: minimum data of each building, a building without measured bills is rejected
#   FR-019.2: data checklist run BEFORE building the dataset (messages with the building and the missing datum)
"""SPEC-019 FR-019.2: check the inventory and the bills of a site's buildings before building its dataset.

    python tools/deployment/check_building_data.py <folder with building.csv and <ID>.csv bill files>
    python tools/deployment/check_building_data.py --site configs/sites/<site>.yaml   # building_data.bills_dir

This is the step before the dataset builder (tools/dataset/): run it first and build only when it exits 0. Exit 1
lists every rejected building with the datum it lacks. Nothing is written.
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

from uc3m.application.deployment import data_checklist as dc  # noqa: E402


def _folder_from_site(path: Path) -> Path:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    folder = (raw.get('building_data') or {}).get('bills_dir')
    if not folder or str(folder).upper().startswith('A_COMPLETAR'):
        raise SystemExit(f'{path}: building_data.bills_dir is not declared (SPEC-019 D-19.2)')
    return (REPO/folder) if not Path(folder).is_absolute() else Path(folder)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folder', nargs='?', type=Path, help='folder with building.csv and the bill files')
    parser.add_argument('--site', type=Path, help='site configuration that declares building_data.bills_dir')
    parser.add_argument('--json', action='store_true', help='print the findings as JSON')
    args = parser.parse_args(argv)
    if (args.folder is None) == (args.site is None):
        parser.error('give either a folder or --site')
    folder = args.folder if args.folder is not None else _folder_from_site(args.site)
    report = dc.check_folder(folder)
    if args.json:
        print(json.dumps({'folder': str(folder), 'ok': report.ok, 'rejected': list(report.rejected),
                          'measured_months': dict(report.measured_months),
                          'findings': [vars(f) for f in report.findings]}, indent=2, ensure_ascii=False))
    else:
        print(dc.format_report(report))
    return 0 if report.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
