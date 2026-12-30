# Runbook de la campaña nueva (sin resultados históricos)

<div align="justify">

Campaña `fresh_iquitos_20261217_factura_v31`, alias de almacenamiento `iquitos_factura_v31`, sobre el dataset
`data/campaigns/iquitos_v6_trial31` (14 edificios Building_0 … Building_13, único código del proyecto desde el 2026-12-06, con su nombre real en `raw/buildingcsv/building.csv`; SPEC-016 D-V6-62, D-V6-74, D-V6-109 y D-V6-133..138; SPEC-018 D-18.30 y D-18.33) (`configs/experiments/iquitos.yaml`, que manda si este texto se queda atrás).
Preparada el 2026-12-17; el commit y el ZIP `iquitos_factura_v31_<commit>_colab_modular_overlay.zip` se registran al publicarlo en `MyDrive/MADRL_campaigns/`.
Pasos en Colab hasta el piloto: este runbook, sección 4; el [plan del módulo 8](../plans/modulo8_campana.md) es el registro histórico de las campañas v15–v20.
Plan: `docs/plans/entrenamiento.md`; diseño: `docs/plans/entrenamiento_diseno.md`.
Estado vigente: `specs/STATUS.md`.

Remediación actual: [contrato v1 y diferencias con el PT](../decisions/contrato_v1_pt.md). Preparar una campaña nueva congela el contrato de algoritmos, todas las entradas, supervisión y aplicabilidad de KPI; una campaña de un corte anterior no se vuelve válida editando hashes manualmente.

El desbloqueo de test pertenece a los artefactos de la campaña explícita y se genera al revalidar la selección HPO. Se conserva con Drive; un `test_unlock.json` arbitrario junto al dataset no abre el conjunto de prueba. Los KPI finales requieren evidencia física del horizonte completo (8784 pasos de validación en 2024 y 8760 de test en 2025); los diagnósticos cortos no cumplen esa puerta. Las configuraciones HPO que comparten una semilla son candidatos distintos, no réplicas adicionales.

Si el planificador aplica un presupuesto de replay, cada intento conserva `phase_budget.json` con su identidad y la copia íntegra del presupuesto utilizado, escrita antes del aprendiz. La restauración y el reuso de un intento completo no dependen de un resultado final de etapa que aún podría no existir tras un corte. Esta custodia no habilita recortar buffers del contrato canónico: actualmente no declara `phase_buffer` y conserva la capacidad nativa.

</div>

## Reglas que no cambian

<div align="justify">

- Única vía de lanzamiento: `python -m uc3m.application.training.cli`. Los
  lanzadores locales `.bat`/`.ps1`, `uc3m/train.py`, el runner Colab anterior y
  AWS están retirados (`governance/repository_layout.yaml`, sección `launch`).
- El entrenamiento se ejecuta en Colab con el único cuaderno de entrenamiento
  `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`, cliente de la CLI. Piloto y etapas oficiales
  usan el mismo cuaderno; no se guardan copias por etapa.
- Un intento nuevo empieza en el episodio 0. Uno cortado por el fin de la sesión (sin
  `completion.json`) continúa desde su último episodio completo: al final de cada episodio el
  lanzador guarda en `native/**/resume/` pesos, optimizadores, generadores aleatorios, contadores,
  estado del observador y del supervisor, y las transiciones nuevas de la memoria de experiencias,
  todo con sha256; Drive conserva el intento en curso en `inprogress/` y 2.1 lo restaura (SPEC-015
  D-M3-14). Un intento terminado se restaura solo si vuelve a coincidir con su plan; en `confirm` y
  `sensitivity` las opciones fijas del algoritmo se aceptan en cualquier orden con los mismos valores,
  porque el manifiesto las guarda en orden alfabético y el intento se lanza con el de
  `configs/algorithms/native.yaml` (SPEC-018 D-18.40). Un intento terminado se restaura
  sin su traza, sus modelos por episodio, `checkpoint_latest.pt` ni `native_cache`: quedan solo en Drive y
  la restauración los comprueba por nombre y tamaño, sin descargarlos (SPEC-018 D-18.41 y D-18.44). La 2.1 escribe su avance cada minuto en líneas
  `[restauración]` (SPEC-018 D-18.43). Un intento que terminó con un fallo o con *salvage* queda como evidencia fallida y se
  lanza otro desde cero. Un intento matado desde fuera (SIGKILL o falta de memoria en el registro del
  kernel) no es un fallo: no recibe `completion.json`, queda en `interruptions.jsonl` y continúa desde
  su último episodio, y Drive solo libera su punto de control en `inprogress/` con una completion
  verificada (D-M3-21). El trace por paso queda en `data/trace.csv`, nunca acumulado en memoria (D-M3-20).
