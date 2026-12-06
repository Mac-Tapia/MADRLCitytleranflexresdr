> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

# Capítulo 3. Metodología

> **Situación vigente (2026-12-05).** No hay campaña vigente y **nada está entrenado**. `factura_v21` (preparada, nunca lanzada) quedó retirada el 2026-12-04. `factura_v22` (SPEC-018), preparada el 2026-12-05 sobre `e13ac711` con `data/campaigns/iquitos_v6_trial15` (15/15 puertas, hash `c427cd73…`) y el perfil `thesis_indicators_v8`, quedó **retirada sin lanzarse** por decisión del propietario del 2026-12-05 (SPEC-016 D-V6-76). La próxima campaña, de nombre aún no fijado, se preparará sobre el dataset `iquitos_v6_trial24`, en construcción (`iquitos_v6_trial23` quedó parcial y se detuvo por la corrección de la composición de la flota, D-V6-95), con el perfil `thesis_indicators_v9`. `configs/experiments/iquitos.yaml` todavía declara `factura_v22`. El sitio tiene 14 edificios y 14 agentes (B01, B06 y B11 salen por tener datos modelados, SPEC-016 D-V6-62). Compiten tres MADRL, HAPPO, MATD3 y MAAC, en un diseño factorial 3×3 (los cuatro MADRL se evaluaron hasta `factura_v20`; MASAC se retiró, SPEC-015 D-M3-26, y queda como trabajo futuro). La campaña nombra un solo ganador (D-M3-24): el `winner` inferencial o, si las pruebas no lo detectan, el de mayor hipervolumen medio en validación (`winner_basis`). El presupuesto, las etapas y las semillas están en `configs/experiments/iquitos.yaml` y `docs/architecture/runbook.md`. §3.4.1-§3.4.4 conservan, marcados como históricos, el dataset y el pipeline retirados. La publicación de v22 se hizo en dos pasos (D-18.13): primero el código corregido y verificado, sin campaña lanzable; después, con trial15 verificado, el `prepare`, el ZIP y Drive de `factura_v22` (2026-12-05), retirada ese mismo día sin lanzarse.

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
- **Variables de control:** dataset (`data/campaigns/iquitos_v6_trial15`, verificado con 15/15 puertas, hash `c427cd73…`), normalizador de observaciones ajustado solo con `train_2023`, semillas (desarrollo 901–903; confirmación 1001–1012; `configs/experiments/iquitos.yaml`), horizonte (8 760 pasos/episodio), función de recompensa (`CityLearnV3MADRLRewardFunction`, pago común `team_mean`; perfil `thesis_indicators_v8` en `factura_v22`, retirada sin lanzarse; el vigente en el código es `thesis_indicators_v9`, SPEC-016 D-V6-97) y hardware. El dataset trial15 citado es el de `factura_v22`; la próxima campaña usará `iquitos_v6_trial24` (en construcción).
- **Métricas primarias:** KPIs energéticos/ambientales/económicos y recompensa MADRL. Accuracy, precision, recall y F1 **no** son métricas centrales de este diseño (control continuo, no clasificación); solo se reportarían como auxiliares si se dicotomizara “mejora vs baseline”.

## 3.3 Unidad de análisis, población y muestra

- **Unidad de análisis:** comunidad inteligente simulada (14 edificios SEAI en la campaña vigente; 17 hasta `factura_v20`) y agentes MADRL cooperativos. La heterogeneidad Dec-POMDP de observación/acción por edificio (\(d_{o_i}=22+5c_i\), \(d_{a_i}=2+n_i^{\mathrm{ch}}\); medida el 2026-12-05 con el código vigente sobre `iquitos_v6_trial15`: \(d_{o_i}\in\{32,37\}\), \(d_{a_i}\in[6,26]\), estado del crítico 506) se detalla en Cap. 2 Tabla 2.A y se operacionaliza en Cap. 4 §4.3.
- **Población:** escenarios simulados con múltiples edificios y DER; series temporales de demanda, precio e intensidad de carbono (2023-2025).
- **Muestreo:** no probabilístico, intencional y técnicamente conveniente, justificado por la disponibilidad del dataset real de Iquitos y la pertinencia técnico-científica de los tres algoritmos evaluados (Hernández-Sampieri & Mendoza, 2018).
- **Tamaño de muestra:** 3 algoritmos MADRL (HAPPO, MATD3 y MAAC) + líneas base (sin control y RBC). Presupuesto declarado para `factura_v22`, retirada sin lanzarse, que sirve de referencia hasta preparar la próxima campaña (`configs/experiments/iquitos.yaml`, episodios de 8 760 pasos; intentos / episodios de entrenamiento, sin contar el calentamiento aleatorio de MATD3): piloto 9 (3 algoritmos × E1 × 3 semillas de desarrollo, D-18.3) / 27; cribado `hpo_screen` 72 (3 algoritmos × 8 configuraciones × E1 × 3 semillas, D-18.3; eran 24 con una semilla) / 504; HPO 81 (los 3 mejores por algoritmo × 3 escenarios × 3 semillas, de una rejilla planificada de 216) / 1 620; confirmación 108 (3 × 3 × 12 semillas, 20 episodios cada uno) / 2 160; sensibilidad 54 / 1 080. La unidad de replicación es la semilla: un entrenamiento independiente por semilla; los episodios, horas, edificios o KPI **no** son réplicas. El diseño 4×3 con semilla única de las corridas anteriores está retirado.

## 3.4 Datos utilizados — Dataset `iquitos_v6_trial15`

