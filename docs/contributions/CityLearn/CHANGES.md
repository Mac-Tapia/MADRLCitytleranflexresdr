# Contribuciones locales a CityLearn

## 2026-12-17 — Servicio mínimo bajo cualquier política (SPEC-016 D-V6-140)

- **Hallazgo.** En `factura_v30` los 48 intentos evaluados del cribado daban peor confort y peor servicio a los VE que no controlar, y sus cadenas se detuvieron al entrar en la HPO.
- **Cambio.** Nuevo `citylearn/v3/service_guard.py`; `citylearn/v3/thermal.py` (`comfort_cooling_kwh`), `citylearn/internal/building_ops.py` (se aplica antes del flujo de despacho), `citylearn/v3/ev_queue.py` (`waiting_for`) y `citylearn/internal/loading.py` (activo donde el esquema declara `dispatch_rule`; `service_guard: false` lo apaga).
- **Pruebas:** `tests/test_service_guard_20261217.py` (fork) y `tests/fresh_training/test_service_guard_year_20261217.py` (padre). Las pruebas de la física del flujo (`test_dispatch_v2g_peak_20261215.py`, `test_wp_env_audit_20261204.py`) declaran el resguardo apagado.

## 2026-12-15 — Defectos latentes de las interfaces de acción y la caché, cerrados (SPEC-015 D-M3-72)

- **Decisión.** Propietario, 2026-12-15 («nada debe quedar abierto»; opción «Corregir en el repo ahora»): los hallazgos menores M-1 a M-4 de la revisión del módulo 3 (2026-11-06) se corrigen. No los alcanza `factura_v30` (HAPPO con 1 hilo, MAAC en `grid`) y llegan después de su ZIP `42f43589`, que no cambia.
- **Cambio.** `scripts/citylearn_v3_training_common.py`: `open_action_map_adapter` y `probe_continuous_action_map` cierran el adaptador de sondeo (M-1); la caché de CSV se escribe en un temporal propio y se mueve con `os.replace` (M-1); `discrete_action_map` declara `local_index` (M-2); un modo discreto que deja a un agente sin acciones de su propio equipo se rechaza (M-3); `discrete_to_continuous` rechaza un índice fuera de las filas válidas del agente (M-4). `scripts/train_citylearn_v3_happo.py` lee el mapa y la descripción del crítico y libera el sondeo antes de entrenar.
- **Pruebas:** `tests/fresh_training/test_latent_action_defects.py` (repositorio principal); cada caso falló antes de la corrección.

## 2026-12-15 — Campaña `factura_v30`: V2G en punta, piso de salida, salud de batería (SPEC-016 D-V6-133 a D-V6-138)

- **Decisión.** Propietario, 2026-12-15: de día la camioneta descarga solo por V2B; en el bloque punta 18-23 h puede exportar (V2G) sin bajar de la energía de su próximo viaje (D-V6-133, D-V6-134); la exportación no se penaliza y el punto de conexión limita solo la importación (D-V6-135); KPI de salud de batería del BESS y de los VE (D-V6-137); profundidad de descarga del BESS 0,8 de la ficha PowerPlus LiFe (D-V6-138).
- **Cambio.** `citylearn/v3/dispatch.py` (regla `pv_first_bess_balance_v2b_peak_v2g` y hora punta), `citylearn/internal/building_ops.py` y `ev_queue.py` (piso por toma 1 − DoD + próximo viaje), `citylearn/v3/reward.py` (`dso_excess` = máx(0, P − L_imp), sin término de exportación), `citylearn/dec_pomdp.py` (solo `grid_import_headroom`), `citylearn/v3/kpi.py`, `citylearn/madrl_kpis.py` y `citylearn/v3/objectives.py` (seis KPI de salud), `data/misc/battery_choices.yaml` (DoD 0,8, con el enlace de la ficha). El constructor del dataset arranca cada BESS en su piso 1 − DoD y su compuerta rechaza un SOC inicial por debajo (auditoría del 2026-12-15).
- **Pruebas:** `tests/test_dispatch_v2g_peak_20261215.py`, `tests/test_wp_env_d_v6_103_20261205.py`, `tests/test_ev_type_codes_20261215.py` (fork); `tests/fresh_training/test_dispatch_rule_gate_20261215.py`, `test_bess_sizing_v6.py`, `test_kpi_physical_contract.py`, `test_export_busbar_price.py` (padre).

## 2026-12-06 — Un solo constructor del simulador v3 (SPEC-016 D-V6-115)

- **Decisión.** Propietario, 2026-12-06: todas las simulaciones del proyecto se hacen en CityLearn v3, nunca en el simulador v2 desnudo, como regla de la v3 con su arnés.
- **Cambio.** `citylearn/dec_pomdp.py`: nuevo `make_citylearn_v3_simulator(schema, *, scenario=None, central_agent=False, offline=True, **kwargs)`, que acepta ruta, nombre de dataset o diccionario y aplica las curvas de ficha del BESS (D-V6-114) y el escenario con sus límites reestimados (D-V6-100); `make_citylearn_dec_pomdp` se construye sobre él. `citylearn/v3/__init__.py` lo exporta.
- **Pruebas:** `tests/test_v3_single_simulator_20261206.py` (fork) y `tests/fresh_training/test_v3_single_simulator_factory.py` (padre; ningún código ni cuaderno del proyecto llama a `CityLearnEnv`).

## 2026-12-06 — La batería se comporta como su ficha (SPEC-016 D-V6-114)

