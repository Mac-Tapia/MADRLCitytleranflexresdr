# Arquitectura profesional y flujo de trabajo CityLearn v3 MADRL

Proyecto: **Multi-agente de aprendizaje por refuerzo profundo para gestion coordinada de flexibilidad energetica, emisiones de carbono y eficiencia economica en comunidades inteligentes**.

Este documento describe la arquitectura **real implementada** en el repositorio actual. No representa una arquitectura conceptual independiente: cada bloque apunta a rutas, scripts, backends, salidas y flujos existentes en el proyecto.

Fuente operativa vigente: `docs/architecture/runbook.md`, `docs/workflow_manifest.json` y `specs/018-campana-factura-v22/spec.md`. La campaña escribe sus artefactos en la raíz de la CLI, `outputs/campaigns/<storage_alias>/`, y copia cada intento verificado a Drive. En las secciones históricas 1 a 19, `<OutputRoot>` era la raíz de salida del lanzador retirado.

> **Situación vigente (2026-12-04).** `factura_v21` (preparada, nunca lanzada) quedó retirada el 2026-12-04 y la sustituye `factura_v22` (SPEC-018), en preparación y **sin ningún entrenamiento**. Usará `data/campaigns/iquitos_v6_trial15`, en reconstrucción (D-18.7, D-18.9, D-18.10); hasta que el integrador propague su hash, `configs/experiments/iquitos.yaml` conserva el `campaign_id` de v21 y `iquitos_v6_trial14`. El sitio tiene 14 edificios y 14 agentes: B01, B06 y B11 salen por tener datos modelados (SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO, MATD3 y MAAC; MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26) y queda como trabajo futuro. Las camionetas de los 14 edificios hacen V2G con exportación, pagada con el componente de generación (D-18.4, D-18.5, D-18.9; supuesto de diseño sin base legal vigente). Se entrena con la CLI `uc3m.application.training.cli` desde el tutorial de Colab, por etapas (`pilot`, `hpo_screen`, `hpo`, `confirm`, `sensitivity`), con el piloto y el cribado sobre 3 semillas y una compuerta robusta entre ellos (D-18.3); ver `docs/architecture/runbook.md`. El plano maestro (§0) muestra la campaña vigente. Las secciones 1 a 19 describen el lanzador local `-Scenario ALL`, el dataset horario anterior de 17 edificios, los 4 MADRL con MASAC y las corridas v3/v4, retiradas el 2026-11-01: son registro histórico.

## 0. Plano maestro de seguimiento del proyecto

Este plano es la lectura principal del proyecto. Se sigue de izquierda a derecha: empieza en el problema de tesis y el dataset, pasa por CityLearn v2, la capa CityLearn v3, los tres MADRL que compiten en `factura_v22`, los tres ejes, la compuerta robusta del piloto, los artefactos de entrenamiento, la evaluacion, las lineas base (sin control y RBC) y termina en los resultados comparativos para la tesis.

```mermaid
flowchart LR
    START([Inicio del proyecto<br/>problema de investigacion])
    PLAN["Plan de tesis y diagnostico<br/>Plan_Tesis_MADRL_Diagnostico_v17.pdf<br/>docs/chapters/cap1_objetivos.md"]
    DATA["Dataset factura_v22<br/>data/campaigns/iquitos_v6_trial15<br/>(en reconstruccion)<br/>14 edificios Iquitos + VE G2V/V2G"]
    V2["CityLearn v2 base<br/>CityLearn/citylearn<br/>simulador + KPIs v2"]
    V3["CityLearn v3 implementado<br/>CityLearn/citylearn/v3<br/>environment + objectives + config"]
    REW["Reward v3 MADRL<br/>perfil thesis_indicators_v8 (D-V6-64)<br/>pesos por eje + pago comun team_mean"]
    ADAPT["Adaptador MADRL comun<br/>citylearn_v3_training_common.py<br/>Dec-POMDP + CTDE: state() con 3 extras del critico"]
    ALGS["3 MADRL en factura_v22<br/>HAPPO, MATD3, MAAC"]
    LAUNCH{"CLI de campana<br/>uc3m.application.training.cli<br/>piloto, cribado, HPO, confirmacion"}
    GATE{"Compuerta robusta del piloto<br/>3 semillas, sin calentamiento,<br/>evaluacion determinista vs sin control<br/>stages/pilot_learning_gate.json"}

    E1["OE1 / E1<br/>Flexibilidad energetica<br/>KPIs: peak, ramping, load factor,<br/>PV, bateria, EV"]
    E2["OE2 / E2<br/>Emisiones CO2<br/>KPIs: carbon_emissions,<br/>control, baseline, delta"]
    E3["OE3 / E3<br/>Costos energeticos<br/>KPIs: electricity_cost,<br/>cost_peak, price deviation"]

    TRAIN["Entrenamiento GPU<br/>PyTorch CUDA<br/>episodios + checkpoints"]
    MON["Monitor del tutorial<br/>celdas 7.2 y 7.6<br/>intentos, RAM, VRAM, GPU, CPU"]
    ART["Artefactos por intento<br/>outputs/campaigns/&lt;storage_alias&gt;<br/>attempt.json, learning_evidence.json,<br/>completion.json, data/trace.csv, checkpoints"]
    EVAL["Evaluacion congelada determinista<br/>KPIs por eje + figuras<br/>traza por paso en confirm y sensitivity<br/>step_trace_*.npz (D-18.6)"]
    B2["Lineas base<br/>sin control + RBC<br/>uc3m/application/evaluation/baselines.py"]
    CMP["Seleccion del modelo<br/>un solo winner (D-M3-24)<br/>inferencial o mayor hipervolumen"]
    FIN([Fin del flujo<br/>evidencia para tesis<br/>tablas + graficas + conclusiones])

    START -->|1. define alcance| PLAN
    PLAN -->|2. selecciona datos| DATA
    DATA -->|3. alimenta simulador| V2
    V2 -->|4. se conserva y extiende| V3
    V3 -->|5. expone entorno multiagente| REW
    REW -->|6. entrega recompensa especifica| ADAPT
    ADAPT -->|7. conecta wrappers| ALGS
    ALGS -->|8. invoca scripts| LAUNCH
    LAUNCH -->|8b. piloto E1 x 3 semillas| GATE
    GATE -->|9a. aprueba: cribado y HPO| E1
    GATE -->|9b. aprueba| E2
    GATE -->|9c. aprueba| E3
    E1 --> TRAIN
    E2 --> TRAIN
    E3 --> TRAIN
    TRAIN -->|10. escribe progreso| MON
    TRAIN -->|11. guarda salidas| ART
    ART -->|12. calcula KPIs| EVAL
    V2 -->|baseline comparable| B2
    B2 --> CMP
    EVAL --> CMP
    CMP -->|13. resultados finales| FIN

    classDef start fill:#ecfeff,stroke:#0891b2,color:#0f172a,stroke-width:2px;
    classDef data fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px;
    classDef core fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px;
    classDef madrl fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px;
    classDef axis fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px;
    classDef train fill:#ffedd5,stroke:#b45309,color:#0f172a,stroke-width:2px;
    classDef eval fill:#fee2e2,stroke:#b91c1c,color:#0f172a,stroke-width:2px;
    classDef finish fill:#f1f5f9,stroke:#334155,color:#0f172a,stroke-width:2px;

    class START start;
    class FIN finish;
    class PLAN,DATA data;
    class V2,V3,REW,ADAPT core;
    class ALGS,LAUNCH,GATE madrl;
    class E1,E2,E3 axis;
    class TRAIN,MON,ART train;
    class EVAL,B2,CMP eval;
```

