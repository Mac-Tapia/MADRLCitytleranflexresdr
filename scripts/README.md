# scripts/ — orquestación operativa (PowerShell + CLIs MADRL)

Inventario canónico verificado **2026-12-06**.
Redacción DOCX de tesis: carpeta única **`tools/thesis/`**
(ver `tools/thesis/README.md`).

## Política

| Ámbito | Ubicación canónica |
|--------|--------------------|
| Frontera de repo / entrenamiento visible / reinicios | `scripts/*.ps1` |
| Estadística operativa MADRL (no DOCX) | `scripts/run_madrl_*.py` |
| Generación / parches Word tesis | `tools/thesis/` |
| Dataset CityLearn Iquitos | `tools/dataset/` |
| KPIs / stats de resultados | `tools/eval/` |
| Colab notebook generate/patch | `tools/colab/` |
| Helpers entrenamiento / baselines | `tools/training/` |
| Integridad workflow / storage | `tools/ops/` |
| Figuras arquitectura (no Word) | `tools/figures/` |
| Entrenamiento agentes CityLearn v3 | `CityLearn/scripts/` |

Los únicos `.py` de tesis permitidos aquí son **shims** (<1 KB) que delegan en
`tools/thesis/`. No debe haber copias completas duplicadas.

## Inventario activo

### Core

| Archivo | Rol |
|---------|-----|
| `verify_project_context.ps1` | Gate de frontera del proyecto |
| `activate_citylearn_v3.ps1` | Activa `.venv39-citylearn-v3` |

### Drive

| Archivo | Rol |
|---------|-----|
| `setup_google_drive_oauth.ps1` | OAuth Google Drive |

### CLIs Python operativos

| Archivo | Rol |
|---------|-----|
| `run_madrl_multicriteria_selection.py` | TOPSIS/AHP multicriterio |

La estadística inferencial tiene un solo motor (SPEC-015 D-M3-28, m8):
`python -m uc3m.application.pipeline analyze`, que usa `uc3m/application/evaluation/fresh_analysis.py`.
La batería no paramétrica de `scripts/` se retiró.

### Subcarpetas

| Carpeta | Contenido |
|---------|-----------|
| `quality/` | Compuertas por fase (`run_foundation_gates.ps1`, `run_fresh_training_gates.ps1`, `run_orchestration_gates.ps1`), rutas de instrucciones de skills y verificación del checkout de CI |
| `skills/` | `register_local_skills.ps1`: registro local de las skills de `tools/skills/` |
| `maintenance/` | Registros ejecutables de mantenimientos ya hechos (consolidación, renombrado de rutas, retiro de históricos); se conservan como procedencia |

### Shims → `tools/thesis/`

| Shim | Destino |
|------|---------|
| `thesis_doctoral_sections.py` | `tools.thesis.thesis_doctoral_sections` |

### Legacy

Los one-shots `_archive/` y `scripts/legacy_bat/` fueron **eliminados** (política 2026-07-29 DELETE).
Los lanzadores locales de entrenamiento (`.bat`/`.ps1`) se retiraron el 2026-11-01: el entrenamiento
se lanza solo con `python -m uc3m.application.training.cli --config ...` (ver `governance/repository_layout.yaml`, `launch`).

## Ejecución

```powershell
powershell -ExecutionPolicy Bypass -File scripts\verify_project_context.ps1
.\.venv39-citylearn-v3\Scripts\python.exe -m uc3m.application.pipeline analyze --manifest <campaign_manifest.json> --stage confirm --split validation_2024
```

## Subdivisión `training/` / `monitoring/` / `setup/`

Propuesta en `docs/decisions/organizacion.md`.
**No ejecutada**: los `.ps1` usan `$PSScriptRoot\..` y moverlos rompería rutas.
