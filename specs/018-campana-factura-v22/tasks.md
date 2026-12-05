# SPEC-018: tareas de la campaña `factura_v22`

Cada tarea se marca solo cuando su evidencia (pytest real, hash o URL) está en el commit integrado. Las decisiones están en [spec.md](spec.md).

## Paquetes de trabajo (un responsable cada uno, sin archivos compartidos)

| Id | Alcance de escritura | Estado | Puerta de integración |
|---|---|---|---|
| WP-ENV | `CityLearn/citylearn/**`, `CityLearn/data/misc/battery_choices.yaml`, `CityLearn/tests/test_wp_env_*`, `tools/dataset/**`, `data/campaigns/iquitos_v6_trial15/`, SPEC-016, `tests/fresh_training/test_write_ev_v6.py` | en curso: reconstrucción de trial15 con D-18.12 y corrección de D-V6-70 (la referencia analítica de VE no coincide con la simulada) | trial15 con todas sus puertas; suites de CityLearn en verde |
| WP-ALG | `external/off-policy/**`, `external/MAAC/**`, `CityLearn/scripts/**`, `configs/algorithms/native.yaml`, `tests/fresh_training/test_algorithm_fixes_*`, contratos de reanudación exacta | revisión (primera y segunda auditoría corregidas; 174 pruebas de reanudación y correcciones en verde) | contratos de reanudación exacta de los 3 backends; `test_algorithm_fixes_*` sin pruebas tautológicas |
| WP-BACK | `uc3m/**` (salvo los archivos de WP-TRACE), `tools/colab/**`, `tools/eval/aggregate_multiseed_seed_kpis.py`, sus pruebas | en curso (auditoría A1-A3, M1-M10 y bajos) | compuerta decidible con la forma real del piloto; pruebas de robustez en verde |
| WP-NB | `examples_madrl_v3/*.ipynb` (salvo las celdas de WP-TRACE), `tests/fresh_training/test_tutorial_notebooks.py` | revisión | sección 5, guía del piloto y celdas 8.6/8.7 por variante integradas por coordinación |
| WP-TRACE | `uc3m/adapters/citylearn/policy_inference.py`, `uc3m/application/evaluation/frozen_evaluation.py`, `step_trace.py`, las celdas nuevas 0.x, 3.x, 4.1, 4.2 y 8.x del tutorial, `tests/fresh_training/test_step_trace*` y `specs/015-modulo3-algoritmos/D-M3-46-traza-por-paso.md` | revisión (segunda auditoría M-3, M-4, L-1 a L-3 y `export_price` en la traza) | KPI idénticos con y sin traza; figuras con traza real o el aviso "sin traza" |
| Coordinación | SPEC-018, `specs/STATUS.md`, `configs/experiments/iquitos.yaml`, `configs/evaluation/kpis.yaml`, docs de tesis (cap2-cap4, `referencias.md`), sección 5 del tutorial, integración y publicación | en curso | todo lo siguiente |

## Pendientes de coordinación

- [ ] `configs/experiments/iquitos.yaml`: campaña `factura_v22` (id y alias), dataset `iquitos_v6_trial15`, 3 semillas en el piloto y en `hpo_screen`, presupuestos y autorización del propietario para v22 en la celda 7.2 del tutorial.
- [x] `configs/evaluation/kpis.yaml`: convenciones de exportación de D-18.9 (26 KPI intactos); `kpi_contract.energy_cost` y `bill_cost` liquidan la exportación con la serie `export_price` (`test_bill_cost.py`).
- [x] D-V6-70: la referencia sin control y su modelo analítico coinciden en los 14 edificios (error < 1e-3 kWh): autodescarga de los VE, revisión del paso 0→1 en `reset()` de CityLearn y traspasos de cola; `tests/fresh_training/test_no_control_reference_ev.py` y `CityLearn/tests/test_wp_env_ev_reference_20261204.py`.
- [x] D-V6-72 (WP-ENV): corregido con `vehicle_free_at` por vehículo en `fifo_queue` (causa: horario de 24 h en B09, B12 y B17), con dos pruebas que fallaban en HEAD; falta el recuento 0 en trial15. Antes la cola `uc3m/application/dataset/ev_queue.py` traspasaba un VE a otro enchufe sin una hora fuera. En trial14 hay 1089 casos (B09, B12, B17) y 11,6 MWh de viaje sin contar. Hay que corregir la cola, añadir una prueba que falle hoy y reconstruir trial15.
- [x] `tuple_contract.term_violations` sin llamadas en producción; `tests/fresh_training/test_v3_tuple_contract.py` acepta solo los dos avisos de D-V6-64.
- [x] D-V6-73: FV por techo útil en los 14 edificios; trial15 reconstruido con las 15 compuertas en verde, hash `c427cd73744ffed6a50aa191e5f485ef76352ad2b447ed970dd805876625e87f`, 0 traspasos de cargador sin hora fuera en 159 610 conexiones, renumeración D-V6-74 y particiones (train `b0d6c9b5…`, validation `0935edae…`, test `c96e66d4…`). La compuerta operativa pasa en E1, E2 y E3.
- [x] D-V6-75 (propietario 2026-12-04): el cargo por potencia se reparte en pasos de como máximo 10 · p_ref,i con la deuda observada (`bill_demand_charge_debt`). En trial15 E1, el mayor término sin control baja de 500 a 21,6 y `term_bound` de 1000 a 43,1. `CityLearn/tests/test_wp_env_d_v6_75_20261204.py` pasa 10 de 10, y el tutorial, cap2 y cap4 están actualizados.
- [ ] Referencias de la recompensa en episodios cortos: con 24 pasos, `carbon_ci_import` de algún edificio tiene una referencia casi nula y satura (compuerta de E2: −70 por agente y paso). No afecta al entrenamiento ni a la evaluación, que usan años completos; queda como limitación declarada de la compuerta.
- [ ] Orientación de `grid_export_*` (minimizar) frente a `ev_v2g_export_total` (maximizar): revisar con el propietario.
- [x] Precio de exportación: columna `electricity_export_pricing` / serie `export_price` de la traza.
- [x] Referencia sin control con VE (D-18.10): resuelta con D-V6-70 (ver arriba); `test_no_control_reference_ev.py` en verde.
- [x] Sección 5 del tutorial: fórmula de la recompensa implementada y términos `*_delta` con peso 0; prueba actualizada.
- [x] SPEC-015:
  - [x] D-M3-24(6) enmendada por D-M3-36 (compuerta robusta);
  - [x] traza por paso: D-M3-46 y su anexo `D-M3-46-traza-por-paso.md`; capas restauradas en D-M3-47;
  - [x] desviaciones del autor (D-18.2): D-M3-29 a D-M3-35 en SPEC-015 y su declaración en `configs/algorithms/native.yaml`.
