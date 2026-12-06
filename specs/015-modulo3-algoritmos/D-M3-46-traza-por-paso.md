# Borrador D-18.6 (SPEC-018, provisional): traza por paso de la evaluación congelada y figuras 6 a 10 del tutorial

- **Estado:** borrador del responsable WP-TRACE para que el coordinador lo integre en SPEC-015 y en el registro de trazabilidad. Este borrador no edita `governance/decision_traceability.yaml` ni `specs/018-campana-factura-v22/`.
- **Origen:** decisión del propietario del 2026-12-04. Antes de la campaña `factura_v22`, la evaluación congelada debe guardar la traza por paso, y el tutorial debe incorporar las figuras y los textos que le faltan respecto al tutorial oficial de CityLearn v2.6.0b2.
- **Identificador en el código y en las pruebas:** `SPEC-018 D-18.6`.

## 1. Decisión

1. `run_frozen_episode` (`uc3m/adapters/citylearn/policy_inference.py`) graba por defecto la traza por paso (`record_step_trace=True`) y la devuelve en `FrozenRun.step_trace`.
   - El registro solo lee el entorno: llama a `CityLearnDecPOMDPEnv.applied_actions(agent)`, lee la acción pedida y la enviada y lee las series de CityLearn al final del episodio.
   - **Acción pedida:** la de una referencia (RBC, sin control) es su propia acción, que guarda en `last_requested_actions`; la de una política nativa es `CityLearnV3BackendAdapter._last_requested_actions`.
   - **Acción enviada:** `CityLearnV3BackendAdapter._last_sent_actions` (interfaz de WP-ALG, SPEC-015 D-M3-42), lo que recibe `CityLearnDecPOMDPEnv.step`. El registrador nunca recalcula la rejilla; si el adaptador no la guarda, se detiene con un error (auditoría M4).
   - Con `record_step_trace=False` el episodio es idéntico y no hay traza.
   - **Las referencias actúan en las unidades del canal (auditoría C1).** `RbcPolicy` y `NoStorageReferencePolicy` envían sus acciones con `adapter.step_env_units` (WP-ALG): límites del canal y rejilla, sin el reescalado a′ = low + (a + 1)/2·(high − low) de `step_continuous` (D-M3-33(1)), que es solo para la salida en [−1, 1] de HAPPO y MATD3. Con `step_continuous`, el aire acondicionado facturado quedaba en ≥ 50 % y una toma de moto con acción 0 cargaba al 50 %. Sin `step_env_units` la referencia se detiene con un error.
2. **Solo guardan la traza las etapas de `evaluation.step_trace_stages`.** Decisión del coordinador del 2026-12-04, por tamaño: la clave está en la configuración de la campaña (`configs/experiments/iquitos.yaml`) y vale por defecto `[confirm, sensitivity]` mientras no exista (`DEFAULT_STEP_TRACE_STAGES`).
   - **Configuración congelada (auditoría L-2):** la lista se lee de la configuración que la campaña congeló al prepararse, el archivo de `inputs.config` de `campaign_manifest.json`, y se exige su sha256 (`step_trace.campaign_trace_stages`). Si el archivo cambió después, `PermissionError` antes de correr ningún episodio. Solo si el manifiesto no registra la configuración (campaña anterior o fixture) se usa la del repositorio, y la fuente queda declarada (`repository_fallback:iquitos.yaml`). `evaluation_manifest.json` registra `step_trace_stages: {stages, source}`.
   - **Validación (auditorías A1 y L-1):** una lista explícita debe ser no vacía, sin repetidos y solo con etapas de la campaña (las claves de su `stages`, que a su vez deben ser de `uc3m.domain.campaigns.STAGES`); si no, `ValueError` antes de correr ningún episodio (`validate_trace_stages(..., campaign_stages=...)`). Un nombre mal escrito nunca apaga la traza en silencio.
   - **Sección vacía (auditoría L-1):** `evaluation` ausente, `evaluation: {}`, `evaluation:` (nulo) o sin `step_trace_stages` valen lo mismo en todos los lectores (`resolve_trace_stages`): el valor por defecto restringido a las etapas de la campaña. El cargador `load_campaign_config` (WP-BACK) debe llamar a `resolve_trace_stages` con `campaign_stages`; hasta entonces `evaluation: {}` sigue fallando allí.
   - Son las evaluaciones que alimentan las figuras finales de `test_2025` y `validation_2024`.
   - La etapa del intento es `resolved['stage']`. `evaluate_frozen(..., step_trace_stages=None)` lee la configuración congelada, o usa la lista que se le pase (validada contra las etapas del manifiesto).
   - **Etapa incluida**, o intento sin etapa o con una etapa que la campaña no conoce (cierre seguro, `stage_keeps_trace`): `run_frozen_episode(record_step_trace=True)` y se aplican las reglas del punto 3.
   - **Etapa no incluida** (`pilot`, `hpo_screen`, `hpo`): `run_frozen_episode(record_step_trace=False)`. No se escribe ninguna traza y `evaluation_manifest.json` registra `"step_traces": "not_recorded_for_stage"` (`NOT_RECORDED`). Los KPI son idénticos byte a byte.
   - Leer una traza de esa evaluación da `StepTraceMissing` ("its stage does not keep the step trace").