> **Estado (2026-12-05).** El dataset de `factura_v22` (retirada sin lanzarse) es `data/campaigns/iquitos_v6_trial15`; la próxima campaña usará `iquitos_v6_trial24`, construido el 2026-12-05 (hash `03012dfa…`, 21/21 compuertas). trial15 se construyó con `tools/dataset/build_fresh_campaign_dataset.py`. Su primera construcción quedó superada (`dataset_verified=false`); la reconstrucción vigente pasa las 15 puertas (`dataset_acceptance.json`, 2026-12-04 23:55 UTC; hash `c427cd73744ffed6a50aa191e5f485ef76352ad2b447ed970dd805876625e87f`; 1 512 balances sin fallos y 504 metas mensuales medidas, ninguna modelada) e incluye: límites de la envolvente 5R1C con fuente, 1,0-9,0 W/m²K (D-18.7; SPEC-016 D-V6-65, derivados de EM.110, NBR 15220-3 y ASHRAE 90.1-2022 addendum bf); V2G con exportación en los 14 edificios, con camionetas bidireccionales añadidas a B05 (+1), B13 (+3) y B15 (+4) como supuesto de diseño (D-18.4, D-18.5; D-V6-63); exportación pagada con el componente de generación, 0,3335 S/kWh (D-18.9; D-V6-69); y referencia sin control con la carga de VE sin gestión (D-18.10; D-V6-70). Tiene 150 tomas, 139 VE, FV de 15 332,3 kWp y BESS de 82 414,2 kWh / 40 208,1 kW en el distrito (Tabla 3.0, leídas de `splits/train_2023/schema.json`); sus dimensiones Dec-POMDP están en la Tabla 2.A. La intensidad de carbono es constante, 0,6669 kgCO₂/kWh, cálculo propio (IPCC 2006, eficiencia supuesta 0,40; D-V6-67). El dataset anterior `iquitos_v6_trial14` (140 tomas, 131 VE, BESS 19 031,1 kWh, PV 4 768,3 kWp) no tiene exportación. **Histórico:** las tablas de §3.4.1 y §3.4.2 y el pipeline de §3.4.4 describen la versión de 17 edificios con lavadoras, retirada.

Decisiones del propietario del 2026-12-04 que fijan el diseño de trial15:

- **FV dimensionada por el techo (SPEC-016 D-V6-73).** En los 14 edificios los módulos ocupan `Area_Techada_m2` × 0,63, con el perfil horario de pvlib `ModelChain` (SAPM). Superado el 2026-12-04 (D-V6-73): la cota FV ≤ carga anual de D-V6-9, que ahora solo rige para los datasets v5. El excedente carga el BESS o se exporta a la red pública y se liquida con la tarifa de exportación (D-V6-69); no se recorta. El LP de MicroGrids se resuelve bajo la misma cota de techo y queda solo como auditoría (`der_sizing_microgrids.json`). **Limitación declarada:** 12 de los 14 edificios superan el tope de 200 kW del proyecto de Reglamento de Generación Distribuida (RM 439-2024-MINEM/DM, prepublicado el 25-11-2024 y no aprobado; el tope se conoce por fuentes secundarias citadas en SPEC-016).
- **Exportación (D-18.9; D-V6-69).** Se paga con el componente de generación, 0,3335 S/kWh (Osinergmin, Res. 070-2026-OS/CD), nunca al precio de compra. El V2G con exportación en los 14 edificios es un supuesto de diseño sin base legal vigente.
- **BESS (D-V6-30, D-V6-66).** La regla de doble función de D-V6-30 se mantiene sobre la nueva FV; da unos 82 MWh de BESS en el distrito, una consecuencia que el propietario aceptó (D-V6-73). La acción del BESS usa los niveles −1/−0,25/0/0,25/1 de su potencia nominal (D-V6-66).
- **Cola de VE (D-V6-72).** Cada vehículo pasa al menos una hora fuera entre dos sesiones, en cualquier enchufe del edificio; en trial14 la cola lo omitía en B09, B12 y B17.
- **Envolvente y apertura solar (D-V6-65, P-V6-26; D-18.12).** La envolvente 5R1C se acota en 1,0-9,0 W/m²K y la apertura solar efectiva en 0,32, ambas con fuente; los edificios que calibran en una cota se declaran uno a uno en `tools/dataset/thermal_bound_decisions.yaml`. La puerta de 8 °C de temperatura interior no se relaja.
- **Renumeración (D-V6-74).** trial15 nombra los edificios Building_0 … Building_13 en el orden del inventario y conserva `original_id` y el mapa `audit/building_id_map.json` (Tabla 3.0).

**Tabla 3.0 — Edificios y equipos de `iquitos_v6_trial15` (D-V6-74).** Cifras leídas el 2026-12-05 de `splits/train_2023/schema.json` (hash del dataset `c427cd73…`). VE por clase: moto / mototaxi / camioneta (las camionetas son bidireccionales, D-V6-63).

| Índice trial15 | ID original | Edificio | Tomas | VE (moto/mototaxi/camioneta) | FV (kWp) | BESS (kWh / kW) |
|---|---|---|---:|---:|---:|---:|
| Building_0 | B02 | Munic. San Juan Bautista | 6 | 5 (2/2/1) | 973,6 | 5 844,3 / 2 851,3 |
| Building_1 | B03 | Aeropuerto Internacional | 24 | 32 (13/13/6) | 730,0 | 3 273,6 / 1 597,1 |
| Building_2 | B04 | Hipermercados Tottus | 14 | 14 (6/3/5) | 304,0 | 270,6 / 132,0 |
| Building_3 | B05 | Hotel Plaza S.A. | 4 | 2 (1/0/1) | 138,9 | 148,5 / 72,5 |
| Building_4 | B07 | UNAP Biología | 8 | 7 (5/1/1) | 986,2 | 5 431,8 / 2 650,1 |
| Building_5 | B08 | PNP Escuela Técnica | 10 | 7 (1/1/5) | 2 555,5 | 15 562,8 / 7 592,8 |
| Building_6 | B09 | GORE Loreto COER | 6 | 4 (1/0/3) | 545,1 | 3 270,3 / 1 595,5 |
| Building_7 | B10 | Gobierno Regional Loreto | 14 | 15 (6/3/6) | 1 739,5 | 8 903,4 / 4 343,8 |
| Building_8 | B12 | EsSalud | 6 | 5 (1/0/4) | 2 214,6 | 10 197,0 / 4 974,9 |
| Building_9 | B13 | UNAP Cs. Económicas | 8 | 7 (3/1/3) | 331,1 | 1 890,9 / 922,5 |
| Building_10 | B14 | Autoridad Portuaria | 12 | 9 (1/1/7) | 2 161,4 | 13 325,4 / 6 501,2 |
| Building_11 | B15 | DREL Colegio Nacional | 12 | 10 (5/1/4) | 1 203,6 | 7 227,0 / 3 525,9 |
| Building_12 | B16 | SIMA Iquitos | 14 | 12 (1/1/10) | 1 252,7 | 6 326,1 / 3 086,4 |
| Building_13 | B17 | Asoc. Civil Selva Amazónica | 12 | 10 (1/1/8) | 196,0 | 742,5 / 362,2 |
| **Distrito** | | | **150** | **139** | **15 332,3** | **82 414,2 / 40 208,1** |