### Seguimiento verificable por etapa

| Paso | Caja del flujo | Archivo o ruta que confirma la etapa | Resultado esperado |
|---|---|---|---|
| 1 | Plan y diagnostico | `Plan_Tesis_MADRL_Diagnostico_v17.pdf`, `docs/chapters/cap1_objetivos.md` | Objetivos y tres ejes definidos. |
| 2 | Dataset | `data/campaigns/iquitos_v6_trial15/` (en reconstrucción; `dataset_acceptance.json` con todas las puertas, incluida `every_building_g2v_and_v2g`, FR-018.3) | 14 edificios reales de Iquitos con facturas medidas + VE con G2V y V2G con exportación (D-V6-62, D-V6-63). Hasta propagar su hash la configuración usa trial14. |
| 3 | CityLearn v2 base | `CityLearn/citylearn` | Simulador y KPIs v2 conservados. |
| 4 | CityLearn v3 | `CityLearn/citylearn/v3/objectives.py`, `CityLearn/citylearn/v3/environment.py` | Objetivos OE1/OE2/OE3 y entorno v3. |
| 5 | Reward v3 | `CityLearn/citylearn/v3/reward.py` | Perfil `thesis_indicators_v8`, común a los MADRL, con términos y ejes normalizados por la corrida sin control (D-M3-25) y la revisión de D-V6-64 (delta con peso 0, cargo por potencia en moneda, `term_bound`, peso de distrito). |
| 6 | Adaptador Dec-POMDP/CTDE | `CityLearn/citylearn/dec_pomdp.py`, `CityLearn/scripts/citylearn_v3_training_common.py` | Observación \(d_{o_i}=21+5c_i\), `state()` con 3 extras solo del crítico, rejilla de 5 niveles (BESS −1/−0,25/0/0,25/1), reescalado a′ de HAPPO y MATD3, trazas y artefactos. |
| 7 | 3 MADRL | `uc3m/adapters/algorithms/native_entrypoint.py`, `configs/algorithms/native.yaml` | Compiten HAPPO, MATD3 y MAAC (D-M3-26), con las correcciones declaradas D-M3-29 a D-M3-33. |
| 8 | CLI de campaña | `uc3m/application/training/cli.py`, `configs/experiments/iquitos.yaml` | Etapas `pilot` (E1 × 3 semillas), `hpo_screen` (72 intentos), `hpo`, `confirm` y `sensitivity`; una sola fase `[[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27; D-18.3). |
| 8b | Compuerta robusta del piloto | `uc3m/application/training/pilot_gate.py`, `stages/pilot_learning_gate.json` | Tendencia sin calentamiento con ruido estimado entre semillas y evaluación determinista mejor que la referencia sin control; sin aprobarla, `hpo_screen` y `hpo` salen con código 3 (D-M3-24(6), D-M3-36). |
| 9 | Monitor | Celdas 7.2 y 7.6 de `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` | Estado de los intentos y uso de RAM, VRAM, GPU y CPU. |
| 10 | Artefactos | `outputs/campaigns/<storage_alias>/` (raíz de la CLI, copiada a Drive) | `campaign_manifest.json`, `stages/`, y por intento `attempt.json`, `learning_evidence.json`, `completion.json`, trace y checkpoints. |
| 10b | Traza de evaluación por paso | `evaluation_manifest.json["step_traces"]`, `step_trace_<candidato>.npz` + `.schema.json` | Solo en `confirm` y `sensitivity` (`evaluation.step_trace_stages`): por paso y candidato (3 MADRL, RBC, sin control) SOC, potencia por toma, cargas, FV, clima interior, precio, acción pedida/enviada/aplicada y recompensa por término; sha256 verificado al leer (D-18.6, estado `revisión`). |
| 11 | Líneas base | `uc3m/application/evaluation/baselines.py`, `uc3m/adapters/citylearn/policy_inference.py` | Sin control (con la carga de VE sin gestión, D-18.10) y RBC sobre el mismo dataset, actuando en las unidades del canal (D-M3-42). |
| 12 | Selección | `uc3m/application/evaluation/model_selection.py` | Un solo `winner` (D-M3-24): inferencial o, si no se detecta, mayor hipervolumen medio en validación (`winner_basis`). |
| 13 | Fin | `outputs/campaigns/<storage_alias>/`, `tools/eval/build_campaign_statistical_report.py` | Evidencia final para tesis (aún no existe: `factura_v22` no se ha entrenado). |

## 1. Lectura del proyecto de inicio a fin

> Histórico (2026-12-03): desde aquí hasta la sección 19 el documento describe el lanzador local retirado, el dataset anterior de 17 edificios, los 4 MADRL y las 12 corridas de las versiones v3/v4. El estado vigente está en la sección 0 y en `docs/architecture/runbook.md`.

El proyecto inicia en el dataset real Iquitos 2023-2025 con 17 edificios y EV, conserva el simulador base CityLearn v2, agrega una capa CityLearn v3 para Dec-POMDP, CTDE, objetivos y artefactos, conecta cuatro backends MADRL oficiales mediante wrappers, ejecuta los tres ejes E1/E2/E3 con `-Scenario ALL`, guarda resultados por algoritmo/eje y finaliza con evaluacion, figuras, benchmark CityLearn v2 y comparador v2 vs v3.

```mermaid
flowchart LR
    A["Inicio del estudio<br/>Problema: gestion coordinada<br/>de comunidad energetica inteligente"]
    B["Dataset oficial<br/>CityLearn/data/datasets/<br/>citylearn_iquitos_2023_2025/schema.json"]
    C["Nucleo CityLearn v2<br/>CityLearn/citylearn<br/>simulador, edificios, DERs, EVs, KPIs v2"]
    D["Capa CityLearn v3<br/>CityLearn/citylearn/v3<br/>environment.py, config.py, objectives.py, backends.py"]
    E["Adaptador comun MADRL<br/>CityLearn/scripts/citylearn_v3_training_common.py"]
    F["4 scripts de entrenamiento<br/>HAPPO, MASAC, MATD3, MAAC"]
    G["Launcher oficial<br/>launch_citylearn_v3_official_training.ps1<br/>-Scenario ALL"]
    H["12 corridas por etapas<br/>E1/E2/E3 x 4 MADRL"]
    I["Artefactos por corrida<br/>results.json, timeseries.csv,<br/>trace.csv, checkpoints, figures"]
    J["Benchmark CityLearn v2<br/>benchmark_citylearn_v2_agents.py"]
    K["Comparador v2 vs v3<br/>compare_citylearn_v2_vs_v3_madrl.py"]
    L["Fin<br/>evidencia para tesis:<br/>KPIs, tablas, graficas y ranking"]

    A --> B --> C --> D --> E --> F --> G --> H --> I --> K --> L
    C --> J --> K
