# SPEC-011 — Flujo integral dataset → entrega

**Estado:** `implemented` (conciliado el 2026-12-15 con el flujo vigente de `factura_v30`; la aceptación del dominio llega con la entrega de la campaña entrenada)  
**Ámbito:** `D:\MADRLCitytleranflexresdr` · **Exclusión:** `D:\madrl_lima`  
**Diseño:** [aprobado](../../docs/plans/modernizacion_diseno.md) · **Estado conciliado:** [STATUS](../STATUS.md)  
**Revisión:** 2026-10-31

## Propósito

Un único flujo ejecutable y verificable: generación del dataset Iquitos → validación → preflight → entrenamiento → evaluación → selección → entrega, con un comando por etapa y manifiesto de entrada/salida en cada frontera.

## Requisitos funcionales

- **FR-011.1** — Generación: `tools/dataset/build_fresh_campaign_dataset.py` produce schema y CSV CityLearn con manifiesto de procedencia (`provenance.json`, `dataset_build_manifest.json`). Sustituye a `orchestrate_citylearn_dataset.py`, retirado con la campaña anterior.
- **FR-011.2** — Validación: el mismo constructor aplica las puertas del dataset y escribe `<dataset_root>/dataset_acceptance.json` con `dataset_verified` y el `dataset_hash` (fail-closed; `iquitos_v6_trial31` pasa 22/22). Sustituye a `check_training_dataset_ready.py`, retirado.
- **FR-011.3** — Puerto `DatasetSource` (`uc3m/data/ports.py`) es la única vía de lectura del dataset desde entrenamiento.
- **FR-011.4** — CLI única `python -m uc3m.application.training.cli` con subcomandos por etapa; los launchers .bat/.ps1 delegan en ella.
- **FR-011.5** — Cada etapa rechaza la entrada si el hash del manifiesto previo no coincide: `prepare_campaign` exige que el árbol del dataset coincida con el `dataset_hash` de su aceptación, y `verify_campaign_inputs` (`uc3m/application/training/integrity.py`) compara al inicio de cada etapa todas las entradas congeladas; la CLI responde `campaign_inputs_changed` (pruebas `tests/fresh_training/test_campaign_integrity.py`, `tests/ops/test_colab_session.py`).
- **FR-011.6** — Prueba de humo end-to-end con dataset reducido en `tests/acceptance/test_pipeline_smoke.py`.

## Criterios de aceptación

1. El humo end-to-end pasa sin red ni GPU.
2. Un cambio de un byte en el dataset bloquea el entrenamiento hasta revalidar.

Un `return_code=0`, un smoke o la convergencia numérica no cierran este SPEC.

## Dependencias

- Requiere: SPEC-002, SPEC-003, SPEC-004
- Bloquea: SPEC-005
