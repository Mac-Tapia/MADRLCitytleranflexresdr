# Módulo 8: campaña de entrenamiento en Colab

> **Registro histórico** (nota del 2026-12-06): las campañas y datasets que este documento llama vigentes ya no lo son; el estado vigente está en `specs/STATUS.md` y `configs/experiments/iquitos.yaml`.

> **HISTÓRICO (2026-12-03):** este plan registra la preparación de las campañas `factura_v15` a `factura_v20`: 4 algoritmos con MASAC, dataset `iquitos_v6_trial13` del sitio anterior a D-V6-62, dos fases, un presupuesto de 4/288/108/144/72 tratamientos y la autorización del 29 de noviembre de 2026 para `factura_v16`. No describe la campaña vigente. El estado vigente es `factura_v21` (`configs/experiments/iquitos.yaml`): 3 MADRL (HAPPO, MATD3 y MAAC; MASAC retirado, SPEC-015 D-M3-26), una sola fase (D-M3-27), `data/campaigns/iquitos_v6_trial14` con 14 edificios (SPEC-016 D-V6-62), presupuesto pilot=3, hpo_screen=24, hpo=81, confirm=108 y sensitivity=54, y autorización del propietario del 3 de diciembre de 2026 para pilot, hpo_screen y hpo encadenados (confirm y sensitivity exigen otra autorización). La guía vigente es `docs/architecture/runbook.md` junto con el tutorial `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`; el estado conciliado está en `specs/STATUS.md`.

**Para:** el propietario del proyecto, que ejecuta la campaña.
**Fecha:** 2026-11-08. **Revisión leída:** `df4f5ccc`, rama `fix/madrl-traceability-docs`, más el árbol de trabajo con las correcciones de esta tanda, todavía sin commit.
**Origen:** [plan completo, módulo 8](implementacion_completa.md).
**Estado:** plan. Este documento no autoriza ninguna etapa y nada de lo que describe se ha ejecutado en Colab.

Los números de línea corresponden a ese árbol de trabajo y pueden moverse con el commit. Las rutas usan `<alias>`, que es `storage_alias` de `configs/experiments/iquitos.yaml`; el cuaderno lo lee del mismo sitio (celda 2.1).

**Dataset y acciones de esta campaña.** El dataset definitivo es `iquitos_v6_trial13`, 13/13 puertas (decisión 4, abajo). Al leer, su carpeta no tiene `dataset_acceptance.json` y `iquitos.yaml` todavía nombra el dataset anterior. Los 4 algoritmos actúan sobre la rejilla común de D-M3-10: 5 niveles por equipo, 44 equipos y 220 acciones.

## Decisiones del propietario del 2026-11-08

Están decididas. Ninguna autoriza una etapa.

1. **`confirm` también se evalúa en `validation_2024`:** son 144 evaluaciones más, porque `pipeline select` las necesita. El orden en `confirm` es C9 en `validation_2024`, C10 con análisis y selección sobre esa partición, y después C9 y C10 en `test_2025`.
2. **Un ganador inferencial tiene que ganar en los tres ejes** (`selection_inference` en `uc3m/application/pipeline.py`). Las decisiones por eje quedan en el informe. No tener ganador es un resultado válido.
3. **La energía horaria de ASHRAE G14 es solo informativa,** no una condición para entrenar. CityLearn v2 evalúa su modelo térmico con el RMSE y el MAPE de la temperatura (`CityLearn/citylearn/end_use_load_profiles/neighborhood.py:362-369`). El criterio térmico es el error de temperatura, como en v2.
4. **`iquitos_v6_trial13` se construye una vez,** con D-V6-57 y D-V6-58 ([SPEC-016](../../specs/016-iquitos-v6/spec.md)), y no se reconstruye más 13/13 puertas. D-V6-20 queda cerrada por D-V6-58.

## 1. Lo primero que hay que saber

**Los dos bloqueos de código del piloto están corregidos, pero sin commit, y el piloto no se ha ejecutado.** El tercer problema se redujo y no desaparece: el piloto sigue sin alcanzar el pico de memoria de MASAC. Falta además lo que pide la sección 2, incluida la decisión escrita del propietario.

| Id | Problema | Estado | Qué se eligió | Evidencia |
|---|---|---|---|---|
| B1 | El tratamiento `pilot/masac/e1/seed_901` no llevaba `--rnn-hidden-dim`. La comprobación de recursos lo rechazaba, y por eso MATD3 y MAAC nunca empezaban. | **Resuelto** en el árbol de trabajo | Dar al piloto de MASAC el único ancho que busca, 128 (D-M3-8), con `--rnn-hidden-dim 128`. Los otros tres algoritmos no cambian. | `single_candidate_arguments` en `uc3m/application/training/fresh_campaign.py`. Prueba: `tests/fresh_training/test_pilot_launchable.py`. El DAG en memoria da `--rnn-hidden-dim 128`. |
| B2 | Autorizar una etapa exigía editar `iquitos.yaml`, que forma parte de la identidad de la campaña. Tras preparar la campaña, la CLI respondía `campaign_inputs_changed`. | **Resuelto** en el árbol de trabajo | La opción `--owner-authorized <texto>` de la CLI autoriza un lanzamiento y añade una línea con ese texto a `outputs/campaigns/<alias>/stages/owner_authorizations.jsonl`, fuera de la identidad. `authorized_stages` sigue en `[]` y no se edita. | `uc3m/application/training/cli.py`. Prueba: `tests/fresh_training/test_pilot_launchable.py`, que comprueba además que el YAML no cambia. |
| B3 | El piloto de 3 episodios no alcanza el lote de 32 episodios del crítico de MASAC. | **Reducido, sigue abierto** | 7.2 guarda el pico de VRAM en `stages/<stage>_gpu_memory.json` y lo imprime. Ya hay una lectura, pero de lotes de hasta 3 episodios, así que la comparación con los 74,5 GiB sigue siendo una extrapolación (sección 6). | `tools/colab/colab_session.py`. Lote del crítico: `external/MARL/src/runner_msac.py:68`. |

B1 y B2 son cambios aplicados por la sesión que integra esta tanda. El propietario los acepta o los rechaza al revisarla: el repositorio no guarda todavía una decisión suya sobre ellos.

**Riesgo conocido.** MASAC alcanza su lote de 32 episodios del crítico por primera vez en `confirm`, en el episodio 32. Por eso ni el piloto ni HPO miden su pico de VRAM (sección 6).

## 2. Requisitos antes del piloto

Cada punto tiene responsable y estado comprobable. Una casilla marcada significa que se comprobó el 2026-11-08 en el árbol de trabajo. Ningún punto autoriza el piloto.

