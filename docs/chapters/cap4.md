# Capítulo 4. Desarrollo de la Propuesta

> **Documento de tesis doctoral — desarrollo de la propuesta.** Describe la arquitectura ejecutable, el entorno CityLearn, la formulación Dec-POMDP/CTDE, los algoritmos MADRL, la recompensa multiobjetivo E1/E2/E3 y el diseño experimental declarado para `factura_v22` (SPEC-018; `configs/experiments/iquitos.yaml`), retirada sin lanzarse el 2026-12-05; la próxima campaña se preparará sobre `iquitos_v6_trial24` (en construcción). Fuentes: `configs/experiments/iquitos.yaml`, `configs/algorithms/native.yaml`, `docs/architecture/runbook.md`, `CityLearn/citylearn/v3/` (`reward.py`, `thermal.py`), `CityLearn/scripts/train_citylearn_v3_*.py` y `uc3m/`. **No inventar datos.** Este capítulo **no** responde hipótesis, **no** declara algoritmo ganador y **no** interpreta significancia estadística de resultados (Cap. 5).

> **Situación vigente (2026-12-05).** No hay campaña vigente y nada está entrenado: `factura_v22` quedó **retirada sin lanzarse** por decisión del propietario del 2026-12-05 (SPEC-016 D-V6-76), y la próxima campaña, de nombre aún no fijado, se preparará sobre el dataset `iquitos_v6_trial24`, en construcción (`iquitos_v6_trial23` quedó parcial y se detuvo por la corrección de la composición de la flota, D-V6-95), con el perfil `thesis_indicators_v9` (SPEC-016 D-V6-97). Lo que sigue describe `factura_v22` y su dataset trial15 como último diseño preparado. **Registro del 2026-12-04.** La corrida `madrl_v3_20260627_164047` se retiró el 2026-11-01; solo §4.2.1 (inventario de 17 edificios) y §4.3.1 (pipeline del dataset anterior) la describen, con su aviso histórico. `factura_v21` (preparada, nunca lanzada) se retiró el 2026-12-04 tras las auditorías de ese día y la sustituye `factura_v22` (SPEC-018), **sin ningún entrenamiento**. Preparada el 2026-12-05 sobre `e13ac711` y publicada en Drive, usa `data/campaigns/iquitos_v6_trial15`, verificado con 15/15 puertas (hash `c427cd73…`; D-18.7, D-18.9, D-18.10), declarado en `configs/experiments/iquitos.yaml` (`fresh_iquitos_20261204_factura_v22`). El sitio tiene 14 edificios y 14 agentes (B01, B06 y B11 salen, SPEC-016 D-V6-62). Compiten HAPPO, MATD3 y MAAC (MASAC se retiró, SPEC-015 D-M3-26). La recompensa de `factura_v22` era `thesis_indicators_v8` con la revisión del 2026-12-04 (SPEC-016 D-V6-64) y pago común `team_mean`; la vigente en el código es `thesis_indicators_v9`. Las correcciones de algoritmo de v22 son D-M3-29 a D-M3-47 de SPEC-015; cada desviación del código del autor está declarada en `configs/algorithms/native.yaml` (`declared_limitations`, D-18.2). Las dimensiones citadas se midieron el 2026-12-05 sobre trial15 con el código vigente. Las correcciones de SPEC-018 que este capítulo describe están en estado `revisión` (entregadas, falta integrarlas y verificarlas sobre el commit final) o `en curso` (envolvente D-18.7, precio de exportación D-18.9, referencia con VE D-18.10, columnas de acción de la traza, reanudación exacta y corrección C1 de las referencias); ninguna equivale a aceptación científica (`scientific_acceptance = false`). Las decisiones del propietario del 2026-12-04 sobre el dataset (FV por techo, D-V6-73; renumeración de edificios, D-V6-74; cola de VE, D-V6-72; envolvente y apertura solar, D-V6-65, P-V6-26 y D-18.12) se describen en §4.2 y §4.8. La publicación se hizo en dos pasos (D-18.13): primero el código corregido y verificado, sin campaña lanzable; después, con trial15 verificado, el `prepare`, el ZIP y Drive de `factura_v22` (2026-12-05).

---

## 4.1 Arquitectura general del sistema

La propuesta implementa un sistema de **coordinación energética multiobjetivo** mediante aprendizaje por refuerzo profundo multiagente (MADRL: HAPPO, MATD3 y MAAC) sobre una **comunidad inteligente heterogénea de Iquitos**. El flujo de datos y control es lineal y reproducible:

**datos → CityLearn → comunidad heterogénea → Dec-POMDP → agentes → CTDE → MADRL → recursos controlables → recompensas E1/E2/E3 → entrenamiento → evaluación → artefactos.**

```mermaid
flowchart LR
  A[Datos SEAI / PVGIS / NASA / facturas Osinergmin] --> B[CityLearn v2 + fork A1–A4]
  B --> C[Comunidad heterogénea 14 edificios]
  C --> D[Dec-POMDP N=14]
  D --> E[Agentes edificio]
  E --> F[CTDE]
  F --> G[MADRL HAPPO/MATD3/MAAC]
  G --> H[BESS / tomas VE / aire acondicionado]
  H --> I[Reward E1/E2/E3]
  I --> J[Entrenamiento 3×3 factura_v22]
  J --> K[Evaluación + baseline v2]
  K --> L[Artefactos outputs/]
```

### 4.1.1 Frontera heredada frente a aportes de la tesis

| Componente | Frontera | Rol |
|---|---|---|
| Física CityLearn v2 (edificios, BESS, PV, EV, KPIs `evaluate_v2`) | **Heredada** (Nweye et al., 2024) | Simulador base; referencias sin control y RBC (`BasicElectricVehicleRBC_ReferenceController`) |
| Dataset `iquitos_v6_trial15` (verificado, hash `c427cd73…`) | **Aporte tesis** (`tools/dataset/build_fresh_campaign_dataset.py`) | 14 edificios SEAI con facturas medidas, 26 304 h (2023-2025; D-V6-62), V2G con exportación en los 14 (D-V6-63) |
| Extensiones A1–A4 (Arrhenius, PV IEC, pico OSINERGMIN, `CarbonIntensityModel`) | **Aporte tesis** (fork) | Realismo tropical / red aislada |
| Capa v3 Dec-POMDP + wrappers CTDE | **Aporte tesis** (`citylearn/v3/`, `dec_pomdp.py`) | Observabilidad parcial y estado centralizado |
| `CityLearnV3MADRLRewardFunction` (E1/E2/E3) | **Aporte tesis** | Operacionalización OE.1–OE.3 |
| Backends HARL / off-policy / MAAC | **Heredados** (`external/`) | Algoritmos de los autores; las correcciones (TD3 en MATD3, entropía por rama en MAAC, límite de tiempo) son desviaciones declaradas con prueba (D-18.2; D-M3-29, D-M3-30, D-M3-32) |
| Wrappers + `train_citylearn_v3_*.py` + adaptador común | **Aporte tesis** | Puente CityLearn ↔ backends |
| Orquestación Colab / validadores / tesis Word | **Aporte tesis** (`scripts/`, `tools/`) | Reproducibilidad y evidencia |

El paquete `uc3m/` (BACT, HPHI, `EmpiricalProtocol`) constituye **sustento de diseño**; los intentos de la campaña se lanzan con la CLI `uc3m.application.training.cli` y entrenan con los backends nativos, no con esa fachada.

---

## 4.2 Comunidad inteligente heterogénea