- **Hallazgo.** CityLearn v2 sortea con la semilla, para una `Battery` sin curvas declaradas, curvas genéricas: potencia de 0,20-0,30 de la nominal cerca de la carga completa y rendimiento de 0,85-1,0 del declarado. No son de ningún producto.
- **Cambio.** Nuevo `citylearn/v3/battery.py` (`flat_curves`, `apply_datasheet_curves`, `describe`): una batería sin curvas declaradas usa la eficiencia de ida y vuelta declarada y la potencia nominal en toda la ventana de SOC; las curvas que el esquema declara se conservan. El constructor del dataset escribe esas curvas planas en el esquema (`tools/dataset/build_v6_parts.py`, `bess_attributes`).
- **Pruebas:** `tests/test_v3_battery_datasheet_20261206.py` (fork), `tests/fresh_training/test_v6_loads.py` (padre).

## 2026-12-05 — Límites del punto de conexión con la red pública (SPEC-016 D-V6-103)

- **Decisión.** Propietario, 2026-12-05: el agente aprende los límites del punto de conexión; importación = suma de la máxima demanda facturada de 2023 (2 655,5 kW en `iquitos_v6_trial24`), exportación = el mismo valor (supuesto declarado); nada se recorta.
- **Cambio.** `citylearn/v3/reward.py`: `dso_excess` definido, máx(0, P − L_imp) + máx(0, −P − L_exp), lineal y sobre su media sin control, 1/4 del eje de flexibilidad; `grid_connection_limits` instala los límites; un split congelado conserva los de train; `grid_headroom` da los márgenes. `citylearn/dec_pomdp.py`: observaciones `grid_import_headroom` y `grid_export_headroom`. CityLearn upstream modela límites del servicio eléctrico por edificio (`electrical_service`, `charging_constraints`) que restringen cargadores y BESS; la capa v3 los lleva al punto de conexión del distrito como señal de aprendizaje, sin recortar FV. Commit del fork `5a65bde1`.
- **Pruebas:** `tests/test_wp_env_d_v6_103_20261205.py` (fork), `tests/fresh_training/test_grid_connection.py` (padre).

## 2026-12-05 — La red llega al adaptador y los splits usan las referencias de train (SPEC-016 D-V6-101)

- **Hallazgo (auditoría independiente).** El adaptador de entrenamiento recorta toda observación normalizada a [0, 1], así que la potencia del distrito negativa (exportación FV) llegaba como 0 a actores y estado. En validación y test, las referencias de la recompensa v3 y las cotas de factura salían del split cargado, de modo que un mismo valor físico se escalaba distinto en cada split. Los extras del crítico no se reiniciaban al abrir un día.
- **Corrección.** `citylearn/dec_pomdp.py`: normalizada, la potencia del distrito se codifica como (x/10 + 1)/2 y los valores del día como x/10; los extras del crítico se ponen a 0 al abrir un día y se acotan a (10, 10, 1). `citylearn/v3/reward.py`: `frozen_baseline_references` sirve las referencias de train a la recompensa de otro split. `citylearn/v3/bill.py`: cotas de exportación y de tarifa de demanda congelables. En el padre, `normalizer.json` guarda `v3_references` (`fit_v3_references`). Commit del fork `b2ea5e39`.
- **Pruebas:** `tests/test_wp_env_d_v6_101_20261205.py` (fork), `tests/fresh_training/test_v3_tuple_contract.py` (padre).

## 2026-12-05 — Observaciones normalizadas dentro de su espacio (SPEC-016 D-V6-100)

- **Hallazgo.** El normalizador congelado declara `clip_and_record`, pero el escalado min-max de CityLearn no recorta: el precio de 2024 llegaba a la política en −0,67. En la ruta genérica, además, el edificio guardaba sus cotas antes de que el escenario reescribiera el precio (fuera de [0, 1] en el 72-77 % de las horas de E1 y E3).
- **Corrección.** `citylearn/dec_pomdp.py`: con observaciones normalizadas cada valor se recorta a su espacio y se registra (`infos[agente]['observation_clipped']`, `out_of_range_record()`); `make_citylearn_dec_pomdp` reestima las cotas tras aplicar el escenario. En el padre, `uc3m/application/dataset/splits.py` acota el precio de compra desde 0 (`ZERO_FLOOR_OBSERVATIONS`). Commit del fork `960f0feb`.
- **Pruebas:** `tests/test_wp_env_d_v6_100_20261205.py` (fork) y `tests/fresh_training/test_temporal_contract.py` (padre).

## 2026-12-05 — La red pública es observación (SPEC-016 D-V6-98 y D-V6-99)

- **Hallazgo.** Verificando las observaciones contra los KPI: los términos de costo pagan la exportación a su precio (D-V6-69), que ningún agente observaba, y los términos de flexibilidad compartidos (pico diario, rampa y 1 − factor de carga) leen la potencia del distrito del paso anterior y el máximo y la media de \|P\| del día, que solo veían los críticos de HAPPO y MATD3 (D-V6-64); los actores y el crítico de MAAC no.
- **Corrección.** `citylearn/v3/bill.py`: cuarto campo de factura `bill_export_usd_kwh` (precio de exportación del paso). `citylearn/dec_pomdp.py`: `GRID_FIELDS` = `grid_district_net_power`, `grid_day_max_abs_power`, `grid_day_mean_abs_power`, antes de los campos de factura, en unidades del pico diario medio sin control; `citylearn/v3/reward.py`: `observed_grid_state`, los valores que leerá la recompensa del paso siguiente (0 al abrir un día). Commit del fork `15195a9d`.
- **Pruebas:** `tests/test_wp_env_d_v6_99_20261205.py` (fork; reproduce la traza de potencia del distrito de la recompensa) y `tests/test_wp_env_d_v6_75_20261204.py`; en el padre `test_v3_tuple_contract.py`, `test_v3_bill_reward.py` y `test_tutorial_notebooks.py`.