- [ ] **Regla del propietario.** Responsable: propietario. No se entrena hasta cerrar los módulos 3 a 7 (D-V6-11, en `configs/experiments/iquitos.yaml:2`). Hoy no están todos cerrados: los módulos 3b, 5, 6 y 7 tienen trabajo abierto ([hoja de ruta](hoja_ruta_modulos.md)). Para lanzar antes, el propietario tendría que cambiar esta regla por escrito.
- [ ] **B1 y B2 en un commit.** Responsable: integrador. Código y pruebas están en el árbol de trabajo. Faltan el commit y la puerta `-Scope Repository`.
- [ ] **Dataset definitivo en un commit.** Responsable: integrador. Si `iquitos_v6_trial13` pasa sus puertas, hay que apuntar a él `storage_alias`, `campaign_id` y `dataset_root`, y hacer commit de su carpeta. Si no las pasa, decide el propietario.
- [x] **Facturas (D-V6-20).** Cerrada por D-V6-58: el propietario decidió no esperar confirmaciones externas. Lo que queda declarado está en la sección 8.
- [ ] **Publicación.** Responsable: integrador, con permiso del propietario para publicar. La celda 1.2 clona GitHub y hace `git checkout` del commit del paquete, así que ese commit y los de los submódulos deben estar publicados. Publicar `CityLearn` antes que el repositorio principal. Al leer, el principal iba 12 commits por delante de `origin` y `CityLearn` 4.
- [ ] **Paquete regenerado (D3).** Responsable: integrador. Se genera al final, después del último commit, porque el ZIP guarda el commit y el hash de cada archivo. El ZIP que hay en disco es de otra campaña y 1.2 lo rechazaría.
- [x] **Requisitos de memoria para `<alias>`.** Desde `factura_v19` (SPEC-015 D-M3-20/D-M3-21) el pico de un intento es el de todo su árbol de procesos, el trace por paso queda en disco, el pool deja `system_ram_reserve_gib` (12 GiB) a la máquina y, tras el piloto, cada algoritmo reserva al menos ceil(1,10 × (pico de su piloto + `ram_growth_gib_per_episode` × episodios que añade la etapa)). Desde `factura_v18` (SPEC-015 D-M3-16) cada reserva de `configs/algorithms/native.yaml` es el pico medido en la `factura_v17` × 1,10 (`measured_peaks`): MASAC 19 GiB de RAM y 8/12 GiB de VRAM (`rnn` 128/256), MATD3 18 y 1, HAPPO 10 y 1, MAAC 11 y 4. Lo comprueba `tests/fresh_training/test_runtime_requirements.py`.
- [ ] **Espacio en Google Drive** y una cuenta de Colab con acceso a la GPU elegida. Responsable: propietario.
- [ ] **Decisión escrita sobre `pilot`.** Responsable: propietario. Ver la sección 4.

## 3. Etapas y presupuesto

Las cifras se obtuvieron ejecutando en memoria `load_campaign_config` y `build_dag`, sin escribir nada, sobre `configs/experiments/iquitos.yaml` y `configs/algorithms/native.yaml`. Se repitió el 2026-11-08 con el alias que hoy nombra ese archivo. No se ejecutó `--stage prepare`. Coinciden con las reglas de esos dos archivos, y `--stage prepare` las imprime en el campo `budget`.

### Etapas que entrenan

| Etapa | Composición | Tratamientos | Episodios por tratamiento | Pasos por tratamiento | Episodios en total | Pasos de entorno en total |
|---|---|---:|---:|---:|---:|---:|
| `pilot` | 4 algoritmos × E1 × semilla 901 | 4 | 3 | 26 280 | 12 | 105 120 |
| `hpo_screen` | 8 candidatos × 4 algoritmos × 3 escenarios × 3 semillas (901, 902, 903) | 288 | 7 | 61 320 | 2 016 | 17 660 160 |
| `hpo` | los 3 mejores de 8 por algoritmo (de 288 planificados) × 3 escenarios × 3 semillas | 108 | 20 | 175 200 | 2 160 | 18 921 600 |
| `confirm` | 4 × 3 escenarios × 12 semillas (1001 a 1012) | 144 | 20 | 175 200 | 2 880 | 25 228 800 |
| `sensitivity` | 4 × 3 escenarios × 2 dominancias (0,55 y 0,65) × 3 semillas (1001 a 1003) | 72 | 20 | 175 200 | 1 440 | 12 614 400 |
| **Total** | | **616** | | | **8 508** | **74 530 080** |

- Un episodio dura 8 760 pasos (`configs/experiments/iquitos.yaml`).
- Desde `factura_v18` (SPEC-015 D-M3-17) el cribado entrena ⌈R/η⌉ = 7 episodios y HPO, confirmación y sensibilidad R = 20, el presupuesto con el que la HPO elige cada configuración (Hyperband, Li et al. 2018); hasta la v17 eran 3, 10 y 50.
- La HPO va por *successive halving* (SPEC-015 D-M3-12): `hpo_screen` entrena las 8 configuraciones de cada algoritmo 7 episodios; al empezar `hpo` la CLI evalúa el cribado en `validation_2024`, publica en `hpo_promotion.json` los ⌈8/3⌉ = 3 mejores factibles de cada algoritmo y solo esos entrenan `hpo`. Con las ventanas de D-M3-11 MASAC busca de nuevo en la rejilla completa (D-M3-8 queda sustituida).
- Un paso de entorno es una hora del distrito completo (el sitio anterior a D-V6-62).
- Cada intento verificado de la HPO conserva su último punto de control en `retained/` (Drive, verificado por sha256; SPEC-015 D-M3-19), unos 150–200 GB en total (estimación). Si las curvas no se estabilizan en R = 20, una versión con R mayor continúa esos intentos en vez de repetir la HPO.

### Reparto por fases

Una etapa corre en un solo pool (decisión del propietario del 2026-11-29). Las fases fijan el orden de entrada: la fase 1 entra primero, MASAC antes que HAPPO, y cada vez que termina un intento su lugar lo toma uno de la fase 1 que quepa o, si no, el más liviano de la fase 2. Tras el primer intento fallido no entra ninguno nuevo (`uc3m/application/training/phases.py`, `_run_pool`).

| Etapa | Fase 1: HAPPO y MASAC | Fase 2: MATD3 y MAAC |
|---|---:|---:|
| `pilot` | 2 | 2 |
| `hpo_screen` | 144 | 144 |
| `hpo` | 54 | 54 |
| `confirm` | 72 | 72 |
| `sensitivity` | 36 | 36 |

Requisitos por trabajador (`configs/algorithms/native.yaml`):

| Algoritmo | RAM (GiB) | VRAM (GiB) |
|---|---:|---:|
| HAPPO | 8 | 4 |
| MASAC | 8 en piloto y cribado, 10 en HPO, 50 en `confirm` y `sensitivity` (D-M3-13) | 8 con `rnn` 128, 11 con 256 (D-M3-11) |
| MATD3 | 8 (su replay ocupa 4,03 GiB; hasta la v15 reservaba 40, D-M3-13) | 4 |
| MAAC | 8 | 4 |

