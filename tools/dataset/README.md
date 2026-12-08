# tools/dataset/ — creación del dataset CityLearn Iquitos

Carpeta **única** para generación, sincronización DER, auditoría y gate
del dataset de cada campaña (`data/campaigns/<dataset>`, hoy `iquitos_v6_trial29`). No mezclar aquí scripts de
tesis, KPIs Drive, Colab ni entrenamiento.

## Campaña actual

El constructor de campañas es `build_fresh_campaign_dataset.py`; su destino
gestionado está bajo `data/campaigns/`. El contrato y las autorizaciones se
describen en [el runbook](../../docs/architecture/runbook.md). La construcción
no habilita por sí sola el entrenamiento ni la aceptación científica.

El constructor v6 vigente (`--dataset-version v6`; la orden completa está en el runbook) construyó
`iquitos_v6_trial29` el 2026-12-08 desde el commit `4783ac03` (hash `70fb7806…`). Aplica, entre otras, estas decisiones de SPEC-016:

- FV por techo: los módulos pvlib SAPM que caben en `Area_Techada_m2 × 0,63`, sin cota de carga; el LP de
  MicroGrids queda solo como auditoría (`pv_kwp_lp`) (D-V6-73).
- Exportación liquidada con la serie `electricity_export_pricing` de `pricing_<k>.csv` (`export_tariff`) (D-V6-69).
- Referencia sin control con la carga inmediata de los VE, igual a la simulación (D-V6-70).
- Cola FIFO: cada VE pasa al menos una hora fuera entre dos sesiones, en cualquier enchufe (D-V6-72).
- Cotas térmicas del 5R1C con fuente en `thermal_envelope_bounds.yaml` (apertura 0–0,32); los edificios en una
  cota no física se declaran en `thermal_bound_decisions.yaml` (D-V6-65, P-V6-26).
- Edificios `Building_0`…`Building_13` en el orden del inventario, cada uno con `original_id` (`Building_0`…`Building_13`);
  `audit/building_id_map.json` (sha256 en `dataset_build_manifest.json`) y `building_ids.py`, que da el nombre a
  partir del ID original (`dataset_name`). Las fuentes y las auditorías por número usan el ID original (D-V6-74).
- FV por techo con las pérdidas de sistema de PVWatts v5 (D-V6-119); acciones solo sobre los equipos que existen,
  verificadas por el simulador v3 en `v3_device_check.json` (D-V6-120).
- Exportación de FV, BESS y V2G al precio en barra efectivo de Electro Oriente MT de la hoja Osinergmin vigente
  de cada mes, con tope en el precio de compra de energía de la hora (`export_credit`, D-V6-121); capex FV
  0,7025 USD/Wp (D-V6-122); diésel B5 con su 5 % biogénico (D-V6-123).
- Al terminar, regenera `docs/tesis.docx` y `docs/articulo.docx` si su origen cambió (D-V6-124).

Las 21 compuertas de `dataset_acceptance.json` en trial29: `hourly_balance`, `citylearn_balance`,
`microgrids_optimal`, `tariff_history_complete`, `tariff_crosscheck`, `csv_integrity`, `bess_verified`,
`v3_operational`, `pv_roof_sized`, `ev_fleet_written`, `ev_pilot_minimum`, `ev_sockets_within_charging_points`,
`ev_every_class_has_a_socket`, `ev_online_queue_written`, `ev_direct_co2_factors`, `peak_contrast`,
`indoor_temperature_in_range`, `thermal_bounds_decided`, `schedule_reproduces_bill`, `every_building_g2v_and_v2g`
y `bess_shaves_peak`. `dataset_verified` exige todas.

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
factura con esa tabla, no con el precio aplanado del simulador. Se regenera desde las fuentes crudas del dataset
vigente (`iquitos_v6_trial29`) con las filas de los 14 edificios del sitio.

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\dataset\build_bill_tariffs.py
```

## Cadena v2 retirada (D-V6-117, 2026-12-06)

La cadena heredada del dataset del paquete CityLearn (retirado) se borró del árbol por decisión del dueño; los archivos siguen en el historial de git:
`orchestrate_citylearn_dataset.py`, `generate_iquitos_dataset.py`, `sync_controlled_machines.py`,
`audit_der_sizing.py`, `audit_training_dataset_provenance.py`, `evaluate_dataset.py`,
`deep_dataset_analysis.py`, `check_training_dataset_ready.py` (y su shim `tools/check_training_dataset_ready.py`)
y `verify_solar.py`. El constructor vigente es `build_fresh_campaign_dataset.py`, con el esqueleto del schema en
`build_v6_parts.py`. El 2026-12-06 se borraron también `dimension_ev_chargers.py`, `size_bess_optimal.py`, `fix_schema_cooling.py` (reactivaba el autosize del aire acondicionado sobre la potencia destilada, FR-016.3), `verify_ev_sessions.py` y `evaluate_iquitos_citylearn_v3_dataset.py` (SPEC-016 D-V6-117); `fix_solar_pvlib.py` queda solo con la cadena pvlib SAPM que usa el constructor.

Integridad del workflow (fuera de esta carpeta):

```powershell
.venv39-citylearn-v3\Scripts\python.exe -B tools\ops\verify_workflow_integrity.py
```

## Soporte y reportes auxiliares (no etapas del orquestador)

| Script | Rol |
|--------|-----|
| `buildingcsv_inputs.py` | Biblioteca de inventario/mediciones (importada por varios) |

Stubs históricos (`calibrate_buildings.py`, `diagnostico_dataset.py`, etc.) fueron
**eliminados** en la auditoría del 2026-07-29 (su informe ya no está en el árbol; queda en el historial de git);
usar solo los scripts listados arriba.
