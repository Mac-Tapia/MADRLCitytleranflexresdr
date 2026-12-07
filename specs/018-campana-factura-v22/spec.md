# SPEC-018: Campaña `factura_v22` (auditoría profunda, correcciones y dataset trial15)

**Estado:** `in_progress` · **Origen:** decisiones del propietario, 2026-12-04
**Ámbito:** `D:\MADRLCitytleranflexresdr` · **Exclusión:** `D:\madrl_lima`
**Estado conciliado:** [STATUS](../STATUS.md) · **Tareas:** [tasks.md](tasks.md)
**Specs relacionadas:** [SPEC-015](../015-modulo3-algoritmos/spec.md) (algoritmos y campaña) · [SPEC-016](../016-iquitos-v6/spec.md) (dataset) · [SPEC-017](../017-universalidad/spec.md) (universalidad)

## Instrucción del propietario (2026-12-04)

> Lo que se hace debe quedar en los specs para que no se pierda nada.

Esta spec es el registro único de la campaña v22. Guarda las decisiones del propietario, los hallazgos de las auditorías, las correcciones con su responsable y estado, y lo pendiente. Las decisiones técnicas de detalle siguen en su spec de dominio:

- algoritmos, compuerta y estadística: SPEC-015, decisiones D-M3-*;
- dataset y entorno: SPEC-016, decisiones D-V6-*.

Aquí se enlazan, pero no se duplican. Ningún punto marcado `implementado` equivale a aceptación científica: `scientific_acceptance` sigue en `false` hasta que el piloto, el cribado y la HPO midan en la H100.

## Origen

El 2026-12-04, cinco auditorías de solo lectura (backend, entorno CityLearn v3, entrenamiento MADRL, notebooks de Colab y literatura) más la auditoría del modelo matemático (Dec-POMDP, CTDE, recompensa y KPI) encontraron fallos de algoritmo, de física y de robustez. Una tesis doctoral no puede apoyarse en esos fallos. La campaña `fresh_iquitos_20261203_factura_v21` (preparada en `50d28535`, nunca lanzada) queda **retirada** y se sustituye por `factura_v22`.

## Decisiones del propietario (2026-12-04)

