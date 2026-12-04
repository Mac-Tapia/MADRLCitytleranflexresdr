# Lote 3: 86 archivos

### examples_madrl_v3/madrl_citylearn_v3_quickstart.ipynb  (656 líneas, tracked)
  L17 [masac,four_madrl,n17]: "Este notebook sigue la estructura del `quickstart.ipynb` original de CityLearn, adaptado al proyecto **CityLearn v3 MADRL**. El simulador base sigue siendo CityLearn v2, y la capa v3 agrega Dec-POMDP
  L19 [old_dataset]: "Los ejemplos usan el dataset congelado de la campaña nueva, split `train_2023` de `data/campaigns/iquitos_v6_trial13/`. El entrenamiento se lanza solo con la CLI `uc3m.application.training.cli` y la 
  L119 [old_dataset]: "DATASET_ROOT = PROJECT_ROOT / 'data/campaigns/iquitos_v6_trial13'\n",
  L122 [old_dataset]: "ARTIFACT_ROOT = PROJECT_ROOT / 'outputs/campaigns/iquitos_v6_trial13'\n",
  L334 [four_madrl]: "HAPPO usa entrenamiento on-policy y critic centralizado desde HARL, con ejecucion descentralizada por edificio. Los cuatro MADRL se entrenan solo mediante la CLI de campaña: la celda prepara la campa
  L382 [masac]: "### Decentralized-Cooperative MADRL: MASAC\n",
  L384 [masac]: "MASAC usa una variante soft actor-critic multiagente con estado global CTDE y politica local discretizada para acoplarse a CityLearn. La celda muestra su tratamiento piloto preparado por la CLI."
  L394 [masac]: "# Muestra el plan piloto de MASAC preparado por la CLI de campaña.\n",
  L395 [masac]: "show_pilot_treatments('MASAC')"
  L483 [four_madrl]: "    print('INSTALL_SB3=False; SB3 no es necesario para los cuatro MADRL oficiales.')"
  L538 [four_madrl]: "El entrenamiento completo no debe lanzarse accidentalmente desde un QuickStart. La campaña tiene etapas en orden obligatorio: piloto, HPO (semillas de desarrollo 901-903, seleccion en `validation_202
  L584 [masac]: "custom_env = make_citylearn_v3_env(schema_path=custom_schema_path, scenario='E2', seed=seed, episode_time_steps=quick_steps, madrl_algorithm='MASAC')\n",

### examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb  (4347 líneas, tracked)
  L21 [masac,old_campaign]: "> `factura_v20` (`595b62bb`), cuyo cribado se detuvo porque no aprendía: MASAC con recompensa plana en 7 años y coste\n",
  L23 [masac]: "> MASAC se retira (SPEC-015 D-M3-26, sección 6.1). En la v21 (D-M3-24) MATD3 actualiza en cada paso, con ruido de medio\n",
  L28 [retired_building]: "> campaña termina con **un solo ganador**. El dataset retira B01, B06 y B11, los tres edificios con datos modelados\n",
  L30 [old_campaign]: "> La v20 había sustituido a `factura_v19` (`7f819400`), cuyo cribado dejó la H100 sin actividad. En la v20 (auditoría de raíz, D-M3-22 y\n",
  L36 [old_campaign]: "> `factura_v18` (`3be3b608`), cuyo cribado se cortó por falta de RAM: el adaptador de CityLearn v3 guardaba en\n",
  L41 [masac]: "> sensibilidad 20, el presupuesto con el que la HPO elige la configuración (SPEC-015 D-M3-17); la memoria de experiencias de MASAC se\n",
  L42 [masac]: "> guarda en float32 y uint8, idéntica bit a bit para el aprendiz (D-M3-15); MASAC hace 52 actualizaciones por\n",
  L44 [masac]: "> medido en la v17 × 1,10 (D-M3-16), porque la RAM medida (MASAC 16,0 y MATD3 15,5 GiB) superaba las reservas de 8.\n",
  L47 [old_campaign]: "> La v17 había sustituido a `factura_v16` (`08f14c8a`, nunca lanzada) para que un intento cortado por el fin de una\n",
  L49 [masac,old_campaign]: "> La v16 había sustituido a `factura_v15` (`d2cc673b`, detenida a los 30 minutos de su piloto): medido en local (RTX 4060, torch 2.8), MASAC\n",
  L51 [masac]: "> necesitaba ~80 GiB en la HPO y ~258 GiB en la confirmación, más que una H100. En la v16 MASAC entrena con 32\n",
  L58 [masac,old_campaign]: "> (`a9a21de7`, nunca lanzada): su pool de etapa medía la VRAM libre al entrar cada intento, y un MAAC que entraba junto a un MASAC ya crecido podía ser rechazado y detener la etapa. Desde la v15 el p
  L62 [masac]: "| Algoritmos | HAPPO · MATD3 · MAAC (MASAC retirado, SPEC-015 D-M3-26) |\n",
  L85 [masac]: "- MASAC (retirado en la v21, D-M3-26) es mSAC, SAC discreto con mezcla lineal monótona: https://arxiv.org/abs/2104.06655; límites de la factorización monótona: Rashid et al. 2020, JMLR 21(178), https
  L86 [masac]: "- Replay recurrente por secuencias con burn-in (MASAC hasta la v20, D-M3-11): R2D2, Kapturowski et al., ICLR 2019 (https://openreview.net/forum?id=r1lyTjAqYX) y DRQN, Hausknecht y Stone, 2015 (https:
  L109 [four_madrl]: "5. La campaña de tarifas registradas conserva los precios de cada edificio y requiere su propio piloto. Al cerrarlo, evalúa los cuatro intentos en **8.3**. El mismo tutorial incluye el congelado de H
  L236 [masac]: "| 0.4 | Los 3 algoritmos MADRL de `factura_v21` y el retiro de MASAC |\n",
  L351 [masac]: "        ALGS[\"3 algoritmos\\nHAPPO · MATD3 · MAAC\\n(MASAC retirado, D-M3-26)\"]\n",
  L521 [masac]: "render_mermaid(\"Diagrama 4 — Los 3 Algoritmos MADRL de factura_v21 y el Retiro de MASAC\", r\"\"\"\n",
  L529 [masac]: "    subgraph MASAC_BOX[\"MASAC — retirado de factura_v21 (D-M3-26)\"]\n",
  L871 [masac]: "    # Referencia del más exigente de factura_v21 (runtime_requirements de native.yaml; MASAC retirado, D-M3-26):\n",
  L1881 [old_budget]: "            # D-M3-12: solo entrenan los candidatos promovidos (por ejemplo 108 de 288).\n",
  L2204 [retired_building]: "**Control por edificio (D-V6-45):** el agente decide BESS, climatización y cada toma de VE. Motos y mototaxis solo cargan desde la red; las camionetas cargan y descargan hacia el edificio por V2L/V2B
  L2206 [masac]: "> **MAPPO no es baseline ni algoritmo de este flujo.** Solo antecedente metodológico de políticas compartidas; en `factura_v21` compiten HAPPO, MATD3 y MAAC (MASAC se evaluó hasta la v20 y se retiró,
  L2438 [old_campaign]: "En el piloto de `factura_v20`, con referencias fijas (25 kW de pico y 15 kW de rampa por edificio), el agente recibía bajo E1 flexibilidad −0,84, CO₂ −0,04 y costo −0,005 por paso: la flexibilidad er
  L2507 [masac]: "**Un solo ganador (D-M3-24).** La selección (`model_selection.select_best_model`) siempre nombra `winner`. Es el ganador inferencial cuando las pruebas lo detectan: domina a los otros dos en los tres
  L2523 [old_campaign]: "#### Rejilla de cada MADRL según su naturaleza y la evidencia de `factura_v20` (D-M3-24)\n",
  L2531 [four_madrl]: "| MAAC | 0.0005, 0.001 (autor) | crítico con atención y 4 actualizaciones cada 100 pasos (unas 350 por año). En el piloto de la v20, a 1e-3, pasó de −0,853 a −0,714 en 3 episodios, el aprendizaje más
  L2539 [old_campaign]: "| **HAPPO** (Zhong et al. 2024, HARL) | `external/HARL/harl/configs/algos_cfgs/happo.yaml` | `ppo_epoch` 5, `critic_epoch` 5, `clip_param` 0,2, razón PPO conjunta `action_aggregation: prod` (solo sob
  L2543 [masac]: "#### Retiro de MASAC (SPEC-015 D-M3-26)\n",
  L2545 [masac,old_campaign]: "MASAC se evaluó hasta `factura_v20` y se retira antes del piloto de la v21. La comparación conserva las tres familias: *on-policy* (HAPPO), *off-policy* determinista (MATD3) y *off-policy* de entropí
  L2552 [old_campaign]: "| Evidencia propia | En `factura_v20` no aprendió: recompensa plana en 7 años, coste +48 % y pico +160-180 % frente a no controlar |\n",
  L2554 [masac]: "Hay contraevidencia (QMIX en un edificio multizona, Chen et al., 2025; SAC continuo en CityLearn, MARLISA 2020), por lo que el argumento es el desajuste de esta variante con 14 edificios acoplados, n
  L2556 [retired_building]: "Comunes a los 3 (declarados en `declared_limitations`): la rejilla común de 5 niveles por equipo (D-M3-7/D-M3-10; MAAC con cabeza multidiscreta, Tavakoli et al. 2018), un solo entorno en paralelo en 
  L2608 [old_budget]: "Consulta la distribución de trabajadores y el presupuesto en el servidor conectado, para `hpo_screen` y para `hpo`. Esta celda solo prepara y muestra los planes. Antes de la promoción el plan de `hpo
  L2698 [masac]: "El piloto es la etapa inicial de la campaña, el cribado `hpo_screen` la siguiente y la HPO la tercera; todas, y las posteriores, se lanzan desde esta celda cambiando `RUN_STAGE`. El piloto, el cribad
  L2702 [two_phases]: "Cada etapa entrena en un solo pool: cada intento reserva la RAM y la VRAM de su algoritmo (`configs/algorithms/native.yaml`) y entra cuando su reserva cabe en lo que dejan los que ya corren. Al entra
  L2723 [masac]: "# sigue con el cribado y la HPO en esta misma ejecución, sin cortar. Compiten HAPPO, MATD3 y MAAC (MASAC retirado,\n",
  L2731 [old_campaign,retired_building]: "        'de factura_v20, aprobar las correcciones D-M3-24, retirar B01, B06 y B11, D-V6-62, la recompensa D-M3-25 '\n",
  L2732 [masac]: "        'y el retiro de MASAC, D-M3-26: compiten HAPPO, MATD3 y MAAC).',\n",
  L2781 [masac]: "    algorithms = {'HAPPO', 'MASAC', 'MATD3', 'MAAC'}\n",