- [x] Pruebas ajustadas al piloto de 9 intentos y al cribado de 72 (D-18.3), a los 3 acumuladores del crítico en el estado CTDE (D-V6-64) y a la tarifa de demanda en la referencia sin control (D-V6-64): `test_attempt_acceptance`, `test_fresh_results_catalog`, `test_fresh_statistical_report`, `test_pilot_launchable`, `test_hpo_successive_halving`, `test_v3_backend_contract` y `test_d_m3_25_axis_references`.
- [ ] SPEC-016: D-V6-63 a D-V6-68 y la nueva D-V6 de la tarifa de exportación, con el hash del trial15 final.
- [ ] Tesis:
  - en cap2-cap4, la tupla completa ⟨𝓘, 𝒮, {𝒜ᵢ}, 𝒯, R, {𝒪ᵢ}, Ω, γ, H, b₀⟩ con J, la recompensa implementada, el crítico de cada backend, la normalización, `reward_scale` de MAAC, la información exógena de un paso y la diferencia entre el criterio de selección y el objetivo de entrenamiento;
  - en `referencias.md`: añadir las referencias de los algoritmos, la estadística y CityLearn (Fujimoto 2018, Schulman 2017, Tavakoli 2018, Christodoulou 2019, Pardo 2018, Li 2018, Jamieson 2016, Eimer 2023, Efron 1987, Kerby 2014, Holm 1979, Demšar 2006, Colas 2019, Patterson 2024, Gorsane 2022, Yu 2022, Nweye 2022, Vázquez-Canteli 2020, Pinto 2021, Pigott 2022, Savino 2025), corregir Kuba (ICLR 2022) y Zhong (JMLR 2024, 25(32), 1-67), y añadir EM.110, ASHRAE 90.1, NBR 15220, RM 439-2024 y Osinergmin 070-2026.
- [x] `docs/architecture/flujo.md`: 14 edificios y 3 backends (WP-DOCS); cap1-cap7 y `referencias.md` actualizados.
- [ ] Auditoría independiente del trabajo de WP-ENV, WP-TRACE y WP-NB antes de integrar.

## Integración y publicación (FR-018.7)

- [x] Ruff (`ruff==0.15.17`) sobre `uc3m tests tools/ops scripts/quality`: limpio.
- [ ] Suite completa en serie: `tests/fresh_training`, `tests/contract`, `tests/unit`, `tests/integration`, `tests/ops` y las pruebas de `CityLearn/tests`.
- [ ] `python tools/skills/validate_skills.py`.
- [x] Reanudación exacta en trial15 (auditoría 2026-12-05, D-M3-48): la caché de CSV perdía la tarifa de exportación al reanudar; corregido en CityLearn `2f8f0a43` con su prueba, y `tests/contract/test_exact_resume_*.py` en verde.
- [x] Commit y push de los forks CityLearn y `external/MAAC` (HARL no cambia) antes de actualizar el repositorio padre. MAAC publicado: `d40003a` en `chore/integrar-limpieza-diagnosticos`.
- [x] Commit del padre con rutas explícitas, sin `.agents/` ni `scripts/thesis_doctoral_sections.py`.
- [x] `prepare` de `factura_v22` (2026-12-05, sobre `e13ac711`; CityLearn `460507aa`), ZIP con `tools/colab/build_colab_bundle.py` y publicación con `tools/colab/publish_bundle_to_drive.py`, retirando el ZIP de v21 a `_retired/`.
- [x] Tutorial, STATUS, runbook y `outputs/README.md` con el commit y el ZIP de v22 (`iquitos_factura_v22_e13ac711_colab_modular_overlay.zip`, sha256 `7f27c086…`, 2578 archivos); commit de registro y push. Dos preparaciones previas se apartaron sin lanzarse y sus ZIP quedaron en `MADRL_campaigns/_retired/`: `dab0b624` no pasaba la trazabilidad de D-M3-48, y `54050783` llevaba seis pruebas que aún suponían trial14 y no tenía la cadena completa de D-18.16.
- [ ] CI de GitHub en verde sobre el commit de registro.
- [x] D-18.16 (propietario, 2026-12-05): la celda 7.2 corre la campaña entera (congelado tras la HPO, `confirm`, `sensitivity` y cierre en validación y prueba) con autorización vigente de las cinco etapas; pruebas `test_tutorial_runs_the_whole_campaign_in_one_execution`, `test_tutorial_relaunch_reuses_the_freeze_the_analyses_and_the_selection` y `test_tutorial_a_refused_closing_step_stops_the_campaign`.
