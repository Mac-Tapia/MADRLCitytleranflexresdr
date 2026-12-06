# Traspaso entre sesiones — remediación MADRL (2026-11-01)

> **Registro histórico** (nota del 2026-12-06): las campañas y datasets que este documento llama vigentes ya no lo son; el estado vigente está en `specs/STATUS.md` y `configs/experiments/iquitos.yaml`.

Nota para cualquier sesión (Revisor A, Revisor B u otra) que retome este trabajo. Describe
quién escribe qué, los contratos acordados entre sesiones, el estado verificado y lo
pendiente. No sustituye a [specs/STATUS.md](../../specs/STATUS.md) ni acredita
aceptación científica: `implementation_ready_for_training=false`,
`scientific_acceptance=false`.

## Reglas que siguen vigentes

- Ejecutar `powershell -ExecutionPolicy Bypass -File scripts/verify_project_context.ps1` antes de editar u operar con Git.
- **Un solo escritor por archivo.** Antes de tocar un archivo de otra sesión, pedirlo por mensaje (`ListAgents` → `SendMessage`).
- **Sin commits ni push** salvo autorización explícita del usuario en esa sesión. El árbol tiene cientos de cambios concurrentes: nunca `git add -A`.
- `resource_authorization.authorized_stages` está vacío: no se entrena, ni local ni en Colab, sin autorización del usuario. Superado el 2026-12-04 (SPEC-018 D-18.1): la autorización del 2026-12-03 era para `factura_v21`, retirada sin lanzarse; `factura_v22` exige la autorización por etapa del propietario (FR-018.4) y ninguna etapa está autorizada (sección del 2026-12-04).
- **Deriva de fuentes:** `run_stage` y la CLI recalculan la identidad de entradas (`uc3m/application/training/integrity.py`). Mientras otra sesión edita fuentes, los tests que preparan y luego ejecutan una etapa pueden fallar con `campaign inputs refused: source_changed`. Es el comportamiento correcto; se repite el test aislado. La suite integral solo vale sobre un corte estable.

## Planes

| Plan | Ejecutor | Estado |
|---|---|---|
| [remediacion_auditoria.md](remediacion_auditoria.md) (P00–P18) | sesión `madrlcitytleranflexresdr-ff` | P00, P02, P03, P08, P09, P12 hechos; P01, P10, P11 parciales; P16–P18 bloqueados por autorización |
| [entrenamiento.md](entrenamiento.md) (T0–T14) | sesión `madrlcitytleranflexresdr-d8` | en curso (ver esa sesión) |
| [cuaderno_colab.md](cuaderno_colab.md) | `-ff` (Tarea 7 y contrato) + agente del generador de `-d8` | Tarea 7 hecha; contrato 29/29 en verde con el generador actual |

Registro detallado de decisiones (`Ruling:`) de `-ff`: `.superpowers/sdd/remediacion_auditoria/progress.md` (ignorado por Git, local).

## Propiedad de archivos

**Sesión `-ff` (esta nota):**
`uc3m/application/training/integrity.py`, `uc3m/application/training/fresh_campaign.py` y `cli.py` (traspasados por `-d8`), `model_selection.py`, `scientific_evaluation.py`, `uc3m/application/thesis/evidence_registry.py`, `uc3m/multicriteria/stats_tests.py`, `uc3m/domain/pareto.py`, `uc3m/reward/hphi.py`, `uc3m/algorithms/factory.py`, `uc3m/data/adapters/{local_csv,remote_http}.py`, `deploy/inference/{app,model_loader,test_app}.py`, `deploy/plant_adapter/modbus_adapter.py`, `deploy/docker-compose.yml`, `tools/ops/capture_modernization_baseline.py`, `tools/eval/build_campaign_statistical_report.py`; tests `tests/fresh_training/{test_campaign_integrity,test_attempt_acceptance,test_fresh_results_catalog,test_pipeline,test_statistical_input_gate,test_evidence_promotion,test_inference_demo_fence}.py`, `tests/ops/test_colab_notebook_cells.py`.

**Sesión `-d8`:** `fresh_analysis.py`, `fresh_acceptance.py`, `fresh_tuning.py`, `frozen_evaluation.py`, `kpi_contract.py`, `policy_inference.py`, `native_entrypoint.py`, `drive_sync.py`, `uc3m/application/dataset/provenance.py`, `configs/` (salvo el bloque `optimizer_owners`, consumido por `-ff`), generador Colab `tools/colab/*`, el `.ipynb`, CI y `pyproject.toml`.

**Sesión `-73`:** `uc3m/application/training/phases.py` (en curso).

**Revisor B (I08, plan [remediacion_integrada.md](remediacion_integrada.md)):** `uc3m/application/pipeline.py` y `uc3m/application/evaluation/results_catalog.py`, cedidos por `-ff` el 2026-11-01 por decisión del usuario (opción a). `-ff` queda como auditor cruzado de I08 en solo lectura: al recibir el `cut_id`, ejecuta `docs/audits/addendum_auditoria_20261101/reproductions.py` (P1, P4, P5) y revisa el diff. `deploy/inference/*` y `remote_http.py` siguen siendo de `-ff`.

