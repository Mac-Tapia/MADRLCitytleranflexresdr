# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.1: every site value of Peru declared with its origin and source
#   FR-019.1: validator of the Peruvian site template and of the sites filled from it
#   FR-019.7: connection points with the public grid and their limits
"""SPEC-019 FR-019.1 and FR-019.7: check a site configuration (or the template) before using it.

    python tools/deployment/validate_site_config.py configs/sites/<site>.yaml
    python tools/deployment/validate_site_config.py --template            # configs/sites/_plantilla_peru.yaml

Exit 0 when the site is complete, 1 when a field is missing or still marked A_COMPLETAR (each one is printed with
the field and what it lacks). The file is only read.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from uc3m.application.deployment import site_template as st  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('site', nargs='?', type=Path, help='site configuration to check')
    parser.add_argument('--template', action='store_true', help='check the template itself (markers allowed)')
    args = parser.parse_args(argv)
    if args.template:
        path = args.site or st.TEMPLATE
        issues = st.check_template(st.load_template(path))
        print(f'Template {path}: {"valid" if not issues else "invalid"}')
        for issue in issues:
            print(f'  [missing] {issue}')
        return 1 if issues else 0
    if args.site is None:
        parser.error('give a site configuration or --template')
    report = st.check_site(args.site)
    print(st.format_report(report))
    return 0 if report.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