- Ninguna entrada puede venir de `outputs/` históricos, del dataset horario
  anterior de CityLearn, de `.cache/` ni de punteros `latest_*`.
- Importes en USD. Facturas en PEN convertidas con el tipo de cambio mensual del
  BCRP (serie PN01210PM, promedio bancario del mes; SPEC-016 D-V6-107).

</div>

## 1. Dataset nuevo (T2)

<div align="justify">

El dataset activo ya está construido y no hay que rehacerlo:
`data/campaigns/iquitos_v6_trial31/dataset_acceptance.json` tiene
`dataset_verified=true`, 22 de 22 puertas y hash `47430227…`.

Un dataset nuevo lleva otro alias y otra campaña. trial31 se construyó con esta orden (desde el commit `2ae71768`; trial30, del commit `63548b62`, arrancaba los BESS bajo su mínimo y queda como evidencia sin usar, SPEC-016 D-V6-138):

</div>

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify_project_context.ps1
.\.venv39-citylearn-v3\Scripts\python.exe -B tools/dataset/build_fresh_campaign_dataset.py --campaign-id fresh_iquitos_20261215_v6_trial31 --storage-alias iquitos_v6_trial31 --dataset-version v6 --fx-from data/campaigns/iquitos_v6_trial29/raw/fx/bcrp_pn01210pm.json --tariffs-from data/tariffs/osinergmin/pliegos
```

<div align="justify">

`--fx-from` copia byte a byte una respuesta oficial de la API del BCRP (serie PN01210PM, 2023-01 a 2025-12) y
`provenance.json` registra su origen y su sha256; sin la opción, el constructor la descarga. `--tariffs-from`
reutiliza los pliegos de Osinergmin ya descargados (42 pliegos) y los vuelve a verificar.

Escribe `data/campaigns/<alias>/{raw,dataset,audit}`, `provenance.json`,
`quality_flags.csv`, `dataset_build_manifest.json` y `dataset_acceptance.json`.
Solo continuar si `dataset_verified=true`. Si la raíz existe, el constructor se
niega: un intento fallido se mueve a `data/maintenance/dataset_builds/failed/`.

</div>

## 2. Splits, normalizador y verificación de equipos (T3, automático)

<div align="justify">

El constructor del paso 1 ejecuta este paso por sí mismo cuando `dataset_verified=true` (SPEC-016 D-V6-120); no
hay una orden aparte. Solo para volver a congelar un dataset ya construido:

</div>

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B tools/dataset/split_campaign.py --storage-alias <alias>
```

<div align="justify">

Escribe `splits/{train_2023,validation_2024,test_2025}`, `split_manifest.json`
(con los parámetros de equipos fijados por diseño, `design_seed=0`),
`normalizer.json` (límites ajustados solo con 2023), `split_smoke.json` y `v3_device_check.json`: cada agente tiene
acción solo sobre los equipos que existen y cada BESS, tanque, cargador, equipo de frío y FV responde a su acción en
una semana de prueba por el simulador v3. Si la verificación falla, el paso termina con código 4 y `prepare` se niega.