## 2026-12-05 — Calefacción por termostato en el modelo térmico v3 (SPEC-017 FR-017.6 (b))

- **Hallazgo.** `ISO13790Building.update_heating_demand` no controlaba la calefacción, porque Iquitos no la tiene; un sitio frío del Perú (sierra y altiplano) la necesita.
- **Corrección.** `citylearn/v3/thermal.py` (`_controls_heating`, `update_heating_demand`, `_heating_thermostat_limit_kwh`): en modo calefacción (`hvac_mode` 2 o 3) la acción `heating_device` es la fracción de la potencia eléctrica nominal del equipo, limitada por un termostato en consigna + banda de confort, simétrico a la refrigeración; el nodo 5R1C recibe ese calor sensible. Sin equipo de calefacción controlado (Iquitos) el comportamiento no cambia. Commit del fork `7ce7f22c`.
- **Pruebas (repositorio padre):** `tests/unit/test_v3_heating.py` y la prueba de aceptación `tests/fresh_training/test_v3_universal_site.py` (sitio sintético frío de 3 edificios con calefacción y un backend de referencia registrado, un episodio en v3 sin editar la capa).

## 2026-12-05 — Cola de VE en línea y CO₂ directo de los VE (SPEC-016 D-V6-90 a D-V6-93, D-V6-96 y D-V6-97)

Decisiones del propietario del 2026-12-05 para el próximo dataset (`iquitos_v6_trial24`, construido el 2026-12-05 y borrado el 2026-12-06; el vigente es `iquitos_v6_trial27`). Commits del fork `8992ad0b`, `bcb85473` y `e76fcbd1`. La calefacción de `citylearn/v3/thermal.py` (SPEC-017 FR-017.6 (b)) va en su propia entrada, más arriba.

- **Cola de VE en línea (D-V6-90).** Nuevo `citylearn/v3/ev_queue.py`: el constructor escribe por edificio una tabla exógena de llegadas (`electric_vehicle_arrivals`) y las tomas quedan libres en los CSV de cargador; durante el episodio una cola FIFO por edificio y clase llena las filas de cada toma, así que el MADRL decide a quién atiende. Un VE se conecta a su llegada solo bajo su umbral de inicio de carga o si el próximo viaje medio lo dejaría bajo la reserva (D-V6-84); la toma descansa una hora tras cada liberación; una llegada que no conecta antes de su salida queda sin atender. Lo activan `citylearn.py` (crea y reinicia la cola al empezar el episodio), `internal/runtime.py` (libera y escribe las filas t y t + 1 de las tomas antes de leerlas) e `internal/building_ops.py` (el viaje del siguiente arribo de la tabla).
- **Observación de la cola por clase (D-V6-91).** `citylearn/v3/charger_aggregate.py` añade `ev_<clase>_queue_count` (VE en espera) y `ev_<clase>_queue_pending_kwh` (su energía hasta lleno), acotados por la flota de la clase en el edificio; sin cola en línea valen 0.
- **KPI de servicio (D-V6-92).** `internal/kpi.py` (`EV_QUEUE_KPIS`), `madrl_kpis.py` y `v3/objectives.py`: sesiones llegadas, atendidas y sin atender, fracción atendida, espera media, energía no entregada y uso de los cargadores (total, unidireccional y bidireccional), por edificio, por clase y del distrito.
- **Ventana del episodio en los datos de cargador (D-V6-93).** `building.py`: cada simulación de cargador es una vista de la ventana del episodio, como las demás series; antes un episodio que no empezaba al inicio de la simulación leía las filas del primero.
- **Liberación de la toma bidireccional (D-V6-96).** Una camioneta libera su toma al llegar al SOC requerido si el agente no la descarga, o a su salida; liberada antes de salir queda estacionada sin toma.
- **KPI de CO₂ directo y red menos directo (D-V6-97).** `internal/kpi.py`: `ev_co2_avoided_direct` (control, referencia y delta, kg CO₂) y `co2_net_direct_indirect` (emisiones de red menos el CO₂ directo evitado). Quedan fuera de los 26 KPI comparables, que no cambian (12/5/9).
- **Referencia sin control con cola propia (D-V6-90, D-V6-96, D-V6-97).** `citylearn/v3/baseline.py` (`uncontrolled_online_ev_charging`): con cola en línea, la referencia corre su propia cola con las mismas llegadas, regla de conexión, FIFO y descanso; toda clase, camionetas incluidas, carga a potencia nominal hasta llenarse y libera; con la misma física de batería que `Battery.charge` (curvas de potencia y eficiencia, degradación) y la misma llegada endógena; guarda la energía de viaje servida por clase (`_served_trip_kwh_by_class`), que fija la referencia del CO₂ directo (`_charger_grid_kwh` queda solo como diagnóstico).
- **Correcciones de la auditoría del 2026-12-05 (Revisor A).** `v3/ev_queue.py`: `_drop` antes de `_admit` (el viaje no atendido va a la sesión correcta), validación de la tabla de llegadas (clase sin tomas, VE inexistente, clase distinta; error D-V6-90), lleno con capacidad degradada, toma bidireccional solo con `max_discharging_power > 0` declarado, utilización sin un paso de más; `madrl_kpis.py`: utilización por dirección; `v3/reward.py`: cabecera v9 y declaración de `term_bound` global y del peso de distrito del eje CO₂ (a medir en el piloto). Pruebas: `tests/test_ev_queue_audit_20261205.py`.
- **Pruebas de la referencia sin control que nunca corrían (D-V6-70).** `tests/test_wp_env_ev_reference_20261204.py` leía el dataset trial14, retirado, y sus 4 pruebas se omitían siempre; ahora escriben su propio horario precalculado sintético (pérdida en reposo 0 y 0,0071/h, VE conectado en la fila 1) y corren siempre (commit `e76fcbd1`; el CO₂ directo por viajes servidos y las correcciones de la auditoría están en `bcb85473`).
- **Recompensa con el CO₂ directo de los VE (D-V6-97), perfil `thesis_indicators_v9`.** Movida aquí desde «2026-12-03 — Auditoría integral para factura_v21», donde se había registrado por error de fecha. `citylearn/v3/reward.py` añade `carbon_ev_direct`, el CO₂ de escape que evitan los VE en el paso al sustituir al vehículo de combustión (energía de viaje servida por la batería, `runtime._endogenous_trip` y `_ev_served_trip_kwh_by_class`, ÷ `kwh_per_km` × `tailpipe_co2_kg_per_km` de la clase, del esquema `electric_vehicle_classes`; propietario 2026-12-05; la energía cargada y los ciclos V2G no cuentan). Es la mitad directa del eje CO₂ (0,5); la red es la indirecta (`carbon_net` 0,25, `carbon_ci_import` 0,25), y los pesos E1/E2/E3 no cambian. `citylearn/dec_pomdp.py` le pasa los factores por clase y la serie de la corrida sin control (`_served_trip_kwh_by_class`), que fija su referencia. Sin factores, el término no aplica y la red vuelve a 0,5/0,5. Pruebas: `tests/test_reward_ev_direct_co2_20261205.py`.
- **Pruebas:** `tests/test_ev_online_queue_20261205.py` y `tests/test_reward_ev_direct_co2_20261205.py`.