Además, cada intento CUDA ocupa 0,6 GiB de contexto en el dispositivo, que el pool reserva aparte (D-M3-13).

Cada intento reserva el requisito de su propio algoritmo y entra cuando su reserva cabe en lo que dejan los que corren. Con lo que midió Colab el 2026-11-29 (164 GiB de RAM, 78,8 GiB de VRAM, 12 CPU), los 4 intentos del piloto entrenan a la vez y en las demás etapas caben 12 intentos simultáneos: las 12 CPU son el límite. Al entrar, cada intento recibe su techo (lo libre menos lo que reservan, con su contexto CUDA, los pendientes que aún pueden entrar a su lado) y el pool lo retiene entero, así que la suma de techos y contextos no supera 78,83 GiB (v15, auditoría del 2026-11-29; v16, contextos). La fracción de CUDA se calcula sobre la VRAM total y cada intento comprueba sus requisitos contra su techo, no contra la memoria libre del instante. Esto es aritmética sobre las reservas de `native.yaml`, no una medición: el dato real es `pool_plan` en la salida de 7.1 y `stages/<etapa>_gpu_memory.json`.

### Etapas que no entrenan

El orden es: `hpo_screen` y `hpo` en 7.2 (la promoción ocurre al empezar `hpo`, dentro de la CLI), C9 con `EVAL_STAGE='hpo'` y C8. Después, `confirm` en 7.2, C9 en `validation_2024`, C10 con análisis y selección, y `sensitivity` en 7.2, C9 y C10 sobre `validation_2024`. Al final, C9 y C10 de `confirm` en `test_2025`. En el cuaderno, C9 va antes que C8, su valor por defecto es `hpo`, y C10 usa la etapa y la partición fijadas en C9.

| Paso | Qué hace | Comando o celda | Requisito |
|---|---|---|---|
| Promoción del cribado | Evalúa los 288 intentos de `hpo_screen` en `validation_2024`, ordena cada algoritmo con la puntuación de la selección y publica en `hpo_promotion.json` los 3 mejores factibles. Un algoritmo sin ninguno la rechaza. | La CLI de `hpo` al lanzarse (`pipeline promote`) | `hpo_screen` completo |
| Evaluación de HPO | Evalúa los 108 intentos promovidos en `validation_2024`. El congelado la exige. | C9 con `EVAL_STAGE='hpo'`, `EVAL_SPLIT='validation_2024'` | HPO completo |
| Congelado | Elige una configuración por algoritmo y escribe `configuration_freezes.json` y `test_unlock.json`. Si un algoritmo queda bloqueado, no se congela ninguno. | C8 (`pipeline freeze`) | Evaluación de HPO (`freeze_hpo` en `uc3m/application/pipeline.py`) |
| Evaluación de `confirm` en validación | Evalúa los 144 intentos de `confirm` en `validation_2024`. `pipeline select` la necesita. C9 copia a Drive mientras corre. | C9 con `EVAL_STAGE='confirm'`, `EVAL_SPLIT='validation_2024'` | `confirm` completo |
| Análisis en validación | `pipeline analyze` calcula la tabla por semilla y las pruebas. Un análisis incompleto se rechaza sin publicarse: C10 no usa `--publish-incomplete`, y un análisis publicado no se reemplaza. | C10 con `RUN_ANALYSIS = True` | Evaluación completa |
| Selección | Candidato descriptivo por hipervolumen, escrito una vez en `model_selection.json`. Solo acepta `validation_2024`. El ganador inferencial exige ganar en los tres ejes, y el estudio puede terminar sin ganador. | C10 con `RUN_SELECTION = True` (`pipeline select`) | Análisis completo en validación (`select_model` en `uc3m/application/pipeline.py`) |
| Sensibilidad | Evalúa los 72 intentos en `validation_2024` y analiza cada variante por separado. No alimenta la selección. | C9 con `EVAL_STAGE='sensitivity'`, `EVAL_SPLIT='validation_2024'`; C10 con `ANALYSIS_CANDIDATE` en `p055` y luego en `p065` | `sensitivity` completa. `pipeline analyze` la rechaza sin `--candidate`. |
| Evaluación congelada en test | Evalúa los 144 intentos de `confirm` en `test_2025`. | C9 con `EVAL_STAGE='confirm'`, `EVAL_SPLIT='test_2025'` | `test_unlock.json` válido (`uc3m/application/evaluation/test_access.py`) |
| Informe estadístico en test | `pipeline analyze` calcula. `tools/eval/build_campaign_statistical_report.py` no calcula nada: solo lee ese análisis tras reverificarlo. Solo `confirm` en `test_2025` puede quedar como `scientifically_complete`. | C10 con `RUN_ANALYSIS = True` | Evaluación completa (`_analyze_stage` en `uc3m/application/pipeline.py`). `pipeline select` rechaza esta partición: dejar `RUN_SELECTION = False`. |

La sección 4 de `docs/architecture/runbook.md` fija el mismo orden. El código no impide abrir `test_2025` antes de seleccionar, porque `test_unlock.json` se escribe al congelar: este orden depende de quien ejecuta las celdas. El código tampoco fija cuándo va la sensibilidad, que aquí conserva su lugar anterior, antes de test.

«Entrenar sin el edificio de factura sintética» (tarea 8.3, D7) queda cerrado: el propietario decidió el 2026-11-08 que todos los edificios del sitio anterior a D-V6-62, incluido el de factura sintética, entrenan en todas las etapas; no hay campaña sin ese edificio y su sensibilidad queda solo en la evaluación (D-M2-4).

## 4. Autorizar una etapa

Cada etapa necesita una decisión explícita del propietario. Ni este plan, ni un agente, ni una sesión anterior pueden darla. **Vigente (`factura_v22`, SPEC-018 D-18.16): el propietario autorizó las cinco etapas (4 y 5 de diciembre de 2026) y la 7.2 corre la campaña entera en una ejecución, con el congelado tras la HPO y el cierre en validación y prueba; lo que sigue de este apartado es el registro de `factura_v16` y sirve para relanzar una etapa a mano.** **El piloto, el cribado y la HPO de `factura_v16` están autorizados por el propietario (chat del 29 de noviembre de 2026); `confirm` y `sensitivity` no.** La celda 7.2 los trae en `STANDING_AUTHORIZATION`: lanza el piloto sin editar nada y, si sus 4 intentos terminan verificados y sincronizados, sigue sin cortar con el cribado y la HPO (`CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo')`). Para `confirm` y `sensitivity` se siguen estos pasos:

1. **El propietario decide y lo deja escrito,** con fecha y etapa. El lugar propuesto es `docs/plans/traspaso_sesiones.md`.
2. En Colab, deja `RUN_STAGE` en esa etapa en la celda 7.2 y revisa el plan que imprime (7.1 muestra el de todas).
3. En 7.2 pone `EXECUTE_STAGE = True`, escribe en `OWNER_DECISION` dónde y cuándo quedó esa decisión, y ejecuta la celda. 7.2 lanza la CLI con `--owner-authorized <texto>`, y la CLI añade a `stages/owner_authorizations.jsonl` la etapa, la fecha UTC, el texto y la vía.
4. Al terminar, vuelve a dejar `EXECUTE_STAGE = False`. Si queda en `True` y se cambia `RUN_STAGE`, 7.2 lanza la etapa nueva.

**No se edita `configs/experiments/iquitos.yaml` y no hace falta ningún commit para autorizar.** Ese archivo entra en la identidad de la campaña: editarlo después de preparar la campaña la invalida. `authorized_stages` sigue en `[]`.

Cada lanzamiento añade una línea al registro. Relanzar la misma etapa tras una desconexión no es una etapa nueva: se repite la misma referencia en `OWNER_DECISION`, y queda registrado igual.

**Lo que este mecanismo no hace.** La CLI no comprueba que exista la decisión escrita ni que el texto sea cierto: `--owner-authorized` es una declaración de quien ejecuta la celda. El archivo prueba que hubo un lanzamiento, no que el propietario lo aprobara. Por eso la decisión escrita es el control real.

Hay tres seguros más: `EXECUTE_STAGE` es `False` por defecto (solo las autorizaciones vigentes lo activan en Colab), 7.2 se detiene si `OWNER_DECISION` está vacío, y sin la opción o con el texto vacío la CLI responde `not_authorized` con código 2.

### Generar el paquete

Se hace una vez por campaña, después del último commit, y no es parte de la autorización:

1. `powershell -ExecutionPolicy Bypass -File scripts\verify_project_context.ps1`
2. `.\.venv39-citylearn-v3\Scripts\python.exe -B tools/colab/build_colab_bundle.py`
3. `.\.venv39-citylearn-v3\Scripts\python.exe -B tools/colab/publish_bundle_to_drive.py`

El paso 2 escribe `outputs/colab_delivery/<alias>/<alias>_<commit8>_colab_modular_overlay.zip` (no toca el cuaderno) y el 3 lo copia a `Mi unidad/MADRL_campaigns/`, verifica su SHA-256 y espera `status: in_drive_cloud`.

**Conservar el ZIP mientras dure la campaña.** Otro ZIP con otras fuentes hace que la campaña restaurada de Drive se rechace por entradas cambiadas. Tras una desconexión hay que subir el mismo archivo.

## 5. El piloto en Colab, paso a paso

### 5.1 Antes de lanzar

1. Abrir `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` con el botón **Open in Colab** (carga la rama publicada en GitHub); el ZIP de la campaña lo trae la celda 1.1b desde Drive.
2. **Entorno de ejecución → Cambiar tipo:** GPU A100, con RAM alta. El plan del módulo 8 asume una A100 de 80 GB. Que Colab ofrezca ese modelo a esta cuenta está **sin verificar**, y Colab no garantiza GPU ni duración de sesión.
3. Usar un solo entorno de ejecución por campaña. El bloqueo protege la copia a Drive, pero no impide que dos sesiones entrenen lo mismo.

### 5.2 Orden de las celdas

| Celda | Acción | Comprobar | Si falla |
|---|---|---|---|
| 0.verify, 1.1–1.2 | Verifica el servidor, trae el ZIP de Drive (1.1b), clona el commit del ZIP con sus submódulos y aplica el paquete (1.2). | Imprime «Paquete, revisión y submódulos verificados». | Detenerse: el paquete no coincide. |
| 1.2b–1.4 | Verifica los archivos e instala Python 3.9 y las dependencias fijadas. | Imprime las versiones y los imports. | Si pide reiniciar, repetir desde 0.verify. |
| 1.5–1.5b | Monta Drive, limpia entrenamientos anteriores y mide su espacio. | Imprime lo borrado y el espacio libre. | Si no puede borrar, detenerse. |
| 2.1 | Comprueba campaña, dataset y fuentes y restaura de Drive los intentos verificados. Anotar `DRIVE_ROOT`. | En la primera sesión, 0 restaurados. | Conflictos o rechazos detienen la celda: no borrar nada, revisar. |
| 7.1 | Prepara la campaña, sin entrenar, e imprime presupuesto, recursos, `phase_plan` y `pool_plan`. | Ver abajo. | Código 2 muestra el motivo. |
| M1 | Celda temporal de monitor (5.3). | Crece `gpu.csv` en Drive. | Sin monitor no hay curva de VRAM para G9: no lanzar. |
| P1 | Celda temporal de prueba del bloqueo (5.4). | Resultado esperado. | Anotar; es una puerta del piloto. |
| 7.2 | Lanza el piloto con su autorización vigente y, si termina verificado, la HPO sin cortar. | Código 0 y `training_complete` o `training_settled` (candidatos de la HPO infactibles por criterio, D-M3-23). Imprime el pico de VRAM y avisa si falló alguna copia a Drive. | Código 1 o 2 lanzan error; un plan con `workers` 0 imprime «sin iniciar» y no lanza nada. |
| Después | 7.3 (estado) y 8.3 [C9] con `RUN_EVALUATION = True`, `EVAL_STAGE, EVAL_SPLIT = 'pilot', 'validation_2024'`. | Cada intento aceptado y evaluado. | Es la primera evaluación real en Colab. |

El cuaderno trae las celdas finales en este orden: 7.3, 8.3 [C9], 8.4 [C8], 9.2 [C10] y 10.1 [C11]. En el piloto hay que cambiar `EVAL_STAGE` de C9, cuyo valor por defecto es `hpo`, y no ejecutar C8, C10 ni C11. Las celdas temporales y los valores editados no cambian la identidad, porque `examples_madrl_v3/` queda fuera de las fuentes vigiladas.

**Qué leer en 7.1 antes de lanzar:**

- `Presupuesto`: debe coincidir con la sección 3.
- `Recursos medidos`: anotar `ram_gib`, `vram_gib` y `cpu_count`. Es la primera medición real.
- `Plan de la etapa pilot`: cada fase con `workers` de 1 o más.
- Si `vram_gib` es menor que 74 o `ram_gib` menor que 50, MASAC se rechazará aunque el piloto consuma mucho menos: la comprobación aplica desde 1 000 pasos por episodio.
- Los 74,5 GiB de una GPU de 80 GB son una conversión usada en las pruebas y en `native.yaml`, no una medición de Colab.

### 5.3 Monitorizar

7.2 ocupa el cuaderno: imprime el avance cada `MONITOR_SECONDS` (120 s) y la salida de cada intento va a su `child.log`. 7.2 guarda solo el pico de la etapa; la curva que pide la sección 6 sale de esta celda temporal, que no se guarda en el repositorio y hay que lanzar antes de 7.2:

```python
# [M1] Monitor temporal del piloto
import subprocess
MONITOR = DRIVE_ROOT.parent/'monitor_piloto'
MONITOR.mkdir(exist_ok=True)
subprocess.Popen(f"nvidia-smi --query-gpu=timestamp,name,memory.total,memory.used,utilization.gpu "
                 f"--format=csv -l 5 >> '{MONITOR}/gpu.csv'", shell=True)
subprocess.Popen(f"while true; do date -u +%FT%TZ; free -g | sed -n 2p; sleep 30; done >> '{MONITOR}/ram.txt'",
                 shell=True, executable='/bin/bash')
```

- Mientras corre, revisar en Drive `gpu.csv`, `ram.txt` y la aparición de `completion.json` dentro de `DRIVE_ROOT`.
- Si la cuenta tiene terminal de Colab (**sin verificar**), se puede ver el avance con `tail -f` sobre el `child.log` más reciente de `outputs/campaigns/<alias>/`.
- `memory.used` muestra lo que PyTorch tiene reservado, no lo que usa en cada instante. Es una cota, no el dato exacto.
- Cada intento guarda `runtime_resources.json`, con la memoria libre **antes** de empezar.
- 7.2 guarda el pico en `stages/pilot_gpu_memory.json`, que la sincronización copia a Drive. Es la memoria más alta de `nvidia-smi` en toda la etapa, leída cada 30 s, y no separa algoritmos. Una subida más corta que ese intervalo puede no verse.
- Si el entorno muere, las últimas líneas de los registros en Drive pueden perderse: **sin verificar**.

### 5.4 Probar el bloqueo de Drive

El bloqueo es `.sync.lock` en `DRIVE_ROOT` (`uc3m/application/training/drive_sync.py:143` y `:272`). Solo está probado en disco local (`docs/architecture/colab.md`, sección «Fronteras y estado real»). Ejecutar después de 7.1:

```python
# [P1] Con el bloqueo tomado, una copia debe rechazarse
import subprocess, time
RETENER = ("import sys, time; from pathlib import Path; from uc3m.application.training.lock import run_lock\n"
           "with run_lock(Path(sys.argv[1])): time.sleep(45)")
retenedor = subprocess.Popen([str(PYTHON), '-c', RETENER, str(DRIVE_ROOT/'.sync.lock')], cwd=PROJECT_ROOT)
time.sleep(10)
ocupado = subprocess.run(SYNC_COMMAND + ['--sync'], cwd=PROJECT_ROOT, capture_output=True, text=True)
print('Con bloqueo:', ocupado.returncode, ocupado.stdout[-300:])   # esperado: 2 y refused
retenedor.wait()
libre = subprocess.run(SYNC_COMMAND + ['--sync'], cwd=PROJECT_ROOT, capture_output=True, text=True)
print('Sin bloqueo:', libre.returncode, libre.stdout[-300:])        # esperado: 0
```

Esto prueba dos procesos en un mismo entorno. Si el bloqueo funciona entre dos entornos distintos sobre Drive está **sin verificar**, y por eso se usa un solo entorno.

### 5.5 Probar la desconexión y la reanudación

Desde `factura_v17` (SPEC-015 D-M3-14), un intento cortado continúa desde su último episodio completo con su estado verificado, y uno terminado se reutiliza. Solo se rehace el episodio que estaba en curso.

1. Esperar a que aparezca en Drive el `completion.json` del primer tratamiento. Con el pool, HAPPO y MASAC entrenan juntos y HAPPO suele terminar primero.
2. Con el segundo tratamiento ya en marcha, **Entorno de ejecución → Desconectar y eliminar**. Hacerlo pronto reduce el trabajo que se repite.
3. Abrir un entorno nuevo y ejecutar de 0.verify a 2.1 con el **mismo ZIP**. 2.1 debe mostrar 1 o más restaurados completos.
4. Un relanzamiento conserva el pico de las sesiones anteriores en `stages/pilot_gpu_memory.json`.
5. Ejecutar 7.1, M1 y 7.2.
6. Comprobar en `outputs/campaigns/<alias>/stages/pilot_result.json`:
   - el primer tratamiento tiene `reused_verified_attempt: true`;
   - el interrumpido sigue en su misma carpeta (`try_01`) y su `learning_evidence.json` registra `resume.resumed_from_episode`;
   - `launch_history` registra el lanzamiento.

Anotar cuánto tarda rehacer 0.verify a 7.1: entra en el cálculo de horas.

### 5.6 Copia y restauración con SHA-256

La copia se hace sola durante 7.2. Si una copia falla, el entrenamiento sigue, y 7.2 imprime el fallo y lo cuenta en `sync_problems` (D9). Ese aviso no sustituye a estas pruebas: son la evidencia de G7.

**Cerrar la copia y revisarla** (`conflicts` debe quedar vacío):

```python
# [P2] Copia final con informe
print(cs.run_cli(SYNC_COMMAND + ['--sync'], cwd=PROJECT_ROOT, on_line=lambda line: None).report)
```

**Restaurar en un entorno limpio:** 0.verify a 2.1 deben terminar sin conflictos ni rechazos. Después se recalcula cada SHA-256 y se compara con el manifiesto de Drive:

```python
# [P3] Cada intento restaurado contra drive_sync_manifest.json
import subprocess
VERIFICAR = """
import json, sys
from pathlib import Path
from uc3m.application.training.drive_sync import directory_digest
artifacts, drive = Path(sys.argv[1]), Path(sys.argv[2])
registro = json.loads((drive/'drive_sync_manifest.json').read_text())
fallos = [r for r, h in registro['attempts'].items()
          if directory_digest(artifacts/r, training_only=True) != h or directory_digest(drive/r, training_only=True) != h]
print('intentos', len(registro['attempts']), 'fallos', fallos)
"""
subprocess.run([str(PYTHON), '-c', VERIFICAR, str(ARTIFACT_ROOT), str(DRIVE_ROOT)], cwd=PROJECT_ROOT)
```

**Probar una alteración sobre una copia,** sin tocar la original:

```python
# [P4] Una copia alterada debe rechazarse
import json, shutil, subprocess
CAJA = DRIVE_ROOT.parent/'prueba_alteracion'
shutil.copytree(DRIVE_ROOT, CAJA)
registro = json.loads((CAJA/'drive_sync_manifest.json').read_text())
alterado = sorted(registro['attempts'])[0]
with (CAJA/alterado/'attempt.json').open('ab') as archivo:
    archivo.write(b' ')
r = subprocess.run([str(PYTHON), '-m', 'uc3m.application.training.drive_sync', '--artifacts', '/content/restaurado_alterado',
                    '--drive', str(CAJA), '--restore', '--campaign-id', CAMPAIGN_ID],
                   cwd=PROJECT_ROOT, capture_output=True, text=True)
print(r.returncode, r.stdout[-600:])   # esperado: 2 y drive_copy_digest_mismatch en ese intento
```