</div>

## 3. Preparar la campaña (no entrena)

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage prepare
```

<div align="justify">

Crea `outputs/campaigns/iquitos_factura_v31/campaign_manifest.json` y
`stages/{pilot,hpo_screen,hpo,confirm,sensitivity}.json`. Compiten los 3 MADRL de la tesis: HAPPO,
MATD3 y MAAC (SPEC-015 D-M3-26). Presupuesto: piloto 9
tratamientos (3 MADRL × semillas de desarrollo 901-903, SPEC-018 D-18.3) × 3 episodios de 8760 pasos /
236 520 pasos (mide RAM, VRAM y tiempo reales; no cuenta como confirmación). Al terminar, la CLI aplica la
compuerta robusta de aprendizaje (SPEC-015 D-M3-24(6) y D-M3-36, `uc3m/application/training/pilot_gate.py`):

- **Tendencia:** una semilla aprende si la diferencia de recompensa entre el último y el primer episodio de entrenamiento supera t·σ, con σ estimada sobre las semillas. Un algoritmo pasa si aprende la mayoría de sus semillas y la mejora media supera t·σ/√n.
- **Control:** el punto de control final de cada semilla, evaluado de forma determinista, supera a su propia referencia sin control.

El resultado queda en `stages/pilot_learning_gate.json`. Si un algoritmo no pasa, la CLI sale con 3 y la cadena se detiene. La HPO se hace por *successive halving* con un escalón (SPEC-015 D-M3-12;
Jamieson y Talwalkar 2016, Li et al. 2018 y 2020): el cribado `hpo_screen` entrena, en E1 con las 3 semillas
de desarrollo (SPEC-018 D-18.3), las 8 configuraciones de la rejilla de cada uno de los 3 MADRL: 72 tratamientos /
504 episodios / 4 415 040 pasos; al empezar `hpo`, la CLI evalúa el cribado en `validation_2024`, ordena cada
algoritmo con la puntuación de la selección y publica en `hpo_promotion.json` (con su hash
en el manifiesto) los ⌈8/3⌉ = 3 mejores factibles, que entrenan `hpo`: 81 tratamientos de
216 planificados / 1 620 episodios / 14 191 200 pasos, desde cero. La configuración se
congela entre los promovidos. Confirmación 108 / 18 921 600; sensibilidad 54 / 9 460 800.
Ese es el presupuesto de entrenamiento, igual para los 3 MADRL. MATD3 simula además 3
episodios aleatorios de calentamiento por intento antes de entrenar (`num_random_episodes` 2, del orden
de los 25 000 pasos iniciales de TD3, D-M3-24); el manifiesto los cuenta en `warmup_episodes` y
`simulated_env_steps`: piloto 9 / 315 360, cribado 72 / 5 045 760, HPO 81 / 14 900 760, confirmación
108 / 19 867 680 y sensibilidad 54 / 9 933 840. La selección final nombra siempre un solo ganador
(`model_selection.json`: `winner` y `winner_basis`, D-M3-24).
La recompensa (perfil `thesis_indicators_v9`, SPEC-015 D-M3-25) normaliza cada término y cada eje por su
magnitud media en la corrida sin control del tramo cargado; sin control, cada eje aporta su peso de la matriz
E1/E2/E3 y se cumple su orden de prioridad. Las referencias quedan en `metadata['axis_references']` del intento.
Cada etapa entrena en un solo pool
(decisión del propietario del 2026-11-29): cada intento reserva la RAM y la VRAM de su
propio algoritmo (`runtime_requirements` de `native.yaml`) y entra cuando su reserva cabe
en lo que dejan los que ya corren. Los 3 MADRL entrenan en una sola fase (SPEC-015 D-M3-27): los intentos entran en el orden de la etapa y,
cada vez que termina uno, su lugar lo toma el siguiente que quepa. Con dos fases y pocas CPU entraba primero
HAPPO y MATD3, el más lento, quedaba al final. Cada intento reserva lo que su corrida necesita (SPEC-015 D-M3-13): la RAM base de cada
algoritmo está en `native.yaml`, tomada del piloto de `factura_v20` (`docs/audits/mediciones_factura_v20.json`,
el primero con el trace en disco): HAPPO 4, MATD3 10 y MAAC 5 GiB, con un piso de 4 GiB (D-M3-27); en una H100
de 48 CPU (medidas en `factura_v17`, `docs/audits/mediciones_factura_v17.json`) y 172 GiB de RAM (piloto de
`factura_v20`) el cribado entra entero a la vez y las demás etapas admiten 26 intentos. Además, tras el piloto, cada uno reserva su pico medido × 1,10
crecido con `ram_growth_gib_per_episode` hasta los episodios de la etapa (D-M3-16, D-M3-21); el
pool cuenta junto a cada intento CUDA su contexto en el dispositivo (0,6 GiB, medido en la
H100), que el asignador de torch no ve. Cada intento recibe al entrar su techo de VRAM y RAM y sus hilos.
El techo es su reserva más una parte igual del sobrante (lo libre menos lo que reservan los pendientes
que pueden entrar a su lado), repartida con los huecos que nadie ha pedido todavía; las CPU se reparten
entre todos los huecos abiertos (SPEC-018 D-18.32, 2026-12-16: en `factura_v30` la cadena de HAPPO pidió
turno antes y su primer intento retuvo todo lo libre, así que MATD3 y MAAC esperaban con la H100 casi ociosa).
El orden de entrada deja a cada cadena al menos 3 intentos corriendo y, por encima de ese mínimo, da el turno a la
cadena con más trabajo pendiente: episodios en espera por los segundos por episodio medidos en sus intentos terminados
(SPEC-018 D-18.39; en `factura_v31`, MATD3 3 708 s, HAPPO 1 994 s y MAAC 658 s). El sitio de esos 3 intentos se guarda aunque la cadena pida turno más
tarde: una cadena que ya los tiene no lo ocupa (SPEC-018 D-18.42). El disco admite un intento si cabe
lo que aún le falta escribir tras 12 GiB de reserva y lo pendiente de los intentos en curso, y una línea `[espera]` dice
por qué no entra el siguiente.
El pool retiene ese techo, de modo que la suma de techos y contextos nunca supera la capacidad medida;
cada intento ocupa una CPU, así que las CPU medidas en el servidor también limitan los intentos a la vez. Cada intento registra su pico CUDA real (`cuda_peak` en `learning_evidence.json`). La fracción
de CUDA es el techo dividido por la VRAM total del dispositivo, que es sobre la que
torch la aplica, y en el pool el hijo comprueba sus requisitos contra el techo concedido,
no contra la memoria libre de ese instante; esta última queda registrada como
`machine_vram_gib` (auditoría del 2026-11-29: con la v14 un intento que entraba junto a otro ya crecido podía ser
rechazado y detener la etapa). Un fallo
no detiene el pool: solo tres fallos seguidos detienen las admisiones, y un tratamiento completo o
resuelto las reanuda (D-M3-22, D-M3-23). `prepare` no entrena, pero mide la RAM
y la VRAM libres y las CPU para imprimir `phase_plan` y `pool_plan`.
Confirmación y sensibilidad exigen `configuration_freezes.json` (congelado por
algoritmo seleccionado en validación); sensibilidad genera catálogos de pesos
derivados con hash en `stages/sensitivity_catalogs/`. Cada intento escribe
`supervision.json` y se rechaza si los términos de VE, BESS y confort dominan los ejes
ponderados (`supervision.max_constraint_dominance_ratio`).

</div>

## 4. Ejecutar una etapa (solo con decisión escrita del propietario)

<div align="justify">

Registro histórico de los pasos de las campañas v15–v20: [plan del módulo 8](../plans/modulo8_campana.md).

1. El propietario deja escrita su decisión, con fecha y etapa. No se edita
   `configs/experiments/iquitos.yaml`, porque entra en la identidad de la campaña:
   `authorized_stages` sigue en `[]`. Autorizar no requiere ningún commit.
2. Publicar primero los submódulos y después el repositorio padre (`git -C CityLearn push`, luego
   `git push`). `build_colab_bundle.py` se niega si hay cambios sin commit en el código de la campaña,
   un submódulo desalineado o un commit que no está en su remoto (D-M3-23): Colab no podría
   descargarlo (error 128). Regenerar el paquete local para Colab una sola vez por campaña, después del
   último commit:
   `.\.venv39-citylearn-v3\Scripts\python.exe -B tools/colab/build_colab_bundle.py`
   crea `outputs/colab_delivery/<alias>/<alias>_<commit8>_colab_modular_overlay.zip`, y
   `tools/colab/publish_bundle_to_drive.py` lo copia a `Mi unidad/MADRL_campaigns/`, de donde
   lo toma la celda 1.1b. Conservar ese ZIP mientras dure la campaña.
   Parar sin perder avance (SPEC-015 D-M3-21): el botón Detener de la celda 7.2 mata la CLI, espera a
   que los intentos se cierren y copia a Drive; si algo queda colgado, en la Terminal de Colab
   `cd /content/MADRLCitytleranflexresdr && .venv39-citylearn-v3/bin/python tools/colab/stop_stage.py`.
   Un intento que el sistema mata por falta de memoria continúa desde su punto de control.
   Las cinco etapas de `factura_v31` tienen autorización vigente (`STANDING_AUTHORIZATION`; propietario,
   2026-12-17, SPEC-018 D-18.33 y D-18.16; antes, las de `factura_v24` a `factura_v30`): en Colab
   la celda 7.2 lanza el piloto sin editar nada y, si termina verificado, sincronizado y supera la compuerta
   de aprendizaje, sigue sin cortar con el cribado y la HPO; evalúa la HPO en validación 2024, congela la
   configuración y entrena `confirm` y `sensitivity`
   (`CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo', 'confirm', 'sensitivity')`); al final cierra la campaña
   (`CLOSE_CAMPAIGN = True`) con las evaluaciones, los análisis y la selección en el orden de abajo.
   Compiten HAPPO, MATD3 y MAAC (D-M3-26). Los pasos 3 y 4 sirven para relanzar una etapa a mano.