### external/README.md  (44 líneas, tracked)
  L18 [masac]: - `MARL`: MASAC/mSAC paper repository.

### external/backends.lock.json  (56 líneas, tracked)
  L28 [masac]: "MASAC": {

### external/off-policy/offpolicy/runner/mlp/base_runner.py  (350 líneas, tracked)
  L106 [masac]: from offpolicy.algorithms.masac.masac import MASAC as TrainAlgo

### governance/decision_traceability.yaml  (393 líneas, tracked)
  L35 [masac,old_campaign]: reason: "with sequence replay the rnn 256 candidate needs 11 GiB, so MASAC searches the whole shared grid (factura_v16)"
  L107 [masac]: reason: "the 11 levels did not fit MASAC on an 80 GB GPU; the owner set 5 levels"

### governance/dependency_roles.yaml  (60 líneas, tracked)
  L25 [masac]: evidence: "Backend MASAC: CityLearn/scripts/train_citylearn_v3_masac.py declara backend_repository external/MARL/src."

### governance/open_source_policy.yaml  (58 líneas, tracked)
  L48 [masac]: reason: "Sin licencia en origen (puyuan1996/MARL); backend MASAC de los resultados v4."

### outputs/README.md  (33 líneas, tracked)
  L20 [n17,old_dataset,old_campaign]: La v20 (`iquitos_factura_v20`, `iquitos_v6_trial13`, 17 edificios) queda como corte anterior.

### requirements.txt  (58 líneas, tracked)
  L2 [masac]: # (HAPPO / MASAC / MATD3 / MAAC). Cubre Windows local y AWS Linux.

### scripts/run_madrl_nonparametric_battery.py  (815 líneas, tracked)
  L56 [masac]: CONFIRMATORY_ALGORITHMS = ("HAPPO", "MASAC", "MATD3", "MAAC")
  L97 [four_madrl]: """Synthetic seed spreads for smoke / offline demos (4 algorithms × 3 OE × n seeds)."""
  L102 [masac]: "OE.1": {"HAPPO": -0.55, "MAAC": -0.62, "MASAC": -0.70, "MATD3": -0.65},  # reward (higher better)
  L103 [masac]: "OE.2": {"HAPPO": 900.0, "MAAC": 850.0, "MASAC": 980.0, "MATD3": 820.0},  # emission (lower better)
  L104 [masac]: "OE.3": {"HAPPO": 400.0, "MAAC": 320.0, "MASAC": 480.0, "MATD3": 360.0},  # cost (lower better)
  L345 [masac]: algorithms = ["HAPPO", "MASAC", "MATD3", "MAAC"]
  L427 [masac]: algorithms = ["HAPPO", "MASAC", "MATD3", "MAAC"]

### specs/001-provenance/tasks.md  (20 líneas, tracked)
  L13 [masac]: - [x] **FR-001.2:** HARL, MARL y MATD3implementation no tienen licencia en origen (API de GitHub `license=null`, sin LICENSE en el árbol fijado) y son backends de HAPPO, MASAC y MATD3. Decisión del pr

### specs/002-objectives/tasks.md  (26 líneas, tracked)
  L14 [n17]: - **Registro por episodio**, en `supervision.json`: los términos escalados de los 17 edificios (`building_reward_terms`: flex, carbon, cost, ev, bess_cycle y total) y su media (`reward_terms_mean`, qu
  L19 [four_madrl]: - **Pruebas:** `tests/fresh_training/test_learning_observer.py`, con el simulador real y un caso falsificado, y `test_real_learning.py`, sobre la corrida real de los 4 algoritmos.

### specs/003-orchestration/spec.md  (32 líneas, tracked)
  L10 [masac]: Extraer el script común de entrenamiento (>9 000 líneas) a módulos de `uc3m` detrás de puertos, conservando los launchers HAPPO/MASAC/MATD3/MAAC y sus argumentos.
  L24 [four_madrl]: 2. Los launchers existentes siguen ejecutando el smoke de 8 pasos para los cuatro algoritmos.

### specs/003-orchestration/tasks.md  (29 líneas, tracked)
  L22 [four_madrl]: - **Verificación final:** pasan 124 pruebas, incluidos los entrenamientos cortos reales de los 4 algoritmos por la CLI (`test_real_learning.py`), en 19 min 36 s.
  L27 [four_madrl]: - [ ] **FR-003:** Desde el 2026-11-28, `tools/ops/audit_modular_training.py` lee los intentos aceptados del piloto de la campaña de `configs/experiments/iquitos.yaml` (no el `outputs/modular_smoke` re

### specs/004-manifests/spec.md  (30 líneas, tracked)
  L22 [masac,four_madrl]: 1. Prueba de continuidad pasa para HAPPO, MASAC, MATD3 y MAAC en horizonte corto.

### specs/007-agents/tasks.md  (15 líneas, tracked)
  L12 [four_madrl]: - [x] Skills legados: el propietario retiró los cuatro el 2026-11-08, sin licencia verificable; recuperables del commit fijado en `tools/skills/registry.yaml`.

### specs/014-modulo2-dataset/spec.md  (85 líneas, tracked)
  L17 [n17]: | 17 de 17 edificios en la cota de área, y ninguna puerta mira FV/carga | `roof_bound_binding`, `gates` de `dataset_acceptance.json` | D3-001 |
  L22 [retired_building]: | La sensibilidad de B01 2023 está declarada y ninguna herramienta la ejecuta | `build_fresh_campaign_dataset.py:1287-1288` | D3-009 |
  L31 [retired_building]: - **D-M2-4, sensibilidad de B01.** Implementada en la evaluación: el mismo episodio resumido sin B01 (`compare_campaign_baselines.py`, `sensitivity_without_modeled`). Mide cuánto pesa B01 en la evalua
  L53 [n17]: 2. `iquitos_v5` construida, con `dataset_verified=true` y FV/carga ≤ 1,0 en los 17 edificios.
  L72 [retired_building]: | Medida | `iquitos_v4` | `iquitos_v5` | `iquitos_v5` sin B01 |
  L79 [retired_building]: Los valores de `iquitos_v4` reproducen exactamente la evidencia D02. El −4,8 % de `v4` estaba inflado por una base casi anulada por el crédito de exportación. Factura y CO₂ siguen en sentidos opuestos

### specs/015-modulo3-algoritmos/spec.md  (139 líneas, tracked)
  L10 [four_madrl]: Dejar los cuatro algoritmos listos para entrenar sobre `iquitos_v5` con su capacidad nativa y con requisitos de recursos que correspondan al dataset activo. No entrena: el entrenamiento es el módulo 8
  L18 [masac]: | MASAC: observación, estado, acciones | 357, 1 652, 89 | 37, 371, 9 |
  L19 [masac]: | MASAC: búfer nativo de 50 episodios | 65,3 GiB | 8,1 GiB |
  L20 [masac]: | MASAC: crítico, lote nativo de 32 episodios, `rnn` 128 / 256 | 74,7 / 103,3 GiB | 35,3 / 63,9 GiB |
  L24 [masac]: Con las cifras de `v1`, el guardián rechazaría MASAC en cualquier entorno disponible y MATD3 en este equipo. La medición sobre `iquitos_v1` reproduce exactamente las cifras declaradas, lo que valida e
  L28 [masac]: - **D-M3-1 (propietario, 2026-11-06): MASAC conserva su capacidad nativa.** Sustituye su elección anterior del mismo día de reformular el búfer, que se tomó sobre las cifras de `v1`. Además, el búfer 
  L29 [masac]: - **D-M3-2: requisitos por candidato.** El requisito de VRAM de MASAC depende de `rnn_hidden_dim` (39 GiB con 128, 71 GiB con 256); el guardián usa el del intento y rechaza un candidato sin requisito 
  L30 [masac]: - **D-M3-4 (propietario, 2026-11-06): los ajustes de Colab no cambian.** La campaña oficial de 50 episodios y su plan de recursos en Colab ya están ajustados y solo pueden mejorarse. Por eso la regla 
  L32 [four_madrl]: - **D-M3-5 (propietario, 2026-11-06): los 4 MADRL conservan la capacidad nativa de sus autores.** La comparación con el código de `external/` dio:
  L37 [masac]: | MASAC (`MARL/.../arguments.py`) | lote del crítico 32 episodios, 1 actualización, `rnn` 64, búfer 5 000 episodios | igual; `rnn` 128/256; búfer 50, que guarda toda la etapa más larga |
  L43 [masac]: - **Interfaces:** HAPPO y MATD3 actúan en continuo sobre todos sus equipos a la vez. MASAC y MAAC actúan en discreto en modo `axis`: un equipo por paso, a −1, 0 o +1.
  L51 [four_madrl]: - **D-M3-7 (propietario, 2026-11-07): los 4 MADRL compiten con las mismas acciones, observaciones, dataset y función de recompensa.** Sustituye la interfaz nativa de D-M3-6 en lo que respecta a la for
  L54 [masac]: - MASAC y MAAC eligen un nivel;
  L58 [masac]: - **Recompensa:** misma función y pesos de la capa v3. MASAC la recibe sumada para el equipo, porque su algoritmo de tipo QMIX aprende un valor de equipo; los demás la reciben por agente. Se declara. 
  L60 [masac,retired_building]: - **Cabeza de acción de MASAC y MAAC (P-M3-2, elegida bajo la misma delegación):** con varios equipos por edificio, el modo `axis` de MASAC y MAAC (un equipo por paso) no puede fijar un nivel en cada 
  L61 [four_madrl,masac]: - **D-M3-9 (propietario, 2026-11-08): se confirma D-M3-7 con P-M3-1 y P-M3-2.** Los 4 MADRL actúan sobre la misma rejilla de 11 niveles por equipo (−1 a +1 cada 0,2); MASAC y MAAC con una salida discr
  L62 [four_madrl,masac]: - **D-M3-10 (propietario, 2026-11-08): la rejilla común tiene 5 niveles por equipo, no 11.** Con 11 niveles y una salida por equipo (hasta 44 equipos por agente en `iquitos_v6`, 484 acciones), MASAC c
  L63 [masac,old_budget]: - **D-M3-8 (propietario, 2026-11-07; sustituida por D-M3-11 el 2026-11-29): en `iquitos_v6`, MASAC busca solo `rnn_hidden_dim` 128.** Con la observación agregada por clase (SPEC-016 D-V6-49: 34 valore
  L65 [masac,old_dataset,old_campaign]: - **D-M3-11 (propietario, 2026-11-29, `factura_v16`): MASAC entrena con ventanas de sus episodios (replay de secuencias).** El autor actualiza el crítico y el actor sobre 32 episodios completos (`exte
  L66 [old_campaign]: - **D-M3-12 (propietario, 2026-11-29, `factura_v16`): la HPO se hace por *successive halving* con un escalón.** La etapa `hpo_screen` entrena todos los candidatos de la rejilla 3 episodios; la misma p
  L67 [masac,old_dataset,old_campaign]: - **D-M3-13 (propietario, 2026-11-29, `factura_v16`): cada intento reserva lo que su corrida necesita, medido.** Un requisito puede declarar en `declared_for_episodes` los episodios que cubren sus cif
  L68 [old_campaign]: - **D-M3-14 (propietario, 2026-11-29, `factura_v17`): un intento cortado continúa exactamente desde su último episodio completo.** Sustituye la regla de que todo intento interrumpido vuelve a empezar 
  L69 [masac,old_dataset,old_campaign]: - **D-M3-15 (propietario, 2026-11-30, `factura_v18`): la memoria de experiencias de MASAC se guarda en float32 y uint8.** El `ReplayBuffer` del autor (`external/MARL/src/common/replay_buffer.py`) rese
  L70 [masac,old_campaign]: - **D-M3-16 (propietario, 2026-11-30, `factura_v18`): cada algoritmo reserva su pico medido × 1,10.** El piloto y el cribado de la `factura_v17` en la H100 de Colab midieron, por intento, la RAM resid
  L71 [old_campaign]: - **D-M3-17 (propietario, 2026-11-30, `factura_v18`): el cribado entrena 7 episodios y HPO, confirmación y sensibilidad 20.** La HPO por *successive halving* (D-M3-12, η = 3) elige cada configuración 
  L72 [masac,old_campaign]: - **D-M3-18 (propietario, 2026-11-30, `factura_v18`): MASAC hace 52 actualizaciones por episodio, la razón de repetición de su autor.** El autor (`external/MARL`) actualiza crítico y actor una vez por
  L73 [old_campaign]: - **D-M3-19 (propietario, 2026-11-30, `factura_v18`): cada intento verificado de la HPO conserva su último punto de control.** Si las curvas de la HPO no se estabilizan en R, una versión posterior con
  L74 [four_madrl,masac,old_campaign]: - **D-M3-20 (propietario, 2026-12-01, `factura_v19`): el trace por paso de un intento queda en disco, nunca acumulado en memoria.** El cribado de `factura_v18` se cortó porque el kernel mató por falta
  L75 [old_campaign]: - **D-M3-21 (propietario, 2026-12-01, `factura_v19`): un intento matado desde fuera es un corte, nunca un resultado.** Si el hijo termina por SIGKILL o el registro del kernel informa de un kill por fa
  L76 [old_campaign]: - **D-M3-22 (propietario, 2026-12-02, revisión de raíz tras el cribado de `factura_v19`): ningún fallo de un tratamiento deja la GPU parada.** El 2 de diciembre de 2026 una lectura de Drive cortó a me
  L77 [four_madrl,masac,retired_building,old_campaign,n17]: - **D-M3-23 (propietario, 2026-12-02, auditoría de raíz de toda la cadena de entrenamiento tras `factura_v19`): la campaña termina sus etapas sin intervención mientras la infraestructura funcione.** T
  L78 [four_madrl,masac,old_budget,old_campaign]: - **D-M3-24 (propietario, 2026-12-03, tras detener el cribado de `factura_v20`): los 4 MADRL deben aprender antes de cribarlos, y la campaña termina con un solo ganador.** El cribado de `factura_v20` 
  L79 [masac,old_dataset,old_campaign]: - **D-M3-25 (propietario, 2026-12-03): la recompensa cumple la matriz de pesos en su orden de prioridad.** En el piloto de `factura_v20`, bajo E1 (flexibilidad 0,60 / coste 0,25 / CO2 0,15, el orden d
  L80 [masac,old_campaign]: - **D-M3-26 (propietario, 2026-12-03): MASAC se retira de `factura_v21`; compiten HAPPO, MATD3 y MAAC por un solo ganador.** La comparación conserva las tres familias: *on-policy* (HAPPO), *off-policy
  L81 [masac,old_campaign,two_phases]: - **D-M3-27 (propietario, 2026-12-03): los 3 MADRL entrenan en una sola fase y las reservas siguen el piloto de `factura_v20`.** El piloto de la v20 (H100 de 94,97 GiB de VRAM y 172,49 GiB de RAM; `do
  L85 [masac]: - **FR-015.1** — Requisitos ligados al dataset activo: una prueba mide las dimensiones de MASAC y MATD3 con sus entornos reales sobre el split `train_2023` de la campaña configurada, calcula las estim
  L86 [masac]: - **FR-015.2** — Requisito por candidato: `runtime_requirements` de MASAC declara la VRAM por `rnn_hidden_dim` para cada valor de la rejilla de HPO. El guardián toma el del argumento nativo del intent
  L94 [masac]: Valores: MASAC, búfer 50 y lote del crítico 32; MATD3, búfer 744 600; MAAC, búfer 10⁶, lote 1 024 y 4 actualizaciones cada 100 pasos.
  L101 [masac]: - exactamente los optimizadores que declara `native.yaml`, que son los que se observan actualizándose, cada uno con sus momentos: HAPPO 18, MASAC 4, MATD3 34 y MAAC 18;
  L110 [four_madrl]: - **Verificación:** simulador real, un caso falsificado y la corrida real de los 4 algoritmos.
  L111 [masac]: - **FR-015.7** — D03, según D-M3-6. **Hecho el 2026-11-06** (CityLearn `387f9c42`; `tests/fresh_training/test_action_masks.py`, 13 pruebas). Mapa discreto en MASAC y MAAC, `continuous_action_map()` en
  L114 [masac]: - MASAC recibe `avail_actions` por agente, la máscara que su backend SMAC ya admite, y nunca elige acciones de equipos inexistentes;
  L118 [n17]: - **Prueba:** sobre el dataset activo, ningún agente discreto puede seleccionar una acción sin equipo, y el mapa coincide con `action_names` en los 17 edificios.
  L136 [masac]: | 1: HAPPO y MASAC | 0 trabajadores, MASAC rechazado por VRAM | 1 trabajador |
  L139 [masac]: En una A100 de 40 GB, la fase 1 sigue rechazada con `insufficient_resources:MASAC:vram`.

### specs/016-iquitos-v6/spec.md  (188 líneas, tracked)
  L10 [n17]: Construir el dataset con el que se entrenará, de modo que cada uno de los 17 edificios tenga sus propios datos, sus propios equipos y su propia factura, todo anclado a datos reales o a normas citadas,
  L24 [retired_building]: No existe ningún perfil horario medido. B01 no tiene factura medida: `B_01.csv` es generado por el proyecto.
  L31 [n17]: | D-V6-2 | **Aire acondicionado en los 17 edificios**, controlable dentro de un límite de confort tomado de una norma de confort para clima cálido y húmedo |
  L32 [retired_building]: | D-V6-3 | **Capacidad del aire acondicionado** según tipo de edificio, personas, potencia por área techada, pisos y oficinas: RNE EM.050 y EM.030 para todos; NTS 110 y 119 del MINSA (ASHRAE 170) y RM
  L35 [retired_building]: | D-V6-6 | **Cargadores** por tipo de edificio, área y plazas de estacionamiento y vehículos estacionados: 1 punto por cada 10 plazas (EPBD 2024, art. 14, existentes) y 5 % de los vehículos estacionad
  L42 [four_madrl]: | D-V6-13 | **Acciones según la operación de cada equipo** (propietario, 2026-11-06): cada equipo controlable es una acción propia con su sentido físico: el BESS carga o descarga, cada cargador fija l
  L44 [retired_building]: | D-V6-15 | **Energía medida = punta + fuera de punta** (propietario, 2026-11-07). `totalEnergiaActiva` no coincide en B02, B09, B11, B16 y B17; queda como campo de auditoría y cada discrepancia se re
  L46 [n17,retired_building]: | D-V6-17 | **Límite de confort = 24 °C** (propietario, 2026-11-07): NTS 110 y 119 del MINSA, áreas generales, 24 °C y 45-60 % de HR (`cited`). Se aplica a los 17 edificios como `design_rule` hasta qu
  L48 [retired_building]: | D-V6-19 | **Ajuste de D-V6-18 con los datos reales de 2023** (propietario, 2026-11-07). (1) Se retira el control de estabilidad de la carga base: su CV reproduce el de la propia factura (B02 de 45 a
  L49 [retired_building]: | D-V6-20 | **Facturas posiblemente parciales** (propietario, 2026-11-07). Con el COP de CityLearn, la refrigeración física del inventario supera la factura todo el año en 11 de 16 edificios (B11 1 19
  L51 [retired_building]: | D-V6-22 | **Acción solo para los cargadores con vehículo** (propietario, 2026-11-07), concreta D-V6-13. De los 398 puntos de carga, solo los 202 con un vehículo eléctrico asignado son acciones (B06:
  L55 [retired_building]: | D-V6-26 | **Flota bien distribuida por edificio, 80/20** (propietario, 2026-11-07), sustituye el reparto de D-V6-24: las clases que nombra el tipo predominante se reparten el 80 % de los vehículos e
  L63 [retired_building]: | D-V6-34 | **Batería y cargador por clase con los supuestos del piloto** (propietario, 2026-11-07, responde a P-V6-17). Hasta que haya fichas por clase, las 3 clases usan los valores del piloto de B0
  L65 [retired_building]: | D-V6-36 | **Factura sintética de B01** (propietario, 2026-11-07): B01 (Electro Oriente) no tiene factura de distribuidora. Su energía mensual es la que ya arma v5 (energía activa medida en `resultad
  L75 [retired_building]: | D-V6-46 | **Tarifa de B01 = MT3, la del archivo** (propietario, 2026-11-07), confirma P-V6-19: la etiqueta del `B_01.csv` generado y de `generate_b01_billing.py`; en v6 la factura sintética y la señ
  L78 [four_madrl,masac]: | D-V6-49 | **Observación de los cargadores agregada por clase** (propietario, 2026-11-07). Con una observación por toma, cada agente de `iquitos_v6` observaba 355 valores (37 en v5) y MASAC, con la c
  L82 [n17]: | D-V6-53 | **5R1C anclado a la factura, no validado con ASHRAE G14** (propietario, 2026-11-08), concreta D-V6-52 tras su estudio. Contra la refrigeración anclada a la factura solo 2 de 17 edificios c
  L86 [retired_building]: | D-V6-57 | **Columna de total impreso desplazada** (propietario, 2026-11-08). En B02, B04 y B17 `totalEnergiaActiva` iguala los registros de otra fila a distancia −5 (32/32 filas comparables), y en B
  L87 [retired_building]: | D-V6-58 | **Segundo suministro de B11** (propietario, 2026-11-08: no esperar confirmaciones externas). El libro nombra dos suministros de `HOSPITAL REGIONAL DE LORETO`: `0104005T`, que es `B_11.csv`
  L91 [retired_building]: | D-V6-62 | **B01 sale del sitio** (propietario, 2026-12-03). B01 ELECTRO ORIENTE S.A. no tenía factura de la distribuidora: su factura era sintética (D-V6-36) y su año 2023 una retroproyección de 202
  L115 [retired_building]: | P-V6-18 | Energía reactiva de B01 = su energía activa × la mediana de la razón reactiva/activa de los mismos pares y mes | `configs/dataset/b01_synthetic_bill.yaml`, `uc3m/application/dataset/b01_sy
  L116 [retired_building]: | P-V6-19 | Tarifa de B01 = MT3, la etiqueta del `B_01.csv` generado y de `generate_b01_billing.py`. La constante del constructor v5 (`B01_TARIFF_ASSUMPTION = 'MT2'`) cita esa misma etiqueta, por lo q
  L117 [retired_building]: | P-V6-20 | Cada toma de un equipo de dos tomas carga a la potencia de su clase; el tope conjunto es el factor de demanda del edificio (`coincidence_cap_kw`), como en el piloto de B01 | `configs/datas
  L121 [retired_building]: | P-V6-24 | Normalización del cargo por potencia como `daily_peak`: aumento en kW sobre el pico del mes ÷ `peak_reference_kw` (25 kW del perfil). Dividir los USD por la escala genérica de costo (20 kW
  L133 [retired_building]: | D-V6-27 (cola, modo, tiempo, PE, FC y factor de carga) | Cola FIFO por clase (`ev_queue.fifo_queue`), tiempo de carga a potencia nominal, PE por clase en el conteo (`ev_sizing.penetrated_fleet`; el 
  L134 [retired_building]: | D-V6-28 y D-V6-32 (V2B por V2L detrás del medidor) | Descarga de 6,6 kW por V2L en `ev_v6.yaml`; en la capa v3, con `electric_vehicle_discharge_limit: building_demand`, la descarga de cada hora se e
  L146 [n17]: - **FR-016.2** — Carga base mayor que 0 en todas las horas de los 17 edificios, con la forma horaria de D-V6-5.
  L154 [four_madrl,masac]: - **FR-016.10** — Adecuación a los 4 MADRL (HAPPO, MASAC, MATD3 y MAAC), decidida por el propietario el 2026-11-06 para cerrar este spec completo antes de entrenar:
  L155 [masac]: - **Acciones:** cada agente controla su aire acondicionado, sus cargadores y su BESS. Los espacios de acción continuos (HAPPO, MATD3, MAAC) y discretos (MASAC por ejes) representan los mismos equipos,
  L157 [four_madrl]: - **Recompensa:** la misma para los 4 algoritmos y los 3 escenarios, con el costo de la factura (D-V6-8) y el CO2, de modo que E2 y E3 queden separados.
  L160 [four_madrl]: - **Prueba de humo:** los 4 algoritmos completan un episodio corto real sobre `iquitos_v6` y guardan su estado de entrenamiento, sin entrenar la campaña.
  L165 [n17]: | `N` | 17 agentes, uno por edificio; los cargadores pertenecen al edificio, no son agentes |
  L178 [n17]: 1. `dataset_verified=true` con todas las puertas, en los 17 edificios.
  L182 [four_madrl]: 5. Los 4 MADRL completan la prueba de humo de FR-016.10 sobre `iquitos_v6`.

### specs/017-universalidad/spec.md  (87 líneas, tracked)
  L21 [masac,four_madrl]: - **Backends cerrados:** los 4 MADRL (HAPPO, MASAC, MATD3 y MAAC) entran por adaptadores escritos para cada uno (`CityLearn/scripts/citylearn_v3_training_common.py`). No hay un contrato declarado que 
  L38 [masac,four_madrl]: - **Sobre los backends actuales:** HAPPO, MASAC, MATD3 y MAAC lo cumplen sin perder su capacidad nativa (SPEC-015 D-M3-5). La interfaz MARLlib (`marllib_env.py`) es una vía más de ese contrato.
  L55 [masac]: | P-017-1 | Declaración de los backends incorporados: HAPPO y MATD3 con acciones continuas; MASAC y MAAC con acciones discretas con máscara; MASAC con recompensa de equipo (su backend SMAC/QMIX devuel
  L71 [retired_building]: | FR-017.5 Trazabilidad | Implementado: `undeclared_values`, `unknown_origins` y `declared_origin` en `uc3m/application/dataset/site.py`; una prueba recorre cada número de `configs/dataset/*.yaml` y `
  L73 [retired_building]: | Criterio 1 (sitio sintético) | Pendiente, se demuestra en el constructor `iquitos_v6` (módulo 3b.4). El constructor `iquitos_v5` lee fuentes propias de Iquitos que requieren red (NASA POWER, pliegos
  L74 [retired_building]: | Auxiliares del constructor | `tools/dataset/fix_solar_pvlib.py` (FV con pvlib) y `dimension_ev_chargers.py` (piloto VE de B01) leen del sitio el lugar, la zona horaria y los años, y cuentan los bisi

### specs/STATUS.md  (176 líneas, tracked)
  L3 [masac,retired_building,old_campaign]: > **Corte vigente 2026-12-03.** Campaña `fresh_iquitos_20261203_factura_v21` (alias `iquitos_factura_v21`, `configs/experiments/iquitos.yaml`) sobre el dataset `data/campaigns/iquitos_v6_trial14` (14 
  L5 [old_campaign,old_dataset,old_budget]: > **Corte anterior 2026-12-02.** Campaña `fresh_iquitos_20261202_factura_v20` (alias `iquitos_factura_v20`, `configs/experiments/iquitos.yaml`) sobre el dataset `data/campaigns/iquitos_v6_trial13` (13
  L7 [masac,old_campaign,old_dataset,old_budget,four_madrl]: > **Corte anterior 2026-11-30.** Campaña `fresh_iquitos_20261130_factura_v18` (alias `iquitos_factura_v18`, `configs/experiments/iquitos.yaml`) sobre el dataset `data/campaigns/iquitos_v6_trial13` (13
  L11 [old_dataset]: > **Higiene 2026-11-28.** `outputs/` queda con `README.md`, `campaigns/` y `colab_delivery/`: se borraron 50 directorios temporales de pruebas, las copias del tutorial y el ZIP de `iquitos_v6_trial13`
  L13 [old_budget]: > Corte histórico de implementación 2026-11-01: rige [el contrato actual v1](../docs/decisions/contrato_v1_pt.md). La ejecución y sus verificaciones se registran en [remediación integrada](../docs/pla
  L51 [retired_building]: | FR-N02 dataset nuevo | `tools/dataset/build_fresh_campaign_dataset.py`, `uc3m/application/dataset/{provenance,construction}.py` | `test_dataset_provenance.py`, `test_der_sizing_inputs.py` | `data/ca
  L54 [masac]: | FR-N05 aprendices reales | `uc3m/adapters/algorithms/{native_entrypoint,learning_observer}.py` | `test_learning_observer.py`, `test_real_learning.py` | HAPPO y MASAC verificados (actualizaciones obs
  L55 [masac]: | FR-N06/N07 configuración y reinicio | `configs/experiments/iquitos.yaml`, `configs/algorithms/native.yaml`, `uc3m/application/training/{fresh_campaign,cli}.py` | `test_campaign_contract.py` | DAG 14
  L65 [four_madrl]: `implementation_ready_for_training`: false hasta cerrar FR-N05 (4 backends) y la
  L77 [masac]: | grilla MASAC colapsada | `native_clamps` (rnn_hidden_dim ≤ 64 si T ≥ 1000) aplicado en el DAG; candidatos idénticos fusionados (c1/c3, c2/c4, c5/c7, c6/c8); HPO 252 tratamientos, 22 075 200 pasos (t
  L78 [masac]: | MASAC 1 actualización/episodio | `--critic-train-steps 1` declarado; limitación declarada en `native.yaml` y en el manifiesto (`declared_limitations`): el lanzador nativo fuerza 1 para T ≥ 1000; no 
  L84 [masac]: de MASAC (4 configuraciones) difiere del resto; el resto de presupuestos de
  L109 [four_madrl]: | [007 — Agentes y skills locales](007-agents/spec.md) | `implemented/partial`: once skills con registro, hashes y licencias, validador, perfiles y enlaces locales. | Invocación real por cliente y med
  L116 [retired_building]: | [014 — Módulo 2: dataset físico y reconexión](014-modulo2-dataset/spec.md) | `implemented`: `iquitos_v5` con 10 de 10 puertas, FV/carga ≤ 1,0 por edificio, `csv_integrity` bloqueante, sensibilidad s
  L117 [masac,four_madrl]: | [015 — Módulo 3: algoritmos y recursos](015-modulo3-algoritmos/spec.md) | `implemented` (2026-11-06): requisitos de memoria ligados al dataset activo y por candidato; capacidad nativa de los 4 MADRL
  L118 [masac,old_dataset,four_madrl]: | [016 — `iquitos_v6`](016-iquitos-v6/spec.md) | `in_progress` (2026-11-08): decisiones D-V6-1 a D-V6-55. Dataset activo `iquitos_v6_trial13` (13/13 puertas, hash `a09e83dd…`; facturas D-V6-57 y D-V6-
  L126 [masac]: 2. **Adaptadores:** `NativeBackend` invoca los launchers HAPPO/MASAC/MATD3/MAAC
  L128 [four_madrl]: un único backend nativo en lugar de los cuatro archivos por algoritmo del plan

### tests/acceptance/test_model_selection.py  (152 líneas, tracked)
  L38 [masac]: "MASAC": {"mean_hypervolume": 0.50, "variance_hypervolume": 0.020, "n_seeds": 3},
  L50 [masac]: assert [row["algorithm"] for row in result["ranking"]] == ["MATD3", "MASAC", "HAPPO", "MAAC"]
  L56 [masac]: evaluation["algorithms"]["MASAC"]["mean_hypervolume"] = 0.55
  L57 [masac]: evaluation["algorithms"]["MASAC"]["variance_hypervolume"] = 0.001
  L61 [masac]: assert result["best_algorithm"] == "MASAC"
  L62 [masac]: assert [row["algorithm"] for row in result["ranking"]][:2] == ["MASAC", "MATD3"]

### tests/acceptance/test_pipeline_smoke.py  (41 líneas, tracked)
  L15 [retired_building]: (root / "Building_1.csv").write_bytes(csv_text.replace("\n", newline).encode("utf-8"))
  L17 [retired_building]: body = json.dumps({"buildings": {"Building_1": {"energy_simulation": "Building_1.csv"}}}, indent=2)
  L35 [retired_building]: assert b"\r\n" in (crlf.parent / "Building_1.csv").read_bytes()

### tests/citylearn_v3/test_schema_smoke.py  (36 líneas, tracked)
  L21 [n17]: assert len(buildings) == 17, "Expected 17 buildings per workflow_manifest.json"

### tests/contract/test_campaign_manifest.py  (32 líneas, tracked)
  L23 [masac]: expected = {'HAPPO', 'MASAC', 'MATD3', 'MAAC'}

### tests/contract/test_episode_resume.py  (124 líneas, tracked)
  L50 [masac]: checkpoint = er.load_episode_checkpoint(tmp_path, algorithm='MASAC')
  L53 [n17]: assert info['episode'] == 2 and checkpoint['counters'] == {'train_steps': 2} and seen['steps'] == 17
  L78 [masac]: er.load_episode_checkpoint(tmp_path, algorithm='MASAC')

### tests/contract/test_exact_resume_entrypoint.py  (86 líneas, tracked)
  L6 [masac]: uninterrupted attempt. CPU, a 40-step horizon (below the resource guard), MASAC with scaled windows.
  L18 [masac]: NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']
  L23 [old_dataset]: args = ['--schema-path', 'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json', '--scenario', 'E1',
  L38 [masac]: return subprocess.run([PYTHON, '-m', 'uc3m.adapters.algorithms.native_entrypoint', '--algorithm', 'MASAC',

### tests/contract/test_exact_resume_happo.py  (146 líneas, tracked)
  L26 [old_dataset]: SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'

### tests/contract/test_exact_resume_maac.py  (200 líneas, tracked)
  L26 [old_dataset]: SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'

### tests/contract/test_exact_resume_masac.py  (156 líneas, tracked)
  L1 [masac,old_campaign]: """SPEC-015 D-M3-14 (factura_v17): an interrupted MASAC attempt resumed with --resume-exact ends in the state of
  L9 [masac]: CPU, campaign MASAC fixed flags (configs/algorithms/native.yaml) on a short horizon whose windows of 8 + 16
  L30 [old_dataset]: SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'
  L35 [masac]: row = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']
  L103 [masac]: a = er.load_episode_checkpoint(runs['A'], algorithm='MASAC')
  L104 [masac]: b = er.load_episode_checkpoint(runs['B'], algorithm='MASAC')
  L116 [masac]: 'algorithms']['MASAC']['fixed']['critic_train_steps']                 # D-M3-18: 52 per episode

### tests/contract/test_exact_resume_matd3.py  (169 líneas, tracked)
  L26 [old_dataset]: SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'

### tests/contract/test_jury_observations.py  (46 líneas, tracked)
  L15 [n17]: assert len(observations) == 17
  L17 [n17]: expected_ids = {f'J-{i:02d}' for i in range(1, 18)}

### tests/contract/training/test_backend_contract.py  (23 líneas, tracked)
  L9 [masac]: @pytest.mark.parametrize('algorithm', ['HAPPO', 'MASAC', 'MATD3', 'MAAC'])

### tests/contract/training/test_real_simulator_matrix.py  (33 líneas, tracked)
  L10 [masac]: @pytest.mark.parametrize('algorithm', ['HAPPO', 'MASAC', 'MATD3', 'MAAC'])
  L26 [n17]: assert adapter.n_agents == 17
  L28 [masac]: result = (adapter.step_discrete([0]*adapter.n_agents) if algorithm in {'MASAC', 'MAAC'}

### tests/fresh_training/conftest.py  (92 líneas, tracked)
  L72 [masac]: # SPEC-015 D-M3-26: MASAC is retired from the campaign, but its backend is kept so earlier campaigns stay
  L74 [masac]: config['algorithms'] = ['HAPPO', 'MASAC', 'MATD3', 'MAAC']

### tests/fresh_training/factories.py  (24 líneas, tracked)
  L8 [masac]: algorithms=('HAPPO', 'MASAC', 'MATD3', 'MAAC'),

### tests/fresh_training/test_action_masks.py  (152 líneas, tracked)
  L33 [masac]: return _common().CityLearnSMACDiscreteEnv(algorithm='MASAC', **KWARGS)
  L110 [retired_building]: assert len(adapter.agents) == 14   # SPEC-016 D-V6-62: B01, B06 and B11 are out of the site
  L148 [masac]: # MASAC and MAAC is declared as a change of their original action head.
  L150 [masac]: for name in ('HAPPO', 'MASAC', 'MATD3', 'MAAC'):

### tests/fresh_training/test_algorithm_grid_override.py  (51 líneas, tracked)
  L1 [old_campaign]: """SPEC-015 D-M3-8 (retired by D-M3-11 in factura_v16): an algorithm may narrow the shared grid with
  L2 [masac]: ``hyperparameter_grid_override``. With sequence replay MASAC's 256 candidate needs 11 GiB, so the campaign searches
  L3 [four_madrl]: the whole grid for the 4 MADRL; the override mechanism stays and is checked on a synthetic configuration."""
  L20 [masac]: AUTHOR_LEARNING_RATE = {'HAPPO': 0.0005, 'MASAC': 0.0005, 'MATD3': 0.0005, 'MAAC': 0.001}
  L39 [masac]: narrowed['algorithms']['MASAC']['hyperparameter_grid_override'] = {'hidden_dimension': [128]}
  L40 [masac]: masac = fc.algorithm_candidates('MASAC', candidates, narrowed)
  L45 [masac]: assert fc.single_candidate_arguments('MASAC', narrowed)[-1] == '128'
  L49 [masac]: row = CONFIG['algorithms']['MASAC']

### tests/fresh_training/test_any_building.py  (70 líneas, tracked)
  L35 [retired_building]: # SPEC-016 D-V6-62: B01, B06 and B11 left the registry, so they leave the site
  L59 [n17]: for literal in ('tuple(range(1, 18))', 'YEARS = (2023', '-3.7491', "'America/Lima'", '26304',

### tests/fresh_training/test_attempt_acceptance.py  (426 líneas, tracked)
  L11 [masac]: MASAC masac_policy/critic_q1/critic_q2/alpha, MAAC maac_agentN_policy + maac_critic).
  L203 [old_campaign]: # SPEC-016 D-V6-62: one agent per building of the configured dataset (14 since iquitos_v6_trial14; 17 until factura_v20).
  L207 [masac]: # SPEC-015 D-M3-26/D-M3-27 (factura_v21): the campaign trains HAPPO, MATD3 and MAAC in one phase. MASAC's backend and
  L209 [old_campaign]: # factura_v20 layout explicitly in a synthetic campaign (two_phase_campaign).
  L210 [masac,two_phases]: TWO_PHASES = [['HAPPO', 'MASAC'], ['MATD3', 'MAAC']]
  L236 [masac,old_campaign]: """The factura_v20 layout {HAPPO, MASAC} then {MATD3, MAAC}, prepared in tmp_path/'campaign'."""
  L243 [n17]: happo = fc.expected_optimizer_owners('HAPPO', algorithm_config, n_agents=17)
  L245 [masac,n17]: assert fc.expected_optimizer_owners('MASAC', algorithm_config, n_agents=17) == MASAC_OWNERS
  L246 [n17]: maac = fc.expected_optimizer_owners('MAAC', algorithm_config, n_agents=17)
  L248 [n17]: matd3 = fc.expected_optimizer_owners('MATD3', algorithm_config, n_agents=17)
  L317 [two_phases]: # Two phases (synthetic, D-M3-27): a refused first phase keeps the second from starting.
  L346 [two_phases]: # Two phases (synthetic, D-M3-27): a session cut in phase 1 keeps phase 2 waiting until the relaunch.
  L354 [masac]: if treatment['algorithm'] == 'MASAC':
  L359 [masac]: assert sorted(calls) == [('HAPPO', 'try_01'), ('MASAC', 'try_01')]  # phase 2 never started
  L371 [masac]: assert sorted(second) == [('MAAC', 'try_01'), ('MASAC', 'try_02'), ('MATD3', 'try_01')]

### tests/fresh_training/test_author_capacity.py  (269 líneas, tracked)
  L1 [four_madrl]: """SPEC-015 D-M3-5: the four MADRL keep the native capacity of their authors (owner 2026-11-06).
  L21 [old_campaign]: # SPEC-015 D-M3-17 (factura_v18): the longest stage of the campaign (10 episodes), read from the config.
  L58 [masac]: 'MASAC': {'critic_batch_size': _assignment(mixer, 'critic_batch_size'),
  L107 [masac]: fixed = ALGORITHMS['MASAC']['fixed']
  L108 [masac]: assert fixed['critic_batch_size'] == author['MASAC']['critic_batch_size']
  L111 [masac]: author_ratio = author['MASAC']['critic_train_steps']*author['MASAC']['critic_batch_size']
  L115 [masac]: assert fixed['buffer_size'] >= min(author['MASAC']['buffer_size'], LONGEST_STAGE_EPISODES)
  L122 [n17]: per_policy = effective_matd3_per_policy_buffer_size(int(fixed['buffer_size']), num_agents=17)
  L196 [masac]: 'MASAC': {'fixed': {'grad_norm_clip': _number_assignment(marl, 'grad_norm_clip')},
  L209 [masac]: LAUNCHERS = {'HAPPO': 'happo', 'MASAC': 'masac', 'MATD3': 'matd3', 'MAAC': 'maac'}
  L268 [masac]: for name in ('HAPPO', 'MASAC', 'MAAC'):

### tests/fresh_training/test_b01_synthetic_bill.py  (104 líneas, tracked)
  L1 [retired_building]: """SPEC-016 D-V6-36: synthetic bill of B01 (Electro Oriente), which has no bill.
  L5 [retired_building]: bills of the same month of the 24 h peers B09, B11, B12 and B17. Max demand = E / (hours x LF). Reactive:
  L8 [retired_building]: SPEC-016 D-V6-62 (owner 2026-12-03): B01 and the peer B11 are out of the site, so the active dataset has neither
  L10 [retired_building]: bills (CityLearn/data/buildingcsv, the source every build copies into raw/); the builder must skip B01 entirely.
  L91 [retired_building]: # SPEC-016 D-V6-62: B01 had no distributor bill (synthetic, D-V6-36) and a backcast 2023; it left the site.
  L98 [retired_building]: assert not (ACTIVE/'dataset'/'Building_1.csv').exists()
  L101 [retired_building]: assert not any(text.startswith('B01') for text in bf.site_limitations(version, bf.BUILDINGS)), version
  L103 [retired_building]: assert sum(text.startswith('B01') for text in with_b01) == 2 and bf.EV_V6_LIMITATION in with_b01

### tests/fresh_training/test_bill_cost.py  (176 líneas, tracked)
  L32 [retired_building]: def trace(power, name='Building_1', price=0.5):
  L71 [retired_building]: ('Building_1', {(1, 2024, 1): RATES[(1, 2024, 1)]})])
  L133 [n17]: assert len(rates) == 17*36
  L134 [n17]: assert {key[0] for key in rates} == set(range(1, 18)) and {key[1] for key in rates} == {2023, 2024, 2025}

### tests/fresh_training/test_bill_tariff_dataset.py  (76 líneas, tracked)
  L72 [n17]: written = bt.write_bill_tariff_files(tmp_path, RATES, buildings=range(1, 18), year=year, month=month, hour=hour)
  L73 [n17]: assert sorted(written) == list(range(1, 18))

### tests/fresh_training/test_builder_v6_mode.py  (61 líneas, tracked)
  L41 [retired_building]: 'dhw_demand': np.zeros(hours)}).to_csv(tmp_path/'Building_1.csv', index=False)
  L42 [retired_building]: schema = {'buildings': {'Building_1': {'cooling_device': {'attributes': {'efficiency': 0.3,

### tests/fresh_training/test_campaign_contract.py  (441 líneas, tracked)
  L26 [masac]: # SPEC-015 D-M3-26: 3 algorithms (MASAC retired) x 3 scenarios x 12 seeds.
  L32 [masac]: # top of the training budget, which stays equal for the 3 backends (owner 2026-11-29; D-M3-26 retires MASAC).
  L33 [old_campaign]: # factura_v18 (D-M3-17): confirm trains R = 20 episodes, the hpo budget.
  L106 [masac]: for algorithm in ('HAPPO', 'MASAC', 'MATD3', 'MAAC'):
  L175 [masac]: # Audit 2026-11-01: frozen configuration, effective weights, replay, MASAC grid.
  L426 [masac]: assert {t.algorithm for t in hpo} == {'HAPPO', 'MATD3', 'MAAC'}   # SPEC-015 D-M3-26: MASAC retired
  L437 [masac]: masac = native['algorithms']['MASAC']

### tests/fresh_training/test_campaign_integrity.py  (257 líneas, tracked)
  L42 [retired_building]: _write(dataset/'dataset/Building_1.csv', 'a,b\n1,2\n')
  L46 [retired_building]: _write(dataset/'splits'/split/'Building_1.csv', f'{split}\n')
  L77 [retired_building]: 'dataset': 'data/campaigns/x/dataset/Building_1.csv',
  L80 [retired_building]: 'split:train_2023': 'data/campaigns/x/splits/train_2023/Building_1.csv',
  L81 [retired_building]: 'split:validation_2024': 'data/campaigns/x/splits/validation_2024/Building_1.csv',
  L82 [retired_building]: 'split:test_2025': 'data/campaigns/x/splits/test_2025/Building_1.csv',
  L252 [retired_building]: (split/'Building_1.csv').write_text('changed\n', encoding='utf-8')

### tests/fresh_training/test_d_m3_24_learning_fixes.py  (173 líneas, untracked)
  L1 [old_campaign]: """SPEC-015 D-M3-24 (factura_v21, owner 2026-12-03): the learning fixes after the factura_v20 screen.
  L3 [old_campaign,masac]: The factura_v20 screen did not learn: MASAC kept a flat reward over 7 years (epsilon 0.487 after 20 years, alpha ~1),
  L27 [masac]: # --- MASAC ------------------------------------------------------------------------------------------
  L30 [masac]: row = NATIVE['MASAC']
  L49 [masac]: steps = NATIVE['MASAC']['fixed']['epsilon_anneal_steps']
  L145 [masac]: algorithms = ['HAPPO', 'MASAC', 'MATD3', 'MAAC']
  L151 [masac]: _pilot_attempt(flat, name, [-1.20, -1.15, -1.10] if name != 'MASAC' else [-1.14, -1.14, -1.14])
  L153 [masac]: assert gate['passed'] is False and gate['algorithms']['MASAC']['passed'] is False
  L163 [masac]: for name, hv in (('HAPPO', 0.30), ('MASAC', 0.20), ('MATD3', 0.25), ('MAAC', 0.10))}

### tests/fresh_training/test_d_m3_25_axis_references.py  (90 líneas, untracked)
  L3 [old_campaign]: The factura_v20 pilot measured the flexibility axis at ~94 % of the weighted reward and the cost axis at ~0.5 % under

### tests/fresh_training/test_d_m3_26_masac_retired.py  (44 líneas, untracked)
  L1 [masac]: """SPEC-015 D-M3-26 (owner, 2026-12-03): MASAC is retired from factura_v21; HAPPO, MATD3 and MAAC compete.
  L22 [masac]: """Without MASAC the comparison still spans the three families: PPO, TD3 and a soft (entropy) actor-critic."""
  L24 [masac]: assert 'MASAC' in rows                                   # backend kept for the earlier campaigns

### tests/fresh_training/test_dataset_bess_rule.py  (129 líneas, tracked)
  L20 [retired_building]: # SPEC-016 D-V6-62: the site is the building registry (14 buildings; B01, B06 and B11 are out)

### tests/fresh_training/test_dataset_physical_bounds.py  (156 líneas, tracked)
  L100 [retired_building]: pd.DataFrame(building).to_csv(tmp_path/'Building_1.csv', index=False)
  L109 [retired_building]: config = {'energy_simulation': 'Building_1.csv', 'chargers': {'c': {'charger_simulation': 'charger_1_1.csv'}}}
  L112 [retired_building]: (tmp_path/'schema.json').write_text(json.dumps({'buildings': {'Building_1': config}}), encoding='utf-8')

### tests/fresh_training/test_dataset_provenance.py  (305 líneas, tracked)
  L101 [retired_building]: assert all('B06:2023-09' not in base[k].inputs for k in modeled)
  L118 [retired_building]: # D-V6-57: B11, January 2023 went from 51 660 to the 83 749 kWh of another row.
  L138 [retired_building]: (f'B11:{year}-{month:02d}',), (), factor, 100.0)
  L142 [retired_building]: # D-V6-58, with the shape of B11: two months measure both supplies, one month only the bill.
  L214 [retired_building]: reason='owner decision: original B01 method')}
  L221 [retired_building]: assert by[(2023, 5)].inputs[0] == 'B01:2024-05'

### tests/fresh_training/test_dataset_realism.py  (277 líneas, tracked)
  L5 [retired_building]: B01); rooftop PV and BESS are sized by the MicroGrids LP on pvlib AC per kWp; every
  L12 [retired_building]: Superseded since then: the B01 pilot by the fleet of SPEC-016 (D-V6-27 to D-V6-35, D-V6-45; bound by
  L32 [retired_building]: # SPEC-016 D-V6-62: B01 (synthetic bill), B06 (8 modeled months) and B11 (projected second supply) left the site

### tests/fresh_training/test_dataset_tariff.py  (214 líneas, tracked)
  L23 [retired_building]: # SPEC-016 D-V6-62: B01 (synthetic bill), B06 (8 modeled months) and B11 (projected second supply) left the site
  L126 [retired_building]: # One building per tariff of the site: BT3, MT4, MT3, MT2 and BT2 (B06/MT3 and B11/MT2 left it, D-V6-62)
  L141 [retired_building]: # months do not validate tariffs; each one stays listed with that reason. B01 (no bill, D-V6-36), B06 and B11

### tests/fresh_training/test_delivery_contract.py  (84 líneas, tracked)
  L10 [masac]: ALGORITHMS = ('HAPPO', 'MASAC', 'MATD3', 'MAAC')

### tests/fresh_training/test_der_sizing_inputs.py  (63 líneas, tracked)
  L5 [retired_building]: covered built area as an upper bound only; EV only as the B01 pilot; controlled

### tests/fresh_training/test_distill_physical.py  (97 líneas, tracked)
  L24 [retired_building]: # B11 hospital, which left the site (SPEC-016 D-V6-62).

### tests/fresh_training/test_drive_sync.py  (320 líneas, tracked)
  L27 [masac,old_campaign]: """SPEC-015 D-M3-26/D-M3-27: the factura_v20 layout {HAPPO, MASAC} then {MATD3, MAAC} in tmp_path/'campaign'."""
  L146 [two_phases]: # Two phases (synthetic, D-M3-26/D-M3-27): a session cut in phase 1 leaves phase 2 never started.
  L153 [masac]: if treatment['algorithm'] == 'MASAC' and not interrupted:
  L155 [masac]: ds.sync_finished_attempts(campaign, drive)            # sync while MASAC is still running
  L173 [masac]: # HAPPO finished before the interruption and is reused; MASAC (interrupted) and the
  L175 [masac]: assert [algorithm for algorithm, _ in calls] == ['MASAC', 'MATD3', 'MAAC']
  L182 [masac]: # SPEC-015 D-M3-14: a session that ends during MASAC leaves an episode checkpoint; Drive keeps the running
  L184 [masac]: # MASAC's checkpoints still matter for earlier campaigns: the synthetic two-phase layout keeps it (D-M3-26).
  L195 [masac]: if treatment['algorithm'] == 'MASAC' and not cut:
  L200 [masac]: er.save_episode_checkpoint(output, algorithm='MASAC', episode=2, modules={'net': torch.nn.Linear(2, 2)})
  L221 [masac]: assert ('MASAC', relative) in calls                            # the same folder, try_01
  L246 [old_campaign]: # SPEC-015 D-M3-22, factura_v19 2026-12-02: a Drive read error in the middle of the in-progress restore left
  L289 [old_campaign]: # The 'try_01.restoring_<hex>' left in Colab by factura_v19 and the new hidden names are not attempts:
  L312 [masac]: er.save_episode_checkpoint(attempt/'native/E1_s901', algorithm='MASAC', episode=1,

### tests/fresh_training/test_drive_sync_recovery.py  (344 líneas, tracked)
  L167 [masac]: if treatment['algorithm'] == 'MATD3':     # SPEC-015 D-M3-26: MASAC is no longer in the campaign

### tests/fresh_training/test_duplicate_consolidation.py  (289 líneas, tracked)
  L233 [retired_building]: 'data/campaigns/a/dataset/Building_1.csv': rows,
  L234 [retired_building]: 'data/campaigns/a/splits/train_2023/Building_1.csv': rows,
  L238 [retired_building]: [group] = groups_with(inventory, 'data/campaigns/a/dataset/Building_1.csv')
  L241 [retired_building]: claims = [{'path': p, 'canonical_path': 'data/campaigns/a/dataset/Building_1.csv',

### tests/fresh_training/test_ev_drift_speed.py  (134 líneas, tracked)
  L87 [retired_building]: # B02, the office that replaces B01 as the charger template (B01 left the site, SPEC-016 D-V6-62)

### tests/fresh_training/test_ev_queue_v6.py  (284 líneas, tracked)
  L29 [n17]: assert s.arrival % 24 in (7, 8) and s.departure % 24 == 17 and s.departure // 24 == s.arrival // 24
  L99 [retired_building]: # SPEC-016 D-V6-62: building.csv still lists B01, B06 and B11; the site plans only the buildings of its
  L139 [retired_building]: # B03, the largest fleet of the site (B06 left it, D-V6-62)
  L203 [retired_building]: for building in (2, 3, 16):     # office, largest fleet, five pickup units (B01, B06, B11 left, D-V6-62)
  L263 [retired_building]: # B04 has the retail_extended schedule B06 had (D-V6-62)

### tests/fresh_training/test_ev_sizing_v6.py  (194 líneas, tracked)
  L99 [n17]: assert len(plans) == 17 and all(p.chargers >= 0 for p in plans.values())
  L186 [old_dataset]: # Audit 2026-11-29: dataset_acceptance.json of iquitos_v6_trial13 still lists the v5 limitation
  L187 [retired_building]: # ("only a 2-motorcycle pilot at B01") although the v6 schema has chargers in every building.

### tests/fresh_training/test_evidence_promotion.py  (157 líneas, tracked)
  L69 [masac]: RANKS = {'MATD3': 9.0, 'MASAC': 7.0, 'HAPPO': 4.0, 'MAAC': 2.0}
  L70 [masac]: GROUPS = {'MATD3': [0.9, 0.8, 0.85], 'MASAC': [0.6, 0.65, 0.7], 'HAPPO': [0.4, 0.3, 0.35], 'MAAC': [0.1, 0.2, 0.15]}
  L74 [masac]: return [{'algorithm_a': 'MATD3', 'algorithm_b': 'MASAC', 'significant': significant, 'p_holm': 0.01}]
  L98 [masac]: assert result['winners'] == ['MATD3', 'MASAC']
  L109 [masac]: groups = {name: [0.5, 0.5, 0.5] for name in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')}

### tests/fresh_training/test_frozen_evaluation.py  (393 líneas, tracked)
  L24 [masac]: NATIVE = ('HAPPO', 'MASAC', 'MATD3', 'MAAC')
  L133 [masac]: elif algorithm == 'MASAC':
  L219 [masac]: grid = algorithm in ('MASAC', 'MAAC') and policy.adapter.discrete_action_mode == 'grid'
  L236 [masac]: elif algorithm in ('MASAC', 'MAAC'):  # D03: every recorded action moves real equipment only
  L253 [masac]: elif algorithm in ('MASAC', 'MAAC'):
  L290 [masac]: assert policy.recurrent == (algorithm == 'MASAC' or bool(getattr(policy, 'model_args', {})
  L336 [masac]: @pytest.mark.parametrize('algorithm', ('MASAC', 'MAAC'))

### tests/fresh_training/test_frozen_evaluation_writer.py  (155 líneas, tracked)
  L90 [retired_building]: (folder/'schema.json').write_text(json.dumps({'buildings': {'Building_1': {'include': True}}}), encoding='utf-8')
  L106 [retired_building]: 3600, ('Building_1',),
  L107 [retired_building]: {'Building_1': {'net_power': (1.0, 2.0)*12, 'price': (0.1,)*24, 'battery_throughput': (0.0,)*24}},
  L114 [retired_building]: 'building_objective_kpis': [{'building': 'Building_1', 'value': 1.0}]})

### tests/fresh_training/test_historical_retirement.py  (189 líneas, tracked)
  L83 [retired_building]: _write(root/'CityLearn/data/buildingcsv/B01.csv'),

### tests/fresh_training/test_hpo_successive_halving.py  (241 líneas, tracked)
  L1 [old_campaign]: """factura_v16: the HPO runs by successive halving and each attempt reserves what its own run needs.
  L57 [masac]: # D-M3-26: 3 MADRL (MASAC retired)
  L59 [old_campaign]: # factura_v18 (D-M3-17): R = 20 and the screen ceil(R/eta) = 7.
  L139 [masac]: manifest = {'campaign_id': CAMPAIGN_ID, 'optimizer_owners': {a: [] for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')},
  L153 [masac]: entries = [_entry(a, ['c1', 'c2', 'c3']) for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')]
  L157 [masac]: assert fc.load_hpo_promotion(tmp_path, manifest)['MASAC'] == ['c1', 'c2', 'c3']
  L161 [masac]: rows = [{'algorithm': 'MASAC', 'candidate': c} for c in ('c1', 'c4')]
  L169 [masac]: [_entry(a, ['c1']) for a in ('HAPPO', 'MASAC', 'MATD3')],                    # an algorithm missing
  L170 [masac]: [_entry(a, ['c9']) for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')],            # not a planned candidate
  L171 [masac]: [_entry(a, []) for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')],                # nothing promoted
  L181 [old_campaign]: # SPEC-015 D-M3-16 (factura_v18): the compact replay of the longest stage is inside the measured peak, so the
  L183 [masac]: declared = NATIVE['algorithms']['MASAC']['runtime_requirements']
  L217 [masac]: counts = {'HAPPO': 8, 'MASAC': 4, 'MATD3': 4, 'MAAC': 8}
  L218 [masac]: v16 = {'HAPPO': {'ram_gib': 8.0, 'vram_gib': 4.0}, 'MASAC': {'ram_gib': 10.0, 'vram_gib': 11.0},
  L237 [masac,two_phases]: report = run_phases(group_by_phase(rows, [['HAPPO', 'MASAC'], ['MATD3', 'MAAC']]), run,
  L240 [masac]: assert max(n for n, _ in peaks) >= 8                      # MASAC no longer leaves room for a single attempt

### tests/fresh_training/test_hvac_capacity.py  (106 líneas, tracked)
  L97 [n17]: assert len(inventory) == 17
  L103 [n17]: assert len(capacity) == 17 and all(np.isfinite(c.kw_thermal) and c.kw_thermal > 0 for c in capacity.values())
  L104 [retired_building]: # iquitos_v5 autosized from the modeled demand: B11 4.7 W/m2 with 120 splits, B04 175.6 W/m2.

### tests/fresh_training/test_iquitos_climate_and_schedule.py  (245 líneas, tracked)
  L66 [old_budget]: with pytest.raises(ValueError, match='288'):
  L85 [retired_building]: 'indoor_relative_humidity': 98.0}).to_csv(tmp_path/'Building_1.csv', index=False)
  L89 [retired_building]: schema = {'buildings': {'Building_1': {'dynamics': {'type': 'citylearn.v3.thermal.ISO13790Dynamics', 'attributes': {
  L106 [retired_building]: before = pd.read_csv(tmp_path/'Building_1.csv')
  L109 [retired_building]: out = pd.read_csv(tmp_path/'Building_1.csv')
  L132 [retired_building]: frame = pd.read_csv(tmp_path/'Building_1.csv')
  L134 [retired_building]: frame.to_csv(tmp_path/'Building_1.csv', index=False)
  L136 [retired_building]: out = pd.read_csv(tmp_path/'Building_1.csv')
  L144 [retired_building]: frame = pd.read_csv(tmp_path/'Building_1.csv')
  L146 [retired_building]: frame.to_csv(tmp_path/'Building_1.csv', index=False)
  L152 [retired_building]: out = pd.read_csv(tmp_path/'Building_1.csv')
  L164 [retired_building]: out = pd.read_csv(tmp_path/'Building_1.csv')
  L171 [retired_building]: area = schema['buildings']['Building_1']['dynamics']['attributes']['floor_area_m2']
  L176 [retired_building]: assert schema['buildings']['Building_1']['dynamics']['attributes']['floor_area_m2'] == pytest.approx(area)
  L225 [retired_building]: frame = pd.read_csv(tmp_path/'Building_1.csv')
  L228 [retired_building]: frame.to_csv(tmp_path/'Building_1.csv', index=False)
  L237 [retired_building]: frame = pd.read_csv(tmp_path/'Building_1.csv')
  L240 [retired_building]: frame.to_csv(tmp_path/'Building_1.csv', index=False)
  L244 [retired_building]: frame.to_csv(tmp_path/'Building_1.csv', index=False)

### tests/fresh_training/test_kpi_physical_contract.py  (186 líneas, tracked)
  L172 [retired_building]: control = _trace({'Building_1': [2.0, 4.0]*12})
  L173 [retired_building]: baseline = _trace({'Building_1': [2.0, 6.0]*12})

### tests/fresh_training/test_learning_observer.py  (282 líneas, tracked)
  L4 [four_madrl]: mock learner. The native micro-training of the four backends lives in
  L121 [masac]: for algorithm in ('HAPPO', 'MASAC', 'MATD3', 'MAAC'):

### tests/fresh_training/test_masac_branching.py  (84 líneas, tracked)
  L1 [masac]: """SPEC-015 D-M3-9/D-M3-10: MASAC with one categorical branch per equipment.

### tests/fresh_training/test_masac_compact_replay.py  (138 líneas, tracked)
  L1 [masac,old_campaign]: """SPEC-015 D-M3-15 (factura_v18, owner 2026-11-30): MASAC's replay is stored compact and trains bit-identically.

### tests/fresh_training/test_masac_sequence_replay.py  (122 líneas, tracked)
  L1 [masac,old_campaign]: """factura_v16: MASAC trains on R2D2 windows of its stored episodes, never on whole 8760-step episodes.
  L3 [old_dataset]: Measured on iquitos_v6_trial13, the author's update over 32 whole episodes needs ~258 GiB of GPU memory.
  L117 [masac]: row = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']

### tests/fresh_training/test_native_capacity.py  (178 líneas, tracked)
  L34 [masac]: # --- MASAC: no clamps at T=8760 ---------------------------------------------------------------------
  L69 [old_campaign]: # factura_v16: the campaign trains on 32 windows of 24 + 168 steps (sequence replay); the author's 32 whole
  L102 [masac]: # MASAC declares VRAM per candidate (SPEC-015); every other backend has one value.
  L103 [masac]: vram = 'min_vram_gib_by_rnn_hidden_dim' if name == 'MASAC' else 'min_vram_gib'
  L107 [masac]: masac = native['algorithms']['MASAC']
  L117 [old_campaign]: # SPEC-016 D-V6-62: one policy per building of the configured dataset (14; 17 and 744600 until factura_v20).
  L150 [masac]: requirements = _requirements()['MASAC']
  L152 [masac]: low_ram = ne.check_runtime_resources('MASAC', requirements, episode_time_steps=EPISODE, native_args=candidate,
  L154 [masac]: assert not low_ram['accepted'] and 'insufficient_resources:MASAC:ram' in low_ram['reasons']
  L155 [masac]: low_vram = ne.check_runtime_resources('MASAC', requirements, episode_time_steps=EPISODE, native_args=candidate,
  L157 [masac,old_campaign]: assert 'insufficient_resources:MASAC:vram' in low_vram['reasons']    # rnn 128 needs 8 GiB (factura_v16)
  L158 [masac]: no_gpu = ne.check_runtime_resources('MASAC', requirements, episode_time_steps=EPISODE, native_args=candidate,
  L160 [masac]: assert 'insufficient_resources:MASAC:vram' in no_gpu['reasons']
  L161 [masac]: ok = ne.check_runtime_resources('MASAC', requirements, episode_time_steps=EPISODE, native_args=candidate,

### tests/fresh_training/test_oom_interruption.py  (267 líneas, tracked)
  L3 [old_campaign]: On 2026-12-01 the kernel's OOM killer ended three hpo_screen attempts of factura_v18 (episodes 4-5 of 7). The
  L28 [old_campaign,masac]: # killed attempt below (MASAC until factura_v20).
  L41 [masac]: er.save_episode_checkpoint(output, algorithm='MASAC', episode=episode, modules={'net': torch.nn.Linear(2, 2)})
  L197 [masac]: _pilot_attempt(tmp_path, 'MASAC', 9.0)
  L199 [masac]: floors = cli.pilot_ram_floors(tmp_path, algorithms, {'HAPPO': 7, 'MASAC': 20, 'MATD3': 7, 'MAAC': 7})
  L201 [masac]: growth = float(algorithms['MASAC']['ram_growth_gib_per_episode'])
  L203 [masac]: assert floors['MASAC']['ram_gib'] == __import__('math').ceil(1.10*(9.0 + growth*17))

### tests/fresh_training/test_peak_contrast.py  (92 líneas, tracked)
  L4 [retired_building]: Only months with a load factor count; synthetic months (B01, D-V6-36) are reported but kept out of the

### tests/fresh_training/test_pilot_launchable.py  (179 líneas, tracked)
  L3 [masac]: - MASAC's guard refuses an attempt without its rnn_hidden_dim candidate; the pilot has no grid values, so it runs with
  L4 [old_campaign]: the heaviest declared width (factura_v16; until then the single width of SPEC-015 D-M3-8) and measures the most any
  L32 [masac]: """SPEC-015 D-M3-26 (factura_v21): MASAC left the campaign but its backend reproduces the earlier ones; its
  L33 [old_campaign]: pilot is planned from a synthetic copy of the campaign that declares it (the factura_v20 layout)."""
  L35 [masac]: payload['algorithms'] = ['HAPPO', 'MASAC', 'MATD3', 'MAAC']
  L36 [masac,two_phases]: payload['training_phases'] = [['HAPPO', 'MASAC'], ['MATD3', 'MAAC']]
  L47 [masac]: masac = next(t for t in masac_pilot if t.algorithm == 'MASAC')
  L49 [masac]: widths = NATIVE['algorithms']['MASAC']['runtime_requirements']['min_vram_gib_by_rnn_hidden_dim']
  L52 [masac]: check = ne.check_runtime_resources('MASAC', NATIVE['algorithms']['MASAC']['runtime_requirements'],
  L59 [masac]: assert next(t for t in masac_pilot if t.algorithm == 'MASAC').hyperparameter_source == 'pilot_declared_candidate'
  L60 [masac]: assert {t.hyperparameter_source for t in masac_pilot if t.algorithm != 'MASAC'} == {'native_default'}
  L116 [masac]: # Audit 2026-11-29 (F1): MAAC enters beside a MASAC whose allocator grew to its ceiling; the free
  L118 [masac]: # MASAC's own grant. The pooled check uses the grant and keeps the instant value recorded.
  L139 [masac]: if treatment.algorithm != 'MASAC':

### tests/fresh_training/test_real_learning.py  (85 líneas, tracked)
  L1 [four_madrl]: """T5: real native micro-training of the four backends on the fresh campaign.
  L18 [retired_building]: # one agent per building of the site: 14 since SPEC-016 D-V6-62 (B01, B06 and B11 left it)
  L21 [masac]: EXTRA = {'MATD3': ['--batch-size', '64'], 'MAAC': ['--batch-size', '64'], 'MASAC': [], 'HAPPO': []}
  L32 [masac]: @pytest.mark.parametrize('algorithm', ['HAPPO', 'MASAC', 'MATD3', 'MAAC'])
  L66 [masac]: @pytest.mark.parametrize('algorithm', ['HAPPO', 'MASAC', 'MATD3', 'MAAC'])

### tests/fresh_training/test_retained_checkpoints.py  (129 líneas, tracked)
  L1 [old_campaign]: """SPEC-015 D-M3-19 (factura_v18, owner 2026-11-30): a verified HPO attempt keeps its last episode checkpoint.
  L69 [masac]: checkpoint = er.load_episode_checkpoint(folder/'native/E1_s901', algorithm='MASAC')
  L87 [masac]: learn({'treatment_id': stage, 'stage': stage, 'algorithm': 'MASAC', 'scenario_catalog_path': str(catalog),

### tests/fresh_training/test_runtime_requirements.py  (233 líneas, tracked)
  L5 [masac]: refused MASAC everywhere. These tests measure the real training environments of the configured
  L30 [masac]: # SPEC-015 D-M3-26 / SPEC-016 D-V6-62: MASAC left the campaign before the 14-building dataset. Its measured peaks
  L31 [n17,old_dataset,old_campaign]: # (factura_v17) and requirements stay bound to the dataset they were measured on, iquitos_v6_trial13 (17 agents),
  L33 [old_dataset]: MASAC_SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'
  L46 [masac]: # D-M3-9/D-M3-10: the action interface the campaign declares for MASAC (the common grid)
  L47 [masac]: mode = NATIVE['algorithms']['MASAC']['fixed'].get('discrete_action_mode', 'axis')
  L49 [masac]: action_bins=3, discrete_action_mode=mode, algorithm='MASAC').get_env_info()
  L52 [n17]: assert dims['n_agents'] == 17          # the dataset of the measurement, not the campaign's 14 buildings
  L87 [old_campaign]: # SPEC-015 D-M3-15/D-M3-16 (factura_v18): the v17 peak minus its float64 replay of 3 episodes is the process
  L91 [masac]: row = NATIVE['algorithms']['MASAC']
  L118 [old_campaign]: # SPEC-015 D-M3-16: the 8 GiB of factura_v16/v17 were the replay estimate, below the 15.49 GiB measured.
  L150 [masac,old_campaign]: # factura_v16: MASAC's sequence replay is a declared adaptation of its update, not capacity
  L162 [masac]: assert capacity['MASAC'] == {'buffer_size': 50, 'critic_batch_size': 32, 'critic_train_steps': 52}   # D-M3-18
  L163 [old_campaign]: # Five 8760-step episodes per policy: 5 x 8760 x 14 buildings (744600 with 17 until factura_v20; D-V6-62).
  L168 [masac]: assert algorithms['MASAC']['fixed']['discrete_action_mode'] == algorithms['MAAC']['fixed']['discrete_action_mode'] == 'grid'
  L173 [masac]: return ne.check_runtime_resources('MASAC', NATIVE['algorithms']['MASAC']['runtime_requirements'],
  L180 [masac]: NATIVE['algorithms']['MASAC']['runtime_requirements']['min_vram_gib_by_rnn_hidden_dim'].items()}
  L181 [old_campaign]: # factura_v16: with sequence replay every width of the shared grid has its own requirement; the guard applies
  L187 [masac]: assert short['accepted'] is False and 'insufficient_resources:MASAC:vram' in short['reasons']
  L195 [masac]: assert any(reason.startswith('unsupported_candidate:MASAC:rnn_hidden_dim') for reason in check['reasons'])
  L213 [masac]: # MASAC reserve no VRAM and pack 17 MASAC attempts on an 80 GB GPU instead of 6.
  L216 [masac]: largest = max(requirements['MASAC']['min_vram_gib_by_rnn_hidden_dim'].values())
  L218 [masac]: plan = worker_limit(['HAPPO', 'MASAC'], requirements, measured, episode_time_steps=EPISODE)
  L219 [old_campaign]: # Each worker also holds its CUDA context on the device (factura_v16).
  L221 [masac]: budget = phase_budget(['HAPPO', 'MASAC'], measured, requirements, {}, episode_time_steps=EPISODE, treatments=36)
  L222 [masac]: assert budget['reservations']['MASAC']['vram_gib'] == largest and int(80.0//device_vram(largest)) == 6
  L223 [masac]: short = worker_limit(['HAPPO', 'MASAC'], requirements, {'ram_gib': 500.0, 'vram_gib': largest - 1, 'cpu_count': 32},
  L225 [masac]: assert short['workers'] == 0 and 'insufficient_resources:MASAC:vram' in short['reasons']

### tests/fresh_training/test_seed_statistics.py  (178 líneas, tracked)
  L13 [masac]: ALGORITHMS = ('HAPPO', 'MASAC', 'MATD3', 'MAAC')

### tests/fresh_training/test_stage_phases.py  (420 líneas, tracked)
  L8 [masac]: (earlier campaigns used {HAPPO, MASAC} then {MATD3, MAAC}); those tests declare that layout in a
  L23 [masac]: # SPEC-015 D-M3-26/D-M3-27 (factura_v21): MASAC retired, one phase.
  L30 [masac,old_campaign]: """The factura_v20 layout {HAPPO, MASAC} then {MATD3, MAAC}, prepared in tmp_path/'campaign'."""
  L50 [masac]: # phase, or the retired MASAC (D-M3-26) are refused.
  L53 [masac,two_phases]: [['HAPPO', 'MASAC'], ['MATD3', 'MAAC']]])
  L75 [two_phases]: # Two phases (synthetic, D-M3-27): the barrier between phases is still the code's.
  L83 [masac]: if treatment['algorithm'] == 'MASAC':
  L88 [masac]: assert sorted(called) == ['HAPPO', 'MASAC']
  L94 [masac]: assert [p['algorithms'] for p in result['phases']] == [['HAPPO', 'MASAC']]
  L187 [old_campaign]: # peak x 1.10 of the factura_v20 pilot (HAPPO 4 / 1, MATD3 10 / 1, MAAC 5 / 4 GiB of RAM / VRAM); the three
  L272 [masac]: assert 'HAPPO' not in frozen['buffers'] and 'MASAC' not in frozen['buffers']
  L307 [masac]: for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')}
  L338 [masac]: for a in ('HAPPO', 'MASAC', 'MATD3', 'MAAC')}
  L389 [masac]: # MASAC and HAPPO of the pilot are inside the learner at the same time and each keeps its reservation.
  L390 [two_phases]: # Two phases (synthetic, D-M3-26/D-M3-27): phase 1 enters first, heaviest first, and phase 2 fills the pool.
  L404 [masac]: if treatment['algorithm'] in ('HAPPO', 'MASAC'):
  L412 [masac]: # MASAC enters first and holds what the 3 other pilot attempts (their VRAM + 0.6 GiB of CUDA context each)
  L413 [old_campaign]: # leave, minus its own context; HAPPO gets what MATD3 and MAAC leave beside it (audit F1; factura_v16).
  L417 [masac]: assert seen['MASAC']['worker_vram_gib'] == pytest.approx(78.83 - others - ctx)
  L419 [masac]: assert seen['HAPPO']['worker_vram_gib'] + seen['MASAC']['worker_vram_gib'] + 2*ctx <= 78.83 + 1e-9
  L420 [masac]: assert seen['HAPPO']['torch_threads'] + seen['MASAC']['torch_threads'] <= 12