3. En las etapas incluidas, `evaluate_frozen` (`uc3m/application/evaluation/frozen_evaluation.py`) guarda la traza de los tres candidatos del mismo episodio: el control (HAPPO, MATD3 o MAAC), la RBC y la referencia sin control `no_storage_reference`.
   - **Partición completa:** la traza de los tres es obligatoria. Si falta alguna, `RuntimeError('... no step trace ...')` antes de calcular cualquier KPI o escribir ningún archivo.
   - **Diagnóstico corto:** guarda las trazas si los tres runs las traen. Si solo las traen algunos, la evaluación se rechaza.
   - Cada traza debe cubrir los pasos y los edificios evaluados, y los nombres de los candidatos deben ser distintos.
4. La traza nunca entra en un KPI: los KPI siguen saliendo de `PhysicalTrace` y de `kpi_contract`. Una prueba sobre un episodio real comprueba que `kpi_report.json` y `frozen_runs.json` son idénticos byte a byte con traza y sin ella.

## 2. Formato, ubicación y sha256

Cada candidato deja dos archivos en la carpeta de la evaluación:

- **Carpeta:** `<attempt_root>/evaluation/<split>/`, o `evaluation/diagnostics/<split>/steps_<n>/` para un diagnóstico corto.
- **`step_trace_<candidato>.npz`:** `numpy.savez_compressed`, con un array float32 de forma `(pasos,)` por columna. Los miembros se llaman `c00000`, `c00001`, … y el esquema les da nombre.
- **`step_trace_<candidato>.schema.json`:** UTF-8, sin NaN, con estas claves:
  - `step_trace_version` (3: añade `export_price` por edificio; la 2 añadió `ev_charger_state` y `ev_departure`), `decision`, `candidate`, `split`;
  - `start` (inicio ISO del split), `seconds_per_step`, `steps`, `dtype` y `buildings`;
  - `static` (metadatos de §4);
  - `quantities` (unidad y descripción de cada magnitud, declaradas una sola vez);
  - `columns`: una fila `{key, name, building, quantity, channel, unit}` por columna.

El candidato es `policy.name`: el algoritmo, `rbc` o `no_storage_reference`. Solo admite `[A-Za-z0-9][A-Za-z0-9_-]*` (`trace_file_name`).

`evaluation_manifest.json` conserva `schema_version` 2 y su campo `files` (`kpi_report.json` y `frozen_runs.json`). Añade `step_traces`, con una entrada por papel (`control`, `baseline`, `no_control`):

```json
{"candidate": "HAPPO", "file": "step_trace_HAPPO.npz", "sha256": "...", "schema_file": "step_trace_HAPPO.schema.json",
 "schema_sha256": "...", "steps": 8760, "columns": 1444, "bytes": 0}
```

La lectura se hace con `read_step_trace(folder, candidate, columns=None)` (`uc3m/application/evaluation/step_trace.py`):

- verifica el sha256 del esquema y del npz contra el manifiesto **antes** de cargarlos;
- carga con `allow_pickle=False`;
- comprueba el dtype float32 y la forma de cada columna;
- con `columns`, carga solo esas columnas (el npz es perezoso por miembro).

Errores claros:

- `StepTraceMissing` (subclase de `FileNotFoundError`): el manifiesto no registra la traza del candidato (evaluación anterior a D-18.6 o sin traza), o falta el archivo registrado.
- `StepTraceCorrupt` (subclase de `ValueError`): el sha256 del npz o del esquema difiere, el esquema no es de la versión o del candidato, falta una columna, un archivo no se puede leer, o el manifiesto no es JSON o su `step_traces` no es ni `not_recorded_for_stage` ni un objeto (auditoría hallazgo 11).
- `FileNotFoundError`: la carpeta no tiene `evaluation_manifest.json`.