## 2026-12-05 — La caché de CSV conserva la tarifa de exportación (SPEC-015 D-M3-48)

- **Hallazgo.** `internal/loading.py` sacaba `electricity_export_pricing` con `pricing.pop(...)` del objeto que la caché de CSV de `scripts/citylearn_v3_training_common.py` guardaba en memoria y en su *pickle* de 24 h. Un proceso reanudado dentro de ese plazo liquidaba la exportación al precio de compra y su recompensa difería de la del intento sin interrupción (`iquitos_v6_trial15`).
- **Corrección.** El cargador lee la columna sin mutar el marco (`drop(columns=..., errors='ignore')`) y la caché guarda una copia (`df.copy()`). Prueba: `tests/test_csv_cache_no_mutation_20261205.py`; las pruebas de reanudación exacta de los 3 MADRL del repositorio padre vuelven a pasar. Commit `2f8f0a43`.

## 2026-12-04 — Auditoría de cinco lentes y campaña factura_v22 (SPEC-018)

Decisión del propietario tras las auditorías del 2026-12-04: corregir todos los hallazgos confirmados del entorno, el dataset y los algoritmos antes de preparar `factura_v22` (SPEC-018). Cada cambio está en SPEC-016 o SPEC-015 con su identificador, en `governance/decision_traceability.yaml` y con pruebas. Rige sobre las entradas anteriores donde estas lo contradigan.

- **Recompensa (D-V6-64).** La rampa es lineal, |ΔP| / media |ΔP| sin control (antes β1·ΔP², cap2 §2.2.8). Los términos `carbon_delta` y `cost_delta` siguen calculados como KPI pero pesan 0: la potencia neta sin control es exógena y solo restaban una constante. Los exógenos son los del paso actual (D-V6-68).
- **Exportación pagada a la tarifa de exportación (D-V6-69).** Nuevo `citylearn/v3/export_tariff.py`, con la columna `electricity_export_pricing` y el bloque `export_tariff` del schema. La exportación cobra el componente de generación (Osinergmin 048-2025 y 070-2026), nunca el precio de compra. Lo usan la recompensa, el costo del edificio y los KPI. Un dataset sin `export_tariff` conserva la facturación neta.
- **Referencia sin control con carga de VE sin gestión (D-V6-70).** `citylearn/v3/baseline.py` (`uncontrolled_ev_charging`, `attach_uncontrolled_ev_charging`): cada VE conectado carga a la potencia nominal de su enchufe hasta llenarse o partir, sin V2G, con su autodescarga.
- **Primer paso de cada episodio.** `CityLearnEnv.reset()` revisa el paso 0→1 para los VE con llegada endógena; antes un VE que llegaba en la primera hora aparecía lleno y su viaje se perdía. Simulación y referencia coinciden en los 14 edificios con error menor de 1e-3 kWh. Prueba: `tests/test_wp_env_ev_reference_20261204.py`.
- **Atributos declarados de la batería de los VE (D-V6-71).** El coeficiente de pérdida por hora sale de la configuración y no del muestreo aleatorio de CityLearn.
- **Envolvente 5R1C con límites citados (D-V6-65, P-V6-26, SPEC-018 D-18.12).** H_tr/A_piso y la apertura solar (cota 0,32: ASHRAE 90.1-2022 addendum am, CZ1, y NBR 15220-3, zona 8) se leen de un archivo declarado. La compuerta de 8 °C de temperatura interior no se relaja.
- **Niveles no uniformes del BESS (D-V6-66):** −1, −0,25, 0, 0,25 y 1.
- **Intensidad de carbono constante (D-V6-67).** Limitación declarada.
- **Algoritmos (scripts de la librería, SPEC-015):**
  - MATD3 es TD3: actor retardado, acotado y con ruido del objetivo recortado (D-M3-29);
  - el fin del *split* es un límite de tiempo, con *bootstrap*, en los 3 MADRL (D-M3-30);
  - HAPPO hace 12 iteraciones PPO por año simulado (D-M3-31);
  - MAAC pondera la entropía por rama (D-M3-32);
  - las acciones y observaciones siguen el modelo matemático (D-M3-33, D-M3-42);
  - fases y diagnósticos por episodio (D-M3-34);
  - huellas de corrida y de código para la reanudación exacta (D-M3-35, D-M3-43). Los puntos de control anteriores ya no se pueden reanudar.

