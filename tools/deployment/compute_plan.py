# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.6: (d) the largest team from the measured cost per agent; (e) concession cost = sum of its teams
#   FR-019.11: compute plan of the concession from the attempt records of the H100 pilot
"""SPEC-019 FR-019.11: compute plan of a concession from the H100 pilot's attempt records.

    python tools/deployment/compute_plan.py --records <pilot attempts root> --team P1=14 [--team P2=9 ...]
        --episodes <planned episodes per team> --memory-budget-gib <GiB> --memory-budget-source "<source>"

--records is searched for learning_evidence.json. Without records the command fails and says so: the plan uses
only measured costs. Nothing is written unless --json-out is given.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from uc3m.application.deployment import compute_plan as cp  # noqa: E402


def _team(text: str):
    point, _, agents = text.partition('=')
    if not point or not agents.isdigit():
        raise argparse.ArgumentTypeError(f'--team expects POINT=AGENTS, got {text!r}')
    return point, int(agents)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--records', type=Path, required=True, help='folder searched for learning_evidence.json')
    parser.add_argument('--team', type=_team, action='append', required=True)
    parser.add_argument('--episodes', type=int, required=True)
    parser.add_argument('--memory-budget-gib', type=float, required=True)
    parser.add_argument('--memory-budget-source', required=True)
    parser.add_argument('--memory-kind', choices=cp.MEMORY_KINDS, default='vram')
    parser.add_argument('--agents', type=int, help='agents of the pilot when the records do not give them')
    parser.add_argument('--json-out', type=Path)
    args = parser.parse_args(argv)
    paths = sorted(args.records.rglob('learning_evidence.json')) if args.records.is_dir() else []
    try:
        plan = cp.concession_plan(cp.load_records(paths), dict(args.team), episodes=args.episodes,
                                  memory_budget_gib=args.memory_budget_gib,
                                  memory_budget_source=args.memory_budget_source, memory_kind=args.memory_kind,
                                  agents=args.agents)
    except ValueError as error:
        print(f'error: {error}', file=sys.stderr)
        return 1
    result = cp.plan_as_dict(plan)
    text = json.dumps(result, indent=2)
    if args.json_out:
        args.json_out.write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