`frozen_runs.json` no cambia: `_run_record` excluye `step_trace`.

## 3. Columnas y unidades

Nombre de columna: `<edificio>/<magnitud>`, `<edificio>/<magnitud>/<canal>` o `district/<magnitud>`. El vocabulario está cerrado (`BUILDING_QUANTITIES`, `CHANNEL_QUANTITIES` y `DISTRICT_QUANTITIES`). `build_step_trace` rechaza cualquier columna no declarada.

### Por edificio

| Magnitud | Unidad | Fuente en CityLearn |
|---|---|---|
| `net_power` | kW | `Building.net_electricity_consumption`, igual (en float32) a la de `PhysicalTrace` |
| `bess_soc` | 1 | `electrical_storage.soc` (fracción de la capacidad, al final del paso) |
| `non_shiftable_load` | kW | `Building.non_shiftable_load` |
| `pv_generation` | kW | `−Building.solar_generation` (CityLearn la da negativa; aquí ≥ 0) |
| `cooling_electricity` | kW | `Building.cooling_electricity_consumption` |
| `indoor_temperature` | degC | `Building.indoor_dry_bulb_temperature` |
| `cooling_set_point` | degC | `Building.indoor_dry_bulb_temperature_cooling_set_point` |
| `occupant_count` | people | `Building.occupant_count` |
| `peak_block` | 1 | columna `peak_block` de `bill_tariff_<edificio>.csv`, filas del episodio desde `episode_start_time_step` (que debe ser 0: la traza empieza en la primera hora del split). Un edificio sin `bill_tariff` es un error, nunca NaN (auditoría B1) |
| `price` | USD/kWh | `Building.pricing.electricity_pricing` |
| `export_price` | USD/kWh | `Building.electricity_export_pricing` (`citylearn.v3.export_tariff`, SPEC-016 D-V6-69 / SPEC-018 D-18.9): precio de exportación del paso. Sin `export_tariff` en el dataset (trial14) es el precio de compra (facturación neta). La misma serie entra en la traza de KPI (`_physical_trace`, unidad `USD/kWh`) y en el hash exógeno; `energy_cost` y `bill_cost` liquidan con ella la energía exportada |

### Por canal

| Magnitud | Canal | Unidad | Fuente |
|---|---|---|---|
| `ev_power` | toma | kW | `Charger.electricity_consumption` (G2V > 0, descarga < 0) |
| `ev_soc` | toma | 1 | `past_connected_evs[t].battery.soc[t]`; NaN sin VE conectado |
| `ev_required_soc_departure` | toma | 1 | `charger_simulation.electric_vehicle_required_soc_departure[t]` con VE conectado, leído como el KPI (`CityLearnKPIService._normalize_soc_target`: un valor en (1, 100] es un porcentaje); NaN sin VE o con un objetivo inválido |
| `ev_charger_state` | toma | state | `charger_simulation.electric_vehicle_charger_state[t]` (1: VE conectado) |
| `ev_departure` | toma | 1 | 1 en la salida de `ev_departure_success_rate` (`CityLearnKPIService._compute_ev_metrics`, `CityLearn/citylearn/internal/kpi.py`): estado 1 en t y distinto de 1 en t + 1, con VE conectado, objetivo válido y SOC finito, para t ≤ min(`time_step` final, len(estados) − 2, len(objetivos) − 1, len(`past_connected_evs`) − 1, pasos − 1) (auditoría M2) |
| `action_requested` | nombre de acción | action | lo pedido en las unidades del espacio de acción de CityLearn, antes de la rejilla D-M3-7: la salida de la política llevada a los límites del canal (`_last_requested_actions`) o la acción de la referencia tal como la pidió (`last_requested_actions`) |
| `action_sent` | nombre de acción | action | `adapter._last_sent_actions`: lo que recibe `CityLearnDecPOMDPEnv.step`, tras los límites y la rejilla si `action_grid_round` (HAPPO y MATD3) |
| `action_applied` | nombre de acción | 1 | `CityLearnDecPOMDPEnv.applied_actions(agent)`: fracción de la potencia del equipo en [−1, 1] tras los límites de SOC, toma, potencia nominal y termostato; NaN si el equipo no tiene escala |
| `reward_term` | término | reward | `decompose_citylearn_v3_breakdown` del paso (`axis_contributions` y `service_terms`), conciliado con la recompensa devuelta por `_RewardTermLedger` (tolerancia 1e-12) |

### Distrito

