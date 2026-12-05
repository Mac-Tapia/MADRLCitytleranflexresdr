# tools/dataset/ — creación del dataset CityLearn Iquitos

Carpeta **única** para generación, sincronización DER, auditoría y gate
del dataset `citylearn_iquitos_2023_2025`. No mezclar aquí scripts de
tesis, KPIs Drive, Colab ni entrenamiento.

## Campaña actual

El constructor de campañas es `build_fresh_campaign_dataset.py`; su destino
gestionado está bajo `data/campaigns/`. El contrato y las autorizaciones se
describen en [el runbook](../../docs/architecture/runbook.md). La construcción
no habilita por sí sola el entrenamiento ni la aceptación científica.

El constructor v6 vigente (`--dataset-version v6 --bess-design-rule`, `iquitos_v6_trial15`) aplica, entre otras,
estas decisiones de SPEC-016 (2026-12-04):

- FV por techo: los módulos pvlib SAPM que caben en `Area_Techada_m2 × 0,63`, sin cota de carga; el LP de
  MicroGrids queda solo como auditoría (`pv_kwp_lp`) (D-V6-73).
- Exportación liquidada con la serie `electricity_export_pricing` de `pricing_<k>.csv` (`export_tariff`) (D-V6-69).
- Referencia sin control con la carga inmediata de los VE, igual a la simulación (D-V6-70).
- Cola FIFO: cada VE pasa al menos una hora fuera entre dos sesiones, en cualquier enchufe (D-V6-72).
- Cotas térmicas del 5R1C con fuente en `thermal_envelope_bounds.yaml` (apertura 0–0,32); los edificios en una
  cota no física se declaran en `thermal_bound_decisions.yaml` (D-V6-65, P-V6-26).
- Edificios `Building_0`…`Building_13` en el orden del inventario, cada uno con `original_id` (`B02`…`B17`);
  `audit/building_id_map.json` (sha256 en `dataset_build_manifest.json`) y `building_ids.py`, que da el nombre a
  partir del ID original (`dataset_name`). Las fuentes y las auditorías por número usan el ID original (D-V6-74).

Las 15 compuertas de `dataset_acceptance.json` en v6: `hourly_balance`, `citylearn_balance`, `microgrids_optimal`,
`tariff_history_complete`, `tariff_crosscheck`, `csv_integrity`, `bess_verified`, `v3_operational`,
`pv_roof_sized`, `ev_fleet_written`, `peak_contrast`, `indoor_temperature_in_range`, `thermal_bounds_decided`,
`every_building_g2v_and_v2g` y `bess_rule_shaves_peak`. `dataset_verified` exige todas.

## Tarifas oficiales (módulo 1, SPEC-013)

`ingest_osinergmin_pba.py` descarga los PDF de tarifas en barra de Osinergmin y los
contrasta con los pliegos. Escribe solo en `data/tariffs/osinergmin/`. Salida: 0
correcto, 2 fuente rechazada, 3 fallos de contraste.

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\ingest_osinergmin_pba.py
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\ingest_osinergmin_pba.py --offline
```

`build_bill_tariffs.py` genera, sin red, `data/tariffs/osinergmin/bill_tariffs.csv`: energía,
potencia y cargo fijo por edificio y mes (`BUILDINGS × YEARS × 12`: 14 × 36 = 504 desde SPEC-016 D-V6-62), con
las reglas del constructor; la columna `building` es el ID original del inventario. La evaluación calcula la
factura con esa tabla, no con el precio aplanado del simulador. El archivo versionado se conserva sin regenerar
(decisión del 2026-12-04): tiene 612 filas, edificios 1 a 17, anteriores a D-V6-62; es un superconjunto con los
mismos valores para los 14 edificios vigentes, se consulta por número de inventario y las filas de los 3 retirados
(B01, B06, B11) no se usan.

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\build_bill_tariffs.py
```

## Orquestador heredado

La orden siguiente modifica `CityLearn/`, una dependencia protegida. Su uso
requiere autorización expresa del usuario para esos archivos en la sesión;
no es la entrada predeterminada de la campaña actual.

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\orchestrate_citylearn_dataset.py `
  --dataset-dir CityLearn\data\datasets\citylearn_iquitos_2023_2025
```

Gate final (también lo ejecuta el orquestador):

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\check_training_dataset_ready.py `
  --manifest-out data\dataset_audit\training_dataset_ready_manifest.json
```

Integridad del workflow (fuera de esta carpeta):

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\ops\verify_workflow_integrity.py `
  --manifest-out data\dataset_audit\workflow_integrity_manifest.json
```

## Orden del pipeline (orchestrate)

1. `generate_iquitos_dataset.py` — base (edificios, weather, pricing, carbon, schema)
2. `distill_building_loads.py` — cargas reales + costos desde `buildingcsv`
3. `fix_solar_pvlib.py` — PV pvlib/TMY
4. `dimension_ev_chargers.py` — cargadores EV
5. `sync_controlled_machines.py` — Washing_Machine_X
6. `fix_schema_cooling.py` — safety_factor cooling
7. `size_bess_optimal.py --write` — BESS
8. `audit_der_sizing.py` / `audit_training_dataset_provenance.py`
9. `clean_dataset_orphans.py` / `audit_citylearn_csv_integrity.py`
10. `evaluate_dataset.py` / `deep_dataset_analysis.py`
11. `check_training_dataset_ready.py` — gate pre-MADRL

## Soporte y reportes auxiliares (no etapas del orquestador)

| Script | Rol |
|--------|-----|
| `buildingcsv_inputs.py` | Biblioteca de inventario/mediciones (importada por varios) |
| `generate_b01_billing.py` | Genera `buildingcsv/B_01.csv` desde Excel |
| `verify_solar.py` | Verificación read-only PV |
| `verify_ev_sessions.py` | Diagnóstico sesiones EV |
| `evaluate_iquitos_citylearn_v3_dataset.py` | Informe formal Mode3/V2G → MD/JSON |

Documentación auxiliar: `dataset_docs/`.

Stubs históricos (`calibrate_buildings.py`, `diagnostico_dataset.py`, etc.) fueron
**eliminados** en auditoría 2026-07-29; usar solo los scripts listados arriba.
Ver `docs/AUDITORIA_TOOLS_2026-07-29.md`.