3. En el tutorial, fijar `RUN_STAGE` en la celda 7.2 (`pilot`, y luego `hpo_screen`, `hpo`,
   `confirm`, `sensitivity`) y revisar el plan que imprime.
4. En la misma celda 7.2, poner `EXECUTE_STAGE = True`, escribir en `OWNER_DECISION` dónde y cuándo
   quedó la decisión, y ejecutarla. La celda pasa `--owner-authorized <texto>` a la CLI,
   que añade una línea a `stages/owner_authorizations.jsonl`. Al relanzar la misma
   etapa se repite la misma referencia. Cada
   intento terminado se copia a Drive. Al terminar, volver a `EXECUTE_STAGE = False`.

Orden obligatorio, el que sigue la 7.2 encadenada (SPEC-018 D-18.16): piloto → cribado (`hpo_screen`) → HPO
→ evaluación de HPO en validación 2024 (C9 con `EVAL_STAGE = 'hpo'`) → congelado de configuración (C8) →
confirmación → sensibilidad (las dos entrenan con el congelado; la sensibilidad no lee la selección) →
evaluación de confirmación en validación 2024 (C9, 108 intentos) → análisis y selección sobre esa
partición (C10) → evaluación de sensibilidad en validación 2024 (C9, 54 intentos; C10 por variante,
`p055` y `p065`) → evaluación congelada de confirmación en prueba 2025 (C9, 108 intentos) → análisis
en prueba 2025 (C10, sin selección). `confirm` y `sensitivity` se niegan sin
congelado de configuración. `pipeline select` solo acepta validación 2024, y nada
vuelve de la prueba a la selección. La evaluación de `confirm` en prueba 2025 se niega
mientras no exista `model_selection.json` de validación 2024
(`uc3m/application/pipeline.py`, `require_selection_before_test`).

