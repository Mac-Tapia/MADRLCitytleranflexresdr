> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

> **Alcance vigente (2026-12-05).** El propietario reformuló el 2026-12-03 las formulaciones con los tres MADRL que compiten: HAPPO, MATD3 y MAAC. La campaña vigente es `factura_v22` (SPEC-018), preparada el 2026-12-05 y sin ningún entrenamiento (el piloto no se ha lanzado), sobre `iquitos_v6_trial15`, verificado con 15/15 puertas (hash `c427cd73…`); `factura_v21` (preparada, nunca lanzada) quedó retirada el 2026-12-04 y es histórica. Hasta `factura_v20` se evaluaron cuatro, con MASAC. MASAC se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`): su mezclador del autor es lineal y monótono y no representa el acoplamiento del pico coincidente, y en `factura_v20` no aprendió. Queda como trabajo futuro evaluarlo con las correcciones de D-M3-24 y un mezclador no monótono. El sitio vigente tiene 14 edificios (`iquitos_v6_trial15`; antes `iquitos_v6_trial14`); B01, B06 y B11 salen por tener datos modelados (SPEC-016 D-V6-62).

# Capítulo 1. Introducción

> **Documento de tesis — borrador integral alineado para Perplexity.** Construido a partir de la documentación y el **código real** del proyecto `MADRLCitytleranflexresdr`: Plan de Tesis UNI, `docs/workflow_manifest.json`, `CityLearn/configs/citylearn_v3_madrl_training.yaml`, scripts de entrenamiento `train_citylearn_v3_{happo,matd3,maac}.py`, `reward_function.py` (`CityLearnV3MADRLRewardFunction`), `scenario_manager.py`, y artefactos de `outputs/citylearn_v3_madrl_full_20260615_074011_v4/`. Los datos inexistentes en el proyecto se marcan con `[Pendiente: ...]`. No inventar cifras.

---

## ░░ PROMPT PARA PERPLEXITY (versión final) ░░

**Rol / Contexto:** Actúa como redactor académico experto en aprendizaje por refuerzo multiagente (MADRL) y sistemas energéticos. Estás puliendo el **Capítulo 1 (Introducción)** de una **tesis de maestría profesionalizante de la Universidad Nacional de Ingeniería (UNI), Perú**, titulada *"COORDINACIÓN ENERGÉTICA MULTIOBJETIVO MEDIANTE APRENDIZAJE POR REFUERZO PROFUNDO MULTIAGENTE EN UNA COMUNIDAD INTELIGENTE HETEROGÉNEA DE IQUITOS: EFECTOS Y DESEMPEÑO ALGORÍTMICO, 2026"*. Autor: Mac Tapia (mac.tapia.c@uni.pe). Caso de estudio: **Sistema Eléctrico Aislado de Iquitos (SEAI)**, Electro Oriente S.A., Loreto, Perú: 14 edificios institucionales/comerciales reales con facturas medidas (`iquitos_v6_trial15`), simulados en **CityLearn v2 extendido con una capa propia CityLearn v3** (Dec-POMDP + CTDE). Se comparan tres algoritmos MADRL: **HAPPO, MATD3 y MAAC**, sobre tres objetivos: **OE.1 flexibilidad energética, OE.2 emisiones de CO₂, OE.3 costos energéticos**.

**Objetivo del prompt:** Convertir el borrador siguiente en una versión final de calidad académica, en español formal, con:
1. Redacción fluida y coherencia argumentativa entre problema → objetivos → hipótesis → justificación.
2. **Citas APA (autor, año)** consistentes con `referencias.md`. No añadir referencias inexistentes sin marcarlas.
3. Completar `[Pendiente: ...]` solo si la información se infiere del documento; si no, dejarlos señalados.
4. **No alterar cifras reales** (intensidad de carbono constante 0,6669 kgCO₂/kWh, SPEC-016 D-V6-67; precio de compra de la factura medida de cada edificio, `pricing_<b>.csv`, más el cargo por potencia del bloque de 18:00 a 23:00, D-V6-8 y D-V6-50; exportación V2G al componente de generación, 0,3335 S/kWh, D-V6-69; 14 edificios; 26 304 horas, 2023-2025). El inventario de equipos de `iquitos_v6_trial15` es de 150 tomas de carga VE para 139 VE, BESS 82 414,2 kWh y PV 15 332,3 kWp (Cap. 3, Tabla 3.0); el de `iquitos_v6_trial14` (2026-12-03, histórico) era de 140 tomas de carga VE para 131 VE, BESS 19 031,1 kWh y PV 4 768,3 kWp. Las cifras anteriores (17 edificios, 185 cargadores, BESS 26 266 kWh, PV 48 790,9 kWp, intensidad 0,790 kgCO₂/kWh y TOU 0,26/0,38 USD/kWh) son de una versión retirada del dataset.

**Instrucciones específicas:** (a) reforzar el problema con evidencia del estado del arte; (b) verificar coherencia vertical PG→OG, PE.i→OE.i→HE.i; (c) afinar la justificación en sus seis dimensiones; (d) precisar alcances/limitaciones sin sobre-prometer (estudio de simulación, no despliegue real).

---

## 1.1 Problema de investigación

### 1.1.1 Contexto y diagnóstico

Las comunidades inteligentes (*smart communities*) son entornos energéticos complejos que integran recursos de energía distribuida (DER): generación solar fotovoltaica (PV), sistemas de almacenamiento en baterías (BESS) y estaciones de carga de vehículos eléctricos (EV). La coordinación multiagente de estos recursos bajo observabilidad parcial es un problema de decisión secuencial no resuelto que afecta simultáneamente la **flexibilidad energética**, las **emisiones de carbono** y los **costos energéticos**.

El caso de estudio es el **Sistema Eléctrico Aislado de Iquitos (SEAI)**, operado por Electro Oriente S.A. en Loreto, Perú. A diferencia de las redes interconectadas, el SEAI **no está conectado al SEIN** y se abastece principalmente con generación diésel, con penetración solar creciente (~15 % en 2022-2023) [por verificar: fuente de la cifra]. El dataset usa un factor de emisión constante de **0,6669 kgCO₂/kWh** (IPCC 2006, gas/diésel, eficiencia supuesta de 0,40; SPEC-016 D-V6-67), igual en las 8760 horas de cada año. Sobre 14 edificios institucionales y comerciales reales se compara cuál de tres algoritmos MADRL (HAPPO, MATD3 y MAAC) gestiona mejor, de forma coordinada, las tres dimensiones objetivo.

El problema se descompone en tres dimensiones:

- **Flexibilidad energética (OE.1):** la ausencia de gestión coordinada de DER limita la modulación de demanda, el desplazamiento de cargas y el aprovechamiento renovable, derivando en comportamiento *grid-interactive* subóptimo y razones pico-promedio elevadas. No existe un estudio comparativo que determine cuál MADRL logra el mejor desempeño de flexibilidad coordinada.
- **Emisiones de carbono (OE.2):** el SEAI tiene un solo factor de emisión y el dataset no dispone de un modelo horario trazable de intensidad, así que se usa la constante de 0,6669 kgCO₂/kWh (SPEC-016 D-V6-67). Las emisiones son entonces proporcionales a la energía importada de la red: sin control coordinado, el distrito no aprovecha la FV, el BESS ni la descarga de las camionetas para reducir esa importación. El escenario E2 se distingue de E1 y E3 solo por los pesos de la recompensa. La intensidad dinámica CI ∈ [0,6715; 0,790] pertenece al dataset retirado.
- **Costos energéticos (OE.3):** la factura medida de Electro Oriente S.A. de cada edificio combina un precio de energía (`pricing_<b>.csv`) y un cargo por potencia sobre el pico del mes en el bloque de 18:00 a 23:00 (SPEC-016 D-V6-8 y D-V6-50). Ese cargo crea incentivos para la flexibilidad, pero las respuestas no coordinadas a nivel de edificio generan resultados colectivos subóptimos. La energía que exportan las camionetas se valora al componente de generación (D-V6-69), como supuesto de diseño sin base legal vigente. La TOU de 0,38/0,26 USD/kWh pertenece al dataset retirado.

### 1.1.2 Limitaciones del estado del arte

La literatura reporta evaluaciones aisladas de algoritmos individuales sobre dimensiones únicas. **No existe un marco comparativo unificado** que cubra HAPPO, MATD3 y MAAC bajo una misma formulación Dec-POMDP y esquema CTDE, aplicado simultáneamente a flexibilidad, CO₂ y costos. Esta brecha impide determinar el mejor agente MADRL para la gestión coordinada en comunidades inteligentes, particularmente en redes aisladas como el SEAI.

### 1.2.1 Formulación del problema

#### 1.2.1.1 Formulación del problema general

PG. ¿En qué medida los algoritmos HAPPO, MATD3 y MAAC producen efectos diferenciales en la coordinación energética multiobjetivo de una comunidad inteligente heterogénea de Iquitos, considerando la flexibilidad energética, las emisiones de CO₂ y los costos energéticos, y cuál presenta el mejor desempeño global?

#### 1.2.1.2 Formulación de los problemas específicos

PE.1. ¿En qué medida los algoritmos HAPPO, MATD3 y MAAC producen efectos diferenciales sobre la flexibilidad energética (eje E1) y cuál presenta el mejor desempeño en la comunidad inteligente heterogénea de Iquitos?

PE.2. ¿En qué medida los algoritmos HAPPO, MATD3 y MAAC producen efectos diferenciales sobre las emisiones de CO₂ (eje E2) y cuál presenta el mejor desempeño en la comunidad inteligente heterogénea de Iquitos?

PE.3. ¿En qué medida los algoritmos HAPPO, MATD3 y MAAC producen efectos diferenciales sobre los costos energéticos (eje E3) y cuál presenta el mejor desempeño en la comunidad inteligente heterogénea de Iquitos?

---

## 1.3 Objetivos e hipótesis

### 1.3.1 Objetivos

#### 1.3.1.1 Objetivo general

OG. Determinar y cuantificar los efectos diferenciales de los algoritmos HAPPO, MATD3 y MAAC en la coordinación energética multiobjetivo de una comunidad inteligente heterogénea de Iquitos, considerando la flexibilidad energética, las emisiones de CO₂ y los costos energéticos, e identificar el algoritmo de mejor desempeño global.

#### 1.3.1.2 Objetivos específicos

OE.1. Determinar y cuantificar los efectos diferenciales de los algoritmos HAPPO, MATD3 y MAAC sobre la flexibilidad energética (eje E1) e identificar el algoritmo de mejor desempeño en la comunidad inteligente heterogénea de Iquitos.

OE.2. Determinar y cuantificar los efectos diferenciales de los algoritmos HAPPO, MATD3 y MAAC sobre las emisiones de CO₂ (eje E2) e identificar el algoritmo de mejor desempeño en la comunidad inteligente heterogénea de Iquitos.

OE.3. Determinar y cuantificar los efectos diferenciales de los algoritmos HAPPO, MATD3 y MAAC sobre los costos energéticos (eje E3) e identificar el algoritmo de mejor desempeño en la comunidad inteligente heterogénea de Iquitos.

**Coherencia vertical:** cada OE responde a su PE, se operacionaliza con un escenario (E1, E2, E3) cuyos pesos de recompensa priorizan el eje correspondiente, y se evalúa con KPI-gains frente al baseline CityLearn v2 y con KPIs físicos de distrito y de edificio. Contrastación en Cap. 5 (§§5.2–5.5).

#### 1.3.1.3 Criterios de determinación del impacto (cumplimiento completo)

Para cumplir el OG y los OE.1–OE.3, y para demostrar las hipótesis, se exige el conjunto **completo** de criterios C1–C5 (sin parciales). **C5 (control de recursos)** es obligatorio. Cada eje se reporta a **nivel distrito** y a **nivel edificio**.

| Id | Criterio | Medida / prueba | Rol |
|---|---|---|---|
| **C1** | Impacto vs baseline | Wilcoxon KPI-gains vs cero + Holm | Inferencial HE |
| **C2** | Diferencias entre algoritmos | **Friedman + Kendall W + Wilcoxon/Holm** (principal); KW/MWU exploratorio | Inferencial HE |
| **C3** | KPIs físicos de distrito por eje | flex_composite / ΔCO₂ / Δcosto | Descriptivo distrito |
| **C4** | KPIs desagregados por edificio por eje | 14 edificios × E1/E2/E3 (17 hasta `factura_v20`) | Descriptivo edificio |
| **C5** | Control de recursos | BESS, EV/V2G, carga desplazable (acciones y éxito EV) | Obligatorio (atribuibilidad) |

Evidencia Cap. 5: §§5.1.1, 5.2 (C3–C4), 5.3–5.5 (C1–C2), 5.4.5 (C5).

### 1.3.2 Hipótesis

> **Nota metodológica:** estudio cuantitativo, aplicado, cuasiexperimental factorial 3×3 (algoritmo × escenario; 4×3 hasta `factura_v20`), basado en simulación. Puerta paramétrica (Shapiro–Wilk); si se rechaza normalidad, solo batería no paramétrica decide las hipótesis (α = 0,05). Unidad primaria: KPI-gains orientados. Campaña vigente `factura_v22` (SPEC-018), preparada y sin entrenamiento (`factura_v21` retirada); la corrida canónica del 2026-06-27 está retirada.

#### 1.3.2.1 Hipótesis general

H0G. Los algoritmos HAPPO, MATD3 y MAAC no producen efectos diferenciales estadísticamente significativos en la coordinación energética multiobjetivo de la comunidad inteligente heterogénea de Iquitos, considerando conjuntamente la flexibilidad energética, las emisiones de CO₂ y los costos energéticos.

H1G. Al menos uno de los algoritmos HAPPO, MATD3 y MAAC produce un efecto diferencial estadísticamente significativo en la coordinación energética multiobjetivo de la comunidad inteligente heterogénea de Iquitos, considerando conjuntamente la flexibilidad energética, las emisiones de CO₂ y los costos energéticos.

#### 1.3.2.2 Hipótesis específicas

HE10. Los algoritmos HAPPO, MATD3 y MAAC no producen efectos diferenciales estadísticamente significativos sobre la flexibilidad energética (eje E1) de la comunidad inteligente heterogénea de Iquitos.

HE11. Al menos uno de los algoritmos HAPPO, MATD3 y MAAC produce un efecto diferencial estadísticamente significativo sobre la flexibilidad energética (eje E1) de la comunidad inteligente heterogénea de Iquitos.

HE20. Los algoritmos HAPPO, MATD3 y MAAC no producen efectos diferenciales estadísticamente significativos sobre las emisiones de CO₂ (eje E2) de la comunidad inteligente heterogénea de Iquitos.

HE21. Al menos uno de los algoritmos HAPPO, MATD3 y MAAC produce un efecto diferencial estadísticamente significativo sobre las emisiones de CO₂ (eje E2) de la comunidad inteligente heterogénea de Iquitos.

HE30. Los algoritmos HAPPO, MATD3 y MAAC no producen efectos diferenciales estadísticamente significativos sobre los costos energéticos (eje E3) de la comunidad inteligente heterogénea de Iquitos.

HE31. Al menos uno de los algoritmos HAPPO, MATD3 y MAAC produce un efecto diferencial estadísticamente significativo sobre los costos energéticos (eje E3) de la comunidad inteligente heterogénea de Iquitos.

#### 1.3.2.3 Resumen de contrastación (Cap. 5)

**Campaña vigente.** El bloque siguiente se llena desde los resultados del entrenamiento descargados de Drive con `python tools/thesis/campaign_results.py all` (SPEC-018 D-18.18); no se edita a mano.

<!-- campana:resultados:inicio -->
*Pendiente: la campaña vigente aún no tiene resultados en Drive.*
<!-- campana:resultados:fin -->

**Histórico (corrida `madrl_v3_20260627_164047`, retirada el 2026-11-01; no es resultado vigente):**

| Hipótesis | Decisión (KPI-gains Capa A, α = 0,05; omnibus principal = Friedman pareado) | Líder descriptivo |
|---|---|---|
| **H0G / H1G** | Se rechaza H0G y se respalda H1G (Friedman χ² = 9,2911, p = 0,0096; Kendall W = 0,1787); sin ganador global único | MAAC (score E1–E3) / MATD3 (mediana KPI / score 0,6667) |
| **HE10 / HE11** | No se rechaza HE10; no se respalda HE11 (Friedman p = 0,0611; KW exploratorio p = 0,4685) | **MAAC** (E1) |
| **HE20 / HE21** | No se rechaza HE20; no se respalda HE21 (Friedman p = 0,0498 sin impacto vs cero ni post hoc Holm; KW exploratorio p = 0,7648) | **MATD3** (E2) |
| **HE30 / HE31** | No se rechaza HE30; no se respalda HE31 (Friedman p = 0,1801; KW exploratorio p = 0,7357) | **MAAC** (E3) |

Fuente: `decisiones_problemas_objetivos_hipotesis.csv`. Detalle en Capítulos 5 y 6.

---

## 1.4 Justificación

- **Técnica:** primera evaluación comparativa unificada de HAPPO, MATD3 y MAAC bajo Dec-POMDP y CTDE sobre un mismo dataset y función de recompensa.
- **Ambiental:** identificar el mejor MADRL para reducción de CO₂ contribuye a la descarbonización del SEAI (factor constante de 0,6669 kgCO₂/kWh en el dataset, D-V6-67; generación térmica dominante).
- **Económica:** orientación accionable para reducir la factura eléctrica de Electro Oriente S.A. (energía y cargo por potencia en el bloque de punta).
- **Metodológica:** Dec-POMDP + CTDE + benchmark unificado + **cuatro aportes originales al motor de simulación** (degradación BESS Arrhenius+C-rate; corrección PV tropical IEC 61215; KPI de pico con ventana de facturación OSINERGMIN MT-3/MT-4; clase `CarbonIntensityModel` para redes aisladas; en la campaña vigente solo actúa la degradación del BESS, ver `docs/thesis/aportes.md`). Todo reproducible con artefactos versionados.
- **Científica:** la evaluación simultánea en tres ejes llena una laguna en la literatura comparativa de MADRL.
- **Social:** comunidades inteligentes flexibles y de bajo costo benefician a usuarios institucionales y residenciales y aportan a la transición energética amazónica.

---

## 1.5 Alcances y limitaciones

### 1.5.1 Alcances
- **Temático:** comparación de HAPPO, MATD3 y MAAC en KPIs de flexibilidad, CO₂ y costos, frente a líneas base CityLearn v2 (`baseline`, `hour_rbc`) y comparadores SB3 (PPO/SAC/A2C de agente central).
- **Espacial:** comunidades inteligentes simuladas en CityLearn v2 / v3; aplicabilidad al SEAI Iquitos (14 edificios reales de Loreto con facturas medidas en todo el periodo, SPEC-016 D-V6-62).
- **Temporal:** dataset 2023-2025 (**26 304 pasos horarios**); literatura MADRL 2015-2026.
- **Metodológico:** cuantitativo, aplicado, comparativo, **cuasiexperimental factorial 3×3** en la campaña vigente (algoritmo × escenario E1/E2/E3; 4×3 hasta `factura_v20`), basado en simulación.
- **Computacional:** Python 3.9, PyTorch 2.8.0+cu126, CUDA 12.6; entrenamiento local en NVIDIA RTX 4060 Laptop 8 GB (perfil `local4060_fast`) y corridas en Colab A100.

### 1.5.2 Limitaciones y supuestos
- No se modela ninguna red eléctrica física; los resultados **no constituyen validación de despliegue real**.
- **CityLearn v3 es una extensión experimental de tesis, no una versión oficial de CityLearn.**
- El dataset de Iquitos se construye por **destilación** de facturación mensual real a perfiles horarios sintéticos que preservan la magnitud energética (Capítulo 3).
- Las corridas locales reportadas usan **5 episodios × 8 760 pasos = 43 800 pasos** por job (presupuesto de cómputo en 8 GB VRAM); esas corridas se retiraron el 2026-11-01. La campaña vigente `factura_v22` (`configs/experiments/iquitos.yaml`; SPEC-018 D-18.3) presupuesta: piloto, 9 intentos (3 MADRL × E1 × 3 semillas de desarrollo × 3 episodios) y 236 520 pasos; `hpo_screen`, 72 intentos y 4 415 040 pasos; de `hpo_screen` a `sensitivity`, 46 988 640 pasos (episodios de 8 760 pasos, sin contar el calentamiento). La confirmación usa 12 semillas. Detalle en `docs/architecture/runbook.md`.
- **Supuestos de diseño de `iquitos_v6_trial15` (propietario, 2026-12-04):** la FV llena el techo útil de los 14 edificios, `Area_Techada_m2` × 0,63, sin cota de carga anual (SPEC-016 D-V6-73), y 12 de ellos superan el tope de 200 kW del proyecto de Reglamento de Generación Distribuida (RM 439-2024-MINEM/DM, no vigente); el excedente va al BESS o se exporta. El V2G con exportación en los 14 edificios no tiene base legal vigente y se paga al componente de generación, 0,3335 S/kWh, nunca al precio de compra (D-V6-69). Los edificios se renumeran Building_0 … Building_13 y conservan su ID original (D-V6-74).
- **Exclusiones:** despliegue en campo, sujetos humanos, despacho económico de generación física y análisis de estabilidad de red.

---

## 1.6 Estructura de la tesis

| Capítulo | Contenido |
|---|---|
| 1. Introducción | Problema, objetivos, hipótesis, justificación, alcances |
| 2. Marco teórico | Estado del arte, bases teóricas (Dec-POMDP, CTDE, los 3 MADRL de la tesis), trabajos relacionados |
| 3. Metodología | Tipo y diseño, dataset Iquitos, variables, técnicas, herramientas, procedimiento |
| 4. Desarrollo de la propuesta | Arquitectura CityLearn v3, modelo de IA, algoritmos, recompensa multiobjetivo, implementación |
| 5. Resultados | Experimentos, métricas, resultados v3/v4, comparación con baseline, tablas, figuras, discusión |
| 6. Conclusiones preliminares | Hallazgos, limitaciones, trabajo pendiente, plan de culminación |

---

### Estado del capítulo
**Veredicto metodológico aplicado (2026-07-18):** diseño cuasiexperimental; PG/OG/HG tipo ranking–Pareto (Semilla C); H₀/H₁ por eje; dos capas de evidencia sincronizadas con Caps. 5–6. Pendientes institucionales: unidad de posgrado (FIEE/FISI), nombre completo del autor, multi-semilla experimental (H2).