La unidad experimental es la comunidad de **14 edificios** del SEAI (Iquitos; Building_0 … Building_13; sin B01, B06 ni B11, SPEC-016 D-V6-62), cada uno con su propio horario, área, demanda, PV, BESS y flota EV, sin clasificarlos por tipo (D-V6-76). El inventario de `iquitos_v6_trial15` (15/15 puertas, hash `c427cd73…`) da PV **15 332,3 kWp**, BESS **82 414,2 kWh**, **150** tomas de VE y **139** VE (por edificio en §4.2.0 y Cap. 3, Tabla 3.0). Respecto de trial14 añade camionetas bidireccionales a B05 (+1), B13 (+3) y B15 (+4), con la especificación de las camionetas existentes y la regla max(1, round(mediana de la fracción de camionetas × VE del edificio)), un supuesto de diseño, no flota medida (D-18.5; D-V6-63). Como referencia histórica, el `schema.json` de `iquitos_v6_trial14` daba PV **4 768,3 kWp**, BESS **19 031,1 kWh**, **140** tomas de VE (62 de camioneta y 78 de solo carga) y **131** VE. La tabla de §4.2.1 es el inventario de la versión anterior de 17 edificios (histórica).

**FV y BESS de trial15 (SPEC-016 D-V6-73, D-V6-30).** La FV de cada edificio llena el techo útil: los módulos ocupan `Area_Techada_m2` × 0,63 (`size_der_microgrids.roof_modules`), con el perfil horario de pvlib `ModelChain` (SAPM). Superado el 2026-12-04 (D-V6-73): la cota FV ≤ carga anual de D-V6-9, que queda solo para los datasets v5. El excedente carga el BESS o se exporta a la red pública y se liquida con la tarifa de exportación (D-V6-69); no se recorta. El LP de MicroGrids se resuelve bajo la misma cota de techo y queda solo como auditoría (`der_sizing_microgrids.json`); la puerta `pv_to_load_bounded` se sustituye en v6 por `pv_roof_sized`. El BESS mantiene la regla de doble función de D-V6-30 sobre la nueva FV y suma unos 82 MWh en el distrito, consecuencia aceptada por el propietario. Limitación declarada: 12 de los 14 edificios superan el tope de 200 kW del proyecto de Reglamento de Generación Distribuida (RM 439-2024-MINEM/DM, prepublicado y no vigente; tope conocido por fuentes secundarias, SPEC-016).

### 4.2.0 Correspondencia de edificios en trial15 (D-V6-74)

trial15 nombra los edificios Building_0 … Building_13 en el orden del inventario. Cada edificio conserva su `original_id` y el mapa queda en `audit/building_id_map.json`. Las tablas de edificios de la tesis muestran las dos columnas.

| Índice trial15 | ID original | Edificio (abreviado) | FV kWp | Energía FV MWh/año | BESS kWh |
|---|---|---|---:|---:|---:|
| Building_0 | B02 | Mun. San Juan Bautista | 973,6 | 1 248,0 | 5 844,3 |
| Building_1 | B03 | Aeropuerto Internacional | 730,0 | 939,4 | 3 273,6 |
| Building_2 | B04 | Hipermercados Tottus | 304,0 | 391,1 | 270,6 |
| Building_3 | B05 | Hotel Plaza S.A. | 138,9 | 187,4 | 148,5 |
| Building_4 | B07 | UNAP Biología | 986,2 | 1 268,1 | 5 431,8 |
| Building_5 | B08 | PNP Escuela Técnica | 2 555,5 | 3 424,9 | 15 562,8 |
| Building_6 | B09 | GORE Loreto — COER | 545,1 | 723,7 | 3 270,3 |
| Building_7 | B10 | Gobierno Regional Loreto | 1 739,5 | 2 331,1 | 8 903,4 |
| Building_8 | B12 | EsSalud | 2 214,6 | 2 964,4 | 10 197,0 |
| Building_9 | B13 | UNAP Cs. Contables y Eco. | 331,1 | 443,1 | 1 890,9 |
| Building_10 | B14 | Autoridad Portuaria Nacional | 2 161,4 | 2 911,1 | 13 325,4 |
| Building_11 | B15 | DREL — Colegio Nacional | 1 203,6 | 1 601,3 | 7 227,0 |
| Building_12 | B16 | SIMA — Iquitos | 1 252,7 | 1 668,6 | 6 326,1 |
| Building_13 | B17 | Asoc. Civil Selva Amazónica | 196,0 | 260,3 | 742,5 |
| **Distrito** | | | **15 332,3** | **20 362,4** | **82 414,2** |

> *Fuente (2026-12-05).* `data/campaigns/iquitos_v6_trial15/splits/train_2023` (hash del dataset `c427cd73…`, 15/15 puertas): kWp y BESS de `schema.json`; energía FV de 2023 = kWp × Σ `solar_generation` (W/kW, perfil pvlib) de cada `Building_<n>.csv`, entre 1 282 y 1 349 kWh/kWp. Tomas y VE por edificio en la Tabla 3.0.

### 4.2.1 Inventario cuantitativo de los 17 edificios (versión anterior del dataset, histórico)

> **HISTÓRICO (2026-12-03):** esta tabla describe el dataset retirado de 17 edificios (185 tomas, BESS 26 266 kWh, FV 48 790,9 kWp, 17 lavadoras controladas). El sitio vigente es `data/campaigns/iquitos_v6_trial15`: 14 edificios (B01, B06 y B11 salen, SPEC-016 D-V6-62), 150 tomas de VE, 139 VE, BESS 82 414,2 kWh y FV 15 332,3 kWp (§4.2.0); sus dimensiones Dec-POMDP están en Cap. 2, Tabla 2.A. Antes lo fue `iquitos_v6_trial14` (140 tomas, 131 VE, BESS 19 031,1 kWh, FV 4 768,3 kWp).

| ID | Edificio (abreviado) | Tipo | Área m² | Demanda MWh | PV kWp | BESS kWh/kW | EV n / kW | Máq. ctrl. |
|---|---|---|---:|---:|---:|---|---|:---:|
| B01 | ELECTRO ORIENTE S.A. | Office | 14 000 | 17 378,1 | 3 360,2 | 6 747 / 1 609 | 4 / 21,8 | Sí |
| B02 | Mun. San Juan Bautista | Office | 8 000 | 247,5 | 1 920,0 | 244 / 50 | 6 / 24,4 | Sí |
| B03 | Aeropuerto Internacional | Assembly | 6 000 | 3 155,2 | 1 440,2 | 2 363 / 511 | 8 / 37,8 | Sí |
| B04 | Hipermercados Tottus | Retail | 2 500 | 4 131,9 | 600,2 | 454 / 409 | 6 / 24,4 | Sí |
| B05 | Hotel Plaza S.A. | MultiFamily_Hotel | 1 141,89 | 3 000,1 | 274,1 | 234 / 124 | 3 / 14,4 | Sí |
| B06 | Mall Aventura S.A. | Commercial_Mall | 20 637 | 34 622,6 | 4 952,9 | 2 541 / 835 | 32 / 119,6 | Sí |
| B07 | UNAP Biología | Education | 8 103,45 | 1 314,1 | 1 944,9 | 984 / 240 | 42 / 153,2 | Sí |
| B08 | PNP Escuela Técnica | Assembly_Military | 21 000 | 873,7 | 5 040,2 | 601 / 129 | 17 / 73,6 | Sí |
| B09 | GORE Loreto — COER | Office_Critical | 4 479,67 | 234,8 | 1 075,3 | 138 / 30 | 10 / 37,4 | Sí |
| B10 | Gobierno Regional Loreto | Office | 14 295,73 | 3 838,1 | 3 431,1 | 2 353 / 591 | 6 / 36,6 | Sí |
| B11 | Hospital Regional Loreto | Healthcare_Hospital | 42 649,33 | 3 018,9 | 10 236,1 | 1 901 / 424 | 3 / 14,4 | Sí |
| B12 | EsSalud | Healthcare | 18 197,48 | 7 120,6 | 4 367,5 | 4 346 / 960 | 3 / 14,4 | Sí |
| B13 | UNAP Cs. Contables y Eco. | Education | 2 723 | 388,6 | 653,8 | 272 / 69 | 11 / 41,4 | Sí |
| B14 | Autoridad Portuaria Nacional | Industrial_Port | 17 761 | 327,9 | 4 262,9 | 229 / 48 | 4 / 21,8 | Sí |
| B15 | DREL — Colegio Nacional | Education | 9 889,92 | 683,7 | 2 373,8 | 500 / 104 | 8 / 31,4 | Sí |
| B16 | SIMA — Iquitos | Industrial | 10 294 | 2 134,6 | 2 470,8 | 1 622 / 357 | 11 / 41,4 | Sí |
| B17 | Asoc. Civil Selva Amazónica | Laboratory | 1 611,23 | 1 406,4 | 386,9 | 737 / 158 | 11 / 41,4 | Sí |
| **Σ** | | | | | **48 790,9** | **26 266 / 6 648** | **185 / 749,4** | **17** |