## Contratos acordados (no cambiar sin avisar a la otra parte)

- **Entradas de campaña:** `prepare_campaign` registra `manifest['inputs'] = {nombre: {kind, path, sha256}}`; `run_stage` y la CLI rechazan si algo cambió (`campaign_inputs_changed`, exit 2).
- **Evidencia de intento:** la única válida es `<attempt_root>/learning_evidence.json` escrita por el proceso hijo; ausente o distinta de lo devuelto → `evidence_not_persisted`. Regla única: `fresh_acceptance.attempt_evidence_reasons(...)`; owners esperados en `configs/algorithms/native.yaml` → `optimizer_owners` (HAPPO `actor_agent{i}`+`critic`, MASAC 4 compartidos, MATD3 `policy_{i}/actor`+`policy_{i}/critic`, MAAC `maac_agent{i}_policy`+`maac_critic`).
- **Relanzamiento (Colab/Drive):** `run_stage` reutiliza el intento completo que pasa `fresh_acceptance.treatment_trust_reasons`; el resto recibe `try_NN` nuevo desde el episodio 0. `completion.json` y `<etapa>_result.json` se publican con `write_json_atomic`.
- **Evaluación:** `<attempt_root>/evaluation/<split>/kpi_report.json` + `evaluation_manifest.json = {"files": {"kpi_report.json": sha256}}`; `context = {campaign_id, treatment_id, algorithm, scenario, seed, split}`. `evaluate_frozen(..., adapters=citylearn_frozen_adapters())`.
- **Pipeline posentrenamiento:** `python -m uc3m.application.pipeline {status|freeze|evaluate|analyze|deliver} --manifest M [--stage] [--split] [--config] [--destination] [--workers N]`; última línea JSON; exit 0 ok/incomplete, 2 rechazo. `pipeline.py` es raíz de composición; nunca entrena.
- **Cuaderno Colab:** celdas con marcador `# [C1]…# [C11]`; contrato en `tests/ops/test_colab_notebook_cells.py`.
- **Presupuesto por fase (decisiones del usuario «Ejecución + buffers», «Congelar por etapa», «No congelar» paralelismo):** los buffers ajustados al reparto en paralelo (`phases.phase_budget`, reglas `phase_buffer` de `native.yaml`) se congelan por etapa en `stages/<etapa>_budget.json` en el primer `--execute` autorizado y son identidad del tratamiento; nunca se redimensionan (un runtime que no los soporta rechaza la fase con `insufficient_resources`). Trabajadores, `torch_threads`, fracción CUDA y parte de RAM/VRAM se recalculan en cada runtime, no son identidad, viajan al hijo por `UC3M_TORCH_THREADS`, `UC3M_CUDA_MEMORY_FRACTION`, `UC3M_WORKER_RAM_GIB`, `UC3M_WORKER_VRAM_GIB` y quedan en `resolved_treatment.json` (`execution`) y en `<etapa>_result.json` (`launch_history`). Pendiente de `-d8`: valores `phase_buffer` y que `native_entrypoint` use esas variables.

## Pendiente

1. ~~Fases de entrenamiento~~ **hecho (`-ff`)** (sustituido el 2026-12-03 por una sola fase `[[HAPPO, MATD3, MAAC]]`, SPEC-015 D-M3-26 y D-M3-27): `training_phases: [[HAPPO, MASAC], [MATD3, MAAC]]` en `configs/experiments/iquitos.yaml`, validado en `load_campaign_config` y registrado en el manifiesto. `run_stage(..., workers=int|lista por fase)` ejecuta con `phases.run_phases`, omite fases sin tratamientos en la etapa, no arranca la Fase 2 si la Fase 1 no quedó completa y serializa `create_attempt`/`treatments.json` con un `threading.Lock`. `cli --stage prepare` imprime `phase_plan` (tratamientos y trabajadores por fase) y `measured_resources`; `--execute` usa esos trabajadores. Un error dentro del learner queda como tratamiento fallido (`error`), no como excepción. Tests: `tests/fresh_training/test_stage_phases.py`.
2. Suite integral `tests/fresh_training` sobre un corte de fuentes estable (pedirlo a `-d8`).
3. P10 restante: columnas de fase/semilla/aceptación en `uc3m/presentation/training_panel.py` (respetar loopback, solo GET, `no-store`, 404 ante traversal).
4. `deploy/docker-compose.aws.yml` sigue publicando puertos en todas las interfaces: decisión del usuario (infraestructura pública).
5. Requieren autorización del usuario: P16 (campañas), ensayo real de desconexión/restauración en Colab (P11), P17 (Word), P18 (operación).

## Entrada propia del Revisor A: dataset v4 y relevo, 2026-11-02