## 2026-12-03 — Retiro total de MASAC

- **Orden del propietario (2026-12-03):** la tesis tiene exactamente 3 MADRL, HAPPO, MATD3 y MAAC (SPEC-015 D-M3-26). MASAC sale del código y del texto vigente.
- **Eliminado:** el entrenador `scripts/train_citylearn_v3_masac.py`, sus optimizaciones de ejecución (`scripts/masac_runtime_optimizations.py`), el adaptador SMAC discreto de `scripts/citylearn_v3_training_common.py`, el perfil de MASAC del contrato de backends y de los validadores, y el submódulo `external/MARL` del repositorio padre.
- **Sustituye** a la línea «Siguen cubriendo los cuatro backends de la librería» de la entrada «Auditoría integral para factura_v21» de este mismo día y a «su código se conserva para reproducir campañas anteriores» de la entrada de D-M3-24: la librería cubre los 3 backends y las correcciones de MASAC de D-M3-24 salen con su código.
- **Registro y trabajo futuro:** MASAC se evaluó hasta `factura_v20`; las entradas anteriores que lo nombran son registro fechado. El sustento del retiro y la recomendación de evaluarlo con un mezclador no monótono están en `docs/audits/retiro_masac_literatura_20261203.md`.

## 2026-12-03 — Auditoría integral para factura_v21

- **Aporte A1 activo en la simulación.** `Building.update_electrical_storage` fija `electrical_storage.cell_temperature_celsius` con la temperatura de bulbo seco exterior del paso, y `Battery.charge` la pasa a `degrade()`. Antes se llamaba siempre a 25 °C (f_T = 1). Supuesto declarado: BESS sin modelo térmico de la celda. Las baterías de los VE siguen a 25 °C. Prueba: `tests/test_battery_arrhenius_wiring.py`. El docstring de `degrade()` corrige las cifras: f_T(35 °C) = 1,38, no 1,14, y f_crate < 1 por debajo de 1C, de modo que A1 no es retrocompatible en magnitud.
- **Recompensa D-M3-25.** La referencia del eje de costo incluye `cost_peak_billing`, reproducido con la regla de `BillTracker` (A1 de la auditoría), y `carbon_ci_import` tiene referencia propia (A6). Perfil `thesis_indicators_v8`.
- **`scripts/check_citylearn_v3_training_ready.py`.**
  - Los conteos de acciones de VE salen del schema: 31/154 en el dataset heredado del paquete (retirado, D-V6-117), 62/78 en `iquitos_v6_trial14`.
  - Las columnas estándar se exigen como prefijo y las añadidas en v6 se informan.
  - Las camionetas se reconocen con el formato v5 (`ev_type`) y con el v6 (`vehicle_class: pickup`, `direction: v2b_through_v2l`).
- **`citylearn/v3/marllib_env.py`.** La descripción de MARLlib usa el número real de edificios.
- **Pruebas alineadas con cambios intencionales del fork.**
  - Semántica terminal: N decisiones por episodio de N horas (commit 70ee386f).
  - Degradación A1 (commit 54b1938e).
  - Rutas de prueba independientes del cwd y del separador de Windows.
  - `test_thesis_statistical_evidence.py` usa `mann_whitney_pairwise_rows`, el nombre que fijó 17d4f783.
- **Validadores `validate_citylearn_v3_*`.** Siguen cubriendo los cuatro backends de la librería; la campaña entrena tres (D-M3-26).

## Persistencia, reanudación y catálogo explícito — continuación

Las fachadas write_json/write_csv y append estable delegan en
uc3m.application.training.persistence. JSON/CSV completos se reemplazan
atómicamente; append rechaza columnas inesperadas y encabezados distintos.

Se corrigió un defecto observado por pruebas existentes: preload conservaba
el contador de filas escritas pero vaciaba el búfer, omitiendo nuevos episodios.
Ahora ambos conservan el mismo prefijo. Coste explícito: memoria histórica
proporcional a las filas. No se proclama una optimización de streaming.

ScenarioManager aplica el catálogo solo mediante UC3M_SCENARIO_CATALOG;
los lanzadores históricos no cambian su tarifa por defecto. Los tratamientos
no soportados de recompensa/restricción se rechazan. Se conserva el criterio
de no aceptar corridas sin KPI ni con etiqueta de escenario incompatible.

Pruebas antiguas que exigían omitir corridas sin KPI se actualizaron al criterio
estricto del SPEC aprobado; no se debilitó producción para satisfacerlas.
El fixture canónico HAPPO actual contiene 50 episodios y KPI auditados, por lo
que su expectativa se actualizó. La prueba de etiquetas erróneas ahora crea
su propio archivo determinista, en vez de omitir la prueba cuando no hay errores.

## 2026-10-31 — Extracción modular de rutas de entrenamiento

Autorización: el usuario pidió realizar los pendientes en su proyecto y aclaró
expresamente que incluye los proyectos derivados open source. Esta autorización
levanta la restricción previa de modificación local de CityLearn y external;
no sustituye las licencias de autores de terceros ni autoriza publicación remota.