*Fuente:* `data/dataset_audit/der_sizing_audit.csv` (columnas `PV_schema_kWp`, `BESS_schema_*`, `EV_schema_*`, `Carga_total_MWh`, `Maquina_controlada_count`). Demanda redondeada a 1 decimal; potencias EV = `EV_schema_kW`.

### 4.2.2 Señales controlables frente a exógenas

| Clase | Variables | Naturaleza |
|---|---|---|
| **Controlables (acción MADRL)** | `electrical_storage` (BESS), `electric_vehicle_storage` × \(n_i^{\mathrm{ch}}\) (VE; G2V en todas las tomas y V2G con exportación solo en las de camioneta, D-V6-63), `cooling_device` (aire acondicionado, modelo 5R1C; SPEC-016 D-V6-1, D-V6-52, D-V6-53) | Un nivel de una rejilla de 5 por canal, en las unidades del canal (§4.7) |
| **Exógenas (no actuadas)** | Precio de compra (`pricing_<b>.csv`), precio de exportación `electricity_export_pricing` (D-V6-69), tarifa de demanda y bloque de punta de la factura (`bill_tariff_<b>.csv`), intensidad de carbono constante 0,6669 kgCO₂/kWh, cálculo propio (IPCC 2006, eficiencia supuesta 0,40; D-V6-67), meteorología (`weather.csv`), ocupación y carga no desplazable | Observables los de la hora *t* (D-V6-68); entran en \(o_i\) y en \(R\), no en \(a_i\) |

La generación PV es física determinista condicionada por GHI/temperatura (aporte A2); el agente no fija potencia PV, solo reacciona vía almacenamiento, VE y aire acondicionado. La lavadora dejó de ser acción y su energía queda en la carga base (SPEC-016 D-V6-1).

---

## 4.3 Datos y preprocesamiento

### 4.3.1 Origen y periodo

> **HISTÓRICO (2026-12-03):** este apartado describe el pipeline del dataset retirado `citylearn_iquitos_2023_2025` (con `Washing_Machine_*.csv`). El dataset de `factura_v22` (retirada sin lanzarse; la próxima campaña usará `iquitos_v6_trial24`) es `data/campaigns/iquitos_v6_trial15` (verificado, hash `c427cd73…`), construido con `tools/dataset/build_fresh_campaign_dataset.py` (Cap. 3 §3.4).

El dataset `citylearn_iquitos_2023_2025` se construye desde datos primarios del **SEAI** (facturación Electro Oriente S.A.), meteorología **PVGIS-ERA5** (2023, vía `pvlib`) y **NASA POWER** (2024–2025), e incentivos tarifarios **TOU** locales (0,38 USD/kWh en punta 18:00–22:59; 0,26 USD/kWh fuera de punta). Periodo: **2023–2025**; horizonte tabular: **26 304 horas**; artefactos activos auditados: **222 CSV**.

Pipeline canónico: `tools/dataset/generate_iquitos_dataset.py` / `orchestrate_citylearn_dataset.py` → `CityLearn/data/datasets/citylearn_iquitos_2023_2025/` (`schema.json`, `Building_*.csv`, `charger_*.csv`, `Washing_Machine_*.csv`, `weather.csv`, `carbon_intensity.csv`, `pricing.csv`).

### 4.3.2 Limpieza, fugas temporales y compuerta NaN/Inf

1. Cargas horarias destiladas de la facturación mensual medida y cerradas contra ella, puntas del bloque de facturación incluidas (`audit/peak_redistillation.json`), con refrigeración física y modelo 5R1C calibrado sobre las cargas finales (`audit/thermal_calibration.json`; SPEC-016 D-V6-53).
2. Meteorología NASA POWER descargada en UTC y convertida a America/Lima para cada año observado (`raw/weather/`); sin remezcla futuro→pasado: el episodio de entrenamiento recorre la partición completa en orden horario.
3. Dimensionamiento FV/BESS/VE/aire acondicionado antes del `schema.json`; sin imputación ad hoc en el bucle MADRL.
4. **Compuerta de calidad:** `tools/dataset/build_fresh_campaign_dataset.py` escribe `dataset_acceptance.json` con los cierres de balance y las puertas del dataset (`gates`). Entre ellas: balance horario y de CityLearn, historial tarifario completo, integridad de los CSV (`csv_integrity`), BESS verificado, flota de VE escrita, operatividad en la capa v3 (`v3_operational`) y temperatura interior en rango. Criterio de aceptación: `dataset_verified=true` (todas las puertas en verde).

No se adopta un dataset CityLearn upstream como caso empírico: los barrios/challenges retenidos en el submódulo sirven solo a integridad y reproducibilidad del paquete (Cap. 3 §3.4.6).

---

## 4.4 Entorno CityLearn y extensiones

### 4.4.1 Capa heredada CityLearn v2

Se conserva la física de edificios, almacenamiento, PV, EV/V2G y la batería de KPIs vía `env.evaluate_v2()`. Las referencias de contraste también provienen de esta capa: la corrida sin control (línea base de CityLearn) y el RBC `BasicElectricVehicleRBC_ReferenceController` con el aire acondicionado como se facturó (`RbcPolicy`, `uc3m/adapters/citylearn/policy_inference.py`; SPEC-016 D-V6-53). La propuesta **extiende** el simulador; no lo sustituye.

### 4.4.2 Aportes A1–A4 del fork (tesis)

| Código | Aporte | Archivo | Función |
|---|---|---|---|
| **A1** | Degradación BESS C-rate + Arrhenius (LiFePO₄) | `energy_model.py` | Realismo térmico tropical |
| **A2** | Corrección PV IEC 61215 | `energy_model.py` | Derating tropical ≈ 10,9–14,4 % vs STC |
| **A3** | Pico con ventana de facturación | `cost_function.py` | Alineación OSINERGMIN MT-3/MT-4 |
| **A4** | `CarbonIntensityModel` | `energy_model.py` | CI dinámica diésel+PV: \(CI(t)=0{,}790\times(1-0{,}15\times\min(GHI/1000,1))\) |

En la configuración vigente (la de `factura_v22`, retirada sin lanzarse, como en `factura_v21`) solo A1 actúa: el BESS se degrada con la temperatura exterior de cada paso. A2 queda inactivo por diseño, porque la generación PV del dataset ya incluye la pérdida térmica (pvlib SAPM, D-V6-9; su potencia instalada sigue el techo útil, D-V6-73); A3 equivale al original en datos horarios (el cargo por potencia lo modela `citylearn/v3/bill.py`); A4 no se usa: el dataset aplica un factor de carbono constante de 0,6669 kgCO₂/kWh, cálculo propio (IPCC 2006, eficiencia supuesta 0,40). Detalle en `docs/thesis/aportes.md`.

Documentación: `docs/thesis/aportes.md`; arquitectura: `docs/architecture/flujo.md` §4b.

---

## 4.5 Formulación Dec-POMDP

El control distrital se formula como Dec-POMDP cooperativo:

\[
\mathcal{M}=\langle\mathcal{I},\mathcal{S},\{\mathcal{A}_i\}_{i\in\mathcal{I}},\mathcal{T},R,\{\mathcal{O}_i\}_{i\in\mathcal{I}},\Omega,\gamma,H,b_0\rangle,\qquad
J(\boldsymbol\pi)=\mathbb{E}\Big[\sum_{t=0}^{H-1}\gamma^{t}R(s_t,\mathbf{a}_t)\Big]
\]