- **Orden del propietario (2026-11-02):** hacer la opción A y continuar lo que estaba haciendo el Revisor B. Revisor A pasa a ser el único escritor de las tareas del Revisor B mientras esa sesión no retome. Última escritura observada del Revisor B en este repositorio: 08:43 (America/Lima). Si esa sesión retoma, debe leer esta entrada y coordinar antes de escribir.
- **Alcance reservado para el dataset:** `configs/dataset/bess_design_rule.yaml`, `tools/dataset/{build_fresh_campaign_dataset,size_der_microgrids,compare_campaign_baselines}.py`, `tests/fresh_training/{test_dataset_bess_rule,test_dataset_realism,test_temporal_contract}.py`, `tests/remediation/test_d01_baseline_compare.py`, `data/campaigns/iquitos_v4/`.
- **Alcance tomado del Revisor B:** puerta de pruebas R008 (`uc3m/application/training/{gate_report,gate_pytest}.py`, `scripts/quality/run_fresh_training_gates.ps1`), L2-003, S8, mantenimiento L2 y validación integrada.
- **Estado:** en curso. Sin commits. `iquitos_v4` construido: `dataset_hash` `eb75eaa0d755…`, 7 puertas en verde, recorte entregado al 100 % en todos los edificios del sitio de entonces en la verificación con serie conocida. `iquitos_v1`, `iquitos_v2` e `iquitos_v3` no se tocan. `authorized_stages` sigue vacío.
- **Bloqueo:** S7 no se cumple (R-A-142, R-A-143). Responsable: propietario, decisión D02. No reconectar la configuración a v4 (S9) antes de esa decisión.
- **Siguiente acción:** terminar los baselines de S10 con el catálogo declarado, reproducir los cuatro fallos de `test_same_ev_services_and_initial_energy` y ejecutar la puerta real sobre un corte estable.

## Entrada propia del Revisor B: c20261101i01, actualización 2026-11-02

- **Proyecto y corte:** `D:/MADRLCitytleranflexresdr`, origen esperado verificado, worktree `.`, rama `fix/madrl-traceability-docs`, HEAD `d55c6c6286a0f66e4909f76fc3f342ae150d703f`. El árbol contiene cambios anteriores y actuales; esta entrada no atribuye al Revisor B todos los cambios observados.
- **Responsable:** Revisor B `/root`, integrador y único escritor canónico del plan por decisión expresa del usuario. Asignaciones anteriores de archivos propios del plan quedan cedidas a esta sesión; se conservan aquí como historia. `/root/final_review` revisa sin escrituras. Implementadores aislados: `/root/i13_data_impl` posee solo cuatro módulos Stage de datos y sus pruebas; `/root/i13_stats_impl` posee seis módulos Stage estadísticos y sus pruebas. Root posee wrappers, RBC, telemetry, KPI auxiliar, gate, freezes y delivery. Stage: `.superpowers/sdd/remediacion_integrada/i13_stage`; no hay escritores concurrentes de un mismo archivo.
- **Estado:** en curso, implementación I13 tras revisión semántica L1 de 122 archivos propios (19 hallazgos adicionales). El corte canónico ya terminó; los parches nuevos se preparan aislados, se revisan y solo root los integra verificando SHA contra seed_manifest. Se preservan cambios previos y evidencia. No se declara revisión semántica completa de los 773 archivos del alcance general.
- **Decisiones y permiso:** se conserva v1 y se documentan las diferencias con el PT. El usuario autorizó expresamente cambios acotados en `CityLearn/citylearn/citylearn.py`, `CityLearn/citylearn/internal/runtime.py`, `CityLearn/citylearn/internal/kpi.py` y `external/HARL/harl/common/valuenorm.py`. Fueron aplicados con respaldo/hash. Permite las regresiones y microentrenamientos; `authorized_stages=[]` canónico sigue sin autorizar campañas anuales. No cubre otros archivos externos, Word, infraestructura pagada ni publicación.
- **Puerta de validación:** `data/maintenance/gates/fresh_profile_20261102T112634787Z.{xml,json,sources.json}` terminó con 632 casos, 628 aprobados, cuatro fallos de igualdad de entradas exógenas, cero errores y cero omitidos; fuentes estables. Los cuatro aprendices completaron el microentrenamiento, pero la puerta de software fue rechazada. Corregir y revalidar, sin promover este resultado a aceptación científica.
- **Evidencia y entrega:** [informe de ejecución](../audits/ejecucion_remediacion_20261101/informe.md), [acta por tarea](../audits/ejecucion_remediacion_20261101/evidencia.md), [recibos de dependencias](../audits/ejecucion_remediacion_20261101/dependency_application.json) y [fundamento científico](../audits/ejecucion_remediacion_20261101/fundamento.md). Las pruebas focalizadas pasan; el perfil completo anterior de627casos quedó rechazado y se conserva. La aceptación científica y operacional permanece falsa.
- **Protocolo global leído:** `C:/Users/Lenovo Legion/.agents/COORDINATION.md` y `C:/Users/Lenovo Legion/.agents/skills/team-agent-orchestration/SKILL.md`, por nueva instrucción del usuario. Cualquier encargo posterior debe incluir esas rutas, responsable, alcance y evidencia; la lectura no crea permiso para nuevos agentes o cambios ajenos.
- **Siguiente acción del Revisor B:** corregir guard del test S3 (incidente contenido y limpieza acotada autorizada completada; recibos I13/incident_s3), reproducir/corregir I13, revisar parches y ejecutar validación integrada. Las campañas anuales, Colab real, Word y operación conservan sus límites y no se autorizan por esta cesión.