El dataset se construye **íntegramente desde datos primarios** (no se adoptan datasets pre-existentes de CityLearn v2) por las condiciones del SEAI: red aislada, generación térmica dominante, clima ecuatorial sin calefacción y facturas medidas de cada edificio.

### 3.4.1 Resumen del dataset (versión retirada de 17 edificios, histórico)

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

### 3.4.2 Los 17 edificios (dimensionamiento DER; versión retirada, histórico: B01, B06 y B11 salieron del sitio, D-V6-62)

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

### 3.4.3 Fuentes de datos de entrada (versión retirada; en trial15 la intensidad de carbono es constante, D-V6-67, y el costo sale de la factura medida, D-V6-8)

- **Meteorología (2023-2025):** PVGIS-ERA5 vía `pvlib` (2023) y NASA POWER REST API (2024-2025); variables T2M, RH2M, irradiancia difusa/directa, WS10M; caché `.cache/weather/{year}.parquet` (Holmgren et al., 2018; NASA POWER, 2024).
- **Consumo eléctrico real:** facturación mensual de Electro Oriente S.A. (2023-2025) destilada a perfiles horarios con `tools/dataset/distill_building_loads.py` (NSL residual = E_medido − cooling/COP − DHW/COP; error de balance mensual < 0.1 %).
- **Señales regulatorias/mercado:** intensidad de carbono CI(t) = 0.790 × (1 − 0.15 × GHI(t)/1000); precios TOU Electro Oriente (0.38 punta / 0.26 fuera de punta) (MINAM, 2019; OSINERGMIN, 2024).

### 3.4.4 Pipeline de construcción (10 etapas)

Implementado en `tools/dataset/generate_iquitos_dataset.py` y orquestado por `tools/dataset/orchestrate_citylearn_dataset.py`: (1) descarga meteorológica; (2) selección de módulo PV Sandia (η≥18 %, montaje fijo 5°, IEC 61730); (3) serie solar por edificio (`pvlib.ModelChain`, SAPM); (4) dimensionamiento BESS por balance energético (Hesse et al., 2017; Little, 1961); (5) `Building_X.csv` (12 columnas, 26 304 filas); (6) 185 `charger_X_Y.csv` (`tools/dataset/dimension_ev_chargers.py`, Ley de Little); (7) 17 `Washing_Machine_X.csv`; (8) `weather.csv`/`carbon_intensity.csv`/`pricing.csv`; (9) `schema.json` (`SchemaBuilder`); (10) validación con `CityLearnEnv` (Nweye et al., 2024).

### 3.4.5 Compuertas de validación (gates)

`tools/dataset/check_training_dataset_ready.py`, `tools/dataset/audit_citylearn_csv_integrity.py`, `tools/ops/verify_workflow_integrity.py` y `tools/dataset/audit_der_sizing.py` producen manifiestos en `outputs/dataset_audit/` (`training_dataset_ready_manifest.json`, `csv_integrity_manifest.json`, `der_sizing_audit.json`, `dataset_evaluation.json`). Aceptación: `status=ready`, 0 NaN/Inf, sin cargadores/máquinas huérfanos.

### 3.4.6 Árbol CityLearn retenido: usados vs disponibles (reproducibilidad)

El submódulo `CityLearn/` conserva, además del dataset Iquitos, el **árbol de datos del ecosistema CityLearn v2** embebido en el fork de la tesis. Ese material **no se elimina** (decisión 2026-07-29): sirve de contexto metodológico, integridad de pruebas del paquete y reproducibilidad offline del simulador. El **caso empírico de contraste de hipótesis (Caps. 5)** es exclusivamente el dataset de la campaña (`data/campaigns/iquitos_v6_trial15` cuando se verifique) + capa MADRL v3.

| Recurso en `CityLearn/data/datasets/` | Rol metodológico | Uso en esta tesis |
|---|---|---|
| `citylearn_iquitos_2023_2025/` | Dataset anterior del SEAI (17 edificios, 2023–2025) | **Retirado**; el empírico es `data/campaigns/iquitos_v6_trial15` (verificado, fuera de `CityLearn/data/datasets/`) |
| `citylearn_challenge_2020_*` … `2023_*` | Challenges históricos de benchmarking comunitario (Nweye et al., 2023c, 2024) | **Contexto / reproducibilidad**; challenge 2022 (+EV) y demos alimentan tests del submódulo; **sin** tablas Cap. 5 |
| `quebec_neighborhood_*`, `ca_alameda_county_neighborhood`, `tx_travis_county_neighborhood`, `vt_chittenden_county_neighborhood` | Barrios de referencia del paquete CityLearn (climas y mercados distintos al SEAI aislado) | **Inventario reproducible**; contraste cualitativo con Iquitos; **sin** entrenamientos MADRL reportados aquí |
| `baeda_3dem/`, `citylearn_three_phase_electrical_service_demo/` | Suites de prueba del simulador | Integridad del submódulo (no evidencia de hipótesis) |