| Id | Decisión | Fuente o justificación | Spec de detalle |
|---|---|---|---|
| D-18.1 | Alcance: corregir todo lo confirmado. Eso incluye A (robustez y notebooks), B (algoritmos) y C (entorno y dataset). Se reconstruye el dataset como `iquitos_v6_trial15` y se prepara una campaña nueva, `factura_v22`. | Auditorías del 2026-12-04 | — |
| D-18.2 | `external/` se puede editar, pero cada desviación del código del autor se declara en `configs/algorithms/native.yaml` (`declared_limitations`) y en SPEC-015, con su prueba. Los forks se publican antes de actualizar el repositorio padre. | — | SPEC-015 |
| D-18.3 | Compuerta del piloto robusta: excluye el calentamiento, evalúa de forma determinista y debe superar a la política sin control. El piloto y `hpo_screen` usan 3 semillas (el cribado pasa de 24 a 72 intentos). | — | SPEC-015 D-M3-24(6), por enmendar |
| D-18.4 | V2G real con exportación a la red. Sustituye la regla sin exportación de D-V6-28 y D-V6-45. | — | SPEC-016 D-V6-63 |
| D-18.5 | Los 14 edificios tienen G2V y V2G: se añaden camionetas bidireccionales trazables a Building_3 (+1), Building_9 (+3) y Building_11 (+4), con la especificación de las camionetas existentes. Regla: max(1, round(mediana de la fracción de camionetas × VE del edificio)). Es un supuesto de diseño declarado. Las motos y mototaxis siguen solo con G2V. | Decisión de diseño | SPEC-016 D-V6-63 |
| D-18.6 | Antes de v22, la evaluación congelada guarda la traza por paso, y el tutorial incorpora las figuras por edificio, la vista previa del dataset, las fórmulas de los KPI y un glosario, tomados del tutorial oficial de CityLearn. | Tutorial oficial CityLearn v2.6.0b2 (`examples/tutorial.ipynb`, `quickstart.ipynb`) y `rl_training.ipynb` de `master` | SPEC-015 (D-M3 de la traza, por redactar) |
| D-18.7 | Envolvente térmica: se amplían los límites del parámetro 5R1C `envelope_w_m2k` (H_tr/A_piso) con fuentes citadas, se recalibra y se reconstruye trial15. No se relaja la puerta de 8 °C de temperatura interior. | Ver «Fuentes de la envolvente» | SPEC-016 D-V6-65 |
| D-18.8 | Niveles del BESS en la rejilla de 5: −1 / −0,25 / 0 / 0,25 / 1. Da más resolución cerca de 0 y la potencia nominal completa para la punta. | — | SPEC-016 D-V6-66 |
| D-18.9 | La exportación se paga solo con el componente de generación: el precio en barra efectivo de Electro Oriente, **0,3335 S/kWh**. Nunca se paga al precio de compra. El V2G con exportación queda declarado como supuesto de diseño sin base legal vigente. | Ver «Fuentes de la tarifa de exportación» | SPEC-016 (nueva D-V6) |
| D-18.10 | La referencia sin control incluye la carga de VE sin gestión, a potencia nominal desde la llegada hasta llenarse o hasta la salida, sin V2G. | Práctica habitual en la literatura de carga inteligente | SPEC-016 y SPEC-015 |
| D-18.11 | Ninguna celda o función de los notebooks se duplica, y todas están sincronizadas con el código. | — | Esta spec, FR-018.6 |
| D-18.12 | Tras la reconstrucción de trial15 (propietario, 2026-12-04): (a) los 12 edificios cuya envolvente calibrada queda en la cota citada 1,0 o 9,0 W/m²K se aceptan en el límite y se declaran uno a uno en `tools/dataset/thermal_bound_decisions.yaml`; (b) la apertura solar efectiva se acota en 0,32, que suma el vidrio que cumple ASHRAE 90.1 CZ1 y la ganancia de la cubierta con FSo ≤ 6,5 % de NBR 15220-3. Se descartan 0,23 (solo vidrio) y 0,45 (lo construido en Iquitos, sin g, F_F ni α verificados). La puerta de 8 °C no se relaja | ASHRAE 90.1-2022 addendum am, Tabla 5.5-1 CZ1 (SHGC 0,23, U 2,72); NBR 15220-3, Tabla C.2 (zona 8); ISO 13790 §11.3-11.4 (secundaria) | SPEC-016 D-V6-65 y P-V6-26 |
| D-18.13 | Publicación en dos pasos (propietario, 2026-12-04): primero el código corregido y verificado, con los forks y el repositorio padre y la CI en verde, sin campaña lanzable; después, con trial15 verificado, el `prepare`, el ZIP y Drive de `factura_v22` en un segundo commit | — | FR-018.7 |
| D-18.14 | FV por el techo (propietario, 2026-12-04): la FV de los 14 edificios llena el techo útil (Area_Techada_m2 × 0,63) y deja de aplicarse la cota FV ≤ carga anual. El excedente se almacena en el BESS o se exporta a la red pública, pagado a la tarifa de D-18.9. La regla del BESS D-V6-30 se mantiene sobre la nueva FV (unos 82 MWh en total) como consecuencia aceptada. La apertura solar de Building_0, Building_3, Building_4 y Building_9, calibrada en la cota de 0,32, se declara como amplía D-18.12. | Decisión del propietario; tope de 200 kW del proyecto RM 439-2024-MINEM/DM declarado como limitación | SPEC-016 D-V6-73, D-V6-30, P-V6-26 |
| D-18.15 | Numeración de los edificios (propietario, 2026-12-04): el dataset trial15 nombra los 14 edificios Building_0 … Building_13 en el orden del inventario, el mismo índice que los agentes. Cada uno conserva `original_id`, y `audit/building_id_map.json` da la equivalencia. Las fuentes (inventario, facturas, decisiones térmicas) siguen con el ID original; trial14 conserva sus nombres como histórico. | Decisión del propietario | SPEC-016 D-V6-74 |
| D-18.16 | Campaña completa en una ejecución (propietario, 2026-12-05: «debe dejar todo listo y verificado… quiero entrenar todo completo en Colab Pro H100»). La celda 7.2 del tutorial encadena las cinco etapas (`CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo', 'confirm', 'sensitivity')`), con autorización vigente para `confirm` y `sensitivity`. Entre la HPO y la confirmación evalúa los candidatos promovidos en `validation_2024` y congela la configuración (las órdenes de 8.3 y 8.4). Con `sensitivity` completa cierra la campaña (`CLOSE_CAMPAIGN`) en el orden de FR-005.6: evaluación, análisis y selección de `confirm` en `validation_2024`, análisis de `sensitivity` por variante y, después, evaluación y análisis de `confirm` en `test_2025`. Cada paso reutiliza lo ya hecho y copia a Drive; una negativa detiene la celda. No cambia el código de la campaña ni su ZIP (`54050783`): usa las órdenes existentes de `uc3m.application.pipeline` y de la CLI. Quedan fuera de la cadena las figuras, la puerta de software (9.2b) y la entrega (10.1). | FR-005.6; D-M3-12 | Tutorial 7.2; `tests/fresh_training/test_tutorial_notebooks.py` |
| D-18.17 | Resultados de la tesis en el PC sin entrenar ni simular (propietario, 2026-12-05: «implementarlo y subirlo a GitHub»). (1) Espejo de solo lectura: `drive_sync.mirror_campaign_readonly` copia `MADRL_campaigns/<alias>/<campaign_id>/outputs` a `outputs/drive_mirror/<alias>/<campaign_id>/` verificando el sha256 de cada archivo; no toma el lock de Drive, no reescribe `drive_sync_manifest.json` ni escribe en Drive (se puede usar mientras Colab entrena), y nunca sobrescribe un intento, una evaluación o un análisis distinto en local (lo informa como conflicto). (2) Interpretación: `uc3m/application/evaluation/thesis_results.py` reverifica cada análisis con `read_verified_analysis` y aplica la regla de `configs/thesis/hypotheses.yaml` (hipótesis → escenario/eje → familia → prueba → criterio; texto literal de H0G, H1G y HE10-HE31 tomado de `docs/chapters/cap1_objetivos.md`). Regla propuesta: HEk1 se respalda si el ómnibus de Friedman confirmatorio de (Ek, eje) da p_Holm < 0,05, con Holm sobre los tres ómnibus (se recalcula y un informe sin Holm se rechaza); H1G se respalda si se respalda al menos un HEk1. Solo decide `confirm/test_2025`; `confirm/validation_2024` y la sensibilidad p055/p065 son robustez; piloto, cribado y HPO son descriptivos. C1 (frente a RBC y a la referencia sin control), C3 (26 KPI), C4 (14 edificios) y C5 (compuerta de servicio) son apoyo. El ganador global es el de `model_selection.json` (validación); TOPSIS e hipervolumen son descriptivos. Si falta o no se verifica algo, el resultado es «incompleto» y nombra lo que falta: nunca se inventa. (3) CLI `tools/thesis/campaign_results.py pull\|check\|interpret\|all` (salida en `outputs/thesis_results/<alias>/<campaign_id>/`: `thesis_results.json` y `resultados_cap5.md` con la estructura de cap5 §5.1-§5.8). No cambia la campaña preparada (Colab verifica el código de su ZIP). **Pendiente del propietario (P-18.1 a P-18.4, `open_questions` del YAML):** unidad de réplica de HE (semilla, D-M3-28, frente al KPI-gain de cap5 §5.2); si C1 interviene en la decisión de HE; si H1G se decide por HEk1 o por un Friedman global sobre los 26 KPI (cap5 §5.6.3); y la fuente de C5 (throughput del BESS y energía V2G por algoritmo). Hasta su respuesta, la regla es provisional. | D-M3-28; FR-005.6 | `tests/unit/test_drive_mirror_readonly.py`, `test_hypotheses_rule.py`, `test_thesis_results_interpret.py`, `test_thesis_results_cli.py` |
| D-18.18 | Capítulos vinculados a los resultados de Drive (propietario, 2026-12-05: «los capítulos deben estar vinculados con el Drive de forma automática»). `campaign_results.py chapters` (y `all`, tras `pull` e `interpret`, solo con resultados completos) escribe `thesis_results.json` y `resultados_cap5.md` de la campaña configurada en `docs/chapters/`: el Cap. 5 completo y, en los Cap. 1, 6 y 7, la tabla de decisiones de las hipótesis y el algoritmo seleccionado. Solo cambia el texto entre `<!-- campana:resultados:inicio -->` y `<!-- campana:resultados:fin -->`; un capítulo sin marcadores se informa y no se toca; no calcula ninguna cifra; resultados incompletos solo con `--allow-incomplete` y marcados como no confirmatorios; conserva los finales de línea. El alias por defecto es el de la campaña de `configs/experiments/iquitos.yaml`, de modo que la campaña nueva sobre trial16 queda vinculada sin editar código. Código: `uc3m/application/evaluation/thesis_chapters.py`, `tools/thesis/campaign_results.py`. | D-18.17; SPEC-019 D-19.4 | `tests/unit/test_thesis_chapters.py` |
| D-18.19 | Factura de las tres referencias con el crédito de exportación aparte (pendiente de la auditoría del 2026-12-05: «la factura sin control y el crédito de exportación no están en kpi_report»). `bill_cost.bill_components` devuelve además `energy_purchase_usd` (energía comprada) y `export_credit_usd` (crédito de la energía exportada, al precio de exportación de la traza o al de compra si la traza no lo tiene), sin cambiar `energy_usd` = compra − crédito. `frozen_evaluation` guarda en `kpi_report.json` `bill_by_role` con la factura de la política, del RBC y de la referencia sin control del mismo episodio (USD, sin IGV; `None` si falta una tarifa). La campaña nueva lo registra desde Colab; no se recalcula en el PC. | D-V6-69; D-18.9; C5 de D-18.17 | `tests/fresh_training/test_bill_cost.py` |
| D-18.20 | **Campaña `factura_v23` sobre `iquitos_v6_trial24`, con las cinco etapas autorizadas** (propietario, 2026-12-05, opción «Las 5 etapas»). `factura_v22` se retira sin lanzarse (SPEC-016 D-V6-76: ningún edificio se clasifica por tipo, dataset nuevo). La campaña nueva es `fresh_iquitos_20261205_factura_v23` (alias `iquitos_factura_v23`) sobre `data/campaigns/iquitos_v6_trial24` (construido sobre `6acfb088`, hash `03012dfa…`, 21/21 compuertas), con las mismas etapas, semillas, presupuesto y compuerta robusta que `factura_v22` (D-18.3, D-18.16). Autorización permanente de `pilot`, `hpo_screen`, `hpo`, `confirm` y `sensitivity`: la celda 7.2 del tutorial encadena las cinco y cierra la campaña sin editar nada; si el piloto no supera la compuerta de aprendizaje, la cadena se detiene (D-M3-36). Las 11 pruebas de evaluación congelada que necesitan un piloto entrenado se cierran con el piloto, antes del cribado. Las autorizaciones de `factura_v22` no se trasladan: cada una se registra de nuevo con esta decisión. |
| D-18.21 | **Campaña `factura_v24` sobre `iquitos_v6_trial27`, con las cinco etapas autorizadas** (propietario, 2026-12-06: «termina lo que falta, déjalo listo para el entrenamiento de toda la campaña»). `factura_v23` se retira sin lanzarse: su dataset `iquitos_v6_trial24` no tiene las correcciones de SPEC-016 D-V6-104 a D-V6-114. La campaña nueva es `fresh_iquitos_20261206_factura_v24` (alias `iquitos_factura_v24`) sobre `data/campaigns/iquitos_v6_trial27`, con las mismas etapas, semillas, presupuesto y compuerta robusta que `factura_v23` (D-18.3, D-18.16). Autorización permanente de `pilot`, `hpo_screen`, `hpo`, `confirm` y `sensitivity`: la celda 7.2 del tutorial encadena las cinco y cierra la campaña sin editar nada; si el piloto no supera la compuerta de aprendizaje, la cadena se detiene (D-M3-36). Las autorizaciones de `factura_v23` no se trasladan: cada una se registra de nuevo con esta decisión. |
| D-18.22 | **Las figuras, las compuertas y la entrega del tutorial también bajan al PC** (propietario, 2026-12-06: «¿esos resultados están sincronizados con el local para la redacción de la tesis por capítulo?»). El tutorial guarda las figuras de la sección 8 y de los datos (`figures/`, con `figures/datos/`), los informes de la compuerta de software (`gates/`) y la entrega final (`delivery/`) junto a `outputs/`, en `MADRL_campaigns/<alias>/<campaign_id>/`. No están en el manifiesto de Drive, así que el espejo de D-18.17 no las traía. `drive_sync.mirror_campaign_folders` las copia en `outputs/drive_mirror/<alias>/<campaign_id>/campaign_folders/`, sin escribir en Drive; las vuelve a copiar si cambian el tamaño o la fecha de modificación y omite las copias a medio escribir. No son resultados: no cambian el estado del espejo de resultados. `campaign_results.py pull` (y `all`) las trae tras el espejo de resultados. | D-18.17 | `tests/unit/test_drive_mirror_readonly.py` |
| D-18.23 | **El monitor de la celda 7.2 separa el calentamiento de MATD3 y mide la velocidad** (piloto de factura_v24, 6 de diciembre de 2026). MATD3 simula 3 episodios de acción aleatoria antes de entrenar (`uncounted_warmup_episodes`, D-M3-24) y su `live_progress.json` los cuenta como episodios: el monitor los presentaba como «3/3 episodios completos, cierre en curso» y después la fila volvía al episodio 1 en gs 0. Hasta que el lanzador escribe las filas de calentamiento en `algorithm_diagnostics.jsonl`, la fila dice «calentamiento aleatorio: episodio k/3», fuera del presupuesto de entrenamiento y sin tiempo restante del intento. El `fps` del archivo es una media móvil escrita cada 250 pasos que arrastra la velocidad del calentamiento (marcaba 5 a 7 pasos/s con 250 pasos cada 10 min); con dos cambios de `global_step` separados al menos 60 s, la fila da la velocidad que mide el propio monitor y el tiempo restante sale de ella. Solo cambia el notebook: los archivos con huella de reanudación exacta (D-M3-14) no se tocan con la campaña en curso. | D-M3-24, D-M3-14 | `tests/fresh_training/test_tutorial_notebooks.py` |
| D-18.24 | **Campaña `factura_v25`: el piloto de `factura_v24` se detiene y se repite con MATD3 corregido** (propietario, 2026-12-06: «debe corregir esos errores, gasta los recursos y presupuesto» y «lo que realmente se necesite para el entrenamiento, corrigiendo MATD3»). El piloto de `factura_v24` cerró los 6 intentos de HAPPO (~105 min, ~4,2 pasos/s) y MAAC (~90 min, ~4,9 pasos/s); MATD3 avanzaba a ~0,7 pasos/s por intento, unas 10 h por intento. `factura_v25` (`fresh_iquitos_20261206_factura_v25`, alias `iquitos_factura_v25`) usa el mismo dataset `iquitos_v6_trial27`, los mismos algoritmos, rejilla, semillas, etapas y compuerta, y MATD3 con SPEC-015 D-M3-52 (la misma cuenta, bit a bit, copiando menos). Las cinco etapas quedan autorizadas como en D-18.21 y D-18.16; el diseño no se recorta por presupuesto. Los intentos de `factura_v24` quedan en Drive como medición, no como resultado. | D-18.21, D-M3-52 | `tests/fresh_training/test_tutorial_notebooks.py` |
| D-18.25 | **Campaña `factura_v26`: MATD3 actualiza cada 25 pasos** (propietario, 2026-12-06: «¿por qué tanto tiempo en MATD3? debería ser igual que los demás» y «sí» a `train_interval` 25). `factura_v26` (`fresh_iquitos_20261206_factura_v26`, alias `iquitos_factura_v26`) es `factura_v25` con SPEC-015 D-M3-53: unas 1 051 rondas de actualización de MATD3 por intento de 3 episodios, las mismas que MAAC. El dataset `iquitos_v6_trial27`, los algoritmos, la rejilla, las semillas, las etapas y la compuerta no cambian, y las cinco etapas quedan autorizadas como en D-18.24. `factura_v25` se retira sin lanzarse: su ZIP (`0013c805`) queda en Drive y no se usa. | D-18.24, D-M3-53 | `tests/fresh_training/test_tutorial_notebooks.py` |