**Copia fuera de Drive:** descargar la carpeta `DRIVE_ROOT` a un disco, fuera del repositorio, y conservarla con el registro de cada comprobación.

La tarea 8.1 compara cada SHA-256 con `drive_sync_manifest.json`. Los intentos de esta campaña no generan `evidence.json`, y `backup_run` los rechaza y remite a `drive_sync` (D5). El manifiesto guarda un SHA-256 por archivo de campaña, evaluación y análisis, y uno por instantánea de intento, no uno por cada archivo del intento.

## 6. Criterios para seguir o detenerse

El piloto no es un resultado de tesis. Sus cifras son de infraestructura y `scientific_acceptance` sigue en `false`. **Se sigue solo si se cumple todo.** Lo decide el propietario con la evidencia delante.

| # | Puerta | Se cumple cuando | Evidencia |
|---|---|---|---|
| G1 | Instalación | 0.verify a 2.1 sin errores | Salida del cuaderno |
| G2 | Plan | `budget` igual a la sección 3 y todas las fases con trabajadores | Salida de 7.1 |
| G3 | Aprendizaje | 4 de 4 tratamientos `training_complete`, con `failed_attempts` en 0, salvo el interrumpido a propósito | `pilot_result.json` y 7.3 |
| G4 | Supervisión | Ningún intento rechazado por `constraint_terms_dominate_weighted_axes` (límite 1,0, solo en E1) | `completion.json` |
| G5 | Bloqueo | P1 da 2 y luego 0 | Salida de P1 |
| G6 | Desconexión | Se cumple la sección 5.5 | `pilot_result.json` |
| G7 | Restauración | P2 sin conflictos, P3 sin fallos, P4 rechaza | Salidas de P2, P3 y P4 |
| G8 | Evaluación | C9 evalúa los 4 intentos sin fallos, y anotar el tiempo | Salida de C9 |
| G9 | VRAM de MASAC | Ver abajo | `gpu.csv`, `stages/pilot_gpu_memory.json` y `runtime_resources.json` |
| G10 | RAM | Ver abajo | `ram.txt` y `runtime_resources.json` |
| G11 | Sesión | El tratamiento más largo cabe en una sesión (sección 7) | Tiempos medidos |
| G12 | Drive | Espacio de los 472 tratamientos disponible (sección 7) | Tamaño de los intentos |
| G13 | Coste | El propietario acepta las horas y el coste estimados | Sección 7 |

### La VRAM de MASAC (G9)

**Resuelto en `factura_v16` con medición (SPEC-015 D-M3-11).** El autor actualiza el crítico y el actor sobre `min(episodios guardados, 32)` episodios completos (`external/MARL/src/runner_msac.py:68`). Medido en local el 2026-11-29 (RTX 4060, torch 2.8, `rnn` 128), el pico reservado fue 2,293 GiB con 2 episodios de 1 095 pasos y 4,549 GiB con 2 de 2 190: lineal en episodios × pasos, 1,04·10⁻³ GiB por episodio-paso, 4,4 veces la estimación del código. Con episodios de 8 760 pasos eso daba ~24 GiB en el piloto, ~80 GiB en la HPO y ~258 GiB en `confirm`: la HPO habría fallado en una H100 y `confirm` en cualquier GPU. La `factura_v15` se detuvo a los 30 minutos de su piloto por este motivo.

MASAC entrena ahora con 32 ventanas de 168 pasos tras 24 de *burn-in* de la GRU (R2D2, Kapturowski et al. 2019; DRQN, Hausknecht y Stone 2015). La memoria ya no depende de la etapa:

| Medida | `rnn` 128 | `rnn` 256 |
|---|---:|---:|
| Estimación calibrada (GiB) | 6,43 | 9,19 |
| Requisito hasta la v17, `max(4, techo(1,10 × estimación))` (GiB) | 8 | 11 |
| Pico asignado medido en la v17 (Colab H100, piloto y cribado, GiB) | 6,42 | 10,60 |
| Requisito desde la v18, `techo(1,10 × pico medido)` (GiB, D-M3-16) | 8 | 12 |
| Pico medido en local (GiB reservados) | 5,96 (corrida de 2 × 2 190 pasos) y 5,80 (intento verificado por el punto de entrada) | no cabe en 8 GB; se mide en el piloto de Colab |

El piloto de MASAC corre `rnn` 256, el candidato más pesado, y cada intento registra su pico en `learning_evidence.json` (`cuda_peak`). **Lectura en el piloto:** si el `cuda_peak.allocated_gib` de MASAC supera 12 GiB, detenerse antes de la HPO.

### La RAM (G10)

- El piloto de la v17 midió la RAM residente máxima de cada proceso (`ram_peak_gib`): MASAC 16,0, MATD3 15,49, MAAC 8,59 y HAPPO 8,54 GiB, por encima de sus reservas de entonces (8 GiB).
- Desde la v18 MASAC guarda su memoria en float32 y uint8 (D-M3-15, idéntica bit a bit para el aprendiz): 0,18 GiB por episodio en vez de 0,95, y 3,65 GiB a 20 episodios. Su reserva es la base medida (13,15 GiB) más esa memoria, × 1,10: 19 GiB en todas las etapas. MAAC suma el crecimiento de su memoria hasta 20 episodios (11 GiB).
- **Lectura en el piloto:** si el `ram_peak_gib` de un algoritmo supera su `min_ram_gib`, detenerse antes del cribado.

## 7. Horas y coste

**Hoy no existe ninguna cifra de horas ni de coste de esta campaña.** Las tiene que medir el piloto. Las «10-12 horas» del antiguo manual de Colab pertenecían a un flujo retirado de 12 corridas y no sirven.

Tampoco vale como estimación de Colab el único tiempo que hay en el repositorio: 2 744 s para 8 783 pasos de evaluación (celda C9), medido en Windows, en CPU y con una política de reglas.

### Qué medir en cada intento

| Medida | Cómo |
|---|---|
| Inicio | `created_at` en `attempt.json` |
| Fin | Fecha de modificación de `completion.json`. El código no guarda un tiempo por intento. |
| Segundos por paso, `s_a` | (fin − inicio) / 26 280, por algoritmo |
| Tamaño | Tamaño del intento en Drive |
| Evaluación, `e` | Segundos de C9 por intento, y `workers` usados |
| Rearranque, `r` | Tiempo de 0.verify a 7.1 en un entorno nuevo |
| Unidades de Colab por hora, `u` | Panel de recursos de Colab durante la sesión |

### Cómo calcular

Para cada etapa y cada fase, donde `w` es `workers` de `phase_plan`:

`Horas de fase = suma por algoritmo de (tratamientos_a × pasos por tratamiento × s_a) / w / 3 600`

- `Horas de etapa` = fases + `(evaluaciones × e) / workers de C9 / 3 600` + `r × sesiones necesarias`.
- `Unidades` = horas × `u`.
- `Coste` = unidades × precio que muestre la cuenta de Colab. El repositorio no contiene ese precio.