Detalle de retención e integración: `docs/INTEGRACION_CITYLEARN_THESIS_2026-07-29.md`. **No** se atribuyen KPIs ni pruebas estadísticas a barrios o challenges upstream en ausencia de artefactos en `outputs/`.

### 3.4.7 Capa de vehículos eléctricos del próximo dataset (piloto; SPEC-016, decisiones del 2026-12-05)

> Estado: las reglas del dataset están implementadas y probadas. La cola en línea (D-V6-90 a D-V6-93, D-V6-96) y el KPI y el término de recompensa de CO₂ directo (D-V6-97) están implementados en el fork `e76fcbd1` y probados sin entrenamiento. El dataset trial24 está construido (hash `03012dfa…`, 21/21 compuertas); las cifras de esta sección son las suyas. La tabla de decisión → código → GitHub → prueba está en SPEC-016, «Nueva construcción del dataset».

**Por qué un piloto.** Iquitos no tiene vehículos eléctricos en los estacionamientos del inventario. Su parque es de vehículos menores: el 91 % según el Plan de Desarrollo Urbano Sostenible de Iquitos 2011-2021 (Municipalidad Provincial de Maynas, 2011, Tomo I, p. 104; también citado por Magallanes Reyes, 2014, p. 5); en el inventario de CONAM (2006, tabla 6), 29 342 motos y 12 780 mototaxis de 46 537 vehículos terrestres. Por eso la capa de VE es un piloto con dos factores declarados: la penetración (PE), que dice cuántos vehículos estacionados son eléctricos, y los puntos de carga (PC), que dicen cuánta infraestructura se admite.

**Penetración (D-V6-94).** La PE de cada clase es igual en todos los edificios. Solo la de la camioneta se cita de una meta pública (NDC, medida ECM30); la de moto y mototaxi es un supuesto del propietario, porque no existe meta pública para la categoría L.
- **Camioneta (vehículo liviano), 5 %.** La medida ECM30 de la NDC del Perú espera 171 359 vehículos livianos y 6 707 ómnibus eléctricos a 2030 (MINAM, catálogo de medidas de mitigación, cifras confirmadas por el OFICIO N.° 00383-2023-MINAM/DM; sector líder MINEM). MINEM/GIZ (2023) la expresa como el 5 % del parque automotor.
- **Moto y mototaxi, 1 % (supuesto del propietario).** Ninguna norma ni plan peruano fija meta para la categoría L: ni la NDC, ni el D.S. 022-2020-EM, ni el D.S. 036-2023-EM, ni la RM 571-2025-MTC. El 1 % extrapola el escenario tendencial nacional a 2030 de Robinson et al. (2022), preparado para el Banco Mundial y Osinergmin. Ese escenario se calcula sobre livianos, buses y camiones, no sobre motos ni mototaxis, así que el valor es un supuesto declarado y no una cifra citada para la categoría L.
- **El uso del edificio no cambia la PE.** El propietario descartó los escalones por uso que tenía D-V6-85.

**Composición (D-V6-95).** Los VE de cada edificio se reparten con las cuotas del parque terrestre de Iquitos calculadas con la tabla 6 de CONAM (2006, p. 16): de los 47 107 «vehículos» del documento, 570 son embarcaciones fluviales (171 motonaves y 399 embarcaciones mayores); los 46 537 terrestres son 29 342 motos (0,6305), 12 780 mototaxis (0,2746) y 4 415 vehículos mayores (autos, camionetas, camiones, combis, ómnibus), contados como camionetas (0,0949). El documento es incoherente consigo mismo (su texto da 46 125 terrestres e imprime 62,29 % y 27,37 % sobre el total con embarcaciones), así que se usan los conteos terrestres de su tabla y la discrepancia queda declarada; una versión anterior contaba las embarcaciones como camionetas (auditoría del 2026-12-05). Las mismas cifras de motos y mototaxis están en el PDUS de Iquitos 2011-2021 (Municipalidad Provincial de Maynas, 2011, Tomo I, cuadro 58, p. 104). Este reparto sustituye al 80/20 por tipo predominante (D-V6-26). El tipo predominante del inventario conserva solo dos usos: la clase de plaza (moto o auto, RNE A.010) y la clase del VE mínimo.

**Vehículos (D-V6-83).** VE de la clase *c* = plazas × 0,85 × cuota_c × PE_c, con el total redondeado una vez y repartido por mayor resto.
- **Plazas:** área de estacionamiento del inventario ÷ el menor área de plaza A.010 de su clase.
- **Ocupación 0,85:** capacidad práctica de un estacionamiento (Shoup, 2005); Portland Bureau of Transportation (2018, pp. 18 y 40) y DDOT (2008) aplican el 85 % en hora punta como meta de buena práctica.
- **Camionetas añadidas:** D-V6-63 añade las camionetas bidireccionales de los edificios que no tienen ninguna.
- **Mínimo:** todo edificio tiene al menos 1 VE y 2 tomas (D-V6-89).

**Llegadas y SOC (D-V6-84, D-V6-86).**
- **Llegadas diarias:** el número de VE de cada clase es la media de llegadas diarias. Cada día abierto llega min(Poisson(media), reserva) vehículos, donde la reserva es el cuantil 99,9 % de la Poisson.
- **Horario:** sigue el horario propio de cada edificio (D-V6-76).
- **Conexión:** cada VE trae su SOC del último viaje y se conecta solo si está bajo su umbral de inicio de carga, sorteado de la distribución medida por Franke y Krems (2013), con una reserva de SOC de 0,10.