Implementación: `CityLearn/citylearn/dec_pomdp.py` (`CityLearnDecPOMDPEnv`), fábrica `citylearn/v3/`, adaptador `CityLearn/scripts/citylearn_v3_training_common.py`. Dimensiones medidas el 2026-12-05 con el código vigente sobre `iquitos_v6_trial15/splits/train_2023` (`central_agent=False`; Cap. 2, §2.2.2 y Tabla 2.A).

| Símbolo | Mapeo físico | Valor Iquitos |
|---|---|---|
| \(\mathcal{I}\), \(N\) | Agentes-edificio | **14** |
| \(\mathcal{S}\) | Estado del simulador; el crítico de HAPPO y MATD3 recibe `state()` = observaciones concatenadas + 3 extras solo del crítico (`CRITIC_EXTRA_NAMES`: máx\|P\| y media\|P\| diarias normalizadas por el pico diario medio sin control y fracción del día; cotas 10/10/1) | \(\sum_i d_{o_i}+3=503+3=\mathbf{506}\) |
| \(o_i\in\mathcal{O}_i\) | `observation_names(agent)`: 18 no ligadas a tomas, 5 por clase de vehículo (D-V6-49), 3 de factura (D-V6-8) y la deuda del cargo por potencia (D-V6-75); exógenos de la hora *t* (D-V6-68); normalizadas con `normalizer.json` ajustado solo con `train_2023` | \(d_{o_i}=22+5c_i\in\{32,37\}\) |
| \(a_i\in\mathcal{A}_i\) | BESS + aire acondicionado + VE×\(n_i^{\mathrm{ch}}\), rejilla de 5 niveles por canal | \(d_{a_i}=2+n_i^{\mathrm{ch}}\in[\mathbf{6},\mathbf{26}]\); \(\sum_i d_{a_i}=\mathbf{178}\) |
| \(R\) | `CityLearnV3MADRLRewardFunction` (§4.9) con `team_mean` | todos los agentes reciben \(\tfrac1N\sum_j r_j\) |
| \(\gamma\) | Descuento | **0,99 / 0,999** (rejilla de HPO; 0,99 por defecto en los lanzadores, D-M3-33(7)) |
| \(H\) | Horizonte por episodio; su fin es un límite de tiempo (D-M3-30) | **8 760** pasos (1 año horario) |
| \(b_0\) | `reset` del schema del *split* con la semilla del intento | — |
| \(\mathcal{T},\Omega\) | Física CityLearn + capa v3; \(\Omega\) determinista (predicciones desactivadas en los *splits*) | Transición horaria; observabilidad parcial estricta |

Agregación cooperativa vigente (`team_mean`): \(R=\tfrac1N\sum_j r_j\) para todo \(i\). Histórico (2026-12-03): la corrida retirada `madrl_v3_20260627_164047` (12 corridas) usaba la mezcla siguiente, que ya no se aplica:

\[
\mathrm{mixed}_i=(1-r_{\mathrm{team}})\,\mathrm{reward}_i+r_{\mathrm{team}}\cdot\mathrm{mean}_j(\mathrm{reward}_j),\quad r_{\mathrm{team}}=0{,}70.
\]

El distrito **no** es un agente adicional: entra por el crítico CTDE (\(s\)) y por KPIs agregados `evaluate_v2`.

---

## 4.6 CTDE

**Entrenamiento centralizado / ejecución descentralizada:**

- **Centralizado (train):** el crítico recibe información conjunta para estabilizar el crédito multiagente; su entrada depende del backend (tabla).
- **Descentralizado (exec):** cada política \(\pi_i(a_i\mid o_i)\) actúa solo con \(o_i\); no hay comunicación entre edificios en despliegue, y el actor nunca recibe los 3 extras del crítico.
- Post-entrenamiento solo persisten las políticas locales.

| Algoritmo | Lectura CTDE en esta tesis |
|---|---|
| HAPPO | On-policy; actor local por edificio; crítico V centralizado con el estado EP del autor tomado de `state()` con sus 3 extras (`ctde_share_observation: dec_pomdp_state_with_critic_extras`, D-M3-33(5)) (`CityLearnHARLEnv`) |
| MATD3 | Off-policy determinístico; una política por edificio con el par de críticos Q₁/Q₂ sobre `state()` con los 3 extras y la acción conjunta, en lugar de la concatenación de observaciones rellenadas del autor (desviación declarada, D-M3-33(5)) (`CityLearnOffPolicyVecEnv`) |
| MAAC | Crítico Q por agente con atención multicabeza sobre las codificaciones de observación y acción de los demás (Iqbal & Sha, 2019); **no** lee `state()` ni sus extras (declarado) (`CityLearnMAACVecEnv`) |

---

## 4.7 Algoritmos MADRL

Los backends residen en `external/`; desde el 2026-12-04 se pueden corregir, pero cada desviación del código del autor se declara en `configs/algorithms/native.yaml` (`declared_limitations`) y en SPEC-015, con su prueba (D-18.2). La tesis aporta wrappers (`CityLearn/scripts/citylearn_v3_training_common.py`) y lanzadores `CityLearn/scripts/train_citylearn_v3_{happo,matd3,maac}.py`, que la CLI de la campaña (`uc3m.application.training.cli`) ejecuta mediante `uc3m/adapters/algorithms/native_entrypoint.py`. Cada backend conserva la regla de actualización de sus autores salvo los cambios declarados en `configs/algorithms/native.yaml` (`declared_limitations`). Sustento teórico de la adecuación: Cap. 2.

| Algoritmo | Wrapper | Backend | Paradigma | Acción |
|---|---|---|---|---|
| HAPPO | `CityLearnHARLEnv` | `external/HARL` | on-policy CTDE, actualización secuencial | continua en [−1, 1], reescalada a′ y redondeada a la rejilla de 5 niveles por equipo |
| MATD3 | `CityLearnOffPolicyVecEnv` | `external/off-policy` | off-policy determinístico (TD3 multiagente) | continua en [−1, 1] (tanh), reescalada a′ y redondeada a la rejilla de 5 niveles |
| MAAC | `CityLearnMAACVecEnv` | `external/MAAC` | crítico con atención, entropía máxima | multidiscreta: muestrea un nivel de 5 por equipo |