| Magnitud | Unidad | Fuente |
|---|---|---|
| `carbon_intensity` | kgCO2/kWh | `carbon_intensity` del primer edificio (`_physical_trace` ya exige que todos coincidan) |
| `outdoor_temperature` | degC | `weather.outdoor_dry_bulb_temperature` del primer edificio |

El orden de `action_applied` es el de `Building.active_actions`. El registrador exige que coincida con `action_names_by_agent` del adaptador, o se detiene con un error.

## 4. Metadatos estáticos (`static` del esquema)

- `chargers[edificio][toma]`:
  - `vehicle_class` (`moto`, `mototaxi` o `pickup`, de `hardware.vehicle_class` del schema) y `label` (`moto`, `mototaxi` o `camioneta`);
  - `max_charging_power_kw` y `max_discharging_power_kw`.
  - Una clase no declarada es un error.
- `action_names[edificio]` y `action_levels[edificio][acción]`: los 5 niveles de `adapter.action_grid.levels` (BESS −1, −0,25, 0, 0,25 y 1, D-V6-66).
- `bess[edificio]`: `capacity_kwh`, `nominal_power_kw`, `efficiency` e `initial_soc`.
- `reward_terms[edificio]`, `agents` y `action_grid` (`grid_rounding`, `discrete_action_mode`).

## 5. Tamaño: estimación por medir en la campaña (auditoría M3)

La misma cifra figura en `step_trace.py`, en el markdown de 8.6 y aquí: **estimación por medir**, con un mínimo de unos 5,4 GB y unos 7-9 GB con políticas que mueven el BESS. La base es la medida de unos 720 B por paso comprimido.

- **Columnas:** el dataset `iquitos_v6_trial14` (14 edificios, 140 tomas) da 1430 columnas por candidato en la versión 2 (medido en la prueba de 48 pasos; eran 1150 en la versión 1) y 1444 en la versión 3, que añade `export_price` por edificio (14 columnas, sin volver a medir el tamaño). En `iquitos_v6_trial15` (150 tomas y 178 canales de acción, Cap. 2 Tabla 2.A) el recuento es mayor y no se ha medido en local (el dueño reservó toda medición al piloto en Colab H100); cada traza lleva su lista de columnas en el manifiesto, así que la lectura no depende de este recuento:
  - 11 × 14 = 154 por edificio en la versión 3 (10 × 14 = 140 en la 2);
  - 5 × 140 = 700 de VE (potencia, estado de la toma, SOC, SOC requerido y marca de salida);
  - 3 × (2 × 14 + 140) = 504 de acciones;
  - 6 × 14 = 84 de términos de recompensa;
  - 2 de distrito.
- **Sin comprimir:** 8760 × 1430 × 4 B = 50,1 MB por candidato y 150,3 MB por evaluación (3 candidatos) en la versión 2; 8760 × 1444 × 4 B = 50,6 MB y 151,8 MB en la 3.
- **Comprimido:** se midió en un episodio real sin control (`train_2023`, E1, semilla 901) de 168 y de 720 pasos. Con la versión 1 (1150 columnas) el npz ocupa 370 834 B y 768 077 B, es decir, unos 720 B por paso más 0,25 MB fijos. Para 8760 pasos son unos **6,6 MB por candidato**, unos 20 MB por evaluación sin contar los esquemas. La versión 2 añade 2 columnas por toma (280), casi constantes, que no se volvieron a medir en 8760 pasos. En episodios cortos el npz puede ocupar más que los datos sin comprimir (la prueba de 48 pasos da 325 258 B frente a 274 560 B), por la cabecera zip de cada una de las 1430 columnas. Las trazas de políticas que mueven el BESS y las tomas cada hora comprimen peor; queda por medir en la primera evaluación real.
- **Campaña completa:**
  - Guardando la traza en todas las etapas, serían unas 378 evaluaciones (pilot 3, hpo_screen 24, hpo 81, confirm 108 × 2 particiones y sensitivity 54), unos 7,5 GB en Drive.
  - **Regla vigente** (decisión del coordinador del 2026-12-04, D-18.6): solo `confirm` y `sensitivity`, unas 270 evaluaciones (confirm 108 × 2 particiones y sensitivity 54). Dan **al menos unos 5,4 GB** con los unos 20 MB por evaluación medidos arriba, y **unos 7-9 GB** si las políticas comprimen entre un 30 y un 65 % peor que la referencia sin control.
  - La cifra anterior del coordinador queda retirada: no corresponde a 270 evaluaciones con la compresión medida.
  - **Por qué no se guarda una sola copia de las referencias (auditoría M7).** La RBC y la referencia sin control solo dependen de (escenario, semilla, split), y cada algoritmo evaluado con esa semilla las repite (unos 13 MB de los 20 MB de cada evaluación). Guardarlas una vez por (escenario, semilla, split) no es seguro con el diseño actual, por cuatro razones:
    1. Cada evaluación se escribe en su carpeta temporal y se publica con un único `rename` atómico. Un archivo compartido quedaría fuera de esa garantía.
    2. Las evaluaciones de la misma semilla pueden correr a la vez en intentos distintos, y no hay un cerrojo común para decidir quién escribe la copia.
    3. Un manifiesto que apunta a un archivo de otro intento deja de ser autocontenido. Borrar o sincronizar con Drive un intento (D-M3-14, 1.5b) dejaría huérfanos a los demás.
    4. `npz` lleva marcas de tiempo del zip, así que dos copias iguales no tienen el mismo sha256 de archivo.
  - Por eso la deduplicación se hace al reducir. `figure_data` lee cada copia, comprueba que su contenido (columnas y metadatos, `_content_digest`) es idéntico al de la primera de esa semilla y la cuenta una sola vez (`reference_copies_checked`). Si dos copias difieren, da `StepTraceCorrupt`. `reference_gain_table` cuenta cada informe una vez por (algoritmo, escenario, split, semilla) y rechaza dos copias con ganancias distintas.