## Entrada propia de la sesión `-e0`: módulo 1, 2026-11-04

- **Orden del propietario (2026-11-04):** «desbloquea y termina». Se toma como cesión de `tools/dataset/build_fresh_campaign_dataset.py` para el cambio acotado de SPEC-013. El resto de la reserva del Revisor A no cambia.
- **Hecho, sin commits:** SPEC-013 y su plan; `uc3m/domain/tariffs.py`, `uc3m/adapters/osinergmin/`, `uc3m/application/dataset/tariff_crosscheck.py`, `tools/dataset/ingest_osinergmin_pba.py`, `data/tariffs/osinergmin/`. En el constructor: importación, `BUSBAR_CSV`, rechazo en `energy_rate_ctm`, `audit/tariff_crosscheck.json` y puerta `tariff_crosscheck`.
- **Efecto para otras sesiones:** una construcción nueva requiere `data/tariffs/osinergmin/busbar_electro_oriente.csv`; sin él, `dataset_verified` es falso. `iquitos_v1` a `iquitos_v4` no se tocaron y `authorized_stages` sigue vacío.
- **Sin ejecutar:** el constructor completo con la puerta nueva.
- **Factura D02 (2026-11-04):** decisión del propietario. `uc3m/application/evaluation/bill_cost.py` y `data/tariffs/osinergmin/bill_tariffs.csv` (612 tarifas) dan el eje de costo `bill_cost_total`. **Efecto para otras sesiones:** `compute_fresh_kpis` sin `extra_measures=bill_measures(...)` deja el KPI primario no disponible y el informe rechazado; `frozen_adapters` ya las inyecta. La recompensa no cambia (D04).
- **Puerta completa (2026-11-05):** una corrida quedó 8,6 h sin resultado porque Windows suspendió el equipo por inactividad de 00:15:59 a 07:08:52. La puerta ahora evita esa suspensión, escribe `data/maintenance/gates/<corte>.execution.progress.jsonl` mientras corre y corta una prueba tras 2 h, dejando la pila en `<corte>.execution.hang.txt`. Sin suspensión tarda 1 h 2 min con 1 573 pruebas. No cerrar la tapa durante una corrida: suspende igual, aunque queda registrado como hueco.
- **Dependencias:** `gymnasium` y `pettingzoo` se declaran en los extras `train` y `all`. `uv.lock` se regeneró porque fijaba `numpy` 2.x contra `numpy<2.0` y no tenía `pypdf`. Ahora fija `numpy` 1.23.5, como `CityLearn`. `gym` queda fuera del bloqueo a propósito: `uv` no puede construir `gym==0.20.0`, que siguen fijando `requirements.txt` y el notebook (`[tool.uv]` en `pyproject.toml`).
- **Cierre del módulo 1 (2026-11-05):** puerta `-Scope Repository` aprobada sobre `0e7657bc`, 1 577 pruebas en 1 h 45 min (`data/maintenance/gates/Repository_profile_20261105T155129670Z.json`). El tiempo depende de la carga del equipo: 61 min con menos procesos concurrentes y más del doble compartiendo memoria con otro proyecto. Siguiente: módulo 2.
- **Publicación:** se excluyen `data/maintenance/integracion/*/D01/discarded/` (facturas crudas; el repositorio es público) y `external/MAAC/.git_commit_msg.tmp`.

## Entrada propia de la sesión `-e0`: módulo 2, 2026-11-05

- **Hecho:** SPEC-014. `iquitos_v5` (`fresh_iquitos_20261105_v5`) es la campaña activa en `configs/experiments/iquitos.yaml`; `iquitos_v1` a `iquitos_v4` no se tocaron.
- **Efecto para otras sesiones:** las pruebas leen `data/campaigns/iquitos_v5`, que no se versiona salvo sus JSON. Una copia sin ese dataset debe reconstruirlo con el runbook (unos 50 min con red) y `split_campaign.py`.
- **Superado el 2026-12-04 (SPEC-016 D-V6-73):** el propietario quitó la cota FV ≤ carga anual. La FV llena el techo útil (Area_Techada_m2 × 0,63) en los 14 edificios, y el excedente va al BESS o a la red pública, pagado a la tarifa de exportación de D-V6-69 (componente de generación, 0,3335 S/kWh; el crédito de exportación 1:1 del registro anterior también queda superado). Registro anterior: **Decisión que acota otras del propietario:** `pv.max_pv_to_load_ratio = 1.0` (D-M2-1). El área de 0,63 y el crédito de exportación 1:1 siguen; subir el valor relaja el límite.
- **Defecto de Linux corregido:** `fresh_policy._under` rechazaba toda entrada de campaña en rutas absolutas POSIX. Afectaba a Colab.
- **Pendiente:** entrenar sin el edificio de factura sintética (fuga de 2023; salió del sitio con D-V6-62), D04 y los supuestos económicos sin fuente.
- **Cierre del módulo 2 (2026-11-06):** puerta aprobada sobre `f27b8592`, 1 612 pruebas en 46 min. S6, S8 y S9 cumplen; S10 y S11 parciales (tabla de `remediacion_integrada.md`).

## Entrada propia de la sesión `-e0`: módulo 3, pausa del 2026-11-06