**Tomas instaladas (D-V6-87, D-V6-88).** Un cargador carga varios VE al día por turnos, según el SOC de cada uno.
- **Fórmula por clase:** tomas = ⌈energía diaria por SOC ÷ (potencia de la clase × horas abiertas × FC)⌉, expresadas en equipos modo 3 de dos tomas (IEC 61851-1; D-V6-82, D-V6-38).
- **Potencias:** moto 0,6 kW, mototaxi 3,52 kW y camioneta 7,04 kW. Las fija el vehículo, no el equipo.
- **FC:** es el factor de demanda del D.S. 036-2023-EM art. 13.3.1, iterado a punto fijo; vale 1,00 en los 14 edificios porque la potencia instalada no supera 100 kW.
- **Tope:** las tomas no superan el PC (D-V6-85; EPBD 2024 art. 14(1): 1 punto por cada 2 plazas en oficinas, 1 por cada 5 en el resto).
- **Día de diseño:** el percentil 95 de conexiones simultáneas se informa, pero no dimensiona.
- **Espera:** los VE que no encuentran toma esperan en la cola.

**Tabla 3.4.7 — Flota de VE y tomas por edificio del dataset `iquitos_v6_trial24` (hash `03012dfa…`, 21/21 compuertas; `audit/ev_fleet_v6.json`).** VE por clase = VE planificados por día abierto (plazas × 0,85 × Σ cuota × PE, D-V6-83/94/95, más la camioneta bidireccional de D-V6-63 en los edificios que no tenían ninguna). Grupo = vehículos distintos que rotan por el edificio en los tres años (D-V6-86). Las sesiones sin atender son la estimación del constructor (cola FIFO a potencia nominal, sin control) sobre 2023–2025; en el entrenamiento la cola corre en línea en CityLearn y la decide el MADRL (D-V6-90). Totales antes de D-V6-63: 19 motos, 4 mototaxis y 10 camionetas; D-V6-63 añade 6 camionetas.

| Edificio | VE moto / mototaxi / camioneta | Grupo moto / mototaxi / camioneta | Tomas (equipos de dos tomas) | PC permitido | Sesiones sin atender |
|---|---:|---:|---:|---:|---:|
| Building_0 (B02) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 54 | 0,0 % |
| Building_1 (B03) | 4 / 1 / 3 | 11 / 5 / 10 | 6 (3) | 133 | 2,0 % |
| Building_2 (B04) | 2 / 1 / 1 | 8 / 5 / 5 | 6 (3) | 60 | 2,1 % |
| Building_3 (B05) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 4 | 0,2 % |
| Building_4 (B07) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 30 | 0,1 % |
| Building_5 (B08) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 31 | 0,0 % |
| Building_6 (B09) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 39 | 0,3 % |
| Building_7 (B10) | 2 / 1 / 1 | 8 / 5 / 5 | 6 (3) | 151 | 3,3 % |
| Building_8 (B12) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 20 | 0,1 % |
| Building_9 (B13) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 18 | 0,3 % |
| Building_10 (B14) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 39 | 0,1 % |
| Building_11 (B15) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 24 | 0,0 % |
| Building_12 (B16) | 1 / 1 / 1 | 5 / 5 / 5 | 6 (3) | 52 | 0,9 % |
| Building_13 (B17) | 1 / 0 / 1 | 5 / 0 / 5 | 4 (2) | 41 | 0,0 % |
| **Distrito** | **19 / 4 / 16** | **82 / 20 / 75** | **64 (32)** | | **1,2 %** (449 de 37 312) |

**Lo que decide el MADRL (D-V6-90 a D-V6-93, D-V6-96; implementado en el fork `e76fcbd1`, probado sin entrenamiento).**
- **Asignación:** el dataset no fija qué VE ocupa cada toma. CityLearn v3 lleva una cola en línea por clase con la tabla de llegadas de cada edificio.
- **Decisión del agente:** cada agente decide cuánto carga cada toma y, en las tomas bidireccionales, cuándo descargar. La camioneta libera la toma cuando ya alcanzó el SOC requerido y el agente no la descarga, así que la toma bidireccional opera solo cuando se requiere.
- **Servicio:** el número de VE atendidos es un resultado del control y se mide con los KPI de servicio.
- **Observación:** los agentes ven los VE en espera y la energía pendiente por clase.

**CO₂ directo (D-V6-97).** El eje CO₂ suma dos partes:
- **Reducción indirecta:** las emisiones de la red, el KPI vigente.
- **Reducción directa:** el CO₂ de escape que evita cada VE frente al vehículo de combustión de su clase:

$$E^{\mathrm{dir}}=\sum_c \frac{E^{\mathrm{VE}}_c}{\eta_c}\,f_c,$$

donde $E^{\mathrm{VE}}_c$ es la energía de los viajes que la batería de los VE de la clase cubrió (por encima de su piso 1 − DoD), $\eta_c$ su consumo (kWh/km) y $f_c$ el CO₂ de escape (kg/km). Es la sustitución del vehículo de combustión interna por el VE en los km que este recorre (propietario, 2026-12-05): la energía cargada, los ciclos V2G y un viaje no cubierto no cuentan.
- **Combustible:** gasolina 2,1602 y diésel 2,6426 kg CO₂/L, del RAGEI 2019 Combustión Móvil (MTC/MINAM), que usa los valores por defecto del IPCC 2006 porque el Perú aún no tiene factores propios.
- **Moto, 0,0481 kg/km:** UPME (2026), mediana de unos 170 km/gal para 101-125 cc.
- **Mototaxi, 0,0831 kg/km:** Rodríguez-Perez y Estrada-Ramírez (2024), 26 km/L. Es evidencia débil, declarada: no hay dato oficial ni del fabricante, y otro pasaje del mismo artículo da una cifra incoherente con esta (26 km con 9 litros).
- **Camioneta, 0,249 kg/km:** Toyota (2025), Hilux 2.4 D, WLTP 241-257 g/km.
- **KPI nuevos:** `ev_co2_avoided_direct` y `co2_net_direct_indirect`. Se añaden al catálogo, fuera de los 26 comparables, que no cambian (12/5/9).
- **Recompensa:** el eje CO₂ se divide en dos mitades, indirecta (red: `carbon_net` 0,25 y `carbon_ci_import` 0,25) y directa (`carbon_ev_direct` 0,5), normalizadas por su magnitud sin control. Los pesos E1/E2/E3 entre ejes no cambian (perfil `thesis_indicators_v9`).
- **Límite:** no se encontró un factor de emisión publicado para el sistema aislado de Iquitos. El 0,6669 kg CO₂/kWh de la parte indirecta (D-V6-67) es un cálculo propio, no un factor publicado: diésel del IPCC 2006 (74 100 kg CO₂/TJ) con una eficiencia de generación supuesta de 0,40 (`configs/dataset/grid_emissions.yaml`).