## 6. Figuras del tutorial (celdas 8.6 y 8.7) y qué muestra cada una

Las celdas 8.6 y 8.7 son nuevas. El kernel solo dibuja: todo el cálculo pasa por `project_call` de la celda 8.0, con el Python del proyecto en un subproceso:

- `op == 'step_traces'` llama a `campaign_figure_data`;
- `op == 'reference_gains'` llama a `reference_gain_table`;
- `op == 'reward_terms'` llama a `reward_term_episodes`.

Entradas:

- **Intentos:** los aceptados (`discover_attempts`) de `TRACE_STAGE` y `TRACE_SCENARIO` que tengan un `kpi_report.json` verificado de partición completa (`read_evaluation_report(..., require_full_split=True)`) y los tres candidatos en `step_traces`. Los demás se listan como faltantes.
- **Variante (auditoría M-3):** las variantes de `sensitivity` (`p050`, …) comparten escenario y semilla, y sus referencias tienen otra recompensa ponderada. `campaign_figure_data(..., candidate=...)` y `reward_term_episodes(..., candidate=...)` filtran por la variante del intento (`attempt_variant`, el segmento de `stage/algoritmo/escenario/variante/seed_N`). Si la etapa tiene varias variantes y no se pide ninguna, devuelven `variant_required` con la lista y no dibujan. `figure_data` rechaza entradas de dos variantes o el mismo algoritmo y semilla dos veces, y deduplica las referencias por (variante, papel, semilla). `reference_gain_table` admite la clave `variant` de cada informe. La celda 8.6/8.7 aún no pasa `candidate` (pendiente del responsable de los notebooks).
- **Por defecto:** `confirm`, `test_2025` y `E1`.
- **Etapa declarada:** la celda 8.6 imprime de qué etapa toma la traza y qué etapas la guardan; la 8.7, de qué etapa son su tabla y su panel.
- **Sin trazas:** si la etapa es una etapa conocida que no está en `step_trace_stages`, `campaign_figure_data` devuelve `stage_not_traced`. Si guarda la traza pero aún no se ha evaluado, devuelve `campaign_not_prepared`, o un estado `no_trace` con los intentos faltantes. Si una traza registrada no se puede leer, devuelve `trace_unreadable` con el error. En todos los casos la celda imprime "Sin traza por paso de …" y no dibuja nada.
- **Pasos horarios (auditoría B2):** `_step_trace` y `figure_data` exigen `seconds_per_step == 3600`; así la energía de un paso en kWh es su potencia media en kW.
- **Guardas (auditoría B9):** 8.6 y 8.7 se detienen si no se ejecutó la 2.1 (`MANIFEST_PATH`) o la 8.0 (`project_call`).

Reglas (`FIGURE_RULES`, impresas con las figuras):