El propietario suspendió el equipo. Ninguna prueba ni proceso quedó en marcha.

- **Commits locales, sin publicar desde `ad8bbae0`:**
  - De esta sesión: `fc1fdd95` (D-M3-5, capacidad del autor), `a2740ac1` (FR-015.4, cancelación de hijos), `646b2f8d` (FR-015.5, estado de entrenamiento) y `a9b5620c` (FR-015.6, recompensa por edificio y cuadre por paso, más las decisiones de D03).
  - Previos: 13 commits, hasta `a7733a6b`.
- **En curso, sin commit: FR-015.7 (D03, D-M3-6, interfaz nativa con máscaras).**
  - **Archivos:**
    - Submódulo `CityLearn/`, sin commit ni push: `scripts/citylearn_v3_training_common.py`, con `discrete_action_rows_by_agent`, `discrete_action_mask_by_agent` y `discrete_action_map()`; `get_avail_agent_actions` con la máscara; MAAC con un espacio por agente y `global_discrete_index`. También `scripts/train_citylearn_v3_maac.py` y `scripts/train_citylearn_v3_masac.py`, que registran el mapa en los hiperparámetros.
    - Repositorio principal: `configs/algorithms/native.yaml` (limitación D03 de HAPPO y MATD3), `uc3m/adapters/citylearn/policy_inference.py` (máscara de MASAC y fila global de MAAC), `tests/fresh_training/test_frozen_evaluation.py` y `tests/fresh_training/test_action_masks.py`, que es nuevo.
  - **Verificado antes de la pausa:** 29 pruebas en verde de `test_frozen_evaluation.py` y `test_action_masks.py`. No se completó la tanda conjunta con `test_real_learning.py`, que se detuvo antes de la suspensión y queda sin resultado.
- **Al retomar:**
  1. Ejecutar `verify_project_context.ps1`.
  2. Repetir la tanda: `test_action_masks`, `test_author_capacity`, `test_campaign_contract`, `test_runtime_requirements`, `test_learning_observer`, `test_real_learning` y `test_frozen_evaluation`. Debe correr sola: un simulador lanzado en paralelo toca la caché antigua y el fixture lo rechaza.
  3. Commit en CityLearn y push a `origin` (fork Mac-Tapia).
  4. Commit en el repositorio principal, con la referencia del submódulo actualizada.
  5. Puerta `-Scope Repository`, CI y push. Con eso se cierra el módulo 3.
- **Cierre del módulo 3 (2026-11-06):** FR-015.7 hecho y publicado (CityLearn `387f9c42`, principal `567a8506`), con `continuous_action_map()` para HAPPO y MATD3. Tanda del módulo, 100 pruebas; puerta `Repository` aprobada sobre `567a8506`, 1 660 pruebas en 30 min. Revisión independiente: I-1 a I-3 corregidos en `e5ae4d4f` (puerta 1 663 pruebas); menores M-1 a M-7 diferidos al módulo 3b: sondeo HAPPO sin cerrar y caché no atómica, mapa MAAC con fila global, modos shared/cartesian sin filas válidas, `step_discrete` sin máscara, reanudación MAAC sin tamaños, entropía objetivo de MASAC con 9 acciones, salidas inertes en el crítico MATD3 y el log-prob HAPPO. Plan de los módulos siguientes: [implementacion_completa.md](implementacion_completa.md).
- **Siguiente:** SPEC-016 (`iquitos_v6`), con D-V6-13: una acción por equipo, sin agrupar cargadores.


## Entrada propia de la sesión `-54`: módulo 3b, 2026-11-07

- **Publicado:** principal `24e85aee` y CityLearn `943f9f92`. Incluye D-V6-49 (observación de cargadores por clase), D-M3-8 (MASAC solo con `rnn_hidden_dim` 128) y la campaña activa en `iquitos_v6`.
- **Commits locales sin publicar:**
  - Principal: `064c3345` (recompensa con factura, D-V6-50) y `ee3345bc` (puerta de recorte del BESS siempre activa en v6).
  - CityLearn: `5e62c5f5` (`citylearn/v3/bill.py` y término `cost_peak_billing`), `fa6b2991` (prueba de acciones de Building_1) y `96dfe888` (nombres de KPI de dos términos).
  - Para publicar: primero CityLearn, después el principal.
- **Decisiones del propietario de hoy:**
  - D04 con el eje de costo en tercios (D-V6-50).
  - Aire acondicionado aplazado como acción (D-V6-51), porque no hay modelo térmico validable.
  - Reconstruir el dataset como `iquitos_v6_trial7` y activarlo.
- **Dataset activo:** `iquitos_v6_trial7`, con hash `ca01c2f3…` y 12/12 puertas.
  - Los splits copian ahora `bill_tariff_Building_<b>.csv`, porque el esquema los referencia.
  - `iquitos_v6` y `iquitos_v6_trial6` se conservan. `trial6` no tiene la puerta `bess_rule_shaves_peak`: el constructor la omitía sin `--bess-design-rule`.