</div>

## 5. Revisar fallos

<div align="justify">

Cada intento deja `attempt.json`, `child.log`, `learning_evidence.json` y
`completion.json`. Rechazos y su significado:

</div>

| Motivo | Significado |
|---|---|
| `no_successful_update:<owner>` | El optimizador no aplicó ninguna actualización con gradientes finitos |
| `parameters_unchanged:<owner>` | Hubo pasos, pero los parámetros no cambiaron |
| `completed_with_salvage` | El backend capturó una excepción y guardó artefactos; no es completitud |
| `trajectory_shorter_than_target` | Los pasos reales no alcanzan episodios × horas declarados |
| `no_checkpoint` | No hay un paquete de checkpoint recargable con tensores finitos |
| `constraint_terms_dominate_weighted_axes` | Los términos de VE, BESS y confort dominan los ejes ponderados |

<div align="justify">

Recuperación: no editar el intento. Relanzar la etapa reutiliza los intentos verificados, continúa
desde su último episodio los cortados con punto de control (D-M3-14) y crea `try_NN+1` desde cero para
los fallidos; en un mismo lanzamiento cada tratamiento tiene dos intentos. En `hpo_screen` y `hpo`, un
rechazo solo por `no_successful_update`, `low_success_ratio`, `parameters_unchanged` o
`constraint_terms_dominate_weighted_axes` deja el candidato infactible: no se reentrena y la etapa
sigue (D-M3-23).

