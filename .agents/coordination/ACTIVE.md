# Coordinación activa: corrección de la auditoría integral del 2026-12-03

Repositorio: `D:/MADRLCitytleranflexresdr`, rama `fix/madrl-traceability-docs` (submódulo `CityLearn`, rama `fix/iquitos-distillation-madrl-docs`).

- Integrador: coordinador de la sesión. Es el único que hace commit y push, y el dueño de `CityLearn/citylearn/v3/reward.py` (código), `CityLearn/citylearn/dec_pomdp.py`, `tests/fresh_training/test_d_m3_25_axis_references.py` y `docs/audits/auditoria_integral_20261203/`.
- Fuente de los hallazgos: `docs/audits/auditoria_integral_20261203/registro_semantico.csv`.
- Estado vigente: `configs/experiments/iquitos.yaml` (factura_v21, 3 MADRL HAPPO/MATD3/MAAC, una fase, 14 edificios en `iquitos_v6_trial14`, D-V6-62, D-M3-24..27).

| Tarjeta | Responsable | Estado | Alcance de escritura (exclusivo) | Puerta |
|---|---|---|---|---|
| AUD-DATA | Implementador DATA → integrador | revisión (constructor corregido por el integrador: `reason` en supuestos de VE v6 y `design_inputs` completos; trial14 en reconstrucción) | `tools/dataset/build_fresh_campaign_dataset.py`, `tools/dataset/dimension_ev_chargers.py`, `data/campaigns/iquitos_v6_trial14/**`, `tests/fresh_training/test_dataset_*.py` (solo si el cambio lo exige) | Reconstrucción determinista; pruebas del dataset en verde; nuevo hash informado |
| AUD-NB | Implementador NB | revisión (61/69 verdes; 8 dependían del dataset y pasan tras la partición) | `examples_madrl_v3/*.ipynb`, `tests/fresh_training/test_tutorial_notebooks.py`, `tests/ops/test_colab_notebook_cells.py` | Pruebas de notebooks en verde; markdown = código |
| AUD-CODE | Implementador CODE | revisión (280 verdes y reanudación exacta de los 3 MADRL) | `configs/**`, `uc3m/**`, `scripts/**`, `tools/figures/**`, `tools/ops/**`, `tools/eval/**`, `tools/training/**`, `tools/thesis/README.md`, `governance/**`, `docs/workflow_manifest.json`, `tests/**` excepto los archivos asignados a otras tarjetas | Pruebas tocadas en verde |
| AUD-CL | Implementador CL | revisión (el integrador adaptó `scripts/check_citylearn_v3_training_ready.py` al schema) | `CityLearn/**` excepto `citylearn/v3/reward.py` (código) y `citylearn/dec_pomdp.py`; en `reward.py` solo docstrings y comentarios | Pruebas de CityLearn tocadas en verde |
| AUD-DOC-A | Implementador DOC-A | revisión (el integrador regeneró `control.png` desde `control.svg`) | `README.md`, `outputs/README.md`, `docs/architecture/**`, `docs/chapters/**`, `docs/instalacion.md` | Coherencia con la configuración vigente |
| AUD-DOC-B | Implementador DOC-B | revisión | `specs/**`, `docs/decisions/**`, `docs/plans/**`, `docs/audits/*.md` (no la carpeta de la auditoría integral), `docs/design/**` | Coherencia con la configuración vigente |
| AUD-SWEEP2 | Implementador SWEEP2 | revisión (más cap4 §4.1-§4.15, cap3 L43 y `evaluate_iquitos_citylearn_v3_dataset.py`, protegido por el integrador) | cap2 L39/L73, cap3, cap4, `docs/decisions/contrato_v1_pt.md`, `docs/decisions/recompensas.md`, `docs/plans/modulo3b_iquitos_v6.md`, `docs/contributions/CityLearn/CHANGES.md`, spec 015 L44, `docs/audits/evaluacion_dataset.md`, quickstart, `tools/thesis/*.py` (avisos), `tools/ops/verify_workflow_integrity.py` | Barrido de cifras retiradas (1856, lavadoras, o₁₇, 185 tomas) sin restos vigentes |
| AUD-CLTEST | Implementador CLTEST | revisión (251 verdes; el integrador activó la temperatura de A1 por decisión del propietario) | `CityLearn/tests/**` (el núcleo `CityLearn/citylearn/**` solo se propone hasta que termine la reconstrucción) | 11 fallos previos de la suite de CityLearn clasificados (intencional/regresión) y en verde |

El hash del dataset reconstruido lo propaga el integrador al final, en una sola pasada.

## Retiro total de MASAC (orden del propietario, 2026-12-03, ~21:30): "eran 3 MADRL no más"

Integrador: sesión principal (corre la suite completa en serie al final, hace commit y push). Las tarjetas AUD-* anteriores quedan integradas en este corte.