## 3.5 Técnicas e instrumentos

### 3.5.1 Técnicas de recolección
Revisión bibliográfica sistemática (50 antecedentes), extracción/preprocesamiento del dataset, y registro de artefactos por intento en la raíz de la campaña (`outputs/campaigns/<storage_alias>/`): `attempt.json`, `child.log`, `learning_evidence.json`, `completion.json`, `supervision.json`, `data/trace.csv` y puntos de control. En las evaluaciones congeladas de `confirm` y `sensitivity` se guarda además la traza por paso de cada candidato (3 MADRL, RBC y referencia sin control): SOC del BESS, potencia, SOC y clase por toma de VE, cargas, FV, aire acondicionado, temperatura interior, consigna, ocupación, bloque de punta, precio, acción pedida, enviada y aplicada, y recompensa por término (`step_trace_<candidato>.npz` con su `.schema.json` y sha256 en `evaluation_manifest.json`; D-18.6, `evaluation.step_trace_stages`).

### 3.5.2 Técnicas de análisis
- KPIs por eje vía `env.evaluate_v2()` de CityLearn v2.
- Comparación inter-algoritmo y selección de un solo ganador (`uc3m/application/evaluation/fresh_analysis.py`, `uc3m/application/evaluation/model_selection.py`; informe único `tools/eval/build_campaign_statistical_report.py`).
- **Pruebas estadísticas no paramétricas por diseño** (α = 0,05; SPEC-015 D-M3-28). Se aplican siempre, sin depender de una prueba de normalidad: con 12 semillas Shapiro–Wilk tiene poca potencia y no puede justificar la elección. Shapiro–Wilk se reporta solo como dato informativo (`normality` en `seed_statistics`). Unidad primaria de contrastación HE: **KPI-gains** orientados, filtrados por escenario objetivo (E1/E2/E3), con emparejamiento por KPI entre algoritmos (Capa A: `problemas_objetivos_hipotesis/`).
  - **Friedman** (principal, datos pareados por KPI) → **Kendall W** (tamaño del efecto) → **Wilcoxon signed-rank** entre pares de algoritmos con corrección de **Holm**.
  - **Wilcoxon signed-rank vs cero** + Holm: impacto frente al baseline (C1).
  - **Kruskal–Wallis** y **Mann–Whitney U** (+ Cliff’s δ, Holm): solo cuando exista independencia real entre grupos; con KPI-gains pareados se reportan únicamente como **análisis exploratorio / sensibilidad**, no como prueba principal de HE.
  - **Protocolo vigente (`fresh_analysis.py`, `FrozenProtocol.for_algorithms`, SPEC-015 D-M3-28):** la unidad de replicación es la semilla (12 de confirmación), alineada por su identificador entre algoritmos. Familias fijadas de antemano para los 3 MADRL, cada una con su corrección de Holm: 3 ómnibus de Friedman (uno por eje), 9 comparaciones post hoc de Wilcoxon pareado (3 pares × 3 ejes), 9 contrastes de una muestra frente a la RBC (3 algoritmos × 3 ejes) y 9 contrastes frente a la referencia sin control `no_storage_reference` (sin despacho de almacenamiento, mismas entradas exógenas, servicios de VE y almacenamiento inicial, traza propia en `frozen_runs.json`). Cada fila declara su referencia (`reference`). Lo anterior de esta lista describe la batería de las corridas retiradas (semilla única, KPI-gains).
  - **Valores p.** El p de Friedman que decide es el de permutación dentro de cada semilla (20 000 permutaciones, semilla 7002); el p asintótico χ² se guarda como información (`p_value_asymptotic`). Wilcoxon usa la distribución exacta; con empates o diferencias nulas, el p exacto condicional por inversión de signos sobre los rangos medios, descartando las diferencias nulas (`p_method = exact_sign_flip`). El p exacto bilateral mínimo con 12 semillas es 2/2¹² ≈ 0,00049.
  - **Tamaños de efecto.** Una sola convención de signo: positivo favorece al primer algoritmo del par (diferencia A − B). Cada fila pareada guarda la biserial de rangos pareada, r = (W⁺ − W⁻)/(W⁺ + W⁻) (Kerby, 2014), y la mediana de las diferencias; la dominancia usa ese signo pareado. El δ de Cliff y la W de Kendall son solo descriptivos. En Mann–Whitney la biserial es 2U/(n₁·n₂) − 1.
  - **Intervalos.** IC 95 % bootstrap BCa (Efron, 1987) de la media por semilla (10 000 remuestreos, semilla 7001; percentil si BCa no está definido) junto al intervalo t (`ci95_mean_t`). Con n = 12 ninguno alcanza el 95 % nominal en datos asimétricos: en simulación (1 000 réplicas, `tools/eval/power_coverage_n12.py`), con datos normales la cobertura es 0,92 (percentil), 0,91 (BCa) y 0,95 (t); con lognormales, 0,84, 0,86 y 0,86. Los intervalos se leen como descriptivos.
  - **Potencia (n = 12).** Wilcoxon pareado bilateral exacto, diferencias normales con efecto estandarizado dz (100 000 réplicas, `tools/eval/power_coverage_n12.py`): con dz = 0,8 la potencia es 0,67 a α = 0,05 y 0,28 al umbral de Holm α/9 de una familia de 9; con dz = 1,2, 0,95 y 0,68 (la auditoría estadística obtuvo 0,69 con otra semilla de simulación); con dz = 0,5, 0,31 y 0,08. Un resultado no significativo no demuestra igualdad: solo se detectan con regularidad efectos grandes.
  - **KPI comparables.** 26 KPI de CityLearn v3, entre los oficiales y los añadidos en la capa v3, tienen ganancia comparable frente a la línea base: 12 de flexibilidad, 5 de CO2 y 9 de costo. Los `*_delta` (línea base 0) y las razones frente a la línea base toman la ganancia de sus totales de control y de línea base. La ganancia orientada usa |b| en el denominador, así que es correcta con línea base negativa; con línea base nula no se define.
  - **Ganancia de la factura.** Se calcula sobre la parte controlable (energía más demanda). El cargo fijo, que el control no puede cambiar, queda fuera del denominador y se registra aparte (`fixed_charge`, `gain_basis = controllable_energy_plus_demand`).
  - **Selección.** Antes de ordenar, la compuerta de servicio excluye y registra (`excluded_by_service_gate`) a los candidatos que no la pasan. Se ordena por el hipervolumen del punto de medias por eje (`hypervolume_of_means`, referencia (−1, −1, −1), ganancias recortadas a [−1, 1]), con IC 95 % bootstrap BCa que remuestrea cada eje por separado (10 000 remuestreos, semilla 7001), porque cada eje viene de un escenario distinto y no hay pareo entre escenarios. Desempate: menor error estándar bootstrap y nombre. `superiority_claim` solo es verdadero con base inferencial; si no, el ganador queda «seleccionado para despliegue, sin superioridad estadística». La AHP reproduce los pesos nominales (0,25/0,25/0,15/0,10/0,10/0,15) y rechaza CR ≥ 0,1; TOPSIS desplaza las columnas con valores negativos antes de normalizar. Ambos son solo descriptivos.