- **Memoria de MASAC sobre `trial7`:** obs 37, estado 599 y 87 acciones. Requiere 25 GiB de RAM y 53 GiB de VRAM con `rnn_hidden_dim` 128.
- **Defecto propio corregido:** el rastreador de factura indexaba con el paso relativo del episodio y guardaba los meses del primer episodio. Lo detectó el microentrenamiento de HAPPO (IndexError 168 de 168); ahora usa la fila inicio + t y relee los meses en cada paso.
- **Humo de los 4 MADRL:** `test_real_learning.py` corre ahora sobre la campaña activa (antes estaba fijo en `iquitos_v5`). Pasa sobre `trial7`: 8 pruebas, con actualizaciones observadas y `training_state.pt`. Tanda amplia: 224 pruebas en verde. Recorrido anual con acciones cero: 8 760 pasos sin aserciones.
- **Pruebas nuevas:** `test_v3_bill_reward.py` (7), `test_v3_tuple_contract.py` (7) y `test_decision_traceability.py` (5, de la tarjeta trace-14 con implementador acotado, revisada aquí).
- **Pendiente del módulo 3b:**
  - Fila 12, rejilla común de acciones (D-M3-7, a confirmar).
  - Etiquetar los 35 identificadores implementados sin etiqueta (ver `governance/decision_traceability.yaml`). Las etiquetas en entradas del constructor cambian la huella de fuentes del dataset, así que van antes de la próxima construcción.
  - Puerta `-Scope Repository`, CI y STATUS final.
  - Confirmar las reglas P-V6-15 a P-V6-24 y P-017-1 a P-017-6.

## Entrada propia de la sesión `-54`: módulo 3b, 2026-11-08

- **Decisiones del propietario:**
  - SPEC-016: D-V6-52 a D-V6-55 (modelo térmico 5R1C anclado a la factura, confort no peor que hoy, re-destilación de picos con la refrigeración).
  - SPEC-015: D-M3-9 (se confirma la rejilla común) y D-M3-10 (5 niveles en lugar de 11).
  - Autorización para editar `external/MAAC` y `external/MARL`.
- **Dataset activo:** `iquitos_v6_trial10`, 12/12 puertas, hash `b8466b46…`.
  - `trial8` falló `csv_integrity`, `peak_contrast` y `bess_rule_shaves_peak`; `trial9` solo `bess_rule_shaves_peak`. Los defectos se corrigieron en la auditoría de columnas, en la re-destilación y en la métrica de recorte.
- **Hallazgos del 5R1C:**
  - Solo 5 edificios del sitio de entonces cumplen ASHRAE G14 frente a la física del inventario.
  - Con la refrigeración facturada, Building_6, Building_10 y Building_12 casi nunca están a 26 °C o menos.
  - Se declara «calibrado a facturas, no validado».
- **Memoria de MASAC con la rejilla común:** 50 GiB de RAM y 74 GiB de VRAM, al borde de la A100 (74,5 GiB).
- **Pendiente:**
  - Etiquetar las decisiones sin etiqueta.
  - Confirmar las reglas P.
  - Publicar los commits locales (CityLearn, MAAC, MARL y principal).
- **Cierre del pendiente (2026-11-08):**
  - Etiquetadas en su código 34 decisiones; solo P-V6-13 queda pendiente, porque es una tolerancia de prueba.
  - El propietario confirmó P-V6-15 a P-V6-25 y P-017-1 a P-017-6.
  - Las fuentes del constructor de `iquitos_v6_trial10` difieren de las actuales solo en comentarios.
  - Sigue abierto: datos medidos para validar el 5R1C con ASHRAE G14.
- **Espacio liberado (2026-11-08):** por decisión del propietario se borraron los datos de `iquitos_v6`, de `trial1` a `trial9` y los crudos de CU-BEMS. De `iquitos_v6` y `trial7` quedan sus 6 JSON. Corrige lo dicho arriba sobre conservarlos.

## 2026-11-08: preparación del piloto en Colab

- **Dataset activo:** `iquitos_v6_trial13`, 13/13 puertas, hash `a09e83dd…`. Reúne D-V6-56 a D-V6-61: capacidad térmica medida, facturas corregidas, segundo suministro de un edificio retirado después (D-V6-62), clima de la estación de Iquitos, y temperatura, horario, feriados y ventilación natural por función. Temperatura de 18 a 25 °C en operación (máx. 25,0; mín. global 19,3); fuera de horario el máximo es 34,5 °C. `trial10`, `trial11` y `trial12` quedan como anteriores.
- **Bloqueos del piloto corregidos:**
  - El piloto de MASAC lleva `--rnn-hidden-dim 128`, su único candidato (`single_candidate_arguments`).
  - La autorización de cada etapa es `--owner-authorized`, que deja constancia en `stages/owner_authorizations.jsonl`. `authorized_stages` sigue vacío y no se edita, porque el YAML forma parte de la identidad de la campaña. El registro prueba un lanzamiento, no una decisión: la decisión del propietario se escribe aquí, con fecha y etapa.
