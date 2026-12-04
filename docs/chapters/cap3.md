> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

# Capítulo 3. Metodología

> **Situación vigente (2026-12-03).** La campaña vigente es `factura_v21` (`fresh_iquitos_20261203_factura_v21`), con dataset `data/campaigns/iquitos_v6_trial14`: 14 edificios y 14 agentes; B01, B06 y B11 salen del sitio por tener datos modelados (SPEC-016 D-V6-62). Los cuatro MADRL se evaluaron hasta `factura_v20`; en `factura_v21` compiten tres, HAPPO, MATD3 y MAAC, de modo que el diseño vigente es factorial 3×3. MASAC se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`) y queda como trabajo futuro. La campaña nombra un solo ganador (D-M3-24): el `winner` inferencial o, si las pruebas no lo detectan, el de mayor hipervolumen medio en validación (`winner_basis`). El presupuesto, las etapas y las semillas están en `docs/architecture/runbook.md`. El resto del capítulo conserva el diseño de las corridas retiradas.

Este capítulo describe el enfoque metodológico que sustenta la respuesta al objetivo general y a los objetivos específicos OE.1 (flexibilidad energética), OE.2 (emisiones de CO2) y OE.3 (costos energéticos), en coherencia con el Resumen de la tesis. El estudio compara tres algoritmos MADRL (HAPPO, MATD3 y MAAC) en CityLearn para el caso del SEAI Iquitos, usando un diseño cuasiexperimental de simulación computacional.

## 3.1 Tipo, nivel y diseño de investigación

- **Enfoque:** cuantitativo (Hernández-Sampieri & Mendoza, 2018).
- **Tipo:** aplicada (Arias, 2020; Tamayo y Tamayo, 2004).
- **Nivel:** comparativo y propositivo (con componente descriptivo de KPIs).
- **Diseño:** **cuasiexperimental**, factorial **3×3** (algoritmo MADRL × escenario E1/E2/E3; 4×3 hasta `factura_v20`), con 12 semillas de confirmación por celda (3 × 3 × 12 = 108 tratamientos), basado en simulación computacional. Se manipula deliberadamente la variable independiente (algoritmo y pesos de recompensa por escenario) bajo protocolo fijo; no hay asignación aleatoria de unidades naturales ni sujetos humanos, por lo que no corresponde a experimento puro (Campbell & Stanley, 1963; Hernández-Sampieri & Mendoza, 2018).
- **Método:** modelamiento computacional Dec-POMDP/CTDE y simulación en CityLearn (Oliehoek & Amato, 2016; Lowe et al., 2017; Nweye et al., 2024), con contraste interalgoritmo MADRL y análisis no paramétrico.

El nivel comparativo es esencial para identificar el algoritmo de mayor efecto por eje (OE.1, OE.2, OE.3) y para el ranking global; el nivel propositivo se justifica por la implementación de la capa CityLearn v3 de tesis sobre CityLearn v2. En consecuencia, se descarta el rótulo de estudio no experimental, porque la VI se manipula de manera explícita y controlada.

### 3.1.3 Coordinación energética multiobjetivo (VD)

La coordinación se implementa mediante una suma ponderada de tres componentes acotados: \(R_s=w_F R_F+w_{CO_2}R_{CO_2}+w_{\mathrm{cost}}R_{\mathrm{cost}}\). Se adopta una jerarquía compensatoria cíclica con nivel dominante 0,60, secundario 0,25 y residual 0,15, en el orden **[flexibilidad, CO₂, costo]**: E1=[0,60; 0,15; 0,25] se vincula con OE.1; E2=[0,25; 0,60; 0,15], con OE.2; y E3=[0,15; 0,25; 0,60], con OE.3. Cada fila suma uno, el peso dominante supera la suma de los otros dos (0,60>0,40) y cada objetivo recibe una vez cada nivel, por lo que la intensidad de preferencia es comparable entre escenarios. La escalarización lineal mediante vectores de preferencia se emplea en gestión energética con aprendizaje por refuerzo (Lu et al., 2022; Nweye et al., 2023a), mientras que estudios energéticos y tesis afines confirman la necesidad de evaluar por separado los compromisos técnicos, ambientales y económicos (Jiménez Perdomo & González Escobar, 2024; Mayanti et al., 2021).

Esta formulación es una **suma ponderada jerarquizada y compensatoria**, no optimización lexicográfica: los objetivos secundarios pueden compensar parcialmente el deterioro del dominante. Una jerarquía lexicográfica estricta exige optimizar los objetivos en secuencia y preservar el óptimo superior —o una tolerancia explícita— antes de atender el siguiente (Huy et al., 2023; Tostado-Véliz et al., 2022). En consecuencia, 0,60/0,25/0,15 representa una decisión del diseño experimental y no un valor universal. Su validez se verificará con KPI independientes —pico y rampa para OE.1, CO₂ para OE.2 y costo para OE.3—, las contribuciones efectivas \(|w_jR_j|\), sensibilidad del peso dominante y repetición por semillas; los resultados obtenidos con ponderaciones anteriores no se reinterpretan y requieren reentrenamiento.

El alcance ejecutado y contrastado en esta tesis comprende exclusivamente los tres ejes E1–E3. El marco auxiliar UC3M de siete ejes se conserva como extensión arquitectónica no ejecutada y, por tanto, no aporta tratamientos, KPI ni evidencia para las decisiones HE10–HE31 o H0G–H1G.

## 3.2 Variables

- **Variable independiente (tratamiento):** algoritmo MADRL (HAPPO, MATD3 y MAAC) bajo Dec-POMDP y CTDE, con escenarios E1/E2/E3 (pesos de recompensa por eje). La capa CityLearn v3 es el entorno común del cuasiexperimento, no la VI primaria.
- **Variable dependiente:** desempeño coordinado en flexibilidad energética, emisiones de CO₂ y costos energéticos, medido por KPIs de CityLearn v2 y por recompensa episódica (`reward_mean_average`, `district_emission`, `district_cost`, etc.).
- **Variables de control:** dataset (`data/campaigns/iquitos_v6_trial14`), semillas (desarrollo 901–903; confirmación 1001–1012; `configs/experiments/iquitos.yaml`), horizonte (8 760 pasos/episodio), función de recompensa (`CityLearnV3MADRLRewardFunction`, perfil `thesis_indicators_v8`, pago común `team_mean`) y hardware.
- **Métricas primarias:** KPIs energéticos/ambientales/económicos y recompensa MADRL. Accuracy, precision, recall y F1 **no** son métricas centrales de este diseño (control continuo, no clasificación); solo se reportarían como auxiliares si se dicotomizara “mejora vs baseline”.

## 3.3 Unidad de análisis, población y muestra

- **Unidad de análisis:** comunidad inteligente simulada (14 edificios SEAI en la campaña vigente; 17 hasta `factura_v20`) y agentes MADRL cooperativos. La heterogeneidad Dec-POMDP de observación/acción por edificio (\(d_{a_i}=2+n_i^{\mathrm{ch}}\); medida el 2026-12-03 sobre `iquitos_v6_trial14`: \(d_{o_i}\in[29,39]\), \(d_{a_i}\in[4,26]\), \(d_s=516\)) se detalla en Cap. 2 Tabla 2.A y se operacionaliza en Cap. 4 §4.3.
- **Población:** escenarios simulados con múltiples edificios y DER; series temporales de demanda, precio e intensidad de carbono (2023-2025).
- **Muestreo:** no probabilístico, intencional y técnicamente conveniente, justificado por la disponibilidad del dataset real de Iquitos y la pertinencia técnico-científica de los tres algoritmos evaluados (Hernández-Sampieri & Mendoza, 2018).
- **Tamaño de muestra:** 3 algoritmos MADRL (HAPPO, MATD3 y MAAC) + líneas base (sin control y RBC). Presupuesto de `factura_v21` (`configs/experiments/iquitos.yaml`, episodios de 8 760 pasos): piloto 3 tratamientos / 9 episodios; cribado `hpo_screen` 24 (3 algoritmos × 8 configuraciones, E1 y semilla 901) / 168; HPO 81 (los 3 mejores por algoritmo × 3 escenarios × 3 semillas, de una rejilla planificada de 216) / 1 620; confirmación 108 (3 × 3 × 12 semillas, 20 episodios cada uno) / 2 160; sensibilidad 54 / 1 080. La unidad de replicación es la semilla: un entrenamiento independiente por semilla; los episodios, horas, edificios o KPI **no** son réplicas. El diseño 4×3 con semilla única de las corridas anteriores está retirado.

## 3.4 Datos utilizados — Dataset `iquitos_v6_trial14`

> **Histórico (2026-12-03):** las tablas de §3.4.1 y §3.4.2 y el pipeline de §3.4.4 describen la versión anterior del dataset (17 edificios, con lavadoras), retirada. El dataset vigente es `data/campaigns/iquitos_v6_trial14` (14 edificios con facturas medidas en todo el periodo; B01, B06 y B11 salen del sitio, SPEC-016 D-V6-62), construido con `tools/dataset/build_fresh_campaign_dataset.py`. El `schema.json` de `iquitos_v6_trial14` (reconstruido el 2026-12-03) da 140 tomas de carga VE (62 bidireccionales de camioneta por V2L/V2B y 78 de solo carga), 131 VE, BESS 19 031,1 kWh y PV 4 768,3 kWp, con \(d_s=516\) (Cap. 2, Tabla 2.A).

El dataset se construye **íntegramente desde datos primarios** (no se adoptan datasets pre-existentes de CityLearn v2) por las condiciones irrepresentables del SEAI: red aislada, generación diésel dominante, factor de emisión 0.790 kgCO₂/kWh, clima ecuatorial sin calefacción y tarifas TOU locales.

### 3.4.1 Resumen del dataset (auditado)

| Componente | Valor |
|---|---|
| Edificios | 17 (B01-B17), institucionales/comerciales reales |
| Horizonte | 26 304 horas (2023-2025) |
| CSV activos auditados | 222 (0 NaN / 0 Inf) |
| Cargadores EV (tomas controlables Mode 3) | 185 |
| Equipos físicos Mode 3 (doble toma) | 96 (192 sockets) |
| Tomas V2G bidireccional (camionetas) | 31 |
| EV en pool | 1 850 |
| Potencia EV nominal simultánea | 749.4 kW |
| BESS | 26 266.0 kWh / 6 648.0 kW |
| PV | 48 790.9 kWp |
| Intensidad de carbono | CI ∈ [0.6715, 0.7900] kgCO₂/kWh |
| Precios horarios (pricing.csv) | 0.383220954 – 1.066918914 (RTP); TOU base 0.26 / 0.38 USD/kWh |
| Carga controlada (lavadoras) | 17 máquinas, 876.6 MWh/año |
| Ubicación | lat −3.7491°, lon −73.2538°, alt 106 m, tz America/Lima |

### 3.4.2 Los 17 edificios (dimensionamiento DER)

| ID | Edificio | Tipo CityLearn | Área m² | PV kWp | BESS kWh | BESS kW | EV kW | Cargadores |
|---|---|---|---:|---:|---:|---:|---:|---:|
| B01 | Electro Oriente S.A. | Office | 14 000 | 3 360.2 | 6 747 | 1 609 | 21.8 | 4 |
| B02 | Municip. San Juan Bautista | Office | 8 000 | 1 920.0 | 244 | 50 | 24.4 | 6 |
| B03 | Aeropuerto Internacional | Assembly | 6 000 | 1 440.2 | 2 363 | 511 | 37.8 | 8 |
| B04 | Hipermercados Tottus | Retail | 2 500 | 600.2 | 454 | 409 | 24.4 | 6 |
| B05 | Hotel Plaza S.A. | MultiFamily_Hotel | 1 141.89 | 274.1 | 234 | 124 | 14.4 | 3 |
| B06 | Mall Aventura | Commercial_Mall | 20 637 | 4 952.9 | 2 541 | 835 | 119.6 | 32 |
| B07 | UNAP Biología | Education | 8 103.45 | 1 944.9 | 984 | 240 | 153.2 | 42 |
| B08 | PNP Escuela Técnica | Assembly_Military | 21 000 | 5 040.2 | 601 | 129 | 73.6 | 17 |
| B09 | GORE Loreto COER | Office_Critical | 4 479.67 | 1 075.3 | 138 | 30 | 37.4 | 10 |
| B10 | Gobierno Regional Loreto | Office | 14 295.73 | 3 431.1 | 2 353 | 591 | 36.6 | 6 |
| B11 | Hospital Regional | Healthcare_Hospital | 42 649.33 | 10 236.1 | 1 901 | 424 | 14.4 | 3 |
| B12 | EsSalud | Healthcare | 18 197.48 | 4 367.5 | 4 346 | 960 | 14.4 | 3 |
| B13 | UNAP Cs. Económicas | Education | 2 723 | 653.8 | 272 | 69 | 41.4 | 11 |
| B14 | Autoridad Portuaria | Industrial_Port | 17 761 | 4 262.9 | 229 | 48 | 21.8 | 4 |
| B15 | DREL Colegio Nacional | Education | 9 889.92 | 2 373.8 | 500 | 104 | 31.4 | 8 |
| B16 | SIMA Iquitos | Industrial | 10 294 | 2 470.8 | 1 622 | 357 | 41.4 | 11 |
| B17 | Asoc. Civil Selva Amazónica | Laboratory | 1 611.23 | 386.9 | 737 | 158 | 41.4 | 11 |
| **Totales** | | | | **48 790.9** | **26 266** | **6 648** | **749.4** | **185** |

Las dimensiones Dec-POMDP locales (\(d_{o_i}\), \(d_{a_i}\)) del sitio vigente se miden en el entorno y se tabulan en Cap. 2 **Tabla 2.A** (14 edificios).

### 3.4.3 Fuentes de datos de entrada

- **Meteorología (2023-2025):** PVGIS-ERA5 vía `pvlib` (2023) y NASA POWER REST API (2024-2025); variables T2M, RH2M, irradiancia difusa/directa, WS10M; caché `.cache/weather/{year}.parquet` (Holmgren et al., 2018; NASA POWER, 2024).
- **Consumo eléctrico real:** facturación mensual de Electro Oriente S.A. (2023-2025) destilada a perfiles horarios con `tools/dataset/distill_building_loads.py` (NSL residual = E_medido − cooling/COP − DHW/COP; error de balance mensual < 0.1 %).
- **Señales regulatorias/mercado:** intensidad de carbono CI(t) = 0.790 × (1 − 0.15 × GHI(t)/1000); precios TOU Electro Oriente (0.38 punta / 0.26 fuera de punta) (MINAM, 2019; OSINERGMIN, 2024).

### 3.4.4 Pipeline de construcción (10 etapas)

Implementado en `tools/dataset/generate_iquitos_dataset.py` y orquestado por `tools/dataset/orchestrate_citylearn_dataset.py`: (1) descarga meteorológica; (2) selección de módulo PV Sandia (η≥18 %, montaje fijo 5°, IEC 61730); (3) serie solar por edificio (`pvlib.ModelChain`, SAPM); (4) dimensionamiento BESS por balance energético (Hesse et al., 2017; Little, 1961); (5) `Building_X.csv` (12 columnas, 26 304 filas); (6) 185 `charger_X_Y.csv` (`tools/dataset/dimension_ev_chargers.py`, Ley de Little); (7) 17 `Washing_Machine_X.csv`; (8) `weather.csv`/`carbon_intensity.csv`/`pricing.csv`; (9) `schema.json` (`SchemaBuilder`); (10) validación con `CityLearnEnv` (Nweye et al., 2024).

### 3.4.5 Compuertas de validación (gates)

`tools/dataset/check_training_dataset_ready.py`, `tools/dataset/audit_citylearn_csv_integrity.py`, `tools/ops/verify_workflow_integrity.py` y `tools/dataset/audit_der_sizing.py` producen manifiestos en `outputs/dataset_audit/` (`training_dataset_ready_manifest.json`, `csv_integrity_manifest.json`, `der_sizing_audit.json`, `dataset_evaluation.json`). Aceptación: `status=ready`, 0 NaN/Inf, sin cargadores/máquinas huérfanos.

### 3.4.6 Árbol CityLearn retenido: usados vs disponibles (reproducibilidad)

El submódulo `CityLearn/` conserva, además del dataset Iquitos, el **árbol de datos del ecosistema CityLearn v2** embebido en el fork de la tesis. Ese material **no se elimina** (decisión 2026-07-29): sirve de contexto metodológico, integridad de pruebas del paquete y reproducibilidad offline del simulador. El **caso empírico de contraste de hipótesis (Caps. 5)** es exclusivamente `data/campaigns/iquitos_v6_trial14` + capa MADRL v3.

| Recurso en `CityLearn/data/datasets/` | Rol metodológico | Uso en esta tesis |
|---|---|---|
| `citylearn_iquitos_2023_2025/` | Dataset anterior del SEAI (17 edificios, 2023–2025) | **Retirado**; el empírico vigente es `data/campaigns/iquitos_v6_trial14` (fuera de `CityLearn/data/datasets/`) |
| `citylearn_challenge_2020_*` … `2023_*` | Challenges históricos de benchmarking comunitario (Nweye et al., 2023c, 2024) | **Contexto / reproducibilidad**; challenge 2022 (+EV) y demos alimentan tests del submódulo; **sin** tablas Cap. 5 |
| `quebec_neighborhood_*`, `ca_alameda_county_neighborhood`, `tx_travis_county_neighborhood`, `vt_chittenden_county_neighborhood` | Barrios de referencia del paquete CityLearn (climas y mercados distintos al SEAI aislado) | **Inventario reproducible**; contraste cualitativo con Iquitos; **sin** entrenamientos MADRL reportados aquí |
| `baeda_3dem/`, `citylearn_three_phase_electrical_service_demo/` | Suites de prueba del simulador | Integridad del submódulo (no evidencia de hipótesis) |

Detalle de retención e integración: `docs/INTEGRACION_CITYLEARN_THESIS_2026-07-29.md`. **No** se atribuyen KPIs ni pruebas estadísticas a barrios o challenges upstream en ausencia de artefactos en `outputs/`.

## 3.5 Técnicas e instrumentos

### 3.5.1 Técnicas de recolección
Revisión bibliográfica sistemática (50 antecedentes), extracción/preprocesamiento del dataset, y registro de artefactos por intento en `outputs/campaigns/iquitos_factura_v21/`: `attempt.json`, `child.log`, `learning_evidence.json`, `completion.json`, `supervision.json`, `data/trace.csv` y puntos de control.

### 3.5.2 Técnicas de análisis
- KPIs por eje vía `env.evaluate_v2()` de CityLearn v2.
- Comparación inter-algoritmo y selección de un solo ganador (`uc3m/application/evaluation/fresh_analysis.py`, `uc3m/application/evaluation/model_selection.py`; informe único `tools/eval/build_campaign_statistical_report.py`).
- **Pruebas estadísticas no paramétricas por diseño** (α = 0,05; SPEC-015 D-M3-28). Se aplican siempre, sin depender de una prueba de normalidad: con 12 semillas Shapiro–Wilk tiene poca potencia y no puede justificar la elección. Shapiro–Wilk se reporta solo como dato informativo (`normality` en `seed_statistics`). Unidad primaria de contrastación HE: **KPI-gains** orientados, filtrados por escenario objetivo (E1/E2/E3), con emparejamiento por KPI entre algoritmos (Capa A: `problemas_objetivos_hipotesis/`).
  - **Friedman** (principal, datos pareados por KPI) → **Kendall W** (tamaño del efecto) → **Wilcoxon signed-rank** entre pares de algoritmos con corrección de **Holm**.
  - **Wilcoxon signed-rank vs cero** + Holm: impacto frente al baseline (C1).
  - **Kruskal–Wallis** y **Mann–Whitney U** (+ Cliff’s δ, Holm): solo cuando exista independencia real entre grupos; con KPI-gains pareados se reportan únicamente como **análisis exploratorio / sensibilidad**, no como prueba principal de HE.
  - **Protocolo vigente (`fresh_analysis.py`, `FrozenProtocol.for_algorithms`, SPEC-015 D-M3-28):** la unidad de replicación es la semilla (12 de confirmación), alineada por su identificador entre algoritmos. Familias fijadas de antemano para los 3 MADRL, cada una con su corrección de Holm: 3 ómnibus de Friedman (uno por eje), 9 comparaciones post hoc de Wilcoxon pareado (3 pares × 3 ejes), 9 contrastes de una muestra frente a la RBC (3 algoritmos × 3 ejes) y 9 contrastes frente a la referencia sin control `no_storage_reference` (sin despacho de almacenamiento, mismas entradas exógenas, servicios de VE y almacenamiento inicial, traza propia en `frozen_runs.json`). Cada fila declara su referencia (`reference`). Lo anterior de esta lista describe la batería de las corridas retiradas (semilla única, KPI-gains).
  - **Valores p.** El p de Friedman que decide es el de permutación dentro de cada semilla (20 000 permutaciones, semilla 7002); el p asintótico χ² se guarda como información (`p_value_asymptotic`). Wilcoxon usa la distribución exacta; con empates o diferencias nulas, el p exacto condicional por inversión de signos sobre los rangos medios, descartando las diferencias nulas (`p_method = exact_sign_flip`). El p exacto bilateral mínimo con 12 semillas es 2/2¹² ≈ 0,00049.
  - **Tamaños de efecto.** Una sola convención de signo: positivo favorece al primer algoritmo del par (diferencia A − B). Cada fila pareada guarda la biserial de rangos pareada, r = (W⁺ − W⁻)/(W⁺ + W⁻), y la mediana de las diferencias; la dominancia usa ese signo pareado. El δ de Cliff y la W de Kendall son solo descriptivos. En Mann–Whitney la biserial es 2U/(n₁·n₂) − 1.
  - **Intervalos.** IC 95 % bootstrap BCa de la media por semilla (10 000 remuestreos, semilla 7001; percentil si BCa no está definido) junto al intervalo t (`ci95_mean_t`). Con n = 12 ninguno alcanza el 95 % nominal en datos asimétricos: en simulación (1 000 réplicas, `tools/eval/power_coverage_n12.py`), con datos normales la cobertura es 0,92 (percentil), 0,91 (BCa) y 0,95 (t); con lognormales, 0,84, 0,86 y 0,86. Los intervalos se leen como descriptivos.
  - **Potencia (n = 12).** Wilcoxon pareado bilateral exacto, diferencias normales con efecto estandarizado dz (100 000 réplicas, `tools/eval/power_coverage_n12.py`): con dz = 0,8 la potencia es 0,67 a α = 0,05 y 0,28 al umbral de Holm α/9 de una familia de 9; con dz = 1,2, 0,95 y 0,68 (la auditoría estadística obtuvo 0,69 con otra semilla de simulación); con dz = 0,5, 0,31 y 0,08. Un resultado no significativo no demuestra igualdad: solo se detectan con regularidad efectos grandes.
  - **KPI comparables.** 26 KPI de CityLearn v3, entre los oficiales y los añadidos en la capa v3, tienen ganancia comparable frente a la línea base: 12 de flexibilidad, 5 de CO2 y 9 de costo. Los `*_delta` (línea base 0) y las razones frente a la línea base toman la ganancia de sus totales de control y de línea base. La ganancia orientada usa |b| en el denominador, así que es correcta con línea base negativa; con línea base nula no se define.
  - **Ganancia de la factura.** Se calcula sobre la parte controlable (energía más demanda). El cargo fijo, que el control no puede cambiar, queda fuera del denominador y se registra aparte (`fixed_charge`, `gain_basis = controllable_energy_plus_demand`).
  - **Selección.** Antes de ordenar, la compuerta de servicio excluye y registra (`excluded_by_service_gate`) a los candidatos que no la pasan. Se ordena por el hipervolumen del punto de medias por eje (`hypervolume_of_means`, referencia (−1, −1, −1), ganancias recortadas a [−1, 1]), con IC 95 % bootstrap BCa que remuestrea cada eje por separado (10 000 remuestreos, semilla 7001), porque cada eje viene de un escenario distinto y no hay pareo entre escenarios. Desempate: menor error estándar bootstrap y nombre. `superiority_claim` solo es verdadero con base inferencial; si no, el ganador queda «seleccionado para despliegue, sin superioridad estadística». La AHP reproduce los pesos nominales (0,25/0,25/0,15/0,10/0,10/0,15) y rechaza CR ≥ 0,1; TOPSIS desplaza las columnas con valores negativos antes de normalizar. Ambos son solo descriptivos.
- El uso de pruebas no paramétricas y reporte de tamaño de efecto sigue recomendaciones para comparación robusta de algoritmos de aprendizaje por refuerzo (Demšar, 2006; Agarwal et al., 2021; Colas et al., 2019; Patterson et al., 2024).
- **Capas de evidencia (no fusionar):** (A) KPI-gains canónicos por problema/objetivo (`problemas_objetivos_hipotesis/`) — **única contrastación HE**; (B) KPI-gains poolados entre escenarios (`analisis_estadistico_madrl.csv`) — no citar como HE; (C) series episódicas OE-alineadas — complementarias/sensibilidad. Suite materializada también en `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`.

### 3.5.3 Instrumentos (software)
Python 3.9 (`.venv39-citylearn-v3`), PyTorch 2.8.0+cu126, CUDA 12.6, CityLearn v2/v3, backends `external/HARL`, `external/off-policy` y `external/MAAC`; Gymnasium, PettingZoo; MARLlib (referencia) y Optuna (HPO previsto).

## 3.6 Procedimiento experimental

1. **Verificación de contexto:** `scripts/verify_project_context.ps1` (obligatorio antes de editar/entrenar).
2. **Construcción y validación del dataset** (gates anteriores).
3. **Entrenamiento por etapas** con la CLI `python -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml` desde el tutorial `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` en Google Colab (una H100): piloto → cribado `hpo_screen` → HPO → congelado de configuración → confirmación → sensibilidad. Los 3 MADRL entrenan en una sola fase `[[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27); cada intento reserva la RAM y la VRAM de su algoritmo (HAPPO 4/1 GiB, MATD3 10/1 GiB y MAAC 5/4 GiB, piso de RAM de 4 GiB) y, al terminar uno, entra el siguiente pendiente que quepa. Un intento cortado continúa desde su último episodio completo (reanudación exacta, D-M3-14) y cada intento verificado se copia a Drive. El piloto, el cribado y la HPO tienen autorización del propietario (2026-12-03); la confirmación y la sensibilidad exigen una autorización aparte.
4. **Monitoreo:** celdas 7.2 y 7.6 del tutorial (estado de los intentos y uso de RAM, VRAM, GPU y CPU); cada intento deja `attempt.json`, `learning_evidence.json` y `completion.json`.
5. **Líneas base** sin control y RBC (`uc3m/application/evaluation/baselines.py`) sobre el mismo dataset. La evaluación congelada corre las dos referencias en el mismo episodio que la política, con las mismas entradas exógenas, servicios de VE y almacenamiento inicial; sin la referencia sin control se niega (SPEC-015 D-M3-28).
6. **Evaluación congelada** en validación 2024 y prueba 2025 y **evidencia de tesis** (`tools/eval/build_campaign_statistical_report.py`).
7. **Determinación del mejor MADRL:** un solo ganador (D-M3-24) entre los que pasan la compuerta de servicio. Es el `winner` inferencial, con `superiority_claim` verdadero, o, si las pruebas no lo detectan, el de mayor hipervolumen de las medias por eje en validación (`winner_basis = descriptive_hypervolume`). En ese caso queda «seleccionado para despliegue, sin superioridad estadística» (D-M3-28, criterio 2 de SPEC-005). La figura 4 del tutorial lee ese resultado de `model_selection.json`.

| Fase | Actividades | Meses |
|---|---|---|
| Preparatoria | Revisión bibliográfica, diagnóstico, dataset y KPIs | 1-3 |
| Diseño técnico | Arquitectura v3, Dec-POMDP, CTDE, backends, Optuna | 4-8 |
| Evaluación por eje | Entrenamiento E1/E2/E3 × 3 algoritmos, KPIs OE.1/2/3 | 9-18 |
| Determinación y cierre | Comparación, ranking, estadística, redacción | 19-24 |

---

### Estado del capítulo
**Actualización (2026-12-03):** §3.1–3.3, §3.5 y §3.6 alineados con `factura_v21` (HAPPO, MATD3 y MAAC; 14 edificios; diseño 3×3 con 12 semillas de confirmación, D-M3-26). **Veredicto metodológico aplicado (2026-07-29, histórico):** §3.1–3.6 alineados al Resumen (HAPPO, MASAC, MATD3, MAAC; CityLearn; Iquitos; OE.1/OE.2/OE.3) con diseño **cuasiexperimental** factorial 4×3, citas APA en tipología/diseño/datos/estadística, VI = algoritmo MADRL y dos capas inferenciales. Multi-semilla experimental permanece como H2. **§3.4.6** documenta el árbol CityLearn retenido (barrios/challenges/launchers) como reproducibilidad, sin resultados fantasma.