- **Fundamento de la batería (lo que implementa SPEC-015 D-M3-28 en `uc3m/application/evaluation/fresh_analysis.py`).** Cada componente se apoya en su fuente propia; ninguna fuente respalda la batería completa:
  - *Descriptivos por semilla:* media, mediana, desviación y media intercuartílica (IQM), que es robusta a semillas atípicas (Agarwal et al., 2021, citado **solo** para el IQM). El IQM solo se informa: no elige a nadie. Si las pruebas no detectan un ganador inferencial (Friedman con Holm, post hoc significativo y dominancia en los tres ejes), el seleccionado para despliegue es el de mayor hipervolumen de las medias por eje en validación, con desempate por menor error estándar *bootstrap* y luego por identificador (`winner_basis = descriptive_hypervolume`, `uc3m/application/evaluation/model_selection.py`, SPEC-015 D-M3-24 y D-M3-28), y no se presenta como superior.
  - *Intervalos:* bootstrap BCa sobre semillas completas (Efron, 1987), 10 000 remuestreos, semilla 7001, junto al intervalo t.
  - *Ómnibus:* Friedman por bloques de semilla con p por permutación dentro de cada semilla; comparación de varios algoritmos sobre los mismos bloques con pruebas no paramétricas y corrección por comparaciones múltiples (Demšar, 2006).
  - *Post hoc y efecto:* Wilcoxon pareado con p exacto y biserial de rangos pareada, r = (W⁺ − W⁻)/(W⁺ + W⁻) (fórmula de la diferencia simple, Kerby, 2014).
  - *Multiplicidad:* Holm (1979) dentro de cada familia fijada de antemano.
  - *Potencia con n = 12:* el número de semillas limita la potencia y solo se detectan con regularidad efectos grandes; el análisis de potencia por número de semillas sigue a Colas et al. (2018), y las cifras propias están arriba.
  - *Diseño y reporte:* Patterson et al. (2024) y Gorsane et al. (2022) para el diseño empírico en RL y en MARL cooperativo (semillas como réplicas independientes, intervalos y protocolo declarado).
- **Ajuste de hiperparámetros por *successive halving* (SPEC-015 D-M3-12, D-M3-17; D-18.3).** Un peldaño de baja fidelidad seguido de la etapa completa (Jamieson & Talwalkar, 2016; Li et al., 2018, Hyperband, con η = 3): `hpo_screen` entrena las 8 configuraciones de cada algoritmo durante ⌈R/η⌉ = 7 episodios en E1 con las **3 semillas de desarrollo** (72 intentos), y `hpo` promueve las ⌈8/3⌉ = 3 mejores de cada algoritmo, evaluadas en `validation_2024`, a R = 20 episodios con los 3 escenarios y las 3 semillas. Con 3 semillas en el cribado la ordenación no depende de una sola corrida, de acuerdo con la sensibilidad de RL a la semilla y a los hiperparámetros (Eimer et al., 2023). La rejilla (tasa de aprendizaje, `hidden_dimension` 128/256 y γ 0,99/0,999) está en `configs/algorithms/native.yaml` (D-M3-24(9)).
- **Compuerta robusta del piloto (SPEC-015 D-M3-24(6), enmendada el 2026-12-04; D-M3-36; D-18.3).** Antes de `hpo_screen` y `hpo`, cada algoritmo debe cumplir dos condiciones sobre los intentos de confianza del piloto (E1 × 3 semillas): (a) *tendencia*: con el calentamiento y las evaluaciones internas excluidos, la mejora entre el primer y el último episodio de entrenamiento supera t·σ en la mayoría de las unidades y t·σ/√n en la media, con σ la desviación combinada entre semillas de las diferencias entre episodios consecutivos, (T−1)(n−1) grados de libertad y t el cuantil unilateral de Student al 95 %; ambos umbrales tienen un mínimo del 1 % de |recompensa sin control|, valor de diseño declarado; (b) *control*: la evaluación determinista del punto de control final de cada unidad supera a la referencia sin control con el mismo *split*, escenario, semilla, horizonte y normalizador, y la media la supera en un 1 % de |referencia media|. Si falta la fase, la referencia o la evaluación, falla cerrada. El resultado se guarda en `stages/pilot_learning_gate.json`, ligado a la campaña y a los sha256 de los intentos; la CLI sale con 3 si no está superada.
- **Capas de evidencia (no fusionar):** (A) KPI-gains canónicos por problema/objetivo (`problemas_objetivos_hipotesis/`) — **única contrastación HE**; (B) KPI-gains poolados entre escenarios (`analisis_estadistico_madrl.csv`) — no citar como HE; (C) series episódicas OE-alineadas — complementarias/sensibilidad. Suite materializada también en `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`.