```

## 2. Arquitectura activa implementada

```mermaid
flowchart TB
    subgraph DATA["Entrada y simulador base"]
        DS["Dataset real<br/>citylearn_iquitos_2023_2025<br/>17 edificios Iquitos + EV/V2G + PV + baterias"]
        V2["CityLearn v2 base<br/>CityLearn/citylearn<br/>fisica, energia, precios, carbono, KPIs v2"]
    end

    subgraph V3["Capa CityLearn v3 implementada"]
        ENV["CityLearn/citylearn/v3/environment.py<br/>entorno v3"]
        OBJ["CityLearn/citylearn/v3/objectives.py<br/>OE1, OE2, OE3 y KPIs"]
        SCN["CityLearn/citylearn/scenario_manager.py<br/>E1, E2, E3"]
        COMMON["CityLearn/scripts/citylearn_v3_training_common.py<br/>adaptador comun, wrappers, artefactos"]
    end

    subgraph MADRL["MADRL conectados al entorno v3"]
        HAPPO["HAPPO<br/>train_citylearn_v3_happo.py<br/>CityLearnHARLEnv<br/>external/HARL"]
        MASAC["MASAC<br/>train_citylearn_v3_masac.py<br/>CityLearnSMACDiscreteEnv<br/>external/MARL/src"]
        MATD3["MATD3<br/>train_citylearn_v3_matd3.py<br/>CityLearnOffPolicyVecEnv<br/>external/off-policy"]
        MAAC["MAAC<br/>train_citylearn_v3_maac.py<br/>CityLearnMAACVecEnv<br/>external/MAAC"]
    end

    subgraph RUN["Ejecucion oficial"]
        LAUNCH["launch_citylearn_v3_official_training.ps1<br/>-Scenario ALL -Episodes 5 -Cuda"]
        MON["monitor_citylearn_v3_official_training.ps1<br/>GPU, job, global_step, reward, costo, CO2"]
        OUT["<OutputRoot><br/>{madrl}/{E*_seed_0}"]
    end

    DS --> V2 --> ENV
    ENV --> COMMON
    OBJ --> COMMON
    SCN --> COMMON
    COMMON --> HAPPO
    COMMON --> MASAC
    COMMON --> MATD3
    COMMON --> MAAC
    HAPPO --> LAUNCH
    MASAC --> LAUNCH
    MATD3 --> LAUNCH
    MAAC --> LAUNCH
    LAUNCH --> OUT
    LAUNCH --> MON