- **Cuaderno:** cifras de requisitos leídas de `native.yaml`; C9 antes de C8; C8 copia a Drive; una copia fallida se avisa; C6 guarda el pico de VRAM de la etapa.
- **Memoria de MASAC:** 50 GiB de RAM y 74 GiB de VRAM, las mismas formas que `trial10`. El candidato 256 necesitaría 105 GiB (95,07 × 1,10); los 84 GiB citados antes eran de `trial7`. D-M3-8 no cambia.
- **Límite conocido:** el piloto de 3 episodios no alcanza el lote de 32 episodios del crítico de MASAC, así que su pico de VRAM no es el máximo de la campaña.
- **Herramientas (tarea 5.2):** 7 más retiradas. Quedan 3 obsoletas con un bloqueo registrado en `retention_blocker` del inventario.
- **Decisiones del propietario (2026-11-08):**
  - Retira los cuatro skills legados (ninguno tiene licencia verificable). Tarea 7.1 cerrada.
  - Las 3 herramientas obsoletas con bloqueo y los duplicados de FR-012.4 quedan como pendientes aceptados y no impiden entrenar.
  - Acepta los arreglos del piloto: MASAC con ancho 128 y autorización con `--owner-authorized`.
  - No se esperan confirmaciones externas de facturas: D-V6-20 quedó cerrada por D-V6-58. El propietario pidió después ajustar al lugar (clima, horarios, feriados, 18 a 25 °C, ventilación natural), lo que llevó a `trial13`.
  - Añadir la barrera: `test_2025` solo se abre tras seleccionar el modelo en validación.
  - Aún no tiene Colab Pro: no se lanza ninguna etapa hasta que lo tenga y la autorice por escrito.
- **D5 y D6 sí se corrigen antes del piloto:** `tools/eval` y `uc3m` entran en la identidad de la campaña, y cambiarlos después de prepararla invalidaría los intentos.
- **D7 cerrado:** el propietario decidió el 2026-11-08 que todos los edificios del sitio anterior a D-V6-62, incluido el de factura sintética, entrenan en todas las etapas; no hay campaña sin ese edificio y su sensibilidad queda solo en la evaluación (D-M2-4).
- **Abierto, sin bloquear el piloto:** D15, D16 y los documentos dudosos de FR-012.4. Ver `modulo8_campana.md`, sección 9.
- **Ninguna etapa está autorizada** y nada se ha ejecutado en Colab.

## 2026-12-03: campaña `factura_v21`

> Superado el 2026-12-04 (SPEC-018 D-18.1): `factura_v21` se retiró sin lanzarse y la sustituye `factura_v22` (sección siguiente). Este registro se conserva como histórico.

- **Campaña vigente:** `fresh_iquitos_20261203_factura_v21` (alias `iquitos_factura_v21`, `configs/experiments/iquitos.yaml`). La v20 (`iquitos_v6_trial13`, sitio anterior a D-V6-62) queda como corte anterior: su cribado se detuvo porque no aprendía.
- **Dataset:** `data/campaigns/iquitos_v6_trial14`, 14 edificios y 14 agentes (Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13). Los tres edificios sin factura medida completa (uno con factura sintética y dos con meses modelados) salen del sitio (SPEC-016 D-V6-62). Esto sustituye el cierre de D7 del 2026-11-08: ya no hay entrenamiento con el edificio de factura sintética. El hash del dataset está pendiente; ver `specs/STATUS.md`.
- **Algoritmos:** compiten HAPPO, MATD3 y MAAC. MASAC se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`): es mSAC (Pu et al., 2021), diseñado solo para SMAC con acciones discretas, y su mezclador del autor es lineal y monótono (Q_tot = Σ|w_i(s)|·Q_i + b(s)), que no representa el acoplamiento del pico coincidente. En `factura_v20` no aprendió (coste +48 %, pico +160-180 % frente a no controlar). Trabajo futuro: evaluarlo con las correcciones de D-M3-24 y un mezclador no monótono. Retiro total (orden del propietario, 2026-12-03): el backend `external/MARL`, el entrenador, el adaptador y las pruebas de MASAC se eliminan del repositorio; la tesis tiene 3 MADRL.
- **Correcciones de aprendizaje (D-M3-24):** MATD3 actualiza en cada paso, con ruido 0,25 y 3 episodios de calentamiento; HAPPO usa 4 minilotes; MAAC no cambia. El piloto tiene una compuerta de aprendizaje (`stages/pilot_learning_gate.json`; la CLI sale con 3 si no aprende). El cribado entrena cada candidato una vez en E1 con la semilla 901: 8 configuraciones por algoritmo, 24 intentos.
- **Recompensa (D-M3-25):** perfil `thesis_indicators_v8`. Cada término y cada eje se normalizan por su magnitud media sin control, así que sin control cada eje aporta su peso de la matriz. Antes la flexibilidad era ~94 % de la parte ponderada.
- **Selección:** un solo ganador (D-M3-24): `winner` inferencial o, si las pruebas no lo detectan, mayor hipervolumen medio en validación (`winner_basis`).
- **Fases y reservas (D-M3-27):** una sola fase `[[HAPPO, MATD3, MAAC]]` en una H100. Reservas de RAM/VRAM del piloto de la v20 × 1,10: HAPPO 4/1 GiB, MATD3 10/1 GiB y MAAC 5/4 GiB, con un piso de RAM de 4 GiB. Al terminar un intento entra el siguiente pendiente que quepa en la memoria libre.
- **Reanudación (D-M3-14):** un corte continúa desde el último episodio completo; ya no rige «cada intento empieza en el episodio 0».
- **Etapas y presupuesto:** pilot → hpo_screen → hpo → freeze → confirm → sensitivity, con pilot=3, hpo_screen=24, hpo=81 (de 216 planificados), confirm=108 y sensitivity=54 tratamientos.
- **Autorización:** el propietario autorizó de forma permanente, en el chat del 3 de diciembre de 2026, pilot, hpo_screen y hpo, encadenados sin corte en la celda 7.2 (`STANDING_AUTHORIZATION`, `CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo')`). Confirm y sensitivity exigen una autorización explícita aparte. Esto sustituye «Ninguna etapa está autorizada» de la sección del 2026-11-08.
- **Estado:** campaña configurada en `configs/experiments/iquitos.yaml`; este registro no tiene constancia de que el piloto de `factura_v21` se haya ejecutado.
- **Presupuesto y lanzamiento:** ver `docs/architecture/runbook.md`.