La rejilla común de 5 niveles por equipo es la misma para los tres (SPEC-015 D-M3-7, D-M3-9, D-M3-10; `citylearn/v3/action_grid.py`). El BESS usa los niveles −1/−0,25/0/0,25/1 de su potencia nominal (SPEC-016 D-V6-66), que dan resolución cerca de 0 y la potencia plena para la punta; el aire acondicionado y las tomas usan niveles uniformes en su rango. En HAPPO y MATD3 la salida \(a\in[-1,1]\) se lleva a los límites de cada canal antes de la rejilla, \(a'=\mathrm{low}+\tfrac{a+1}{2}(\mathrm{high}-\mathrm{low})\) (D-M3-33(1)); antes, en los canales [0, 1], la mitad del rango caía en el nivel 0. La RBC y la referencia sin control dan acciones ya en las unidades del canal y entran por `step_env_units`, sin reescalado (D-M3-42). La traza registra la acción pedida (`requested__*`), la enviada (`action__*`) y la aplicada tras los límites de SOC, cargador, potencia y termostato (`applied__*`, `CityLearnDecPOMDPEnv.applied_actions`; D-M3-33(3)), y la evaluación congelada solo carga modelos con `action_semantics_version = madrl.action_semantics.v2` (D-M3-44). Las salidas continuas se rellenan hasta el mayor número de equipos y las que no tienen equipo en su edificio se cortan antes del simulador (D-M3-6) y valen 0 en MATD3 (`real_action_mask`, D-M3-29).

### 4.7.1 HAPPO

Actualización secuencial con región de confianza recortada tipo PPO para agentes heterogéneos (`train_citylearn_v3_happo.py`; Kuba et al., 2022; Zhong et al., 2024; Schulman et al., 2017). La mejora monótona de la teoría vale para la actualización exacta, no para esta implementación aproximada (Cap. 2, §2.2.4). Razón conjunta del autor (`action_aggregation` `prod`) solo sobre los equipos reales y recorte de gradiente 10. Cada episodio de 8 760 pasos se parte en 12 fragmentos de 730 pasos con el crítico haciendo *bootstrap* entre fragmentos; por iteración, 5 épocas × 4 minilotes = 20 pasos de gradiente, 240 por año (D-M3-31; antes 20 por año). El fin del año se marca como límite de tiempo con `use_proper_time_limits` del autor (D-M3-30).

### 4.7.2 MATD3

TD3 multiagente (`train_citylearn_v3_matd3.py`; Fujimoto et al., 2018): doble crítico, actor y objetivos retardados cada 2 actualizaciones del crítico con actualización suave solo junto al actor, actor acotado con tanh y ruido del objetivo N(0; 0,2) recortado a ±0,5, escalados por la semiamplitud de cada salida (D-M3-29; el autor no avanzaba el contador y el actor no se retardaba). Una política por edificio, una actualización por paso del entorno, ruido de exploración 0,25 (medio nivel de la rejilla), lote 256, memoria total de 613 200 transiciones (43 800 por política) y 3 episodios aleatorios de calentamiento marcados `warmup` y fuera del presupuesto de entrenamiento (SPEC-015 D-M3-24, D-M3-34). El fin del año se guarda con la observación final real y `done` = 0 (D-M3-30).

### 4.7.3 MAAC

Crítico con atención multicabeza sobre los 14 agentes (`train_citylearn_v3_maac.py`; Iqbal & Sha, 2019). Esquema del autor: memoria de hasta 10⁶ transiciones, lote 1 024, 4 actualizaciones cada 100 pasos y recompensa estandarizada al muestrear con la media y la desviación de todo el *replay* (`norm_rews`, declarado). Con la cabeza multidiscreta (*action branching*, Tavakoli et al., 2018) Q es la media de las K ramas y log π su suma; el objetivo suave y la pérdida de la política dividen log π entre K (Christodoulou, 2019). La temperatura por rama es α = 1/`reward_scale` = 1/100 sobre recompensas estandarizadas, y la conjunta de un agente 1/(`reward_scale`·K), distinta entre agentes (D-M3-32). El fin del año se guarda con `done` = 0 y la observación final real (D-M3-30).

### Rejilla de hiperparámetros (SPEC-015 D-M3-24)

Fuente: `configs/algorithms/native.yaml` (`hyperparameter_grid` y `hyperparameter_grid_override`). Cada algoritmo busca 2 × 2 × 2 = 8 configuraciones; los demás parámetros quedan fijos y se serializan por intento en `resolved_backend_config.json`.

| Parámetro | HAPPO | MATD3 | MAAC |
|---|:---:|:---:|:---:|
| Tasa de aprendizaje | 5e-4 / 1e-3 | 3e-4 / 5e-4 | 5e-4 / 1e-3 |
| `hidden_dimension` | 128 / 256 | 128 / 256 | 128 / 256 |
| `gamma` (\(\gamma\)) | 0,99 / 0,999 | 0,99 / 0,999 | 0,99 / 0,999 |

La validación local comprueba el pipeline; no sustituye las etapas de la campaña en Colab (H100).

---

## 4.8 Recursos controlables

Las acciones del schema Iquitos son exactamente tres familias (§2.2.6.3):

\[
a_{i,t}=\big(a_i^{\mathrm{BESS}}(t),\,a_i^{\mathrm{AC}}(t),\,a_{i,1}^{\mathrm{EV}}(t),\ldots,a_{i,n_i^{\mathrm{ch}}}^{\mathrm{EV}}(t)\big),\quad\text{cada canal en una rejilla de 5 niveles de su rango (orden de \texttt{action\_names})}.
\]

### 4.8.1 BESS

- **Modelo:** batería CityLearn v2 + degradación A1 (C-rate y Arrhenius).
- **Límites:** capacidad/potencia por edificio en el `schema.json` del dataset; SoC acotado por la física del `Battery`; autodescarga 0,14/8760 por hora (ficha técnica, 14 %/año; antes 100 veces mayor; corrección en estado `revisión` en SPEC-018 WP-ENV).
- **Acción:** `electrical_storage` en los niveles −1/−0,25/0/0,25/1 de la potencia nominal (descarga/carga; SPEC-016 D-V6-66).
- **Dimensionamiento:** la regla de doble función de D-V6-30 (excedente FV más vehículos, o energía trasladada de punta a valle) se mantiene sobre la FV por techo de D-V6-73; el excedente diario de FV domina la energía.
- **Inventario distrital:** con la FV por techo, 82 414,2 kWh / 40 208,1 kW en los 14 edificios, consecuencia aceptada por el propietario (D-V6-30, D-V6-73); la cifra por edificio está en §4.2.0. Histórico: en `iquitos_v6_trial14`, con FV/carga ≤ 1,0, 19 031,1 kWh.

### 4.8.2 EV / V2G

- **Modelo (D-18.4, D-18.5; SPEC-016 D-V6-63, que sustituye la regla sin exportación de D-V6-28, D-V6-32 y D-V6-45):** los 14 edificios tienen G2V y V2G. Las camionetas bidireccionales descargan hacia el edificio y **exportan el excedente a la red**; motos y mototaxis solo cargan. B05, B13 y B15 reciben camionetas añadidas (+1, +3 y +4) con la especificación de las existentes: supuesto de diseño, no flota medida. El V2G con exportación es un **supuesto de diseño sin base legal vigente** en Perú: el Reglamento de Generación Distribuida es un proyecto (RM 439-2024-MINEM/DM) cuyos arts. 3.8-3.9 no cubren baterías ni VE; se valora con su art. 13.2.c, que paga el excedente solo con el componente de generación.
- **Límites:** solo físicos (`_limit_ev_actions_physically`): potencia de descarga del cargador, SOC mínimo 1 − DoD más la energía del siguiente viaje, eficiencias del cargador y de la batería; sin límite de exportación del punto de conexión porque no hay un dato trazable para Iquitos (declarado). Una toma sin vehículo no pide potencia. En un viaje el SOC baja solo hasta 1 − DoD y los kWh no servidos se miden (`ev_unserved_trip_kwh`) y se penalizan. SoC, llegada/salida y ventana operativa entran en la observación agregada por clase (D-V6-49).
- **Tomas bidireccionales solo cuando se requieren (SPEC-016 D-V6-96, próximo dataset; en implementación):** con la cola en línea (D-V6-90), una camioneta libera su toma bidireccional en cuanto alcanza el SOC requerido y el agente no la descarga. Mientras el agente la descarga, conserva la toma. La toma pasa entonces al siguiente VE en espera, de modo que el V2G opera cuando el MADRL lo decide y la toma no queda ocupada todo el tiempo.
- **Cola de sesiones (D-V6-72):** cada vehículo pasa al menos una hora fuera entre dos sesiones, en cualquier enchufe del edificio, de modo que su viaje se descuenta del SOC y se repone en la carga. En trial14 la cola conectaba de nuevo la camioneta en otro enchufe a la misma hora en los edificios de 24 h (B09, B12 y B17) y ese viaje no se contaba.
- **Precio de exportación (D-18.9; D-V6-69):** precio en barra efectivo de Electro Oriente MT, 33,35 ctm S/kWh (Osinergmin, Res. 070-2026-OS/CD, mayo de 2026 a abril de 2027) y 30,71 ctm S/kWh (Res. 048-2025-OS/CD, mayo de 2025 a abril de 2026); las horas sin resolución obtenida llevan el valor de 2026, declarado. Nunca se paga al precio de compra. Columna `electricity_export_pricing` de cada `pricing_<b>.csv`.
- **Acción:** `electric_vehicle_storage` por toma, en 5 niveles de su rango; la parte negativa (descarga) solo actúa en las tomas de camioneta.

### 4.8.3 Aire acondicionado

- **Modelo:** edificio térmico ISO 13790 5R1C (`ISO13790Building`, `CityLearn/citylearn/v3/thermal.py`; SPEC-016 D-V6-52, D-V6-53). La lavadora dejó de ser acción y su energía queda en la carga base (SPEC-016 D-V6-1).
- **Parámetros con cota citada (D-V6-65, P-V6-26; D-18.7, D-18.12):** la envolvente `envelope_w_m2k` (H_tr/A_piso) se acota en 1,0-9,0 W/m²K, derivada de EM.110, NBR 15220-3 y ASHRAE 90.1-2022; la apertura solar efectiva, en 0,32 (vidrio que cumple ASHRAE 90.1 CZ1 más la cubierta con FSo ≤ 6,5 % de NBR 15220-3, con ecuaciones de ISO 13790). Los edificios que calibran en una cota se declaran uno a uno en `tools/dataset/thermal_bound_decisions.yaml` como limitación; la puerta de 8 °C de temperatura interior no se relaja.
- **Límites:** potencia eléctrica nominal del `cooling_device` del edificio; un termostato detiene el equipo en el borde inferior de la banda de confort (SPEC-015 D-M3-23).
- **Acción:** `cooling_device` = fracción de la potencia eléctrica nominal del equipo; los valores negativos se tratan como 0 (no hay calefacción en Iquitos).
- Las cargas residuales no desplazables permanecen **exógenas**.

---

## 4.9 Función de recompensa E1/E2/E3

Clase `CityLearnV3MADRLRewardFunction` (`CityLearn/citylearn/v3/reward.py`), perfil `thesis_indicators_v9` (SPEC-015 D-M3-25), común a los tres MADRL (`happo_thesis_indicators_v9`, `matd3_thesis_indicators_v9`, `maac_thesis_indicators_v9`, con los mismos parámetros):

\[
r_i(t)=\kappa\Big[w_F\,F(t)+w_C\,\omega^{C}_i\,C_i(t)+w_{\$}\,\omega^{\$}_i\,K_i(t)+0{,}25\,\mathrm{EV}_i(t)-0{,}10\,B_i(t)-0{,}25\,\Theta_i(t)\Big],\qquad \kappa=\texttt{reward\_scale}=1,
\]

con \(F\), \(C_i\) y \(K_i\) los ejes normalizados (definición completa en Cap. 2, §2.2.5) y \(R(t)=\tfrac1N\sum_i r_i(t)\).

- **Ejes y subpesos** (`_CITYLEARN_V3_BASE_PROFILE`): flexibilidad, distrital y compartida, con `daily_peak` (incremento del máximo diario de \|P\|), `ramp` (\|ΔP\| lineal, en ambos sentidos) y `load_factor` a un tercio cada uno (`dso_excess` peso 0: no hay límite del punto de conexión con fuente). CO₂ (perfil `thesis_indicators_v9`, SPEC-016 D-V6-97): mitad indirecta de red, `carbon_net` 0,25 y `carbon_ci_import` 0,25, y mitad directa de los VE, `carbon_ev_direct` 0,5 (CO₂ de escape evitado por clase, normalizado por su magnitud sin control); sin factores de clase en el esquema el término no aplica y las mitades de red vuelven a ½ y ½. Costo: `cost_net` (importación al precio de compra, exportación al precio de exportación, D-V6-69) y `cost_peak_billing`, ½ y ½. `carbon_delta`, `cost_delta` y `cost_price_signal` tienen **peso 0**: los delta se calculan y siguen como KPI, pero con la referencia exógena solo duplicaban el peso del término neto (SPEC-016 D-V6-64(2)).
- **Cargo por potencia** (D-V6-64(3)): en una hora del bloque de punta, tarifa de demanda × aumento del pico del mes en el bloque (kW = energía del paso ÷ horas del paso), en moneda, dividido por la referencia de costo \(p_i\) del edificio. Ese cargo bruto se reparte (SPEC-016 D-V6-75): la deuda \(D_t = D_{t-1} + \text{cargo}_t\) emite \(e_t=\min(D_t,\,c\,p_i)\) con \(c=10\) (en el último paso del episodio, todo \(D_t\)), \(D_t \leftarrow D_t - e_t\), y el término es \(e_t/p_i\), sin recorte. La suma de \(e_t\) es el cargo del episodio, así que la factura y los KPI no cambian. Sin reparto, el aumento del pico concentraba el cargo mensual en una hora y el término llegaba a 500 veces su media en trial15; repartido, el mayor término sin control es 21,6 (Henderson et al., 2018; Engstrom et al., 2020). El agente observa \(D_t/(c\,p_i)\) (`bill_demand_charge_debt`), de modo que la recompensa sigue siendo markoviana. Sin tarifa de factura en el schema el término no se aplica y su peso pasa a `cost_net`.
- **Normalización por la referencia sin control** (D-M3-25, D-V6-64(4)): cada término se divide por su magnitud media en la corrida sin control del *split* cargado (pico: pico diario medio sin control; rampa: rampa media; CO₂ y costo: medias de cada edificio) y cada eje por su magnitud media sin control, de modo que, sin control, cada eje ponderado aporta en media su peso E1/E2/E3. La referencia sin control incluye la carga de VE sin gestión, a potencia nominal desde la llegada hasta llenarse o hasta la salida, sin V2G, con la autodescarga de cada hora conectada (D-18.10; D-V6-70). La referencia uc3m (`NoStorageReferencePolicy`) y el modelo analítico de CityLearn (`citylearn.v3.baseline.uncontrolled_ev_charging`) coinciden en los 14 edificios con un error menor de 1e-3 kWh (`tests/fresh_training/test_no_control_reference_ev.py`). La medición de 2026-12-03 (cada eje igual a su peso en `train_2023` de trial14) es anterior a esta revisión y se repetirá sobre trial15.
- **`term_bound`** \(=\max(4,\;2\times\) mayor término normalizado sin control\()\): ningún término satura en la corrida sin control (`uncontrolled_saturation_fraction` = 0). Con el cargo repartido (D-V6-75) vale 43,1 en trial15 E1 sobre un año.
- **Peso de distrito por edificio** (D-V6-64(7)): los ejes de CO₂ y costo de cada edificio se multiplican por \(N\times\) su fracción del total del distrito sin control, para que la media `team_mean` siga a los KPI del distrito.
- **Restricciones fuera de los ejes** (D-V6-64(8)): servicio de VE (`ev_weight` 0,25; déficit en kWh normalizado por la capacidad de la flota del edificio, violación de carga y energía de viaje no servida, cada una en [0, 1]), confort térmico desde 1 ocupante, en bandas de 2 °C sobre la consigna y acotado en `term_bound` (`comfort_weight` 0,25; SPEC-016 D-V6-53) y ciclado del BESS lineal en la energía movida, 1 solo a potencia nominal (`bess_cycle_weight` 0,10).
- **Pago común:** `team_mean` en `CityLearnDecPOMDPEnv`, juego de interés idéntico; todos los agentes reciben la misma recompensa. La mezcla individual/equipo (`team_reward_ratio`) se eliminó y pasarla es un error.
- **Markovianidad:** los términos diarios de flexibilidad dependen de acumuladores del día que ningún agente observa; el estado del crítico de HAPPO y MATD3 los incluye (`CRITIC_EXTRA_NAMES`, §4.5).
- **MAAC:** la recompensa común se estandariza en el *replay* y `reward_scale` 100 del autor actúa como 1/α (D-M3-32); el \(\kappa\) de la función de recompensa sigue siendo 1.

| Escenario | OE | \(w_{\mathrm{flex}}\) | \(w_{\mathrm{carbon}}\) | \(w_{\mathrm{cost}}\) | KPI primario |
|---|---|:---:|:---:|:---:|---|
| **E1** | OE.1 Flexibilidad | **0,60** | 0,15 | 0,25 | `district_daily_peak`, `district_ramping`, `one_minus_load_factor` |
| **E2** | OE.2 CO₂ | 0,25 | **0,60** | 0,15 | `co2_total` |
| **E3** | OE.3 Costos | 0,15 | 0,25 | **0,60** | `bill_cost_total` (factura con cargo de potencia) |

Los pesos salen de `configs/objective_policies.yaml` a través del catálogo `configs/scenarios_recorded.yaml` (tarifa medida `billed`, restricciones `ev_bess_safe`); los KPI, de `configs/evaluation/kpis.yaml`. Los niveles principal/secundario/residual (0,60/0,25/0,15) rotan entre los tres ejes y cada fila suma uno. Es una **suma ponderada jerarquizada compensatoria**, no una optimización lexicográfica.

**Nota metodológica:** la recompensa es el **objetivo de entrenamiento**, **no** el criterio de selección ni el KPI de contrastación. La selección de modelos (SPEC-015 D-M3-28) aplica primero la compuerta de servicio (`excluded_by_service_gate`) y ordena después por el hipervolumen del punto de medias de ganancia por eje en validación; TOPSIS y AHP son descriptivos. Los efectos diferenciales se miden en Cap. 5 con KPI físicos y ganancias de KPI frente a las referencias.

---

## 4.10 Diseño experimental

Campaña `factura_v22` (SPEC-018; `campaign_id` `fresh_iquitos_20261204_factura_v22`, alias `iquitos_factura_v22`; retirada sin lanzarse el 2026-12-05, se conserva como último diseño preparado): 3 algoritmos (HAPPO, MATD3, MAAC) × 3 escenarios (E1, E2, E3) sobre `data/campaigns/iquitos_v6_trial15` (14 edificios, verificado, hash `c427cd73…`), particiones `train_2023`, `validation_2024` y `test_2025`. Cada intento empieza desde cero y entrena en `train_2023` con episodios de 8 760 pasos. Las etapas y su presupuesto (`configs/experiments/iquitos.yaml`, que ya incluye D-18.3; `docs/architecture/runbook.md`):

| Etapa | Escenarios × semillas | Tratamientos | Episodios por tratamiento | Episodios totales |
|---|---|---:|---:|---:|
| `pilot` | E1 × {901, 902, 903} (D-18.3) | 9 | 3 | 27 |
| `hpo_screen` | E1 × {901, 902, 903}, 8 configuraciones por algoritmo (D-18.3) | 72 | 7 | 504 |
| `hpo` | 3 × {901, 902, 903}, 3 configuraciones promovidas por algoritmo | 81 | 20 | 1 620 |
| `confirm` | 3 × 12 semillas (1001–1012), configuración congelada | 108 | 20 | 2 160 |
| `sensitivity` | 3 × {1001, 1002, 1003}, variantes de dominancia 0,55/0,65 | 54 | 20 | 1 080 |

- **Piloto y compuerta robusta (SPEC-015 D-M3-24(6) enmendada, D-M3-36, D-M3-37; D-18.3):** el piloto mide RAM, VRAM y tiempo reales y decide si cada algoritmo aprende. Excluye el calentamiento y las evaluaciones internas (`training_phase`), estima el ruido entre episodios con las 3 semillas (t de Student unilateral al 95 %, (T−1)(n−1) grados de libertad, mínimo del 1 % de \|recompensa sin control\|) y exige además que la evaluación **determinista** del punto de control final de cada unidad supere a la referencia sin control con el mismo *split*, escenario, semilla, horizonte y normalizador. Falla cerrada si falta la fase, la referencia o la evaluación; `prepare` rechaza un piloto con menos de 2 semillas o 2 episodios de entrenamiento. El resultado, `stages/pilot_learning_gate.json`, queda ligado a la campaña y a los sha256 de los intentos; sin él, `hpo_screen` y `hpo` salen con código 3. Detalle en Cap. 3, §3.5.2.
- **HPO por *successive halving* (D-M3-12, D-M3-17; Jamieson & Talwalkar, 2016; Li et al., 2018):** el cribado entrena las 8 configuraciones de cada algoritmo con las 3 semillas; al empezar `hpo`, la CLI las evalúa en `validation_2024` y promueve las ⌈8/3⌉ = 3 mejores factibles de cada uno (`hpo_promotion.json`; 81 de los 216 tratamientos de la rejilla completa).
- **Selección y congelado:** factible en `validation_2024` significa confort y servicio de VE no peores que el RBC; gana la mayor ganancia media de ejes frente al RBC con pesos de un tercio (`uc3m/application/training/fresh_tuning.py`, `SELECTION_RULE`). `confirm` y `sensitivity` exigen `configuration_freezes.json`.
- **Autorización:** la del 2026-12-03 era para `factura_v21`, retirada. `factura_v22` quedó retirada sin lanzarse; la próxima campaña exigirá la autorización por etapa del propietario (FR-018.4; `resource_authorization.authorized_stages` vacío); ninguna etapa se ha lanzado.

Orquestación: CLI `uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage <etapa>`, lanzada desde `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` en Colab. Raíz de artefactos: `outputs/campaigns/<storage_alias>/`, con el alias que fije la configuración de `factura_v22`.

---

## 4.11 Entrenamiento

| Fase | Contenido |
|---|---|
| **Inicialización** | `schema.json` de `train_2023`; escenario E1/E2/E3 con su tarifa medida (`recorded_tariff`); semilla de la etapa; configuración del intento (`resolved_backend_config.json`); verificación de contexto y de entradas de la campaña |
| **Interacción** | Episodios de \(T=8760\) pasos horarios; observación local \(o_i\); acción \(a_i\) en la rejilla de 5 niveles; transición física; recompensa común `team_mean` |
| **Actualización** | Según el backend: on-policy HAPPO; off-policy MATD3 y MAAC (§4.7) |
| **Punto de control** | Al final de cada episodio se guardan pesos, optimizadores, generadores aleatorios, contadores y memoria de experiencias con sha256; un corte de sesión reanuda desde el último episodio completo (SPEC-015 D-M3-14) |
| **Recursos** | Una sola fase `[[HAPPO, MATD3, MAAC]]` en un pool por etapa en una H100; reservas de RAM/VRAM de `native.yaml` (HAPPO 4/1, MATD3 10/1, MAAC 5/4 GiB; D-M3-27) |
| **Terminación** | Cupo de episodios de la etapa; un intento fallido queda como evidencia y la etapa sigue; tres fallos seguidos detienen las admisiones (D-M3-22) |
| **Almacenamiento** | Por intento: `attempt.json`, `child.log`, `learning_evidence.json`, `supervision.json`, `completion.json` y el punto de control |

Aceptación de cada intento: el optimizador aplica actualizaciones con gradientes finitos, los parámetros cambian, la trayectoria alcanza los pasos declarados, existe un punto de control recargable y los términos de VE, BESS y confort no dominan los ejes ponderados (`supervision.max_constraint_dominance_ratio` = 1,0). Motivos de rechazo: `docs/architecture/runbook.md` §5.

---

## 4.12 Evaluación

| Elemento | Especificación |
|---|---|
| **Referencias** | RBC `BasicElectricVehicleRBC_ReferenceController` con el aire acondicionado como se facturó (`RbcPolicy`) y la línea base sin control de CityLearn (`evaluate_objectives`) |
| **Evaluación congelada** | `run_frozen_episode` (`uc3m/adapters/citylearn/policy_inference.py`): política determinista sin actualizaciones, dentro de `recorded_tariff`, sobre la partición completa; solo carga modelos con la semántica de acción vigente (D-M3-44); las referencias actúan en las unidades del canal (D-M3-42) |
| **Traza por paso (D-18.6)** | En `confirm` y `sensitivity` (`evaluation.step_trace_stages`), para los 3 MADRL, la RBC y la referencia sin control: SOC del BESS; por toma, potencia (G2V > 0, V2G < 0), SOC, SOC requerido y clase; carga no desplazable, FV, aire acondicionado, temperatura interior, consigna, ocupación, bloque de punta y precio; acción pedida, enviada y aplicada; recompensa por término. `step_trace_<candidato>.npz` (float32, comprimido) con `.schema.json` y sha256 en `evaluation_manifest.json["step_traces"]`; la lectura verifica el sha256 y los KPI son idénticos con y sin traza. Alimenta las figuras por edificio del tutorial (celdas 8.6 y 8.7). Estado: `revisión` (SPEC-018 WP-TRACE) |
| **Particiones** | Selección solo en `validation_2024`; `test_2025` se evalúa al final, sin selección, y solo después de `model_selection.json` (`require_selection_before_test`) |
| **KPI** | Catálogo `configs/evaluation/kpis.yaml`: 9 indicadores de la tesis (3 ejes × 3 dimensiones), KPI de CityLearn v3 por objetivo y ganancias orientadas de los 26 KPI comparables (12/5/9); los `*_delta` y las razones toman la ganancia de sus totales de control y de línea base (D-M3-28) |
| **Estadística** | `FrozenProtocol.for_algorithms(['HAPPO', 'MATD3', 'MAAC'])` (`uc3m/application/evaluation/fresh_analysis.py`): 12 semillas de confirmación; por punto final confirmatorio (E1 flexibilidad, E2 CO₂, E3 costo), Friedman ómnibus con p por permutación (20 000, semilla 7002; el p asintótico es informativo), 3 pares × 3 ejes = 9 contrastes de Wilcoxon pareados (p exacto, por inversión de signos con empates o ceros), 3 algoritmos × 3 ejes = 9 contrastes de una muestra frente a la RBC y 9 frente a la referencia sin control `no_storage_reference`, con Holm por familia; biserial de rangos pareada y mediana de diferencias como efecto, delta de Cliff y W de Kendall descriptivos; IC 95 % *bootstrap* BCa (10 000 remuestreos) e intervalo t, α = 0,05 (SPEC-015 D-M3-28; potencia y cobertura con n = 12 en §3.5.2) |
| **Selección final** | Un solo ganador en `model_selection.json` (`winner`, `winner_basis`; D-M3-24) entre los que pasan la compuerta de servicio (`excluded_by_service_gate`), por hipervolumen de las medias por eje con IC 95 % (`hypervolume_of_means`, `hypervolume_ci95`); `superiority_claim` solo con base inferencial; si no, «seleccionado para despliegue, sin superioridad estadística» (D-M3-28) |

Este capítulo fija el **contrato de evaluación**; no reporta tablas de resultados ni decisiones de hipótesis.

---

## 4.13 Reproducibilidad

| Dimensión | Valor |
|---|---|
| **Software** | Python 3.9.25 (`.venv39-citylearn-v3`), PyTorch 2.8.0+cu126, CUDA 12.6 |
| **Configuración** | `configs/experiments/iquitos.yaml` (entrada con hash de la campaña), `configs/algorithms/native.yaml`, `configs/scenarios_recorded.yaml`, `configs/evaluation/kpis.yaml` |
| **Hardware** | Validación local en NVIDIA RTX 4060 Laptop 8 GB; etapas de la campaña en Google Colab H100 |
| **Semillas** | Desarrollo 901–903; confirmación 1001–1012; *bootstrap* 7001 |
| **Rutas** | Dataset `data/campaigns/iquitos_v6_trial15/` (verificado, hash `c427cd73…`); artefactos `outputs/campaigns/<storage_alias>/` de `factura_v22`. El dataset anterior `CityLearn/data/datasets/citylearn_iquitos_2023_2025/` está prohibido como entrada (`governance/repository_layout.yaml`) |

---

## 4.14 Validación técnica

### 4.14.1 Suite automatizada

La suite de pruebas (`tests/`) se ejecuta con `.\.venv39-citylearn-v3\Scripts\python.exe -m pytest`. *Histórico (2026-12-03):* el recuento del 2026-07-29 (184 pruebas en `tests/uc3m/` y `tests/citylearn_v3/`) corresponde a la corrida retirada y no se reproduce aquí como evidencia vigente.

### 4.14.2 Controles de integridad operativa

- Acciones en la rejilla de los actuadores; SoC de BESS y VE bajo la física CityLearn; filtros **NaN/Inf** en tensores y CSV del dataset.
- `uc3m.application.training.cli --stage prepare`: escribe el manifiesto y el plan de cada etapa sin entrenar, mide RAM, VRAM y CPU e imprime `phase_plan` y `pool_plan`.
- `python -m tools.ops.audit_modular_training`: auditoría del entrenamiento de la campaña configurada.

La validación de software **no** sustituye el entrenamiento en Colab ni la batería estadística del Cap. 5.

---

## 4.15 Correspondencia OE.1→E1, OE.2→E2, OE.3→E3 y OG→E1+E2+E3

Se citan los elementos definitivos de investigación (sin reformular) y su operacionalización técnica. **Cap. IV no contrastará hipótesis.**

| Alcance | Texto rector (efectos diferenciales) | Escenario / pesos (flex / CO₂ / costo) | Variables / KPI de diseño | Rutas |
|---|---|---|---|---|
| **OE.1** | Determinar y cuantificar los efectos diferenciales de HAPPO, MATD3 y MAAC sobre la **flexibilidad energética (eje E1)** e identificar el algoritmo de mejor desempeño en la comunidad inteligente heterogénea de Iquitos | **E1:** 0,60 / 0,15 / 0,25 | `district_daily_peak`, `district_ramping`, `one_minus_load_factor` | Intentos `E1` de `confirm`; `CityLearnV3MADRLRewardFunction` |
| **OE.2** | … sobre las **emisiones de CO₂ (eje E2)** … | **E2:** 0,25 / 0,60 / 0,15 | `co2_total` (+ ganancias frente a las referencias) | Intentos `E2` de `confirm`; `carbon_intensity.csv` |
| **OE.3** | … sobre los **costos energéticos (eje E3)** … | **E3:** 0,15 / 0,25 / 0,60 | `bill_cost_total` (factura con cargo de potencia, tarifa medida) | Intentos `E3` de `confirm`; `bill_tariff_Building_<b>.csv` |
| **OG** | Determinar y cuantificar los efectos diferenciales … en la **coordinación energética multiobjetivo** … e identificar el algoritmo de mejor desempeño **global** | **E1+E2+E3** (integración) | Ganancia media de ejes frente al RBC con pesos de un tercio (`SELECTION_RULE`, `uc3m/application/training/fresh_tuning.py`) | `outputs/campaigns/<storage_alias>/` de `factura_v22` (`model_selection.json`) |

Tema del título: **coordinación energética multiobjetivo**; mecanismo: **MADRL HAPPO/MATD3/MAAC**; unidad: **comunidad inteligente heterogénea de Iquitos**. La identificación del mejor desempeño pertenece al objetivo y se resuelve con evidencia en Cap. 5; no se anticipa aquí.

---

### Estado del capítulo

Estructura **4.1–4.15 completa** (actualización 2026-12-05: `factura_v22` retirada sin lanzarse; la próxima campaña usará `iquitos_v6_trial24` y `thesis_indicators_v9`. Contenido descrito, `factura_v22`: 14 edificios, trial15 verificado con sus cifras en §4.2.0, 3 MADRL con las correcciones D-M3-29 a D-M3-47, V2G con exportación, recompensa `thesis_indicators_v8` revisada por D-V6-64 con `team_mean`, piloto y cribado con 3 semillas, compuerta robusta y traza por paso). Sin resultados de entrenamiento vigentes. Se conservan como históricos, con su aviso, el inventario de 17 edificios de §4.2.1 y el pipeline del dataset anterior de §4.3.1. Pendiente de consumo en Cap. 5: interpretación de artefactos y contrastación de hipótesis.