```

## 3. Componentes reales por capa

| Capa | Ruta real | Funcion en el proyecto |
|---|---|---|
| Dataset | `CityLearn/data/datasets/citylearn_iquitos_2023_2025/schema.json` | Entrada oficial con 17 edificios reales de Iquitos, EV/V2G, PV, baterias, precios, carbono y series necesarias. |
| Simulador base | `CityLearn/citylearn` | CityLearn v2 conservado como nucleo fisico y de evaluacion. |
| Capa v3 | `CityLearn/citylearn/v3` | Capa agregada para objetivos, entorno v3, configuracion y compatibilidad de backends. |
| Escenarios | `CityLearn/citylearn/scenario_manager.py` | Define E1, E2 y E3 usados por el launcher oficial. |
| Objetivos | `CityLearn/citylearn/v3/objectives.py` | Define OE1, OE2 y OE3, sus KPIs y metrica de proyecto por eje. |
| Adaptador comun | `CityLearn/scripts/citylearn_v3_training_common.py` | Conecta CityLearn v3 con los backends, genera trazas, figuras, tablas y reportes. |
| Launcher oficial | `CityLearn/scripts/launch_citylearn_v3_official_training.ps1` | Ejecuta los MADRL por escenario con `-Scenario ALL`. |
| Monitor | `CityLearn/scripts/monitor_citylearn_v3_official_training.ps1` | Muestra estado, matriz E1/E2/E3 x MADRL, GPU, rewards, costo, CO2 y artefactos. |
| Benchmark v2 | `CityLearn/scripts/benchmark_citylearn_v2_agents.py` | Evalua agentes originales CityLearn v2 con el mismo dataset. |
| Comparador | `CityLearn/scripts/compare_citylearn_v2_vs_v3_madrl.py` | Compara resultados CityLearn v2 vs CityLearn v3 MADRL. |

## 4. Conexion real de los 4 MADRL

| MADRL | Script activo | Wrapper CityLearn v3 | Backend activo | Salida canonica |
|---|---|---|---|---|
| HAPPO | `CityLearn/scripts/train_citylearn_v3_happo.py` | `CityLearnHARLEnv` | `external/HARL` | `outputs/.../happo/E*_seed_0` |
| MASAC | `CityLearn/scripts/train_citylearn_v3_masac.py` | `CityLearnSMACDiscreteEnv` | `external/MARL/src` | `outputs/.../masac/E*_seed_0` |
| MATD3 | `CityLearn/scripts/train_citylearn_v3_matd3.py` | `CityLearnOffPolicyVecEnv` | `external/off-policy` | `outputs/.../matd3/E*_seed_0` |
| MAAC | `CityLearn/scripts/train_citylearn_v3_maac.py` | `CityLearnMAACVecEnv` | `external/MAAC` | `outputs/.../maac/E*_seed_0` |

### Backends fijados

| Backend | Ruta | Repositorio fuente | Commit / rama |
|---|---|---|---|
| HAPPO | `external/HARL` | `https://github.com/PKU-MARL/HARL` | `b1af98b0dbab72a2eee9d160751cd09aedbb8ce2` |
| MASAC | `external/MARL` | `https://github.com/puyuan1996/MARL` | `3bda2edc73e6bc611010052c247888ad0cfc8066` |
| MATD3 fuente clonada | `external/MATD3implementation` | `https://github.com/JohannesAck/MATD3implementation` | `fd6c7d0df4fc4effd4e0fa11abdbc7d12d8f01a1` |
| MATD3 activo PyTorch | `external/off-policy` | `https://github.com/marlbenchmark/off-policy` | `release`, `41fd5eb46d12df2847e1c2e29842997ff2c24998` |
| MAAC | `external/MAAC` | `https://github.com/shariqiqbal2810/MAAC` | `6174a01251251e6778c4ada26bc8d9cd930e3856` |
| MARLlib compatibilidad | `external/MARLlib` | `https://github.com/Replicable-MARL/MARLlib` | `80e9973a430271a93c781d7422133acb1198f84b` |

Nota: `external/MARLlib` y `CityLearn/citylearn/v3/marllib_env.py` existen como compatibilidad. El launcher oficial actual de 12 corridas usa directamente los cuatro scripts `train_citylearn_v3_*.py`.

## 4b. Aportes Originales al Motor de Simulación (2026-06-13)

El fork `github.com/Mac-Tapia/CityLearn.git` incorpora cuatro extensiones originales al núcleo físico de simulación (commit `54b1938e` del submódulo CityLearn). A2, A3 y A4 son retrocompatibles; A1 no lo es en magnitud (f_crate < 1 por debajo de 1C). En la campaña vigente (`factura_v22`, como en `factura_v21`) solo A1 actúa: el BESS se degrada con la temperatura exterior de cada paso. A2 queda inactivo por diseño, porque la generación PV del dataset ya incluye la pérdida térmica (pvlib SAPM, D-V6-9); A3 equivale al original en datos horarios (el cargo por potencia lo modela `citylearn/v3/bill.py`); A4 no se usa: el dataset aplica un factor de carbono constante de 0,6669 kgCO₂/kWh. Detalle en `docs/thesis/aportes.md`.

