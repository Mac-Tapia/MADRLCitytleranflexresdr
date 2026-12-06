# Evaluacion final dataset Iquitos - CityLearn v3

> **Registro histórico** (nota del 2026-12-06): las campañas y datasets que este documento llama vigentes ya no lo son; el estado vigente está en `specs/STATUS.md` y `configs/experiments/iquitos.yaml`.

> **HISTÓRICO (2026-12-03):** describe la evaluación del 2026-06-13 del dataset retirado `citylearn_iquitos_2023_2025` (sitio anterior a D-V6-62, borrado por D-V6-117; 185 tomas, 1 850 VE en pool, estado CTDE 1856). El estado vigente está en `configs/experiments/iquitos.yaml` (`factura_v21`, `data/campaigns/iquitos_v6_trial14`: 14 edificios, 140 tomas de VE y 131 VE) y en `docs/chapters/cap2.md`, Tabla 2.A (\(d_s=516\)). El contenido siguiente solo se reescribió el 2026-12-06 para no fijar el número de edificios de aquel sitio (orden del propietario); las demás cifras se conservan.

Fecha UTC: `2026-06-13T02:21:38.076871+00:00`

## Resultado

- Estado global: `OK`.
- Edificios cargados: todos los del sitio anterior a D-V6-62.
- Edificios con tomas EV: todos.
- Tomas/loadpoints Mode 3 CityLearn: `185`.
- Equipos fisicos Mode 3 doble toma: `96`.
- EV definidos en pool: `1850`.
- Potencia EV nominal simultanea: `749.4` kW.
- Unidades fisicas con simultaneidad observada en ambas tomas: `89` de `89`.

## Carga CityLearn v3

| Escenario | Estado | Agentes | State dim | EV acciones | EV observaciones |
|---|---:|---:|---:|---:|---:|
| E1 | OK | uno por edificio | 1856 | True | True |
| E2 | OK | uno por edificio | 1856 | True | True |
| E3 | OK | uno por edificio | 1856 | True | True |

## Criterio EV

El dataset trata `charger_X_Y.csv` como toma/loadpoint controlable Mode 3. Cada equipo fisico agrupa dos tomas mediante `physical_charger_id` y ambas pueden cargar simultaneamente. Los EV no son fijos 1:1 con tomas: cada toma usa un pool de EVs y cada sesion queda gobernada por `electric_vehicle_estimated_soc_arrival` y `electric_vehicle_required_soc_departure`.

## Evidencia

- Manifest JSON: `D:\MADRLCitytleranflexresdr\outputs\dataset_audit\dataset_evaluation.json`
- Compueras previas: `outputs/dataset_audit/csv_integrity_manifest.json` y `outputs/dataset_audit/training_dataset_ready_manifest.json`.