Cambio: `CityLearn/scripts/citylearn_v3_training_common.py` reexporta las cinco
funciones de layout desde `uc3m/application/training/layout.py`. Se conserva
`HAPPO/E1` para semilla cero y `HAPPO/E1_s7` para semilla siete, las carpetas de
artefactos y las funciones legacy de descubrimiento/reanudación. No se movieron
datasets, checkpoints ni resultados. Se preservaron los demás cambios locales.

Pruebas: `tests/unit/application/training/test_layout.py` pasó de tres fallos
por módulo inexistente a tres aprobadas. La prueba existente
`CityLearn/tests/test_internal_refactor_parity.py` aprobó sus dos casos.

La extracción hace que los scripts CityLearn requieran la carpeta padre UC3M
para estas funciones; el lanzador agrega PROJECT_ROOT antes de importarlas.
El repositorio derivado debe distribuirse junto al superproyecto o con UC3M
instalado; ya no es autónomo para estos lanzadores.

## Sustento científico (APA)

Charbonnier, F. (2023). *Multi-agent reinforcement learning for the coordination
of residential energy flexibility* [Tesis doctoral, University of Oxford].
<https://doi.org/10.5287/ora-ovzyxredj>

Costea, C. C. (2026). *Multi-Agent Reinforcement Learning Building Energy
Optimization: Taxonomy and Experimental Evaluation in CityLearn* [Tesis de
maestría, Politecnico di Torino]. <https://webthesis.biblio.polito.it/40396/>

Charbonnier, F., Morstyn, T., & McCulloch, M. (2022). Scalable multi-agent
reinforcement learning for distributed control of residential energy flexibility.
*Applied Energy*. Registro institucional y manuscrito:
<https://ora.ox.ac.uk/objects/uuid:e5bfd168-d8ca-4462-a0a3-6ccd1f97376c>

Estos trabajos sustentan comparación experimental y evaluación de coordinación
energética. La extracción de módulos es una decisión de ingeniería para mantener
esa reproducibilidad; no se atribuye a estas fuentes una arquitectura Python
específica ni validación del código local.

## Hallazgo de procedencia

HARL declara MIT en su `setup.py` local y en
<https://github.com/PKU-MARL/HARL/blob/main/setup.py> . La auditoría conservadora
anterior solo inspecciona LICENSE/LICENCE/COPYING de raíz. La declaración es
evidencia adicional, no un texto de licencia recuperado ni una resolución de
las otras dependencias. No se ha añadido una licencia ajena por conjetura.

## 2026-11-01 — Deriva SOC de EV no conectados: índice por vehículo

Archivo: `citylearn/internal/runtime.py`, `CityLearnRuntimeService.simulate_unconnected_ev_soc`.
El método recorría, en cada paso, todos los cargadores para cada vehículo (1 850 EV × 185 tomas
en la campaña Iquitos v1). Según un perfil cProfile de un microentrenamiento MATD3, esto consumía
el 91 % del tiempo, unos 18 s por paso, y afectaba por igual a los cuatro backends. Ahora los
cargadores se indexan una vez por paso por el id de vehículo actual o siguiente, en el orden
original de edificio y cargador. Solo esos cargadores pueden actuar sobre un vehículo, así que el
resultado, incluidas las extracciones del generador aleatorio, no cambia.
Verificación: `tests/fresh_training/test_ev_drift_speed.py` compara con una copia literal del
bucle original. SOC de los 1 850 EV, potencia neta por edificio y recompensas son idénticos en
4 pasos, y la versión nueva es más de 5 veces más rápida.
Autorización: el usuario pidió continuar con todo lo necesario para el entrenamiento nuevo; el
fork es propio (preferencia registrada del usuario).

## 2026-11-01 — Recompensa v3: auditoría, módulo propio y facturación neta

Autorización del propietario (2026-11-01): modificar la recompensa del fork, trasladarla a
CityLearn v3 («haslo traslada») y no desperdiciar excedente FV («si existe exceso de
generación se debe almacenar en BESS o suministrar a la red pública … nada se debe
desperdiciar», opción «Crédito a precio de compra»; los tres ejes deben reflejarlo).

- Módulo: `CityLearnV3MADRLRewardFunction`, `scenario_catalog_axis_weights` y las tablas v3
  se trasladaron de `citylearn/reward_function.py` a `citylearn/v3/reward.py`. En el módulo
  antiguo queda solo un alias perezoso (PEP 562) al mismo objeto: la ruta
  `citylearn.reward_function.CityLearnV3MADRLRewardFunction` y los checkpoints siguen
  resolviendo, sin segunda implementación. Ruta canónica en `citylearn/v3/config.py`,
  `citylearn/v3/environment.py` y en la etiqueta de los cuatro `train_citylearn_v3_*.py`.
  Las recompensas base (MARL, SolarPenaltyReward, …) no cambian.
- Pesos: la recompensa lee `axis_weights` del catálogo `UC3M_SCENARIO_CATALOG`
  (`configs/objective_policies.yaml` o un catálogo derivado de sensibilidad con hash); la
  tabla embebida queda como respaldo heredado. `scenario_manager.py` dejó de rechazar
  políticas derivadas (validadas por el cargador).
- Perfil `fresh_kpi_aligned_v6_net_billing` (v5 + facturación neta):
  - sin mezcla 0,70/0,30 interna (no tenía efecto bajo `team_mean`); pago común por
    `CityLearnDecPOMDPEnv.reward_aggregation="team_mean"`; `team_reward_ratio` es error;
  - flexibilidad sobre la potencia neta distrital bidireccional: pico cuadrático de |P|
    (un pico de inyección penaliza como uno de importación) y rampa lineal de |ΔP|;
  - costo = consumo neto × precio (exportación acreditada al precio de compra);
    CO2 = consumo neto × intensidad (la inyección desplaza generación térmica);
    términos con signo acotados simétricamente en ±`term_bound`, saturación registrada;
  - EV (déficit de servicio y violación de carga) y ciclado BESS solo como penalizaciones
    fuera del vector ponderado; no se usan los incentivos energéticos EV de la base;
  - desglose por término `raw_*`, `norm_*`, `bounded_*`, `sat_*`, `weighted_*`, `local_reward`.
  Guardar o exportar lo decide el compromiso ponderado E1/E2/E3, sin reglas fijas.