| Figura | Qué muestra | Agregado entre semillas |
|---|---|---|
| 6 | SOC del BESS de los 14 edificios en la semana típica y en la de pico, para HAPPO, MATD3, MAAC, RBC y sin control | media entre semillas y banda mín.–máx.; las referencias, una vez por semilla (sus copias deben ser idénticas) |
| 7a | carga neta del distrito en la semana típica y en la de pico, con el bloque de punta sombreado (`peak_block` del primer edificio), y curva de duración de carga (carga ordenada de mayor a menor en todo el split) | media y banda; la curva de duración es la media de las curvas ordenadas de cada semilla |
| 7b | perfil diario medio de 24 h de la carga neta por edificio | media y banda de los perfiles de cada semilla |
| 8a | fracción de horas en cada uno de los 5 niveles por tipo de equipo (BESS, aire acondicionado, VE moto, VE mototaxi y VE camioneta) y algoritmo | conteos sumados sobre todas las semillas. Cada paso se asigna al nivel más cercano de `action_sent`; en las tomas de VE solo cuentan las horas con un vehículo conectado. Solo los 3 MADRL |
| 8b | `action_sent` en la semana de pico para los edificios representativos; cada clase de VE es la media de sus tomas **con un vehículo conectado**; una hora sin ninguno queda en blanco (auditoría B4) | la **semilla mediana**: la de energía neta del distrito mediana en el episodio (la mediana inferior con un número par) |
| 9 | SOC a la salida por clase, frente al SOC requerido mediano y con el porcentaje de salidas que lo cumplen (SOC ≥ requerido − 1e-6). Las salidas son las de `ev_departure_success_rate` (columna `ev_departure`): una conexión todavía abierta al final de un episodio truncado no es una salida. Energía G2V y de descarga (V2B + V2G) por edificio | salidas agrupadas de todas las semillas (percentiles 5, 25, 50, 75 y 95); la energía, como media entre semillas |
| 10a | T interior − consigna en las horas con `occupant_count > 0`, por edificio y candidato | horas agrupadas de todas las semillas (percentiles 5, 25, 50, 75 y 95) |
| 10b | temperatura interior y consigna en la semana cálida, para los edificios representativos; tabla `service_gate` de cada `kpi_report.json` | media y banda; la tabla va por informe |
| 8.7 | tabla `axis_gains_by_reference` (`rbc` y `no_storage_reference`) por algoritmo, escenario, variante, split y eje, y panel de `reward_terms_mean` por episodio de entrenamiento de `supervision.json` | media, mínimo y máximo entre las semillas con ganancia definida; `undefined` cuenta las indefinidas (auditoría B6). El panel usa solo `supervision.json` cuyo `learning_evidence.json` está verificado y registra los mismos pasos por episodio; un episodio repetido tras reanudar cuenta una vez, con su último registro (auditoría B5). Solo cuentan los episodios con `training_phase == 'train'` y `evaluation == false` (D-M3-34, D-M3-37); el calentamiento, las evaluaciones internas, los `mixed` y los no etiquetados se excluyen y se cuentan en `excluded_episodes`; el eje es el ordinal del episodio de entrenamiento. Si `learning_evidence.json` trae `supervision_sha256`, se exige ese sha256 (`sha256_verified`); si no, el intento queda `not_verified_no_sha256` en `supervision_integrity` (auditoría M-4) |

**Semanas.** Son semanas de calendario completas, de lunes 00:00 a domingo 23:00, dentro del split.

- **Típica:** la de carga media del distrito sin control (media de las semillas) más cercana a la mediana de las medias semanales.
- **De pico:** la que contiene la hora de mayor carga sin control.
- **Cálida:** la de mayor temperatura exterior media.
- Si no hay ninguna semana completa (diagnóstico corto), se usa toda la traza y se marca `partial`.

**Edificios representativos.** Los de mayor, mediana y menor capacidad de BESS del schema.

## 7. Tutorial oficial de CityLearn v2.6.0b2: qué se toma y qué no

Referencias:

- `https://raw.githubusercontent.com/citylearn-project/CityLearn/v2.6.0b2/examples/tutorial.ipynb`, celdas 33-50 (vista previa de datos), 64-79 (KPI y funciones de figuras) y 132-148 (acciones y recompensas).
- `examples/rl_training.ipynb` de `master` en el mismo repositorio.

