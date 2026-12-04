"""Verifica y pre-crea los directorios de artefactos para las 9 corridas MADRL (HAPPO, MATD3, MAAC x E1-E3)."""
import argparse
import sys
sys.path.insert(0, 'CityLearn/scripts')
from citylearn_v3_training_common import ensure_artifact_layout, resolve_job_run_dir
from pathlib import Path

ALGORITHMS = ['happo', 'matd3', 'maac']   # SPEC-015 D-M3-26
SCENARIOS  = ['E1', 'E2', 'E3']


def default_output_root() -> Path:
    pointer = Path("outputs/latest_visible_training_output_root.txt")
    if pointer.is_file():
        value = pointer.read_text(encoding="utf-8-sig").strip()
        if value:
            return Path(value)
    return Path("outputs/artifact_layout_probe")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--output-root",
    type=Path,
    default=default_output_root(),
    help="Output root to verify. Defaults to latest pointer, otherwise outputs/artifact_layout_probe.",
)
args = parser.parse_args()
OUT = args.output_root

print("=" * 70)
print("VERIFICACION DE ESTRUCTURA DE DIRECTORIOS -- 9 CORRIDAS MADRL")
print("=" * 70)

all_ok = True
for sc in SCENARIOS:
    print(f"\n  Escenario {sc}:")
    for alg in ALGORITHMS:
        run_dir = resolve_job_run_dir(OUT, alg, sc, 0)
        dirs = ensure_artifact_layout(run_dir)
        chk  = dirs["checkpoints"].exists()
        dat  = dirs["data"].exists()
        fig  = dirs["figures"].exists()
        tab  = (dirs["figures"] / "tables").exists()
        ok   = chk and dat and fig and tab
        if not ok:
            all_ok = False
        tag = "OK" if ok else "ERROR"
        print(f"    [{tag}] {alg.upper():5} | checkpoints={chk} data={dat} figures={fig} tables={tab}")
        print(f"           {run_dir}")
        # Mostrar archivos que se generaran al completar
        expected = [
            dirs["data"] / "results.json",
            dirs["data"] / "training_summary.json",
            dirs["data"] / "checkpoint_manifest.json",
            dirs["data"] / "artifact_audit.json",
            dirs["data"] / "timeseries.csv",
            dirs["data"] / "trace.csv",
        ]
        missing = [str(p.relative_to(OUT)) for p in expected if not p.exists()]
        if missing:
            print("           Pendientes (se crean al completar):")
            for m in missing:
                print(f"             - {m}")

print()
if all_ok:
    print("Todos los directorios pre-creados correctamente.")
else:
    print("ERROR en algunos directorios.")
    sys.exit(1)