| # | Aporte | Archivo | Método / Clase | Modelo |
| --- | ------ | ------- | -------------- | ------ |
| A1 | Degradación BESS C-rate + Arrhenius (LiFePO4) | `energy_model.py` | `Battery.degrade(temperature_celsius)`; la temperatura la pasa `Building.update_electrical_storage` | `ΔC = base × C_rate^0.55 × exp[Ea/R × (1/T_ref−1/T)]` |
| A2 | Corrección PV temperatura tropical (IEC 61215) | `energy_model.py` | `PV.get_generation(dry_bulb_temperature, ghi)` | `T_cell = T_amb + (NOCT−20)/800×G`; `P(T) = P_STC[1+γ(T_cell−25)]` |
| A3 | KPI pico con ventana de facturación configurable | `cost_function.py` | `CostFunction.peak(billing_window_steps=1)` | Máximo rodante antes de agrupación diaria; OSINERGMIN MT-3/MT-4 |
| A4 | Intensidad de carbono dinámica diesel+PV | `energy_model.py` | `CarbonIntensityModel(base_ci=0.790, pv_factor=0.15)` | `CI(t) = 0.790 × (1−0.15×min(GHI/1000,1))` |

Documentación completa: `docs/thesis/aportes.md` (17 referencias, 2019–2024).

## 5. Tres ejes del proyecto

Los tres ejes estan definidos como objetivos de proyecto en `CityLearn/citylearn/v3/objectives.py` y como escenarios de ejecucion en `CityLearn/citylearn/scenario_manager.py`.

| Eje | Escenario | Objetivo | KPIs principales |
|---|---|---|---|
| OE1 | `E1` | Flexibilidad energetica: aumentar desplazamiento de cargas y aprovechar baterias, EVs y autoconsumo. | `peak_average`, `ramping_average`, `one_minus_load_factor_average`, KPIs PV, bateria y EV. |
| OE2 | `E2` | Emisiones de CO2: reducir huella ambiental y minimizar importaciones en horas de alta intensidad de carbono. | `carbon_emissions`, `carbon_emissions_control`, `carbon_emissions_baseline`, `carbon_emissions_delta`. |
| OE3 | `E3` | Costos energeticos: optimizar gasto, reducir picos y aprovechar tarifas dinamicas. | `electricity_cost`, `electricity_cost_control`, `electricity_cost_delta`, `price_signal_deviation`, KPIs de picos de costo. |

```mermaid
flowchart LR
    E1["E1 / OE1<br/>Flexibilidad energetica<br/>RTP, sin outages"]
    E2["E2 / OE2<br/>Emisiones de CO2<br/>carbon-aware, outages"]
    E3["E3 / OE3<br/>Costos energeticos<br/>RTP, outages"]
    L["Launcher<br/>-Scenario ALL"]
    M["4 MADRL<br/>HAPPO, MASAC, MATD3, MAAC"]
    O["Outputs separados<br/>{madrl}/E1_seed_0<br/>{madrl}/E2_seed_0<br/>{madrl}/E3_seed_0"]

    L --> E1 --> M --> O
    L --> E2 --> M
    L --> E3 --> M
```

## 6. Flujo de trabajo operativo desde cero

```mermaid
sequenceDiagram
    participant U as Usuario
    participant PS as PowerShell
    participant L as Launcher ALL
    participant V3 as CityLearn v3 Adapter
    participant B as Backend MADRL
    participant O as Outputs
    participant C as Comparador

    U->>PS: Solicita entrenamiento oficial desde cero
    PS->>PS: Detiene procesos previos y limpia outputs
    PS->>L: Ejecuta launch_citylearn_v3_official_training.ps1 -Scenario ALL
    L->>V3: Crea entorno por escenario E1, E2, E3
    V3->>B: Entrega observaciones locales, estado CTDE y acciones
    B->>V3: Entrena politica/critic segun MADRL
    V3->>O: Escribe live_progress, trace, timeseries, KPIs y figuras
    L->>L: Continua con el siguiente MADRL/escenario
    O->>C: Resultados v3 disponibles para comparacion
    C->>O: Reportes v2 vs v3, tablas, graficas y ranking
```

## 7. Comando oficial de entrenamiento

El entrenamiento oficial actual debe ejecutarse con `-Scenario ALL` para cubrir los tres ejes, pero solo despues de confirmacion explicita del usuario. Para revision de archivos se usan readiness y smoke tests; no se lanza la cadena completa.

Lanzamiento visible recomendado (wrapper raiz):

```powershell
$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
$root = "outputs\citylearn_v3_madrl_full_$ts"
Set-Content outputs\latest_visible_training_output_root.txt $root -Encoding UTF8

pwsh.exe -NoProfile -ExecutionPolicy Bypass `
  -File scripts\run_citylearn_v3_full_training_visible.ps1 `
  -OutputRoot $root `
  -Scenario ALL `
  -Seed 0 `
  -EpisodeTimeSteps 8760 `
  -Episodes 5 `
  -TorchThreads 8 `
  -GpuProfile local4060_fast `
  -LiveProgressInterval 1000 `
  -ArtifactProfile efficient `
  -TraceRecordInterval 10 `
  -TraceDetail compact `
  -Cuda
```

El wrapper `scripts\run_citylearn_v3_full_training_visible.ps1` invoca internamente `CityLearn\scripts\launch_citylearn_v3_official_training.ps1`. Usar `pwsh.exe` (PowerShell 7), no `powershell.exe`.

Continuar corrida interrumpida con `-SkipCompleted`:

```powershell
pwsh.exe -NoProfile -ExecutionPolicy Bypass `
  -File CityLearn\scripts\launch_citylearn_v3_official_training.ps1 `
  -Scenario ALL -Seed 0 -EpisodeTimeSteps 8760 -Episodes 5 `
  -SchemaPath CityLearn\data\datasets\citylearn_iquitos_2023_2025\schema.json `
  -OutputRoot <OutputRoot> -TorchThreads 8 -GpuProfile local4060_fast `
  -LiveProgressInterval 1000 -Cuda -SkipCompleted
```

