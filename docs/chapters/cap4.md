# Capítulo 4. Desarrollo de la Propuesta

> **Documento de tesis doctoral — desarrollo de la propuesta.** Describe la arquitectura ejecutable, el entorno CityLearn, la formulación Dec-POMDP/CTDE, los algoritmos MADRL, la recompensa multiobjetivo E1/E2/E3 y el diseño experimental de la campaña vigente `factura_v21` (`configs/experiments/iquitos.yaml`). Fuentes: `configs/experiments/iquitos.yaml`, `configs/algorithms/native.yaml`, `docs/architecture/runbook.md`, `CityLearn/citylearn/v3/` (`reward.py`, `thermal.py`), `CityLearn/scripts/train_citylearn_v3_*.py` y `uc3m/`. **No inventar datos.** Este capítulo **no** responde hipótesis, **no** declara algoritmo ganador y **no** interpreta significancia estadística de resultados (Cap. 5).

> **Situación vigente (2026-12-03).** La corrida `madrl_v3_20260627_164047` se retiró el 2026-11-01 y no es evidencia vigente; desde esta actualización solo §4.2.1 (inventario de 17 edificios) y §4.3.1 (pipeline del dataset anterior) la describen, con su aviso histórico; el resto del capítulo describe el estado vigente. La campaña vigente es `factura_v21`, con `data/campaigns/iquitos_v6_trial14`: 14 edificios y 14 agentes (B01, B06 y B11 salen del sitio, SPEC-016 D-V6-62). Compiten HAPPO, MATD3 y MAAC; MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`) y queda como trabajo futuro. La recompensa es `thesis_indicators_v8`, con pago común `team_mean` y ejes normalizados por la corrida sin control (D-M3-25). La rejilla busca `gamma` 0,99/0,999, `hidden_dimension` 128/256 y dos tasas de aprendizaje por algoritmo (D-M3-24). El diagrama de §4.1 muestra el estado vigente; el presupuesto está en `docs/architecture/runbook.md`.

---

## 4.1 Arquitectura general del sistema

La propuesta implementa un sistema de **coordinación energética multiobjetivo** mediante aprendizaje por refuerzo profundo multiagente (MADRL: HAPPO, MATD3 y MAAC) sobre una **comunidad inteligente heterogénea de Iquitos**. El flujo de datos y control es lineal y reproducible:

**datos → CityLearn → comunidad heterogénea → Dec-POMDP → agentes → CTDE → MADRL → recursos controlables → recompensas E1/E2/E3 → entrenamiento → evaluación → artefactos.**

```mermaid
flowchart LR
  A[Datos SEAI / PVGIS / NASA / TOU] --> B[CityLearn v2 + fork A1–A4]
  B --> C[Comunidad heterogénea 14 edificios]
  C --> D[Dec-POMDP N=14]
  D --> E[Agentes edificio]
  E --> F[CTDE]
  F --> G[MADRL HAPPO/MATD3/MAAC]
  G --> H[BESS / tomas VE / aire acondicionado]
  H --> I[Reward E1/E2/E3]
  I --> J[Entrenamiento 3×3 factura_v21]
  J --> K[Evaluación + baseline v2]
  K --> L[Artefactos outputs/]