| Del tutorial oficial | En este tutorial |
|---|---|
| Vista previa del CSV de un edificio y su `describe()` (celdas 33-38) | **Se toma.** Celda 3.2: carga no desplazable y `solar_generation` (W/kW, sin convertir) de un edificio, y `describe()` de cada edificio, sobre los CSV reales de `splits/train_2023` de `DATASET_ROOT` |
| Vista previa del clima (39-44) | **Se toma.** Celda 3.2: temperatura, humedad e irradiancias difusa y directa de `weather.csv` (los pronósticos no se dibujan) |
| Precio (45-46) | **Se adapta.** Se dibuja la tarifa por bloque de la factura (`bill_tariff`: energía y cargo de demanda, con el bloque de punta sombreado), que es la que mide el KPI de costo, no el precio TOU del ejemplo |
| Intensidad de carbono (47-50) | **Se toma.** Celda 3.2 |
| — | **Se añade.** Disponibilidad de VE por clase (no existe en el oficial) |
| KPI de `env.evaluate()` y sus figuras (64-73) | **No se toman.** Los KPI salen del contrato `kpi_contract` sobre la traza física (sección 8.A, con fórmulas); `env.evaluate()` no es entrada |
| `plot_building_load_profiles` / `plot_district_load_profiles` (74-77) | **Se adaptan.** Figuras 7a y 7b, con RBC y sin control como referencias, media y banda entre semillas, bloque de punta, curva de duración y perfil diario |
| `plot_battery_soc_profiles` (78-79) | **Se adapta.** Figura 6, en dos semanas elegidas con regla declarada en vez del episodio entero |
| `plot_actions` (132, 143-144) | **Se adapta.** Figuras 8a (niveles de la rejilla D-M3-7) y 8b (semana de pico, semilla mediana) |
| Recompensa personalizada (135-139) | **No se toma.** La fórmula de la recompensa va en la sección 5, con el perfil `thesis_indicators_v8` |
| `plot_rewards` por episodio (145-148) y curvas de `rl_training.ipynb` | **Se adaptan.** La figura 5 (8.2) ya existía; el panel por término de 8.7 añade la descomposición de `supervision.json` |
| Q-learning tabular, SAC de un solo agente y entrenamiento dentro del notebook | **No se toman.** Se entrena solo con la CLI de campaña y los 3 MADRL (HAPPO, MATD3 y MAAC) |

## 8. Textos añadidos al tutorial

- **0.A:** glosario (Dec-POMDP, CTDE, BESS, G2V/V2G/V2B, SOC, bloque de punta, IQM y Holm, con las definiciones de `fresh_analysis.iqm` y `fresh_analysis.holm`) y la nota "CityLearn v3 no es CityLearn 3.x": capa propia sobre el fork `2.6.0b2`. Las camionetas hacen V2B y V2G con exportación (D-18.4, que sustituye a D-V6-45); la sección 4 y la celda 4.2 dicen lo mismo (auditoría M5).
- **1.4 (D-18.11):** sin copias de `same_executable` ni `restart_runtime`; exige la 1.3 y se detiene con un mensaje claro si falta. La prueba de duplicados recorre todas las definiciones anidadas y el código de las cadenas que se ejecutan en subproceso en los 4 notebooks.
- **8.A:** las fórmulas LaTeX de los 5 KPI primarios, tomadas de `kpi_contract._quantity` y `bill_cost.bill_components`, y la ganancia orientada `oriented_gain`, con el denominador controlable de la factura (m16).
  - La ganancia por eje es la media de los primarios de `axes`.
  - Los 26 KPI comparables (12/5/9) usan `gain_source`.
  - Incluye por qué la evaluación es determinista y está congelada, y la frase "La recompensa es la señal de aprendizaje; los KPI juzgan el episodio".
  - **Factura (auditoría M6):** separa importación $P^{+}$ a la tarifa de energía y exportación $P^{-}$ abonada a $p^{\mathrm{exp}}_t$, el precio de exportación de D-18.9 (0,3335 S/kWh, componente de generación). WP-ENV aún no publicó el nombre del campo; un comentario de la celda indica que el código se alinea en la integración y el coordinador lo verifica contra `bill_cost`.
- **3.1, 3.2, 4.1 y 4.2:** usan `DATASET_ROOT` (celda 2.1 o el `dataset_root` de la configuración), sin ningún trial fijo en el código. La 4.2 añade la eficiencia y el SOC inicial del BESS, y la potencia nominal y las máximas de carga y descarga de cada toma (`SOCKET_POWER`, tomada de los atributos del schema).

## 9. Pruebas que lo implementan