</div>

## 5b. Resultados de la tesis en el PC (SPEC-018 D-18.17 y D-18.18)

<div align="justify">

Sin entrenar ni simular, y también mientras Colab entrena:

</div>

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe tools\thesis\campaign_results.py all
```

<div align="justify">

Sin `--alias` se usa la campaña configurada en `configs/experiments/iquitos.yaml`. Con resultados completos,
`all` termina con `chapters`, que escribe el Cap. 5 y el resumen de decisiones y del algoritmo seleccionado de
los Cap. 1, 6 y 7 en `docs/chapters/`, solo entre los marcadores `<!-- campana:resultados:inicio -->` y
`<!-- campana:resultados:fin -->` (D-18.18).

`pull` copia `MADRL_campaigns/<alias>/<campaign_id>/outputs` de Drive a
`outputs/drive_mirror/<alias>/<campaign_id>/`, verificando el sha256, sin lock ni escrituras en Drive.
`check` reverifica cada análisis con `read_verified_analysis`. `interpret` aplica
`configs/thesis/hypotheses.yaml` y escribe `thesis_results.json` y `resultados_cap5.md` en
`outputs/thesis_results/<alias>/<campaign_id>/`. Solo `confirm/test_2025` decide H0G/H1G y HE10-HE31.
Códigos de salida: 0 completo, 1 incompleto (nombra lo que falta), 2 rechazado. No ejecutar
`pipeline analyze` dentro del espejo: escribe en `campaign_manifest.json` y rompe el siguiente `pull`.
El propietario decidió P-18.1 a P-18.4 el 2026-12-05 (`owner_decisions` en `configs/thesis/hypotheses.yaml`).

</div>

## 6. Retiro de históricos (T0)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/maintenance/retire_historical_outputs.ps1 -Phase Plan
powershell -ExecutionPolicy Bypass -File scripts/maintenance/retire_historical_outputs.ps1 -Phase Execute -Manifest data/maintenance/historicos/retirement_plan.json
```

<div align="justify">

Solo la lista cerrada R-01..R-07. Resultado en
`data/maintenance/historicos/retirement_result.json`.

</div>