```

### 4.1.1 Frontera heredada frente a aportes de la tesis

| Componente | Frontera | Rol |
|---|---|---|
| Física CityLearn v2 (edificios, BESS, PV, EV, KPIs `evaluate_v2`) | **Heredada** (Nweye et al., 2024) | Simulador base; referencias sin control y RBC (`BasicElectricVehicleRBC_ReferenceController`) |
| Dataset `iquitos_v6_trial14` | **Aporte tesis** (`tools/dataset/build_fresh_campaign_dataset.py`) | 14 edificios SEAI con facturas medidas, 26 304 h (2023-2025; D-V6-62) |
| Extensiones A1–A4 (Arrhenius, PV IEC, pico OSINERGMIN, `CarbonIntensityModel`) | **Aporte tesis** (fork) | Realismo tropical / red aislada |
| Capa v3 Dec-POMDP + wrappers CTDE | **Aporte tesis** (`citylearn/v3/`, `dec_pomdp.py`) | Observabilidad parcial y estado centralizado |
| `CityLearnV3MADRLRewardFunction` (E1/E2/E3) | **Aporte tesis** | Operacionalización OE.1–OE.3 |
| Backends HARL / off-policy / MAAC | **Heredados** (`external/`) | Algoritmos; no se editan |
| Wrappers + `train_citylearn_v3_*.py` + adaptador común | **Aporte tesis** | Puente CityLearn ↔ backends |
| Orquestación Colab / validadores / tesis Word | **Aporte tesis** (`scripts/`, `tools/`) | Reproducibilidad y evidencia |

El paquete `uc3m/` (BACT, HPHI, `EmpiricalProtocol`) constituye **sustento de diseño**; los intentos de la campaña se lanzan con la CLI `uc3m.application.training.cli` y entrenan con los backends nativos, no con esa fachada.

---

## 4.2 Comunidad inteligente heterogénea

La unidad experimental es la comunidad de **14 edificios** institucionales/comerciales del SEAI (Iquitos; `iquitos_v6_trial14`, sin B01, B06 ni B11, SPEC-016 D-V6-62), tipológicamente heterogénea en área, demanda, PV, BESS y flota EV. El `schema.json` de `iquitos_v6_trial14` (reconstruido el 2026-12-03) da PV **4 768,3 kWp**, BESS **19 031,1 kWh**, **140** tomas de carga VE (62 bidireccionales de camioneta y 78 de solo carga) y **131** VE. La tabla de §4.2.1 es el inventario de la versión anterior de 17 edificios (histórica).

### 4.2.1 Inventario cuantitativo de los 17 edificios (versión anterior del dataset, histórico)

> **HISTÓRICO (2026-12-03):** esta tabla describe el dataset retirado de 17 edificios (185 tomas, BESS 26 266 kWh, FV 48 790,9 kWp, 17 lavadoras controladas). El sitio vigente es `data/campaigns/iquitos_v6_trial14`: 14 edificios (B01, B06 y B11 salen, SPEC-016 D-V6-62), 140 tomas de VE (62 bidireccionales de camioneta por V2L/V2B y 78 de solo carga), 131 VE, BESS 19 031,1 kWh y FV 4 768,3 kWp; sus dimensiones Dec-POMDP están en Cap. 2, Tabla 2.A.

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
| **Controlables (acción MADRL)** | `electrical_storage` (BESS), `electric_vehicle_storage` × \(n_i^{\mathrm{ch}}\) (VE; descarga V2L/V2B solo en camionetas), `cooling_device` (aire acondicionado, modelo 5R1C; SPEC-016 D-V6-1, D-V6-52, D-V6-53) | Setpoints en \([-1,1]\) por canal |
| **Exógenas (no actuadas)** | Precio TOU/RTP (`pricing.csv`), intensidad de carbono CI ∈ [0,6715; 0,790] kgCO₂/kWh (`carbon_intensity.csv`), meteorología (`weather.csv`: T, RH, irradiancia, viento), carga no desplazable residual | Observables; entran en \(o_i\) y en \(R\), no en \(a_i\) |

La generación PV es física determinista condicionada por GHI/temperatura (aporte A2); el agente no fija potencia PV, solo reacciona vía almacenamiento, VE y aire acondicionado. La lavadora dejó de ser acción y su energía queda en la carga base (SPEC-016 D-V6-1).

---

## 4.3 Datos y preprocesamiento

### 4.3.1 Origen y periodo

> **HISTÓRICO (2026-12-03):** este apartado describe el pipeline del dataset retirado `citylearn_iquitos_2023_2025` (con `Washing_Machine_*.csv`). El dataset vigente es `data/campaigns/iquitos_v6_trial14`, construido con `tools/dataset/build_fresh_campaign_dataset.py` (Cap. 3 §3.4).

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

En la campaña vigente (`factura_v21`, 2026-12-03) solo A1 actúa: el BESS se degrada con la temperatura exterior de cada paso. A2 queda inactivo por diseño, porque la generación PV del dataset ya incluye la pérdida térmica (pvlib SAPM, D-V6-9); A3 equivale al original en datos horarios (el cargo por potencia lo modela `citylearn/v3/bill.py`); A4 no se usa: el dataset aplica un factor de carbono constante de 0,6669 kgCO₂/kWh. Detalle en `docs/thesis/aportes.md`.

Documentación: `docs/thesis/aportes.md`; arquitectura: `docs/architecture/flujo.md` §4b.

---

## 4.5 Formulación Dec-POMDP

El control distrital se formula como Dec-POMDP cooperativo:

\[
\mathcal{M}=\langle\mathcal{S},\{\mathcal{A}_i\}_{i=1}^{14},\mathcal{T},R,\{\mathcal{O}_i\}_{i=1}^{14},\Omega,\gamma,T\rangle
\]

Implementación: `CityLearn/citylearn/dec_pomdp.py`, fábrica `citylearn/v3/`, adaptador `CityLearn/scripts/citylearn_v3_training_common.py`. Dimensiones medidas el 2026-12-03 con `make_citylearn_v3_env` sobre `iquitos_v6_trial14` (`central_agent=False`; Cap. 2, Tabla 2.A).

| Símbolo | Mapeo físico | Valor Iquitos |
|---|---|---|
| \(N\) | Agentes-edificio | **14** |
| \(\mathcal{S}\) | Estado CTDE \(s=[o_1,\ldots,o_{14}]\) | \(\lvert\mathcal{S}\rvert=d_s=\sum_i d_{o_i}=\mathbf{516}\) |
| \(o_i\in\mathcal{O}_i\) | Observación local (calendario, meteo, carga, térmica, PV, SoC BESS, tomas VE agregadas por clase de vehículo (SPEC-016 D-V6-49), precio, CI) | \(d_{o_i}\in[\mathbf{29},\mathbf{39}]\) |
| \(a_i\in\mathcal{A}_i\) | BESS + aire acondicionado + VE×\(n_i^{\mathrm{ch}}\) | \(d_{a_i}=2+n_i^{\mathrm{ch}}\in[\mathbf{4},\mathbf{26}]\); \(\sum_i d_{a_i}=\mathbf{168}\) |
| \(R\) | Recompensa común cooperativa `thesis_indicators_v8` | `team_mean`: todos los agentes reciben la misma recompensa (SPEC-015 D-M3-25) |
| \(\gamma\) | Descuento | **0,99 / 0,999** (rejilla de HPO, `configs/algorithms/native.yaml`; SPEC-015 D-M3-24) |
| \(T\) | Horizonte por episodio | **8 760** pasos (1 año horario) |
| \(\mathcal{T},\Omega\) | Física CityLearn + observación schema | Transición horaria; observabilidad parcial estricta |

Agregación cooperativa vigente (`team_mean`, SPEC-015 D-M3-25): \(r_i=\mathrm{mean}_j(\mathrm{reward}_j)\) para todo \(i\). Histórico (2026-12-03): la corrida retirada `madrl_v3_20260627_164047` (12 corridas) usaba la mezcla siguiente, que ya no se aplica:

\[
\mathrm{mixed}_i=(1-r_{\mathrm{team}})\,\mathrm{reward}_i+r_{\mathrm{team}}\cdot\mathrm{mean}_j(\mathrm{reward}_j),\quad r_{\mathrm{team}}=0{,}70.
\]

El distrito **no** es un agente adicional: entra por el crítico CTDE (\(s\)) y por KPIs agregados `evaluate_v2`.

---

## 4.6 CTDE

**Entrenamiento centralizado / ejecución descentralizada:**

- **Centralizado (train):** el crítico (o mezcla Q, según backend) recibe información conjunta —en la práctica el estado CTDE \(s\in\mathbb{R}^{516}\) (Tabla 2.A) o su equivalente por wrapper— para estabilizar el crédito multiagente.
- **Descentralizado (exec):** cada política \(\pi_i(a_i\mid o_i)\) actúa solo con \(o_i\); no hay comunicación entre edificios en despliegue.
- Post-entrenamiento solo persisten las políticas locales.

| Algoritmo | Lectura CTDE en esta tesis |
|---|---|
| HAPPO | On-policy; actor local por edificio; crítico centralizado con el estado CTDE (`CityLearnHARLEnv`) |
| MATD3 | Off-policy determinístico; una política por edificio con críticos que reciben observaciones y acciones conjuntas (`CityLearnOffPolicyVecEnv`) |
| MAAC | Crítico con atención multicabeza sobre los agentes; actores locales (`CityLearnMAACVecEnv`) |

---

## 4.7 Algoritmos MADRL

Los backends residen en `external/` y no se editan; la tesis aporta wrappers (`CityLearn/scripts/citylearn_v3_training_common.py`) y lanzadores `CityLearn/scripts/train_citylearn_v3_{happo,matd3,maac}.py`, que la CLI de la campaña (`uc3m.application.training.cli`) ejecuta mediante `uc3m/adapters/algorithms/native_entrypoint.py`. Cada backend conserva la regla de actualización de sus autores salvo los cambios declarados en `configs/algorithms/native.yaml` (`declared_limitations`). Sustento teórico de la adecuación: Cap. 2.

| Algoritmo | Wrapper | Backend | Paradigma | Acción |
|---|---|---|---|---|
| HAPPO | `CityLearnHARLEnv` | `external/HARL` | on-policy CTDE, actualización secuencial | continua, redondeada a la rejilla común de 5 niveles por equipo |
| MATD3 | `CityLearnOffPolicyVecEnv` | `external/off-policy` | off-policy determinístico (TD3 multiagente) | continua, redondeada a la rejilla de 5 niveles |
| MAAC | `CityLearnMAACVecEnv` | `external/MAAC` | crítico con atención | multidiscreta: un nivel de 5 por equipo |

La rejilla común de 5 niveles por equipo es la misma para los tres (SPEC-015 D-M3-7, D-M3-9, D-M3-10). Las salidas continuas se rellenan hasta el mayor número de equipos y las que no tienen equipo en su edificio se cortan antes del simulador (D-M3-6).

### 4.7.1 HAPPO

Actualización secuencial con región de confianza para agentes heterogéneos (`train_citylearn_v3_happo.py`). Razón conjunta del autor (`action_aggregation` `prod`) solo sobre los equipos reales, recorte de gradiente 10, 5 épocas de PPO y 4 minilotes por episodio de 8 760 pasos (SPEC-015 D-M3-24).

### 4.7.2 MATD3

Doble crítico, *policy delay* y ruido sobre el objetivo (`train_citylearn_v3_matd3.py`). Una política por edificio, una actualización por paso del entorno, ruido de exploración 0,25 (medio nivel de la rejilla), lote 256, memoria total de 613 200 transiciones (43 800 por política) y 3 episodios aleatorios de calentamiento fuera del presupuesto de entrenamiento (SPEC-015 D-M3-24).

### 4.7.3 MAAC

Crítico con atención multicabeza sobre los 14 agentes (`train_citylearn_v3_maac.py`). Esquema del autor: memoria de hasta 10⁶ transiciones, lote 1 024, 4 actualizaciones cada 100 pasos, recompensa escalada por 100 y normalizada al muestrear.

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
a_{i,t}=\big(a_i^{\mathrm{BESS}}(t),\,a_{i,1}^{\mathrm{EV}}(t),\ldots,a_{i,n_i^{\mathrm{ch}}}^{\mathrm{EV}}(t),\,a_i^{\mathrm{AC}}(t)\big)\in[-1,1]^{d_{a_i}}.
\]

### 4.8.1 BESS

- **Modelo:** batería CityLearn v2 + degradación A1 (C-rate y Arrhenius).
- **Límites:** capacidad/potencia por edificio en el `schema.json` de `iquitos_v6_trial14`; SoC acotado por la física del `Battery`.
- **Acción:** `electrical_storage` ∈ \([-1,1]\) (carga/descarga normalizada).
- **Inventario distrital:** 19 031,1 kWh en los 14 edificios de `iquitos_v6_trial14`.

### 4.8.2 EV / V2G

- **Modelo:** 140 tomas de VE y 131 VE en `iquitos_v6_trial14`. Las 62 tomas de camioneta son bidireccionales por V2L/V2B detrás del medidor (SPEC-016 D-V6-32, D-V6-45); las 78 de motos y mototaxis solo cargan de la red al vehículo.
- **Límites:** potencia por toma en el `schema.json`; SoC, llegada/salida y ventana operativa entran en la observación agregada por clase de vehículo (SPEC-016 D-V6-49).
- **Acción:** `electric_vehicle_storage` por cargador ∈ \([-1,1]\); la parte negativa (descarga) solo actúa en las tomas de camioneta.

### 4.8.3 Aire acondicionado

- **Modelo:** edificio térmico ISO 13790 5R1C (`ISO13790Building`, `CityLearn/citylearn/v3/thermal.py`; SPEC-016 D-V6-52, D-V6-53). La lavadora dejó de ser acción y su energía queda en la carga base (SPEC-016 D-V6-1).
- **Límites:** potencia eléctrica nominal del `cooling_device` del edificio; un termostato detiene el equipo en el borde inferior de la banda de confort (SPEC-015 D-M3-23).
- **Acción:** `cooling_device` = fracción de la potencia eléctrica nominal del equipo; los valores negativos se tratan como 0 (no hay calefacción en Iquitos).
- Las cargas residuales no desplazables permanecen **exógenas**.

---

## 4.9 Función de recompensa E1/E2/E3

Clase `CityLearnV3MADRLRewardFunction` (`CityLearn/citylearn/v3/reward.py`), perfil `thesis_indicators_v8` (SPEC-015 D-M3-25), común a los tres MADRL (`happo_thesis_indicators_v8`, `matd3_thesis_indicators_v8`, `maac_thesis_indicators_v8`, con los mismos parámetros):

\[
\mathrm{reward}_i(t)=\mathrm{reward\_scale}\cdot\Big[\sum_{e\in\{\mathrm{flex},\mathrm{carbon},\mathrm{cost}\}} w_e\,\frac{\mathrm{axis}_{e,i}(t)}{\mathrm{ref}_e}+\mathrm{ev}_i+\mathrm{bess}_i+\mathrm{comfort}_i\Big],\qquad \mathrm{reward\_scale}=1.
\]

- **Ejes:** cada eje reúne un término denso por indicador de la tesis, con subpesos de un tercio. Flexibilidad: `daily_peak`, `ramp` y `load_factor` (`dso_excess` pendiente, peso 0). CO₂: `carbon_net`, `carbon_delta` y `carbon_ci_import`. Costo: `cost_net`, `cost_delta` y `cost_peak_billing` (`cost_price_signal` pendiente, peso 0).
- **Normalización (D-M3-25):** cada término y cada eje se dividen por su magnitud media en la corrida sin control del tramo cargado (`set_baseline_series`). La referencia de costo incluye la facturación de punta y `carbon_ci_import` tiene referencia propia (correcciones A1/A6 de la auditoría del 2026-12-03). Sin control, la magnitud media de cada eje ponderado es igual a su peso: medido sobre `iquitos_v6_trial14`, `train_2023` completo (8 760 pasos), en E1, E2 y E3; `daily_peak` satura en el 11 % de los pasos-edificio.
- **Restricciones fuera de los ejes:** servicio de VE (`ev_weight` 0,25), confort térmico en horas ocupadas (`comfort_weight` 0,25; SPEC-016 D-V6-53) y ciclado del BESS (`bess_cycle_weight` 0,10).
- **Pago común:** `team_mean`, juego de interés idéntico; todos los agentes reciben la misma recompensa. La mezcla individual/equipo (`team_reward_ratio`) se eliminó y pasarla es un error.

| Escenario | OE | \(w_{\mathrm{flex}}\) | \(w_{\mathrm{carbon}}\) | \(w_{\mathrm{cost}}\) | KPI primario |
|---|---|:---:|:---:|:---:|---|
| **E1** | OE.1 Flexibilidad | **0,60** | 0,15 | 0,25 | `district_daily_peak`, `district_ramping`, `one_minus_load_factor` |
| **E2** | OE.2 CO₂ | 0,25 | **0,60** | 0,15 | `co2_total` |
| **E3** | OE.3 Costos | 0,15 | 0,25 | **0,60** | `bill_cost_total` (factura con cargo de potencia) |

Los pesos salen de `configs/objective_policies.yaml` a través del catálogo `configs/scenarios_recorded.yaml` (tarifa medida `billed`, restricciones `ev_bess_safe`); los KPI, de `configs/evaluation/kpis.yaml`. Los niveles principal/secundario/residual (0,60/0,25/0,15) rotan entre los tres ejes y cada fila suma uno. Es una **suma ponderada jerarquizada compensatoria**, no una optimización lexicográfica.

**Nota metodológica:** la recompensa es la señal de entrenamiento, **no** el KPI de contrastación. Los efectos diferenciales se miden en Cap. 5 con KPI físicos y ganancias de KPI frente a las referencias.

---

## 4.10 Diseño experimental

Campaña `fresh_iquitos_20261203_factura_v21` (alias `iquitos_factura_v21`): 3 algoritmos (HAPPO, MATD3, MAAC) × 3 escenarios (E1, E2, E3) sobre `data/campaigns/iquitos_v6_trial14` (14 edificios), particiones `train_2023`, `validation_2024` y `test_2025`. Cada intento empieza desde cero y entrena en `train_2023` con episodios de 8 760 pasos. Las etapas y su presupuesto (`configs/experiments/iquitos.yaml`; `docs/architecture/runbook.md`):

| Etapa | Escenarios × semillas | Tratamientos | Episodios por tratamiento | Episodios totales |
|---|---|---:|---:|---:|
| `pilot` | E1 × 901 | 3 | 3 | 9 |
| `hpo_screen` | E1 × 901, 8 configuraciones por algoritmo | 24 | 7 | 168 |
| `hpo` | 3 × {901, 902, 903}, 3 configuraciones promovidas por algoritmo | 81 | 20 | 1 620 |
| `confirm` | 3 × 12 semillas (1001–1012), configuración congelada | 108 | 20 | 2 160 |
| `sensitivity` | 3 × {1001, 1002, 1003}, variantes de dominancia 0,55/0,65 | 54 | 20 | 1 080 |

- **Piloto:** mide RAM, VRAM y tiempo reales y aplica la compuerta de aprendizaje: cada algoritmo debe mejorar su recompensa media entre el primer y el último episodio (`stages/pilot_learning_gate.json`; D-M3-24).
- **HPO por *successive halving* (D-M3-12):** el cribado entrena una vez las 8 configuraciones de cada algoritmo; al empezar `hpo`, la CLI las evalúa en `validation_2024` y promueve las ⌈8/3⌉ = 3 mejores factibles de cada uno (`hpo_promotion.json`; 81 de los 216 tratamientos de la rejilla completa).
- **Selección y congelado:** factible en `validation_2024` significa confort y servicio de VE no peores que el RBC; gana la mayor ganancia media de ejes frente al RBC con pesos de un tercio (`uc3m/application/training/fresh_tuning.py`, `SELECTION_RULE`). `confirm` y `sensitivity` exigen `configuration_freezes.json`.
- **Autorización:** pilot, hpo_screen y hpo están autorizados por el propietario (3 de diciembre de 2026) y se encadenan sin corte; confirm y sensitivity exigen una autorización explícita aparte.

Orquestación: CLI `uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage <etapa>`, lanzada desde `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` en Colab. Raíz de artefactos: `outputs/campaigns/iquitos_factura_v21/`.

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
| **Evaluación congelada** | `run_frozen_episode` (`uc3m/adapters/citylearn/policy_inference.py`): política determinista sin actualizaciones, dentro de `recorded_tariff`, sobre la partición completa |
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
| **Rutas** | Dataset `data/campaigns/iquitos_v6_trial14/`; artefactos `outputs/campaigns/iquitos_factura_v21/`. El dataset anterior `CityLearn/data/datasets/citylearn_iquitos_2023_2025/` está prohibido como entrada (`governance/repository_layout.yaml`) |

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
| **OG** | Determinar y cuantificar los efectos diferenciales … en la **coordinación energética multiobjetivo** … e identificar el algoritmo de mejor desempeño **global** | **E1+E2+E3** (integración) | Ganancia media de ejes frente al RBC con pesos de un tercio (`SELECTION_RULE`, `uc3m/application/training/fresh_tuning.py`) | `outputs/campaigns/iquitos_factura_v21/` (`model_selection.json`) |

Tema del título: **coordinación energética multiobjetivo**; mecanismo: **MADRL HAPPO/MATD3/MAAC**; unidad: **comunidad inteligente heterogénea de Iquitos**. La identificación del mejor desempeño pertenece al objetivo y se resuelve con evidencia en Cap. 5; no se anticipa aquí.

---

### Estado del capítulo

Estructura **4.1–4.15 completa** (actualización 2026-12-03, `factura_v21`: 14 edificios, 3 MADRL, diseño 3×3 por etapas, recompensa `thesis_indicators_v8` con `team_mean`). Se conservan como históricos, con su aviso, el inventario de 17 edificios de §4.2.1 y el pipeline del dataset anterior de §4.3.1. Pendiente de consumo en Cap. 5: interpretación de artefactos y contrastación de hipótesis.