- Evaluación alineada (`uc3m/application/evaluation/kpi_contract.py`,
  `configs/evaluation/kpis.yaml`): costo y CO2 netos; pico diario de |P|, rampa |ΔP| y
  1 − media|P|/max|P|. El factor de carga no tiene término por paso en la recompensa; en
  una traza de almacenamiento que lleva la potencia a cero empeora aunque pico, rampa,
  costo y CO2 mejoren (prueba `test_store_versus_export_moves_the_three_axes_consistently`).
- Núcleo CityLearn sin cambios: `Building.net_electricity_consumption_cost` ya es neto
  (consumo neto × precio, puede ser negativo), mientras que
  `net_electricity_consumption_emission` se recorta en 0 (`max(0, net × intensidad)`,
  `building.py` ~2517-2520). Los KPI nativos `evaluate_v2` de emisiones siguen esa
  convención sin crédito; la evaluación nueva usa la traza física, no esos agregados.

Pruebas: `tests/uc3m/test_reward_net_billing.py`, `tests/uc3m/test_reward_kpi_alignment.py`,
`tests/uc3m/test_reward_term_telemetry.py`, `CityLearn/tests/test_citylearn_v3_reward_hierarchy.py`,
`tests/fresh_training/test_kpi_physical_contract.py`.

## 2026-11-01 — MASAC con capacidad nativa, sin recortes silenciosos

Instrucción del propietario: «los MADRL entrenan a su máxima potencia y su naturaleza sin
restricciones … entrenamiento largo colab pro con los recursos ya definidos en el notebook».

`scripts/train_citylearn_v3_masac.py`:

- se eliminaron los recortes aplicados cuando `episode_limit >= 1000` (`critic_batch_size → 1`,
  `critic_train_steps → 1`, anchos `rnn/qmix/hyper → 64/32/64`) y el bucle que reducía
  `buffer_size` hasta caber bajo `--max-replay-buffer-gib`;
- `resolve_masac_capacity` (función pura): valores del autor (`external/MARL/src/common/arguments.py`:
  lote del crítico 32 episodios, 1 paso de crítico, réplica 5000 episodios) salvo lo que fija la
  campaña; `qmix = rnn/2` y `hyper = rnn` (razón del autor 64/32/64) si no se pasan; la réplica
  nunca guarda más episodios que la corrida (cota sin pérdida, registrada en `capacity_notes`);
- `estimate_masac_critic_gpu_gib` (estimación conservadora float32 de una actualización QMIX sobre
  B×T) y `check_masac_capacity`: si la RAM disponible medida (psutil) o la VRAM libre
  (`torch.cuda.mem_get_info`) no alcanzan, `MemoryError insufficient_resources:MASAC:<ram|vram>`
  con los números; nada se encoge. Defaults del CLI: `--buffer-size 5000`, `--critic-batch-size 32`,
  `--qmix/--hyper-hidden-dim` derivados, `--max-replay-buffer-gib` = RAM medida.
- Nota: con `two_hyper_layers=False` (autor) `hyper_hidden_dim` no interviene en `QMixNet`.

Pruebas: `tests/fresh_training/test_native_capacity.py`.

## 2026-11-01 — Emisiones netas, recompensa v7 por indicadores de la tesis

- `citylearn/building.py`: `net_electricity_consumption_emission` deja de recortarse en cero
  (`max(0, net × intensidad)` → `net × intensidad`), igual en las variantes `_without_storage` y
  `_without_storage_and_pv` de `Building` (decisión del propietario: la inyección FV desplaza
  generación térmica, ξ^disp = ξ). Prueba: `tests/fresh_training/test_citylearn_net_emissions.py`
  (simulador real; FV ×50; las horas exportadoras dan emisiones negativas).
  No cambiado y pendiente del propietario: `CostFunction.carbon_emissions` y `CostFunction.cost`
  siguen recortando cada paso en cero dentro de las razones `evaluate_v2`
  (`carbon_emissions_total`, `cost_total`), los `DynamicsBuilding` `_partial_load` conservan su
  `.clip(min=0)`, y el schema `iquitos_v1` liquida el costo por el mercado comunitario
  (`community_market.enabled = true`, comercio local a 0,8 × precio, `grid_export_price = 0.0`),
  así que el costo de CityLearn no es facturación neta aunque el término de recompensa sí lo sea.
- `citylearn/v3/reward.py`, perfil `thesis_indicators_v7`: un término denso por indicador de la
  tesis (Tabla 2.1; cap2 §2.2.8), `CITYLEARN_V3_REWARD_TERMS` con eje, indicador, fuente y estado:
  flex = incremento diario exacto de max|P| (peak_average), rampa cuadrática (β1·ΔP²,
  ramping_average), incremento diario exacto de 1 − media|P|/max|P|
  (one_minus_load_factor_average), exceso sobre P_lim_DSO (pendiente, peso 0); CO2 = neto,
  delta frente a la línea base por paso (net − consumo de almacenamiento y cargadores EV, la
  condición WITHOUT_STORAGE_BUT_WITH_PV de evaluate_v2; verificado igual a
  `net_electricity_consumption_without_storage`) y consumo ponderado por CI (solo importación);
  costo = neto y delta; pico facturable y price_signal_deviation pendientes (peso 0). Subpesos
  internos declarados en el perfil, suman 1 por eje, iguales para los 4 MADRL y E1/E2/E3
  (desde `factura_v21` compiten 3; ver la entrada del 2026-12-03).