Validacion previa sin entrenamiento:

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B CityLearn\scripts\check_citylearn_v3_training_ready.py `
  --strict `
  --schema-path CityLearn\data\datasets\citylearn_iquitos_2023_2025\schema.json `
  --scenario E1

.\.venv39-citylearn-v3\Scripts\python.exe -B CityLearn\scripts\run_citylearn_v3_env_smoke.py `
  --schema-path CityLearn\data\datasets\citylearn_iquitos_2023_2025\schema.json `
  --scenario E1 `
  --episode-time-steps 4 `
  --steps 3
```

Monitor visual:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File CityLearn\scripts\monitor_citylearn_v3_official_training.ps1 `
  -OutputRoot <OutputRoot> `
  -IntervalSeconds 5 `
  -LogTail 20
```

## 8. Operacion visible en VS Code

El proyecto incluye tareas de VS Code para ejecutar y monitorear el entrenamiento sin ocultar la salida en procesos silenciosos.

Ruta:

```text
Terminal > Run Task...
```

Tareas disponibles:

| Tarea VS Code | Funcion |
|---|---|
| `CityLearn v3 MADRL - entrenamiento oficial visible` | Lanza `launch_citylearn_v3_official_training.ps1` con `-Scenario ALL`, CUDA, 5 episodios, 8760 pasos y schema Iquitos. Usar solo con confirmacion. |
| `CityLearn v3 MADRL - monitor visible` | Ejecuta `monitor_citylearn_v3_official_training.ps1` en la terminal integrada. |
| `CityLearn v3 MADRL - validar contrato cooperativo CTDE` | Regenera `cooperative_ctde_validation.json` para 4 MADRL x 3 ejes. |

Las tareas estan configuradas sin `problemMatcher` para que los mensajes `INFO`, progreso, rewards, costo, CO2 y logs de checkpoints no aparezcan como falsos errores en la pestana `Problems`.

## 9. Validacion cooperativa CTDE

La validacion activa del contrato cooperativo esta implementada en:

```text
CityLearn/scripts/validate_citylearn_v3_cooperative_ctde.py
```

Comando:

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B CityLearn\scripts\validate_citylearn_v3_cooperative_ctde.py `
  --output outputs\validation\cooperative_ctde_validation.json
```

Condiciones verificadas:

- 17 edificios/agentes por entorno.
- `reward_aggregation = team_mean`.
- Estado global CTDE con dimension igual a la suma de observaciones locales.
- Recompensa compartida identica para todos los edificios en una transicion.
- `team_reward` e `individual_reward` trazables en `infos`.
- `not_using_marl_base_weights = true`.

Salida:

```text
outputs/validation/cooperative_ctde_validation.json
```

## 10. Matriz oficial de ejecuciones

El launcher planifica 12 trabajos. Con la ruta operativa normal (`LiveOutput=false`) ejecuta escenarios en paralelo dentro de cada algoritmo; en RTX 4060 Laptop 8 GB (8188 MiB, driver 560.94) permite hasta 2 escenarios para HAPPO/MATD3 y mantiene MASAC/MAAC en 1 por seguridad de VRAM. Con `LiveOutput=true` pasa a modo secuencial para depuracion visual.

| Escenario | HAPPO | MASAC | MATD3 | MAAC |
|---|---|---|---|---|
| E1 flexibilidad | `happo/E1_seed_0` | `masac/E1_seed_0` | `matd3/E1_seed_0` | `maac/E1_seed_0` |
| E2 CO2 | `happo/E2_seed_0` | `masac/E2_seed_0` | `matd3/E2_seed_0` | `maac/E2_seed_0` |
| E3 costos | `happo/E3_seed_0` | `masac/E3_seed_0` | `matd3/E3_seed_0` | `maac/E3_seed_0` |

### Tiempos reales de entrenamiento (RTX 4060 Laptop, 5 episodios, 8760 pasos)

Medidos en corridas v3 y v4 (Torch 2.8.0+cu126, cuda_memory_fraction=0.812):

| Algoritmo | E1 | E2 | E3 | Modo | Fuente |
|---|:---:|:---:|:---:|---|---|
| HAPPO | 66.5 min | 66.15 min (paralelo c/E1) | 57.75 min | 2 paralelo → 1 sec | v4 corrida |
| MASAC | 125.88 min | 148.33 min | 135.72 min | 1 secuencial | v4 corrida |
| MATD3 | 95.13 min | 95.30 min (paralelo c/E1) | 80.70 min | 2 paralelo → 1 sec | v3 corrida |
| MAAC | 52.33 min | 51.74 min | 54.16 min | 1 secuencial | v3 corrida |

**Total corrida completa (estimado):** ~10-11 horas en RTX 4060 Laptop.

### Estado de corridas al 2026-06-17 (histórico)

| Corrida | Estado | Jobs completados |
|---|---|---|
| `outputs/citylearn_v3_madrl_full_20260613_010234` | **COMPLETADA** | 12/12 (HAPPO+MASAC preexistentes, MATD3+MAAC en esta sesion) |
| `outputs/citylearn_v3_madrl_full_20260615_074011_v4` | **COMPLETADA** | 12/12 (HAPPO, MASAC, MATD3 y MAAC en E1/E2/E3) |