Regla común: MASAC sale de todo lo activo (código, configuración, pruebas, notebooks, texto vigente, backend `external/MARL`). Solo quedan los registros fechados (decisiones D-M3-*, auditorías y mediciones de campañas pasadas, entradas históricas de CHANGES) y la mención de D-M3-26 como trabajo futuro. Sin pytest pesado en paralelo (RAM 15,7 GB): solo pruebas enfocadas y ligeras.

| Tarjeta | Responsable | Estado | Alcance de escritura (exclusivo) | Puerta |
|---|---|---|---|---|
| RM-CL | Implementador CL | en curso | `CityLearn/**` | Sin MASAC en código/pruebas/docs vigentes de CityLearn; pruebas enfocadas en verde |
| RM-CODE | Implementador CODE | en curso | `uc3m/**`, `configs/**`, `tools/**`, `scripts/**`, `governance/**`, `docs/workflow_manifest.json`, `requirements.txt`, `.gitmodules`, `external/MARL` (retiro del submódulo), `external/README.md`, `external/backends.lock.json` | Sin MASAC activo; importaciones y CLI `--help` sin error |
| RM-TEST | Implementador TEST | en curso | `tests/**` | Pruebas tocadas en verde (ligeras); parametrizaciones solo HAPPO/MATD3/MAAC |
| RM-DOC | Implementador DOC | en curso | `README.md`, `outputs/README.md`, `docs/**` (excepto `docs/workflow_manifest.json`), `specs/**`, `examples_madrl_v3/*.ipynb` | Texto vigente con 3 MADRL; markdown = código; históricos fechados intactos |

## Correcciones de la auditoría estadística (2026-12-03, ~22:30)

| Tarjeta | Responsable | Estado | Alcance de escritura (exclusivo) | Puerta |
|---|---|---|---|---|
| ST-FIX | Implementador ST | en curso | `uc3m/application/pipeline.py`, `uc3m/application/evaluation/**`, `uc3m/multicriteria/**`, `tools/eval/**`, `scripts/run_madrl_nonparametric_battery.py` (retiro), pruebas de estadística/selección/KPI, figura 4 del tutorial, cap3 §3.5-3.6, specs 005 y 015 (D-M3-28) | I1-I8 y m1-m16 corregidos con prueba roja→verde; reproducciones de la auditoría ya no fallan |
| RM-CL, RM-CODE, RM-TEST, RM-DOC | — | integrado por el coordinador (submódulo external/MARL retirado; off-policy sin ramas SAC; tutorial sin external/MARL) | — | Suite completa en serie pendiente |

## Pase del 2026-12-05 (tarde): traspaso de la sesión anterior, trial16 sin clasificar edificios y análisis factorial

Integrador: sesión principal (único que hace commit y push). Fase 1 publicada en `6ec84982` (CI verde).

| Tarjeta | Responsable | Estado | Alcance de escritura (exclusivo) | Puerta |
|---|---|---|---|---|
| RES-V22 fase 2 | Implementador RES | en curso | `configs/thesis/hypotheses.yaml`, `uc3m/application/evaluation/thesis_results.py`, `thesis_energy.py` (nuevo), `tools/thesis/campaign_results.py`, `tests/unit/test_hypotheses_rule.py`, `test_thesis_results_*.py`, `test_thesis_energy_balance.py` | C1∧C2, prueba cerrada H0G, C5 balance energético por horario propio; pruebas rojo→verde |
| DS-T16 | Implementador DS | en curso | `tools/dataset/**`, `configs/dataset/**`, `uc3m/application/dataset/**`, validador de sitio, pruebas de dataset afectadas, `data/campaigns/iquitos_v6_trial16/` | SPEC-016 D-V6-76; trial16 con todas las puertas; sin tipos |
| FACT-3x3 | integrador → implementador | pendiente (tras RES-V22 fase 2) | `uc3m/application/evaluation/fresh_analysis.py` y sus pruebas | matriz 3×3 en los 3 ejes, ART por eje con Holm, relación entre ejes |
| CAMP-V23 | integrador | pendiente (tras DS-T16 y FACT-3x3) | `configs/experiments/iquitos.yaml`, specs, docs, tutorial, ZIP y Drive | retirar `factura_v22` sin lanzar; preparar la campaña nueva |

## Auditoría total del proyecto (orden del propietario, 2026-12-08)

Integrador: sesión principal (único escritor; hace commit y push solo con autorización). Revisión auditada: `702136d5` (campaña vigente `factura_v27`, ZIP publicado). Los auditores son de solo lectura; las correcciones se hacen después, una fase revisada por vez.

| Tarjeta | Responsable | Estado | Alcance | Puerta |
|---|---|---|---|---|
| AUD-TOTAL-20261208 | integrador + auditores de solo lectura (workflow) | en curso | lectura de todo el repositorio y del fork CityLearn; diffs del proyecto en `external/`; escritura solo en el scratchpad de la sesión | inventario mecánico por archivo, cobertura semántica honesta, hallazgos verificados de forma adversarial y síntesis en `docs/audits/auditoria_total_20261208/` |