### 3.5.3 Instrumentos (software)
Python 3.9 (`.venv39-citylearn-v3`), PyTorch 2.8.0+cu126, CUDA 12.6, CityLearn v2/v3, backends `external/HARL`, `external/off-policy` y `external/MAAC`; Gymnasium, PettingZoo; MARLlib (referencia) y Optuna (HPO previsto).

## 3.6 Procedimiento experimental

1. **Verificación de contexto:** `scripts/verify_project_context.ps1` (obligatorio antes de editar/entrenar).
2. **Construcción y validación del dataset** (gates anteriores).
3. **Entrenamiento por etapas** con la CLI `python -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml` desde el tutorial `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` en Google Colab (una H100): piloto → compuerta robusta del piloto (§3.5.2) → cribado `hpo_screen` → HPO → congelado de configuración → confirmación → sensibilidad. Los 3 MADRL entrenan en una sola fase `[[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27); cada intento reserva la RAM y la VRAM de su algoritmo (HAPPO 4/1 GiB, MATD3 10/1 GiB y MAAC 5/4 GiB, piso de RAM de 4 GiB) y, al terminar uno, entra el siguiente pendiente que quepa. Un intento cortado continúa desde su último episodio completo (reanudación exacta, D-M3-14) y cada intento verificado se copia a Drive. La autorización del 2026-12-03 era para `factura_v21`, retirada; `factura_v22` quedó retirada sin lanzarse (2026-12-05) y la próxima campaña exigirá la autorización por etapa del propietario (FR-018.4); ninguna etapa se ha lanzado.
4. **Monitoreo:** celdas 7.2 y 7.6 del tutorial (estado de los intentos y uso de RAM, VRAM, GPU y CPU); cada intento deja `attempt.json`, `learning_evidence.json` y `completion.json`.
5. **Líneas base** sin control y RBC (`uc3m/application/evaluation/baselines.py`) sobre el mismo dataset. La evaluación congelada corre las dos referencias en el mismo episodio que la política, con las mismas entradas exógenas, servicios de VE y almacenamiento inicial; sin la referencia sin control se niega (SPEC-015 D-M3-28).
6. **Evaluación congelada** determinista en validación 2024 y prueba 2025 (con la traza por paso en `confirm` y `sensitivity`, D-18.6) y **evidencia de tesis** (`tools/eval/build_campaign_statistical_report.py`).
7. **Determinación del mejor MADRL:** un solo ganador (D-M3-24) entre los que pasan la compuerta de servicio. Es el `winner` inferencial, con `superiority_claim` verdadero, o, si las pruebas no lo detectan, el de mayor hipervolumen de las medias por eje en validación (`winner_basis = descriptive_hypervolume`). En ese caso queda «seleccionado para despliegue, sin superioridad estadística» (D-M3-28, criterio 2 de SPEC-005). La figura 4 del tutorial lee ese resultado de `model_selection.json`.

| Fase | Actividades | Meses |
|---|---|---|
| Preparatoria | Revisión bibliográfica, diagnóstico, dataset y KPIs | 1-3 |
| Diseño técnico | Arquitectura v3, Dec-POMDP, CTDE, backends, Optuna | 4-8 |
| Evaluación por eje | Entrenamiento E1/E2/E3 × 3 algoritmos, KPIs OE.1/2/3 | 9-18 |
| Determinación y cierre | Comparación, ranking, estadística, redacción | 19-24 |

---

### Estado del capítulo
**Actualización (2026-12-05):** `factura_v22` quedó retirada sin lanzarse; la próxima campaña se preparará sobre `iquitos_v6_trial24` con `thesis_indicators_v9`. **Actualización (2026-12-04):** §3.1–3.6 alineados con `factura_v22` (SPEC-018: HAPPO, MATD3 y MAAC; 14 edificios renumerados Building_0 … Building_13 con su ID original, Tabla 3.0, D-V6-74; trial15 verificado con FV por techo, D-V6-73, Tablas 2.A y 3.0 con sus cifras del 2026-12-05; piloto y cribado con 3 semillas; compuerta robusta; diseño 3×3 con 12 semillas de confirmación; batería estadística de D-M3-28 con la fuente de cada componente). Sin resultados de entrenamiento vigentes. **Veredicto metodológico aplicado (2026-07-29, histórico):** §3.1–3.6 alineados al Resumen (HAPPO, MASAC, MATD3, MAAC; CityLearn; Iquitos; OE.1/OE.2/OE.3) con diseño **cuasiexperimental** factorial 4×3, citas APA en tipología/diseño/datos/estadística, VI = algoritmo MADRL y dos capas inferenciales. Multi-semilla experimental permanece como H2. **§3.4.6** documenta el árbol CityLearn retenido (barrios/challenges/launchers) como reproducibilidad, sin resultados fantasma.