Pruebas: `tests/fresh_training/test_kpi_catalog_complete.py`, `tests/uc3m/test_reward_*`.

## 2026-11-01 — CostFunction sin recorte en pasos exportadores («Sí, quitarlo»)

- `citylearn/cost_function.py`: `CostFunction.carbon_emissions` y `CostFunction.cost` ya no
  aplican `.clip(min=0)` por paso; un paso exportador acredita −export × precio y
  −export × intensidad, de modo que las razones de `evaluate_v2` (`carbon_emissions_total`,
  `cost_total`) y los 26 KPI comparables de CityLearn v3 siguen la facturación neta.
- `citylearn/building.py` (`DynamicsBuilding`): las emisiones de línea base
  `_without_storage_and_partial_load[_and_pv]` también dejan de recortarse. Motivo: son la línea
  base de `evaluate_v2` para edificios dinámicos (`WITHOUT_STORAGE_AND_PARTIAL_LOAD_BUT_WITH_PV`);
  si el control acredita la exportación y la línea base no, el delta y la razón quedan sesgados.
  En iquitos_v1 los edificios son `Building`, por lo que no cambia sus valores, solo la coherencia.
- `tests/test_kpi_v2.py`: la expectativa heredada `cost_total = 0.5` («clipped CostFunction.cost
  semantics») pasa a `−0.5` = (−2 + 1)/(1 + 1): es la consecuencia directa y buscada del cambio.
- Pruebas: `tests/fresh_training/test_citylearn_net_cost_function.py` (RED observado: 2 fallos),
  `CityLearn/tests/test_kpi_v2.py`, `test_building_objective_kpis.py`, `test_kpis.py` en verde.
- Advertencia: con facturación neta el baseline de costo o CO2 puede ser ≤ 0 en distritos
  exportadores; las razones `control/baseline` cambian de signo o quedan indefinidas y la
  ganancia orientada usa |baseline| (`objective_kpi_rows`).

## 2026-12-03 — Recompensa v8 y correcciones de aprendizaje para `factura_v21` (SPEC-015 D-M3-24, D-M3-25, D-M3-26)

Cambios en el árbol de trabajo del submódulo, pendientes de commit en la fecha de esta nota.

- `citylearn/v3/reward.py`, perfil `thesis_indicators_v8` (D-M3-25): `set_baseline_series` toma
  la corrida sin control del tramo cargado (`citylearn/v3/baseline.py`,
  `uncontrolled_net_series`) y fija dos referencias antes de entrenar. Cada término se divide por
  su magnitud media sin control y cada eje por la suya. Sin control, cada eje aporta su peso de la
  matriz E1/E2/E3. Antes, con `peak_reference_kw` 25 y `ramp_reference_kw` 15, la flexibilidad era
  ~94 % de la parte ponderada. No cambian la matriz, los subpesos, `term_bound` ni el pago común
  `team_mean`. Sin la corrida sin control quedan las referencias fijas.
  Prueba: `tests/fresh_training/test_d_m3_25_axis_references.py`.
- `citylearn/dec_pomdp.py` (D-M3-25): el entorno llama a `set_baseline_series` con la serie sin
  control, el precio y la intensidad de carbono de cada edificio del tramo cargado.
- `scripts/train_citylearn_v3_matd3.py` (D-M3-24): nuevo argumento `--act-noise-std` (por defecto
  el 0,1 del autor). `configs/algorithms/native.yaml` fija 0,25, `train_interval` 1 y 2 episodios
  aleatorios, que el runner del autor convierte en 3 de calentamiento.
- `scripts/train_citylearn_v3_happo.py` (D-M3-24): el lanzador ya no recorta `num_mini_batch` a
  los hilos salvo en la política recurrente; `native.yaml` fija 4 minilotes.
- `scripts/train_citylearn_v3_masac.py` y `scripts/masac_runtime_optimizations.py` (D-M3-24):
  nuevos argumentos `--epsilon-anneal-steps`, `--target-entropy` e `--initial-alpha`, con los
  valores del autor por defecto. `native.yaml` fija 17 520 pasos, `discrete_annealed`
  (`discrete_target_entropy`, entropía objetivo de SAC discreto) y α inicial 0,2. Estas correcciones se escribieron pero no se
  entrenaron: MASAC se retiró de `factura_v21` (D-M3-26) y su código se conserva para reproducir
  campañas anteriores. Pruebas: `tests/fresh_training/test_d_m3_24_learning_fixes.py`,
  `tests/fresh_training/test_d_m3_26_three_madrl_only.py`.

## 2026-12-06 — Almacenamiento térmico con su propio tanque (SPEC-016 D-V6-120)

- `citylearn/building.py` del núcleo v2 calcula la energía de la acción `dhw_storage` con
  `heating_storage.capacity` y la de `heating_storage` con `cooling_storage.capacity`; la de
  `cooling_storage` omite la duración del paso. Sin tanque de calefacción (Iquitos), el tanque de ACS
  de Building_3 y Building_8 nunca cargaba: SOC 0 durante 24 h con la acción +1.
- `citylearn/v3/thermal.py`, `ISO13790Building`: redefine `update_cooling_storage`,
  `update_heating_storage` y `update_dhw_storage` con la capacidad de su propio tanque, la salida libre
  del equipo al cargar y la demanda al descargar. El núcleo v2 no se modifica.
  Prueba: `tests/fresh_training/test_v3_thermal_storage.py`.
