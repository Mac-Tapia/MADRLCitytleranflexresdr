#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Orquestador del pipeline Word → 2 canónicos (Tesis + Informe).

No regenera la Tesis (protege ediciones manuales). El 2026-12-03 se retiraron el regenerador, los
parches de Cap. 3-4 y el verificador del canal v4, que incrustaban los resultados de una campaña con un
algoritmo retirado (SPEC-015 D-M3-26).

Pasos:
  1) update PG/PE/OE/H en los 2 canons
  2) sync Cap.5 Tesis → Informe
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_THESIS_DIR = Path(__file__).resolve().parent
REPO = _THESIS_DIR.parents[1]
PY = sys.executable


def run_step(label: str, script: str, extra: list[str] | None = None) -> int:
    cmd = [PY, "-B", str(_THESIS_DIR / script), *(extra or [])]
    print(f"\n=== {label} ===")
    print(" ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(REPO))
    return int(proc.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pipeline Word tesis (2 canons)")
    parser.add_argument("--skip-generate", action="store_true", default=True, help=argparse.SUPPRESS)
    parser.add_argument("--sync-only", action="store_true", help="Solo sync Cap.5")
    parser.add_argument("--dry-run-sync", action="store_true", help="Sync Cap.5 en dry-run")
    args = parser.parse_args()

    sync_args = ["--dry-run"] if args.dry_run_sync else []
    if args.sync_only:
        return run_step("sync Cap.5", "sync_cap5_to_canon_words.py", sync_args)

    steps: list[tuple[str, str, list[str]]] = [
        ("update PG/PE/OE/H", "update_pg_pe_oe_h_exact_docx.py", []),
        ("sync Cap.5", "sync_cap5_to_canon_words.py", sync_args),
    ]

    for label, script, extra in steps:
        rc = run_step(label, script, extra)
        if rc != 0:
            print(f"FALLO en paso: {label} (exit={rc})")
            return rc
    print("\nPipeline OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