Siguen vigentes las decisiones anteriores: solo 3 MADRL (HAPPO, MATD3 y MAAC; SPEC-015 D-M3-26), nunca se reducen los 26 KPI comparables (12/5/9; D-M3-28), no hay entrenamiento local (se mide en el piloto de la H100) y un corte de Colab se reanuda desde el último episodio (D-M3-14).

### Fuentes de la envolvente (D-18.7)

- Los límites anteriores, 0,33-2,66 W/m²K, son el P10-P90 de 20 zonas interiores de un único edificio de oficinas de 7 plantas en Bangkok (CU-BEMS; `docs/audits/validacion_5r1c_cubems_20261108/README.md`, líneas 59-66; Pipattanasomporn et al. 2020, https://doi.org/10.1038/s41597-020-00582-3). El rango completo en `data/validation/cubems/validation_5r1c.json` es 0,21-2,67. No representan la envolvente de Iquitos.
- **EM.110 (DS 006-2014-VIVIENDA).** Su aplicación es optativa (p. 4). Maynas pertenece a la zona 9, tropical húmedo (Anexo 1A, p. 26).
  - U máximas de la zona 9 (Tabla 2, p. 19): muro 3,60, techo 2,20 y piso 2,63 W/m²K.
  - Conductividades (Anexo 3, pp. 72-73): ladrillo King Kong 0,47, ladrillo corriente 0,84, bloque de concreto 0,50 y mortero 1,40 W/mK.
  - Vidrio de 6 mm: U 5,70 (p. 75).
  - Resistencias superficiales Rsi/Rse: muro 0,06/0,11 (p. 36) y techo 0,17/0,05 (p. 59).
  - https://cdn.www.gob.pe/uploads/document/file/2366726/72%20EM.110%20CONFORT%20T%C3%89RMICO%20Y%20LUM%C3%8DNICO%20CON%20EFICIENCIA%20ENERG%C3%89TICA.pdf
- **NBR 15220-3, proyecto de 2003 (Tabla D.4).** Cubierta de teja o fibrocemento sin cielo raso: U 4,55-4,60; con cielo raso de madera: 2,00. https://labeee.ufsc.br/sites/default/files/projetos/normalizacao/Termica_parte3_SET2004.pdf Valores confirmados el 2026-12-05 en la norma publicada ABNT NBR 15220-3:2005, Tabla D.4, p. 28 (y Tabla C.2, p. 22: cubierta leve refletora FSo ≤ 6,5 %; Tabla 23, p. 10: zona 8): https://labeee.ufsc.br/sites/default/files/publicacoes/15220_3.pdf
- **ASHRAE 90.1-2022, addendum bf (Tabla 5.5-1, CZ1).** Muro másico U-3,293 sin requisito de aislamiento. https://www.ashrae.org/file%20library/technical%20resources/standards%20and%20guidelines/standards%20addenda/90_1_2022_bf_20250731.pdf
- **Cálculo derivado.** U = 1/(Σe/k + Rsi + Rse), con los valores de EM.110. H_tr/A_piso va de ≈1,0 W/m²K (varias plantas, losa y poco vidrio) a ≈9,0 W/m²K (una planta con calamina sin cielo raso). Es una derivación con supuestos de geometría, no una cifra publicada. Siempre que el inventario lo permita, el valor se fija por edificio.

### Fuentes de la tarifa de exportación (D-18.9)

- **DL 1221 (2015), art. 2.** Reconoce el derecho a inyectar excedentes, pero remite las condiciones comerciales a un reglamento.
- **El Reglamento de Generación Distribuida sigue siendo un proyecto.** Se prepublicó con la RM 439-2024-MINEM/DM (25 de noviembre de 2024): https://www.gob.pe/institucion/minem/normas-legales/6223160-439-2024-minem-dm (PDF del proyecto: https://cdn.www.gob.pe/uploads/document/file/7281740/6223160-decreto-supremo-que-aprueba-el-reglamento-de-generacion-distribuida.pdf). EDERA-PUCP (*Revista Jurídica Ambiental*, n.º 1, abril de 2026, p. 45) confirma que no se ha aprobado: https://conexionambiental.pe/wp-content/uploads/2026/03/Edera-REV.-AMBIENTAL-NA%C2%B0-1-WEB.pdf
- **Proyecto, art. 13.2.c (compensación de inyecciones).** Valora los excedentes solo con el componente de generación de la tarifa del usuario y lo aplica también a los sistemas aislados. Los arts. 3.8-3.9 limitan la generación distribuida a renovables y cogeneración, así que la descarga de baterías y de VE no está cubierta.
- **Osinergmin, Res. 070-2026-OS/CD (Cuadro 12, p. 27; vigente de mayo de 2026 a abril de 2027).** Precio en barra efectivo de Electro Oriente en MT: 33,35 ctm S/kWh. https://www.osinergmin.gob.pe/Resoluciones/pdf/2026/Osinergmin-070-2026-OS-CD.pdf
- **Años anteriores.** Res. 048-2025-OS/CD (Cuadro 13, p. 28; mayo de 2025 a abril de 2026): 30,71 ctm S/kWh. https://www.osinergmin.gob.pe/Resoluciones/pdf/2025/Osinergmin-048-2025-OS-CD.pdf. Si no hay una resolución citable para un año de los splits, se declara el valor aplicado.
- Iquitos no tiene costo marginal publicado, porque no participa en el Mercado de Corto Plazo del COES.
- **Pendiente de verificar:** una posible aprobación del reglamento entre abril y diciembre de 2026, el pliego tarifario de Iquitos y el efecto de la Res. 133-2026-OS/CD.

## Hallazgos y correcciones por paquete de trabajo

Estados: `pendiente`, `en curso`, `revisión` (entregado, falta integrar y verificar), `integrado`. La evidencia de cada paquete es su informe de entrega y la salida real de pytest. La integración se verifica sobre el commit final.

### WP-ENV: entorno CityLearn v3 y dataset (`CityLearn/citylearn`, `tools/dataset`, `battery_choices.yaml`, SPEC-016)

| Hallazgo | Corrección | Estado |
|---|---|---|
| La autodescarga del BESS era 0,00159817 = 14/8760, 100 veces la ficha técnica (14 %/año) | 0,14/8760 = 1,598e-5 en `CityLearn/data/misc/battery_choices.yaml` | revisión |
| En los viajes, el SOC del VE se recortaba a 0 y la energía desaparecía | El SOC baja solo hasta 1−DoD; los kWh no servidos se miden (KPI `ev_unserved_trip_kwh`) y se penalizan | revisión |
| El tope de V2B dejaba que los VE exportaran | V2G con límites físicos (potencia, SOC mínimo + siguiente viaje, eficiencias); una toma vacía no pide potencia; motos y mototaxis no descargan | revisión |
| Recompensa no markoviana: los acumuladores diarios no estaban en el estado | El crítico recibe 3 extras, `CRITIC_EXTRA_NAMES` (máx\|P\| y media\|P\| diarias normalizadas, y fracción del día), con cotas inferiores 0 y superiores (10, 10, 1). El actor no los recibe | revisión |
| Los términos `carbon_delta` y `cost_delta` eran redundantes con `*_net` | Pasan a peso 0 (siguen como KPI); cada eje reparte ½ y ½ | revisión |
| El cargo por potencia se normalizaba en kW, sin la tarifa de demanda | `cost_peak_billing` = tarifa de demanda × Δpico, dividido por πᵢ | revisión |
| `term_bound` se saturaba | Referencia de pico = pico diario medio sin control; rampa lineal; `term_bound` = máx(4, 2 × mayor término sin control); 0 % de saturación sin control | revisión |
| Los KPI de distrito usaban P con signo y solo rampas de subida | Usan \|P\| y rampas en ambos sentidos (cambio declarado del fork) | revisión |
| Se trataban kWh por paso como kW | Se divide entre las horas del paso (`reward.py`, `runtime.py`, `bill.py`) | revisión |
| El adaptador MARLlib no redondeaba a la rejilla, no exponía `state` y usaba E1 por defecto | Usa la misma `ActionGrid`, expone `state` y exige el escenario | revisión |
| La acción nula salía un 33 % más barata | La causa era el aire acondicionado apagado, más 17 890 kWh de viaje perdidos y el tope de la penalización de confort; se corrige con los puntos anteriores | revisión |
| La acción aplicada no estaba expuesta | `applied_actions(agent)` e `infos[agent]["applied_action"]` | revisión |
| La intensidad de carbono es constante (0,6669) | No existe un modelo horario con fuente; queda declarado (D-V6-67) | revisión |
| La envolvente salía en los límites (12/14) y Building_4/Building_9 superaban la puerta de 8 °C | D-18.7 y D-18.12: límites con fuente, 12 edificios declarados en el límite, apertura solar acotada en 0,32 y nuevo trial15 | en curso (reconstrucción) |
| La FV estaba acotada por la carga anual en 11 de 14 edificios | D-18.14 / D-V6-73: FV por techo útil, excedente al BESS o a la red; prueba `tests/fresh_training/test_pv_roof_sizing_v6.py` | revisión (en trial15) |
| La cola de VE pasaba un vehículo a otro enchufe sin una hora fuera (1089 casos en trial14) | D-V6-72: `vehicle_free_at` por vehículo en `ev_queue.fifo_queue`; 0 traspasos en la reconstrucción | revisión |
| Los nombres de los edificios no eran consecutivos (llevaban el número original del inventario) | D-18.15 / D-V6-74: Building_0 … Building_13 con `original_id` y mapa | en curso (reconstrucción) |
| Exportación al precio de compra | D-18.9 / D-V6-69: serie `electricity_export_pricing` por edificio (Osinergmin 048-2025 y 070-2026); recompensa, coste del edificio y KPI de CityLearn; en uc3m, `energy_cost` y la factura liquidan con la serie `export_price` de la traza (coordinación) | revisión |
| La referencia sin control no incluía la carga de VE | D-18.10 / D-V6-70: `citylearn.v3.baseline.uncontrolled_ev_charging` en las referencias de la recompensa y de los KPI | revisión |

El dataset `iquitos_v6_trial15` de la primera construcción (`dataset_hash ae9ebb0a…`, `dataset_verified=false`, 12/15 puertas) queda **superado**. Se reconstruye con D-18.7, D-18.9 y D-18.10. Las construcciones siguientes (hash 1386ce11, 14/15 puertas, falló `thermal_bounds_decided`) también quedan superadas; la reconstrucción vigente lleva además D-18.12, D-18.14, D-18.15, D-V6-70 y D-V6-72.

### WP-ALG: algoritmos (`external/off-policy`, `external/MAAC`, `CityLearn/scripts`, `native.yaml`)

| Hallazgo | Corrección | Estado |
|---|---|---|
| MATD3 no incrementaba `num_updates`, así que no había actor retardado | Contador real; los objetivos se actualizan de forma suave solo al actualizar el actor (TD3, Fujimoto et al. 2018) | revisión |
| El actor de MATD3 no estaba acotado y el ruido del objetivo no se recortaba | Actor con tanh hacia [low, high]; ruido N(0, 0,2) recortado a ±0,5; máscara en las dimensiones de relleno | revisión |
| El fin del año se trataba como terminal (sin bootstrap) | Truncamiento por límite de tiempo (Pardo et al. 2018): `bad_transition` en HAPPO y `final_obs` con done=0 en MATD3 y MAAC | revisión |
| HAPPO hacía 1 iteración PPO por año | 12 fragmentos por episodio (730 pasos por rollout) | revisión |
| MAAC sumaba la entropía de las K ramas | log π/K por rama (Christodoulou 2019; Tavakoli et al. 2018) | revisión |
| En los canales [0, 1], la mitad de las acciones caía en el nivel 0 | Reescalado a′ = low + (a+1)/2·(high−low) antes de la rejilla | revisión |
| La traza solo registraba la acción pedida | Columnas `requested__*`, `action__*` y `applied__*` | en curso |
| La gamma por defecto era 0,9999 | 0,99 en los 5 lanzadores | revisión |
| Los críticos no leían `state()` | HAPPO y MATD3 usan `state()` con los 3 extras | revisión |
| La justificación de `train_interval` era falsa | Corregida: el script del autor usa 1 hilo e intervalo 100; UTD 1 según sfujim/TD3 | revisión |
| Auditoría independiente A1: la reanudación exacta no comprobaba argumentos ni código | Huella de argumentos y de código en los 3 backends; segunda auditoría M-1/M-2/L-6: grupos `uc3m_env` e `inputs`, HARL `env_wrappers`, YAML de CityLearn y esquema por defecto (174 pruebas) | revisión |
| Auditoría M1-M5 y B1-B8: cifras obsoletas en `native.yaml`, etiqueta del crítico, declaración de α en MAAC, restauración de objetivos, versión de la semántica de acción y pruebas tautológicas | Corrección con pruebas de comportamiento | en curso |
| **Auditoría de la traza, C1 (crítico, confirmado por coordinación leyendo el código):** la RBC y la referencia sin control llamaban a `step_continuous`, que reescala con a′, aunque sus acciones ya están en unidades del canal. El aire acondicionado de referencia quedaba en ≥50 % y las tomas de moto con acción 0 cargaban al 50 %. Esto falseaba los KPI de referencia, la ganancia frente a la RBC, `service_gate` y la compuerta del piloto | `step_env_units` sin reescalado para las referencias, `_last_sent_actions` y prueba de regresión frente a `as_billed_cooling_action` (WP-ALG y WP-TRACE) | en curso |

No se amplía la rejilla de HPO con la frecuencia de actualización. Los valores quedan fijos en los de los autores y el presupuesto no cambia (decisión de coordinación).

### WP-BACK: robustez del backend (`uc3m/`, `tools/colab`, `tools/eval`)

| Hallazgo | Corrección | Estado |
|---|---|---|
| Un intento verificado se podía perder entre `learning_evidence` y `completion.json` | La liberación de checkpoints se aplaza hasta después de `completion.json` | revisión |
| Un OSError de Drive cortaba la sincronización | `copy_retry` y `retained_retry`; copia incremental de los intentos en curso | revisión |
| La compuerta del piloto comparaba el último episodio con uno de calentamiento y no tenía referencia sin control | `stages/pilot_learning_gate.json` con la referencia `NoStorageReferencePolicy`; la CLI sale con 3 en `hpo_screen` y `hpo` si no aprueba | revisión |
| Detección de OOM, `promote_hpo`, `RLock`, `_probe_resources`, pico de GPU y ZIP retirados | Se mueven a `MADRL_campaigns/_retired/`, sin borrar | revisión |
| Auditoría independiente A1: con 1 semilla y 3 episodios la compuerta no se podía decidir | 3 semillas en el piloto (D-18.3) y `prepare` rechaza las formas que no se pueden decidir | en curso |
| Auditoría A2: la fase de calentamiento no llegaba a la evidencia | `training_phase` en `episode_kpis`, con fallo cerrado si el conteo no cuadra | en curso |
| Auditoría A3: un corte podía perder el checkpoint retenido de la HPO | `retained.json` atómico antes de mover | en curso |
| Auditoría M1-M10 y bajos: ruido 0, compuerta sin vínculo con la campaña, borrado remoto, `_end_trees` y otros | Corrección con pruebas | en curso |

### WP-NB: notebooks de Colab (`examples_madrl_v3/`, `test_tutorial_notebooks.py`)

| Hallazgo | Corrección | Estado |
|---|---|---|
| `hpo_screen` podía lanzarse sin la compuerta del piloto | `pilot_gate_passed()` en la celda 7.2; la salida 3 da `PILOT_GATE_STOP` | revisión |
| No había pytest en el entorno virtual; PyTorch sin versión fija | `pytest==8.4.2`, `torch==2.8.0` y `torchvision==0.23.0` | revisión |
| Un clon parcial no se recuperaba | La celda 1.2 vuelve a clonar si el checkout está cortado | revisión |
| Los notebooks secundarios instalaban en el kernel 3.12 de Colab | Remiten al tutorial y usan el Python 3.9 del proyecto | revisión |
| Las celdas 8-10 importaban `uc3m` en el kernel | Todo pasa por `project_call` con el Python del proyecto; el kernel solo dibuja | revisión |
| Las celdas 2.1b y 7.3 eran idénticas, y `file_sha256` estaba definida dos veces | Una sola definición; prueba `test_notebook_cells_are_never_duplicated` (D-18.11) | revisión |
| La sección 5 citaba términos `*_delta` con peso | Fórmula implementada, subpesos ½ y ½, `*_delta` calculados con peso 0 y exportación a la tarifa D-V6-69 | revisión |
| La prueba de duplicados no veía copias en otro ámbito (segunda auditoría M-5) | También compara el nombre simple y el cuerpo normalizado; la función anidada `run` de 8.100b pasa a `run_python` | revisión |
| La guía contaba 33 intentos del piloto (`len('development')`) | La prueba resuelve el grupo de semillas; guía y tabla con 9 intentos, cribado de 72 y la compuerta robusta | revisión |

### WP-TRACE: traza de evaluación y figuras (D-18.6)

| Entregable | Estado |
|---|---|
| Traza por paso para los 3 MADRL, la RBC y la referencia sin control. Contiene 1150 columnas por candidato: SOC del BESS; por toma de VE, potencia (G2V > 0, V2G < 0), SOC, SOC requerido y clase; carga no desplazable, FV, aire acondicionado, T_int, consigna, ocupación, bloque de punta y precio; acción pedida, enviada y aplicada; y recompensa por término. Formato `step_trace_<candidato>.npz` (float32, comprimido) con un `.schema.json`, y los dos sha256 en `evaluation_manifest.json["step_traces"]`. La lectura verifica el sha256 (`StepTraceMissing`, `StepTraceCorrupt`). Los KPI salen idénticos byte a byte con y sin traza | revisión |
| **Regla de almacenamiento (coordinación, 2026-12-04):** la traza solo se guarda en las evaluaciones de `confirm` y `sensitivity` (`evaluation.step_trace_stages`), que alimentan las figuras finales. Medido en corridas reales sin control de 168 y 720 pasos: unos 720 B por paso comprimido, 6,6 MB por candidato y unos 20 MB por evaluación. Unas 270 evaluaciones en `confirm` y `sensitivity` suman unos **5,4 GB** en Drive, frente a unos 7,5 GB en todas las etapas. La estimación previa de coordinación, 1,5 GB, era errónea | revisión |
| Celdas 8.6 y 8.7: figuras 6, 7a, 7b, 8a, 8b, 9, 10a y 10b, tabla `service_gate`, tabla `axis_gains_by_reference` y recompensa por término. Por algoritmo se muestra la media entre semillas con banda mínimo–máximo; la 8b usa la semilla mediana. Sin traza, la celda lo dice y no dibuja | revisión |
| Celda 3.2 con la vista previa de los CSV reales de `train_2023`. Las celdas 3.1, 4.1 y 4.2 usan `DATASET_ROOT`; la 4.2 añade la eficiencia y el SOC inicial del BESS y la potencia de cada toma | revisión |
| 0.A: glosario y nota "CityLearn v3 (capa propia sobre el fork 2.6.0b2) no es CityLearn 3.x oficial". 8.A: fórmulas LaTeX de los 5 KPI primarios (de `kpi_contract` y `bill_cost`), la ganancia orientada, los 26 KPI y la evaluación determinista y congelada | revisión |
| Borrador de la decisión en `specs/015-modulo3-algoritmos/D-M3-46-traza-por-paso.md`, que se integrará en SPEC-015 | revisión |
| Auditoría independiente: C1 (referencias reescaladas, ver WP-ALG), A1 (un nombre de etapa mal escrito desactivaba la traza), M1 (funciones anidadas duplicadas en la celda 1.4 que la prueba no veía), M2 (salidas de VE de la figura 9 distintas del KPI), M3-M7 (tamaño, `action_sent`, texto V2G, fórmula de la factura con D-18.9, referencias triplicadas) y B1-Building_8 | en curso |

## Requisitos funcionales

- **FR-018.1.** Cada corrección tiene una prueba que falla antes y pasa después. Las pruebas que solo buscan texto en el código no cuentan como evidencia de comportamiento.
- **FR-018.2.** Cada desviación del código del autor está declarada en `native.yaml` y en SPEC-015 (D-18.2).
- **FR-018.3.** `iquitos_v6_trial15` pasa todas sus puertas, incluida `every_building_g2v_and_v2g`. Su hash queda en SPEC-016 y en `configs/experiments/iquitos.yaml`.
- **FR-018.4.** `factura_v22` usa trial15, con 3 semillas en el piloto y en `hpo_screen`. Mantiene los 26 KPI, los 3 MADRL y la autorización por etapa del propietario.
- **FR-018.5.** La exportación se valora con D-18.9 de forma coherente en la recompensa, `bill.py`, los KPI de CityLearn, `configs/evaluation/kpis.yaml` y la evaluación de uc3m.
- **FR-018.6.** Los notebooks están sincronizados con el código, sin celdas ni funciones duplicadas, y ninguna celda importa `uc3m` en el kernel.
- **FR-018.7.** Integración y publicación:
  - se publican los forks (CityLearn y `external/MAAC`) antes de actualizar el padre;
  - los commits van con rutas explícitas;
  - se ejecuta la suite completa en serie;
  - se prepara la campaña, se construye el ZIP y se publica en Drive;
  - el CI debe quedar en verde.

## Riesgos y limitaciones declaradas

- La intensidad de carbono es constante, porque no existe un modelo horario con fuente.
- El V2G con exportación no tiene base legal vigente en Perú: se valora con el escenario del proyecto de reglamento.
- La envolvente es una derivación normativa, no una medición en Iquitos.
- El contador de OOM del cgroup cuenta todo el contenedor de Colab.
- La referencia sin control no se ha probado de extremo a extremo en local; se mide en el piloto de la H100.
- Con n = 12 por celda, la potencia estadística es limitada (SPEC-015 D-M3-28).