## 2026-12-04: campaña `factura_v22` (SPEC-018)

Registro de las decisiones del propietario del 2026-12-04. El detalle y el estado de cada paquete de trabajo están en [SPEC-018](../../specs/018-campana-factura-v22/spec.md) y [tasks.md](../../specs/018-campana-factura-v22/tasks.md); las decisiones de dominio, en SPEC-015 (D-M3-*) y SPEC-016 (D-V6-*).

- **Campaña:** `factura_v22`, en preparación, sobre `data/campaigns/iquitos_v6_trial15`, en reconstrucción. `factura_v21` queda retirada, nunca lanzada (D-18.1). Hasta que el integrador propague el hash de trial15, `configs/experiments/iquitos.yaml` conserva el `campaign_id` de v21 y trial14.
- **Publicación en dos pasos (D-18.13):** primero el código corregido y verificado (forks y repositorio padre, CI en verde, sin campaña lanzable); después, con trial15 verificado, el `prepare`, el ZIP y Drive de `factura_v22` en un segundo commit.
- **Dataset trial15 (SPEC-016):**
  - FV por techo en los 14 edificios (D-V6-73): `Area_Techada_m2` × 0,63, perfil horario de pvlib `ModelChain` (SAPM), sin la cota FV ≤ carga anual de D-V6-9. El excedente va al BESS o se exporta a la red pública. El LP de MicroGrids queda solo como auditoría. Limitación: 12 de 14 edificios superan el tope de 200 kW del proyecto de reglamento de generación distribuida (RM 439-2024-MINEM/DM, no vigente; fuentes secundarias en SPEC-016).
  - Exportación pagada con el componente de generación, 0,3335 S/kWh (Osinergmin 070-2026-OS/CD), nunca al precio de compra (D-V6-69). V2G real en los 14 edificios, como supuesto de diseño sin base legal vigente (D-V6-63).
  - BESS con la regla D-V6-30 sobre la nueva FV: unos 82 MWh en total, aceptado por el propietario. Niveles −1/−0,25/0/0,25/1 (D-V6-66).
  - Renumeración (D-V6-74): Building_0 … Building_13 en el orden del inventario. Desde el 2026-12-06 (regla del dueño) es el único código de edificio del proyecto; toda tabla de edificios muestra Building_i y el nombre real de `raw/buildingcsv/building.csv` del dataset configurado.
  - Referencia sin control con la carga de VE sin gestión, a potencia nominal desde la llegada, sin V2G (D-V6-70). Cola de VE con al menos una hora fuera entre sesiones (D-V6-72).
  - Envolvente 1,0-9,0 W/m²K y apertura solar 0,32 con cotas citadas; edificios en la cota declarados uno a uno (D-V6-65, P-V6-26, D-18.12). Intensidad de carbono constante (D-V6-67).
- **Recompensa (D-V6-64):** rampa lineal, |ΔP| / media |ΔP| sin control (ya no cuadrática); `carbon_delta` y `cost_delta` con peso 0; el crítico centralizado recibe tres acumuladores diarios.
- **Algoritmos (SPEC-015):** MATD3 es TD3 (D-M3-29); el fin del *split* es un límite de tiempo (D-M3-30: MATD3 y MAAC hacen *bootstrap* desde la observación final; HAPPO usa `use_proper_time_limits` del autor, limitación declarada); HAPPO hace 12 iteraciones PPO por año (D-M3-31); MAAC pondera la entropía por rama (D-M3-32); la compuerta robusta del piloto usa 3 semillas (9 intentos) y el cribado 72 intentos (D-18.3, D-M3-24(6) enmendada, D-M3-36).
- **Cifras:** las cifras por edificio de trial15 (kWp, MWh, BESS) no son definitivas hasta que el dataset pase todas sus puertas (FR-018.3). Los capítulos llevan la nota «Cifras de trial15 pendientes de la reconstrucción con D-V6-74; se actualizan al verificar el dataset (SPEC-018 D-18.13)».
- **Autorización:** ninguna etapa de `factura_v22` está autorizada; cada una exige la autorización del propietario (FR-018.4).