La corrida v4 fue el re-run con funcion de recompensa actualizada (penalidad BESS C-rate/Arrhenius + urgencia EV). Se retiró el 2026-11-01 y no es fuente vigente de KPIs de tesis.

## 11. Estructura de salida esperada

```text
<OutputRoot>/
  official_full_status.json
  official_full_manifest.json
  logs/
    E1_happo.log
    E1_happo.stderr.log
    E2_happo.log
    ...
  happo/
    E1_seed_0/
      data/results.json
      data/training_summary.json
      data/timeseries.csv
      data/trace.csv
      data/checkpoint_manifest.json
      data/artifact_audit.json
      checkpoints/
      figures/
        tables/
    E2_seed_0/
    E3_seed_0/
  masac/
  matd3/
  maac/
```

## 12. Artefactos por corrida

| Archivo / carpeta | Funcion |
|---|---|
| `live_progress.json` | Progreso vivo transitorio durante entrenamiento activo; se elimina al completar. |
| `data/results.json` | Resultado consolidado de la corrida. |
| `data/training_summary.json` | Resumen tecnico: algoritmo, backend, escenario, hiperparametros, artefactos y KPIs. |
| `data/timeseries.csv` | Serie temporal distrital: rewards, carga, costo, emisiones, precio e intensidad de carbono. |
| `data/trace.csv` | Traza por agente: reward, acciones, observaciones y estadisticos. |
| `data/checkpoint_manifest.json` | Manifest de checkpoints guardados. |
| `data/artifact_audit.json` | Auditoria de consistencia entre pasos esperados, episodios y trazas. |
| `figures/` | Figuras de entrenamiento, convergencia, rewards, KPIs y comparativas. |
| `figures/tables/` | Tablas CSV auxiliares para analisis y graficas. |

## 13. Evaluacion y comparacion final

El cierre del proyecto no termina al entrenar. El flujo final usa los resultados v3 y los compara con agentes CityLearn v2.

```mermaid
flowchart LR
    V3["Resultados CityLearn v3 MADRL<br/><OutputRoot>"]
    V2["Benchmark CityLearn v2<br/>benchmark_citylearn_v2_agents.py"]
    CMP["Comparador maestro<br/>compare_citylearn_v2_vs_v3_madrl.py"]
    REP["Salidas finales<br/>comparison_summary.json<br/>figuras, tablas, ranking"]
    TESIS["Documento de tesis<br/>evidencia por OE1, OE2, OE3"]

    V3 --> CMP
    V2 --> CMP
    CMP --> REP --> TESIS
```

El script `benchmark_citylearn_v2_agents.py` apunta por defecto al dataset Iquitos (`citylearn_iquitos_2023_2025/schema.json`). No es necesario pasar `--schema-path`.

Comandos base:

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe CityLearn\scripts\benchmark_citylearn_v2_agents.py `
  --scenario ALL `
  --episode-time-steps 8760 `
  --agents baseline hour_rbc `
  --output-dir outputs\citylearn_v2_original_benchmark
```

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe CityLearn\scripts\compare_citylearn_v2_vs_v3_madrl.py `
  --v2-root outputs\citylearn_v2_original_benchmark `
  --v3-root <OutputRoot> `
  --output-dir outputs\comparison_citylearn_v2_vs_v3_madrl `
  --scenario ALL `
  --auto-benchmark-v2 `
  --v2-agents baseline hour_rbc
```

## 14. Trazabilidad cientifica

Cada resultado debe poder trazarse asi:

```mermaid
flowchart LR
    D["Dataset oficial"] --> S["Escenario E1/E2/E3"]
    S --> A["Algoritmo MADRL"]
    A --> H["Hiperparametros y seed"]
    H --> C["Checkpoint"]
    C --> T["timeseries.csv y trace.csv"]
    T --> K["KPIs por eje"]
    K --> B["Baseline CityLearn v2"]
    B --> R["Comparacion, graficas y tablas"]
```

## 15. Componentes existentes pero no activos en el launcher oficial actual

Estos componentes existen en el repositorio, pero no son el camino activo del launcher oficial de las 12 corridas actuales:

| Componente | Ruta | Estado |
|---|---|---|
| MARLlib | `external/MARLlib` | Disponible como backend clonado y compatibilidad. |
| Adaptador MARLlib | `CityLearn/citylearn/v3/marllib_env.py` | Disponible, no invocado por `launch_citylearn_v3_official_training.ps1`. |
| MATD3implementation | `external/MATD3implementation` | Repositorio MATD3 clonado; la ruta activa de entrenamiento MATD3 Python 3.9 usa `external/off-policy`. |

## 16. Archivos de arquitectura renderizables ya generados

Generados con los scripts de la carpeta `tools/`. Regenerar con:

```powershell
C:\Python314\python.exe tools\figures\generate_architecture_pdfs.py   # PDFs (markdown -> HTML -> PDF)
C:\Python314\python.exe tools\figures\generate_architecture_pngs.py   # PNGs (infografia HTML -> screenshot)
```

| Archivo PDF | Fuente Markdown | Contenido | Tamano |
|---|---|---|---|
| `docs/architecture/flujo.pdf` | `flujo.md` | Arquitectura completa + plano maestro de 19 secciones. | 567 KB |
| `docs/architecture/coordinacion.pdf` | `coordinacion.md` | Cooperacion CTDE + KPIs por escenario + Score_OG. | 282 KB |
| `docs/architecture/plano.pdf` | — | Plano visual estatico de la arquitectura real (version anterior). | 45 KB |
| `docs/architecture/plano.pdf` | — | Copia integrada del plano real (version anterior). | 45 KB |