- `tests/fresh_training/test_step_trace_rbc_units.py` (auditoría C1): 48 pasos reales de la RBC y de la referencia sin control sin ningún sustituto del adaptador. En cada paso, la acción de aire que llega a `_step` es `as_billed_cooling_action` y todo canal llega como lo pidió la referencia (dentro de sus límites). Una mutación que envía las referencias por `step_continuous` la hace fallar (aire 0 → 0,5, moto 0,8 → 0,9).
- `tests/fresh_training/test_step_trace.py`: episodios reales de 48 pasos de `train_2023` (E1, semillas 901 y 902) de la RBC como control, la RBC y la referencia sin control, a través de `evaluate_frozen`, sin entrenar. Comprueba:
  - KPI idénticos con traza y sin ella: la misma evaluación como intento de `confirm` escribe la traza y como intento de `hpo` no la escribe y registra `not_recorded_for_stage`;
  - `step_trace_stages` sale de la configuración o del valor por defecto y vale `confirm, sensitivity`; una lista vacía, un nombre desconocido o repetido es un error antes de correr; un intento sin etapa o con una etapa desconocida exige la traza;
  - la acción pedida de las referencias es la de la RBC y la enviada es `_last_sent_actions`, sin reescalar;
  - las salidas de la traza son exactamente las del KPI en los episodios reales (`departures_total` y `departures_met` de `CityLearnKPIService`), y en casos de conexiones seguidas, episodio truncado y objetivo en porcentaje;
  - `peak_block` con desfase y sin `bill_tariff`, pasos no horarios, y que la recompensa sin control del piloto y la comparación de líneas base no graban la traza (B7);
  - esquema y sha256;
  - todas las magnitudes por edificio;
  - igualdad con `PhysicalTrace`;
  - SOC dentro de [0, 1];
  - motos y mototaxis sin descarga;
  - BESS sin despacho en la referencia sin control;
  - suma de los términos de recompensa igual a los totales del ledger;
  - el tamaño registrado en el manifiesto y la misma estimación en el módulo, el tutorial y este borrador;
  - errores por traza ausente o alterada;
  - rechazo de una evaluación completa sin traza;
  - nombres seguros.
- `tests/fresh_training/test_step_trace_figures.py`: las reducciones recalculadas desde dos semillas reales (media, banda mín.–máx., semilla mediana), la máscara de VE de la figura 8b, las referencias contadas una vez por semilla y el rechazo de copias distintas, los pasos no horarios, las ganancias indefinidas y repetidas, la verificación de `supervision.json` y la celda 8.6 dibujando las 9 figuras con todos los ejes rotulados.
- `tests/fresh_training/test_step_trace_campaign.py` (auditoría de 2026-12-04, M-3, M-4, L-1 y L-2): dos variantes de `sensitivity` con la misma semilla y referencias con otra recompensa (`variant_required`, figura por variante, rechazo de mezclas y de semillas repetidas); panel de recompensa solo con episodios de entrenamiento, por variante, con sha256 verificado, no verificado y alterado; validación contra las etapas de la campaña y sección vacía; etapas leídas de la configuración congelada, respaldo declarado y rechazo de una configuración cambiada antes de correr.
- `tests/fresh_training/test_tutorial_notebooks.py` (pruebas nuevas): 8.6 y 8.7 sin campaña evaluada dicen "sin traza" y no dibujan; fórmulas y conteos de 8.A; glosario y nota de versión; 3.2 sobre el dataset configurado; BESS y tomas en 4.2.

## 10. Límites conocidos

- La traza de una política nativa (HAPPO, MATD3 o MAAC) no se probó con un modelo entrenado: la regla del propietario prohíbe entrenar aquí. El registro es el mismo para todos los candidatos (`policy.adapter`), pero falta una prueba con un intento verificado de la campaña.
- `action_applied` depende de `CityLearnDecPOMDPEnv.applied_actions` (WP-ENV, sin commit). Si falta, la evaluación se detiene con un error.
- `step_env_units` y `_last_sent_actions` son de WP-ALG (SPEC-015 D-M3-42), presentes en el árbol de trabajo de `CityLearn/` sin commit. Las pruebas ya no instalan ningún sustituto: fallan si la interfaz falta.
- `supervision_sha256` en `learning_evidence.json` lo escribe `native_entrypoint.py` (WP-BACK), aún no aplicado: hasta entonces todo panel de 8.7 sale `not_verified_no_sha256`.
- Las celdas 8.6 y 8.7 no pasan todavía `candidate` ni la variante de cada informe a `reference_gain_table`; con `TRACE_STAGE = 'sensitivity'` y varias variantes, 8.6 dice `variant_required` y no dibuja.
- El tamaño de la traza de una política que mueve el BESS no está medido (§5).
- El término de exportación de la fórmula de 8.A espera el nombre del campo de WP-ENV (D-18.9). La traza ya lleva `export_price` (versión 3) y la celda 8.A del tutorial ya describe ese término (revisión de la auditoría independiente del 2026-12-05).
