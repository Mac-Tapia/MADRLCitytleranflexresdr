"""Verify that the Iquitos dataset, training and evidence workflow is wired.

Runs the current readback, tools/ops/fresh_workflow.py ``verify``, against configs/experiments/iquitos.yaml (the
campaign it declares, with HAPPO, MATD3 and MAAC on the 14 site buildings). The validators of the retired v4
workflow (the inherited package dataset, its launchers, SB3 benchmark scripts and output pointers) were deleted on
2026-12-06 with that dataset (SPEC-016 D-V6-117).

This check is static plus lightweight JSON/schema inspection. It does not start
training and it does not create training artifacts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-out", type=Path, default=None,
                        help="Optional JSON report path; without it the report is only printed.")
    args = parser.parse_args()

    from tools.ops.fresh_workflow import verify
    report = verify(ROOT)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.manifest_out is not None:
        out = args.manifest_out if args.manifest_out.is_absolute() else ROOT / args.manifest_out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