| Etapa | Tratamientos en fases 1 y 2 | Pasos por tratamiento | Evaluaciones | Horas | Coste |
|---|---|---:|---:|---|---|
| `hpo_screen` | 144 y 144 | 26 280 | 288 en validación (promoción) | sin medir | sin medir |
| `hpo` | 54 y 54 | 87 600 | 108 en validación | sin medir | sin medir |
| `confirm` | 72 y 72 | 438 000 | 144 en validación y 144 en test | sin medir | sin medir |
| `sensitivity` | 36 y 36 | 438 000 | 72 en `validation_2024` | sin medir | sin medir |

### Por qué el resultado será una cota inferior

- **MASAC:** con ventanas (D-M3-11) cada actualización tiene el mismo tamaño en todas las etapas, así que su `s_a` del piloto sirve para las demás.
- **Hiperparámetros:** el piloto no usa candidatos de la rejilla, sino los valores por defecto del lanzador; la excepción es MASAC, que corre su ancho más pesado, 256. Un `hidden_dimension` distinto en HPO cambia el tiempo de los otros tres. Ver `resolved_backend_config.json` de cada intento.
- **Paralelismo:** `s_a` de la fase 2 se mide con los trabajadores de esa sesión. Con otro reparto cambia.
- **Repeticiones:** cada corte o rechazo repite el tratamiento desde cero.
- **GPU:** Colab puede dar otro equipo en otra sesión.

### Dos límites que no son horas

- **Sesión (G11).** Ningún intento continúa tras un corte, así que un tratamiento que dure más que la sesión no terminará nunca. Calcular `438 000 × s_a` para cada algoritmo con la corrección de MASAC. El resultado debe ser menor que la duración real de sesión observada, que el repositorio no documenta. Sin esto, `confirm` no puede completarse.
- **Drive (G12).** Sumar `tratamientos × tamaño por episodio × episodios` por algoritmo, más las evaluaciones. Comparar con el espacio libre. MASAC y los lotes guardados pueden no crecer de forma lineal: **sin verificar**.

## 8. Limitaciones al leer los resultados

- **Aire acondicionado 5R1C.** Está calibrado a facturas y **sus parámetros de Iquitos no están validados con medición propia**. La validación es del método, en un edificio análogo de Bangkok con CU-BEMS ([informe](../audits/validacion_5r1c_cubems_20261108/README.md)):
  - La temperatura a 24 h supera la referencia en 20 de 20 zonas.
  - En simulación libre de 6 meses, el RMSE mediano es 1,68 °C.
  - La energía mensual cumple ASHRAE G14 en 6 de 20 zonas y la horaria en 0 de 20. Por decisión del propietario, G14 es solo informativo y no condiciona el entrenamiento; el criterio térmico es el error de temperatura, como en CityLearn v2.
  - 16 de 20 zonas tienen parámetros en el límite.
  - La capacidad térmica de Iquitos adopta la mediana de ese edificio (2,27 veces la clase media, D-V6-56).
  - Por eso conviene leer los ahorros por hora de refrigeración con cautela, como resultado del modelo y no como medición de Iquitos.
- **Facturas (D-V6-20, cerrada por D-V6-58, [SPEC-016](../../specs/016-iquitos-v6/spec.md)).** La factura parcial de un edificio retirado después del sitio (D-V6-62) se completaba con su segundo suministro. Los otros 9 edificios (Building_6, Building_1, Building_10, Building_0, Building_8, Building_12, Building_13, Building_5 y Building_9) no tienen otro identificador en el repositorio: se tratan como completos y su brecha sigue bajo el tope de D-V6-19.
- **MASAC entrena con ventanas:** 32 ventanas de 168 pasos tras 24 de *burn-in* en lugar de episodios completos (D-M3-11); su estado recurrente ve como mucho 192 pasos de historia dentro de una actualización.
- **HPO por *successive halving*:** los candidatos se ordenan tras 3 episodios y solo el tercio mejor entrena 10 (D-M3-12); un candidato que aprende tarde puede quedar fuera.
- **Actualizaciones no comparables:** MASAC y MAAC difieren de los demás en actualizaciones por paso de entorno; es una limitación declarada (`configs/algorithms/native.yaml:72` y `:112`).
- **Un solo entorno paralelo** en HAPPO y MAAC, frente a 20 y 12 de los autores (`native.yaml:40` y `:111`).
- **Cabeza de acción cambiada:** MASAC y MAAC usan una rejilla común con varias salidas discretas, y HAPPO y MATD3 redondean su salida continua.
- **Poca potencia estadística:** 12 semillas por celda. No detectar diferencias no prueba que sean iguales, y un solo distrito no da validez geográfica externa (`uc3m/application/evaluation/fresh_analysis.py`).
- **Puede no haber ganador:** el ganador inferencial tiene que ganar en los tres ejes (`selection_inference`), y que no lo haya es un resultado válido. `select_best_model` da un candidato descriptivo, y el informe registra `winner_forced` en `false`.
- **Pendientes del módulo 8 que afectan a la lectura:** los supuestos económicos sin fuente (tarea 8.5) y el peso del edificio de factura sintética (D-M2-4, y D7 en la sección 9; salió del sitio con D-V6-62).

## 9. Diferencias encontradas entre documentos, cuaderno y código

Estado al 2026-11-08. «Corregido» significa corregido en el árbol de trabajo, sin commit todavía. Las correcciones del cuaderno están en `tools/colab/build_modular_colab_notebook.py`, la única fuente del `.ipynb`, y llegan a Colab solo con el cuaderno y el ZIP regenerados (D3).

### Resueltas o resueltas en esta tanda