**PNGs de infografia** generados con `tools/figures/generate_architecture_pngs.py` (Chrome headless, factor escala 2x):

| Archivo PNG | Contenido | Tamano |
|---|---|---|
| `docs/architecture/arquitectura.png` | Arquitectura completa: pipeline datos, formulacion multiagente, 4 backends, 3 ejes, estado v3/v4. | 494 KB |
| `docs/architecture/trabajo.png` | Flujo oficial: 5 pasos, matriz 12 corridas con tiempos reales y estado v4, artefactos y criterio de cierre. | 426 KB |
| `docs/architecture/plano.png` | Plano integrado version anterior (estatico). | — |
| `docs/architecture/plano.png` | Plano real version anterior (estatico). | — |

## 17. Renderizado del Markdown

Este archivo esta listo para renderizar porque usa Markdown estandar y bloques Mermaid.

Opciones recomendadas:

1. GitHub: abrir el `.md` en el repositorio. GitHub renderiza Mermaid automaticamente.
2. VS Code: usar Markdown Preview con soporte Mermaid.
3. Exportar a PDF con una extension como Markdown Preview Enhanced.

Archivo fuente:

```text
docs/flujo.md
```

## 18. Criterio de finalizacion del proyecto

El proyecto queda completo cuando existan:

1. Corridas CityLearn v3 MADRL para E1, E2 y E3 con HAPPO, MASAC, MATD3 y MAAC.
2. Artefactos por corrida: `results.json`, `training_summary.json`, `timeseries.csv`, `trace.csv`, checkpoints, figuras y tablas.
3. Benchmark CityLearn v2 con los agentes originales disponibles.
4. Comparador maestro v2 vs v3 con delta, mejora porcentual y ranking por eje.
5. Documentacion final con arquitectura, metodologia, resultados, graficas y conclusion por OE1, OE2 y OE3.

## 19. Estado del proyecto al 2026-06-15 (histórico)

### Hardware y entorno

| Parametro | Valor |
|---|---|
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU |
| VRAM | 8,188 MiB dedicados |
| Driver NVIDIA | 560.94 |
| PyTorch | 2.8.0+cu126 |
| Python | 3.9 (`.venv39-citylearn-v3`) |
| CUDA memory fraction | 0.812 |
| GPU profile activo | `local4060_fast` |

### Progreso de corridas oficiales

**Corrida v3** — `outputs/citylearn_v3_madrl_full_20260613_010234` — COMPLETADA

| Job | Estado | Duracion | Perfil reward |
|---|:---:|:---:|---|
| HAPPO/E1 | ✓ completado (preexistente) | — | v3 base |
| HAPPO/E2 | ✓ completado (preexistente) | — | v3 base |
| HAPPO/E3 | ✓ completado (preexistente) | — | v3 base |
| MASAC/E1 | ✓ completado (preexistente) | — | v3 base |
| MASAC/E2 | ✓ completado (preexistente) | — | v3 base |
| MASAC/E3 | ✓ completado (preexistente) | — | v3 base |
| MATD3/E1 | ✓ completado | 95.13 min | v3 base |
| MATD3/E2 | ✓ completado | 95.30 min | v3 base |
| MATD3/E3 | ✓ completado | 80.70 min | v3 base |
| MAAC/E1 | ✓ completado | 52.33 min | v3 base |
| MAAC/E2 | ✓ completado | 51.74 min | v3 base |
| MAAC/E3 | ✓ completado | 54.16 min | v3 base |

**Corrida v4** — `outputs/citylearn_v3_madrl_full_20260615_074011_v4` — COMPLETADA 12/12 (re-run definitivo)

| Job | Estado | Duracion | Perfil reward |
|---|:---:|:---:|---|
| HAPPO/E1 | ✓ completado | 66.5 min | v4 BESS penalty + EV urgency |
| HAPPO/E2 | ✓ completado | 66.15 min | v4 BESS penalty + EV urgency |
| HAPPO/E3 | ✓ completado | 57.75 min | v4 BESS penalty + EV urgency |
| MASAC/E1 | ✓ completado | 125.88 min | v4 BESS penalty + EV urgency |
| MASAC/E2 | ✓ completado | 148.33 min | v4 BESS penalty + EV urgency |
| MASAC/E3 | ✓ completado | 135.72 min | v4 BESS penalty + EV urgency |
| MATD3/E1 | ⟳ corriendo | — | v4 BESS penalty + EV urgency |
| MATD3/E2 | ⟳ corriendo | — | v4 BESS penalty + EV urgency |
| MATD3/E3 | ⏳ pendiente | — | v4 BESS penalty + EV urgency |
| MAAC/E1 | ⏳ pendiente | — | v4 BESS penalty + EV urgency |
| MAAC/E2 | ⏳ pendiente | — | v4 BESS penalty + EV urgency |
| MAAC/E3 | ⏳ pendiente | — | v4 BESS penalty + EV urgency |

### Proximos pasos al completar v4

1. Verificar `official_full_status.json` con `status = completed` y 12 jobs `exit_code = 0`.
2. Ejecutar benchmark CityLearn v2 (`benchmark_citylearn_v2_agents.py`).
3. Ejecutar comparador v2 vs v3 MADRL (`compare_citylearn_v2_vs_v3_madrl.py`).
4. Generar evidencia de tesis (`generate_thesis_objective_evidence.py`).
5. Auditar KPIs, estadistica y artefactos finales en `outputs/thesis_objective_evidence/`.