| Id | Qué pasaba | Estado |
|---|---|---|
| D1 | La celda 0 decía que MASAC pedía 72 GiB de RAM y 82 de VRAM, y que su rechazo en una A100 era lo esperado. `native.yaml` pide 50 y 74 GiB. | Corregido: la celda toma las cifras de `native.yaml`. |
| D2 | C6 decía que MASAC era «el rechazo esperado» en una GPU de 80 GB. | Corregido: un rechazo por recursos se presenta como etapa incompleta que hay que revisar. |
| D3 | El ZIP en disco tiene alias `iquitos_v6`, campaña `fresh_iquitos_20261107_v6` y commit `93591dbe`. C3 lo rechazaría. | **Se resuelve al final de la tanda:** hay que regenerarlo después del último commit (sección 4). Sigue pendiente; el integrador es el responsable. |
| D4 | El texto de C5 decía que `prepare` no consulta la GPU, pero la CLI mide RAM y VRAM también al preparar. | Corregido en el texto de C5. La frase de `fresh_campaign.py` describe `prepare_campaign`, que no mide nada; la medición la hace la CLI. |
| D8 | C8 (congelar) iba antes que C9 (evaluar), con `confirm` por defecto. El congelado exige HPO evaluado en validación. | Corregido: C9 va antes que C8 y su valor por defecto es `hpo`. |
| D9 | El hilo de copia a Drive ignoraba el código de salida, así que un conflicto no se veía. | Corregido: cada copia fallida se muestra y queda en `sync_problems`, y C6 avisa. |
| D10 | C8 no sincronizaba con Drive, y un corte podía perder el congelado local. | Corregido: C8 sincroniza después de congelar. |
| D11 | `docs/architecture/runbook.md` traía alias y campaña de `iquitos_v5`, HPO con 288 tratamientos y `RUN_STAGE`. | Corregido en esta tanda: alias y campaña activos, HPO con 252 tratamientos y 22 075 200 pasos, `STAGE` en C5 y `EXECUTE_STAGE` en C6. |
| D12 | El manual y la lista de Colab antiguos describían una vía retirada. | Retirados del árbol el 2026-11-08 por decisión del propietario (FR-012.4); commit de recuperación en `data/audits/repository_hygiene_manifest.json`. En esa fecha este plan pasó a ser la guía; desde el 2026-12-03 la guía vigente es `docs/architecture/runbook.md` con el tutorial `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`. |
| D13 | `docs/architecture/colab.md` hablaba de `RUN_TRAINING=True`, 12 tratamientos, tope de 85 % de VRAM, buffers reducidos y una celda de preflight que comprobaba el bloqueo. | Corregido en esta tanda. Las frases de «no ejecutado en Colab» se conservan porque siguen siendo ciertas. |
| D14 | `configs/algorithms/native.yaml:73` atribuía el tamaño de MASAC a 87 acciones por eje. | Corregido: ahora nombra las 220 acciones de D-M3-10 y da 105 GiB para el candidato 256, que coincide con 95,07 GiB más el 10 % (`native.yaml:60` y `native_entrypoint.py:226-229`). |
| D17 | `docs/plans/hoja_ruta_modulos.md` mostraba los módulos 3b a 7 como «Pendiente». | Corregido en esta tanda: estados actualizados, sin dar por cerrado lo que sigue abierto. |
| D5 | La tarea 8.1 y `backup_run` exigían `evidence.json` y `experiment.json`, que los intentos de esta campaña no generan. | Resuelta. `backup_run` rechaza un intento fresco y remite a `drive_sync`. FR-008.3 se cumple con `drive_sync_manifest.json`: SHA-256 por archivo de campaña, evaluación y análisis, uno por instantánea de intento, verificados al copiar y restaurar, más la regla de confianza. Probado solo en carpetas locales. |
| D6 | `tools/eval/build_campaign_statistical_report.py` no encontraba estos intentos, y `select_best_model` no tenía comando. | Resuelta. `pipeline analyze` calcula, `build_campaign_statistical_report.py` solo lee ese análisis tras reverificarlo, y `pipeline select` da el candidato descriptivo por hipervolumen solo en `validation_2024`. Probado con KPI sintéticos, sin campaña real. |

Los comentarios que nombraban `iquitos_v6_trial10` en `native.yaml` e `iquitos.yaml` también se actualizaron al alias que esos archivos nombran hoy. Además, en el árbol de trabajo, los límites de ejecución ya llegan al entrenador (`_execution_env` en `uc3m/application/training/cli.py`), y la medición de recursos corre en un proceso hijo que termina, para no retener VRAM.

### Abiertas, sin bloquear el piloto

| Id | Diferencia | Responsable | Siguiente acción | Por qué no bloquea el piloto |
|---|---|---|---|---|
| D7 | «Entrenar sin el edificio de factura sintética» (tarea 8.3). | Cerrada: el propietario decidió el 2026-11-08 que todos los edificios del sitio anterior a D-V6-62, incluido el de factura sintética, entrenan en todas las etapas; no hay campaña sin ese edificio y su sensibilidad queda solo en la evaluación (D-M2-4). | Definir tratamientos, presupuesto y dataset antes de la tarea 8.3. | El piloto no incluye ese escenario. Si se añade, cambia la campaña, y hay que decidirlo antes de preparar la definitiva. |
| D15 | El foco 5 del plan del módulo 8 pide fallar «con la ruta del archivo», y `drive_sync` informa la ruta del intento. | Propietario | Con la salida de P4 delante, decidir si basta la ruta del intento o si hay que cambiarla. | La copia alterada se rechaza igual; solo cambia el detalle del mensaje. |
| D16 | `docs/architecture/runbook.md` dice 8 784 pasos de validación, y C9 trae 8 783 medidos. Puede ser pasos frente a transiciones: **sin verificar**. | Quien ejecute el piloto | Leer el número en la primera evaluación en Colab (G8). | Es una diferencia de texto o de conteo que el propio piloto permite aclarar. |

## 10. Sin verificar

- Todo lo que depende de Colab: instalación, GPU, CUDA, montaje de Drive y duración de sesión. `docs/architecture/colab.md` y el punto 4 de la conciliación de `specs/STATUS.md` lo mantienen pendiente.
- Que Colab ofrezca una A100 de 80 GB a esta cuenta, y su VRAM libre real. Los 74,5 GiB no son una medición.
- Que `source_snapshot` calculado en Windows coincida con el de Linux. 2.1 lo comprueba y se detiene si no.
- Bloqueo de Drive entre dos entornos.
- Evaluación congelada de los 4 algoritmos en Colab.
- Si `child.log` trae marcas de tiempo por episodio.
- Si las fechas de archivo se conservan en Drive. `shutil.copytree` las copia, pero no se ha probado sobre Drive. Si no se conservan, usar las de la copia local antes de desconectar.
- Que los commits de los submódulos estén disponibles en la URL de `.gitmodules`.
- `drive_sync_manifest.json` sobre Drive real, con evaluaciones y análisis: solo se ha probado en carpetas locales (D5).
- `pipeline analyze`, `build_campaign_statistical_report.py` y `pipeline select` sobre una campaña real: solo se han probado con KPI sintéticos (D6).
- `--owner-authorized`, `sync_problems`, el pico de VRAM, la copia de C9, los límites de ejecución y la medición en un proceso hijo solo tienen pruebas locales. Ninguno ha corrido en Colab.

## 11. Después del piloto

Con las puertas cumplidas y las horas calculadas, el propietario decide si autoriza `hpo`. Las secciones 3 y 7 traen sus cifras. Cada etapa siguiente sigue la sección 4 y repite 0.verify a 7.2 cambiando `RUN_STAGE`. Las tareas 8.2 a 8.6 de [implementacion_completa.md](implementacion_completa.md) siguen vigentes, y necesitan su propio detalle cuando el piloto dé datos.

Cada sesión de trabajo deja registrados en [traspaso_sesiones.md](traspaso_sesiones.md): etapa, revisión, nombre y SHA-256 del ZIP, GPU, recursos medidos, tiempos, puertas cumplidas y fallos.
