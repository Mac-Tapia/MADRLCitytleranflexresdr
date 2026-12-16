> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

> **Situación vigente (2026-12-16).** La campaña vigente y definitiva (decisión del propietario) es `factura_v30` (`fresh_iquitos_20261215_factura_v30`, alias `iquitos_factura_v30`, SPEC-018 D-18.30; cadenas independientes por MADRL, D-18.29; cinco etapas autorizadas; lanzada en Colab H100 el 2026-12-16 desde el ZIP `iquitos_factura_v30_e7165fb7_colab_modular_overlay.zip` (rama `fix/v30-shared-pool-fair-share`: `42f43589` más el reparto justo del planificador compartido, SPEC-018 D-18.32, por enmienda de fuente con el mismo ID de campaña), **piloto en curso, sin resultados todavía**) sobre el dataset `data/campaigns/iquitos_v6_trial31` (construido, hash `47430227…`, 22/22 puertas). Las entradas de la campaña quedan congeladas desde `42f43589` (D-18.31), salvo el planificador compartido (D-18.32). Los VE hacen V2B de día y V2G solo en la punta 18–23 h (SPEC-016 D-V6-133); el término de red de la recompensa y `dso_excess` son solo de importación (D-V6-135); seis KPI de salud de la batería con su sentido declarado (D-V6-137, D-V6-139); cada BESS arranca en su mínimo, 1 − DoD (D-V6-138).

> **Registro del 2026-12-06 (superado).** La campaña vigente era `factura_v24` (`fresh_iquitos_20261206_factura_v24`, alias `iquitos_factura_v24`, SPEC-018 D-18.21; cinco etapas autorizadas, **sin entrenamiento**, `scientific_acceptance` falso), sobre el dataset `data/campaigns/iquitos_v6_trial27` (construido, hash `ea3ee5ef…`). `factura_v22` (`iquitos_v6_trial15`) y `factura_v23` (`iquitos_v6_trial24`) se retiraron sin lanzarse, como antes `factura_v21` (`iquitos_v6_trial14`). Todo entorno se crea con el constructor único v3 `citylearn.dec_pomdp.make_citylearn_v3_simulator` (SPEC-016 D-V6-115); la batería usa las curvas de su ficha en `citylearn/v3/battery.py` (D-V6-114) y el BESS de cada edificio es el óptimo del LP de MicroGrids con la batería del catálogo PowerPlus LiFe2433P, sin regla de diseño (D-V6-116, que sustituye a D-V6-104). Recompensa `thesis_indicators_v9`; 26 KPI. Sitio: 14 edificios y 14 agentes (`Building_0..13` = Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13); los tres edificios con datos modelados salen del sitio (SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO (*on-policy*), MATD3 (*off-policy* determinista) y MAAC (*off-policy* estocástico de entropía máxima). MASAC se evaluó hasta `factura_v20` y se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`); queda como trabajo futuro. La campaña termina con un solo ganador (D-M3-24). Los diagramas 1, 3 y 4 y los bloques de pago y perfil del diagrama 6 muestran el estado vigente; el resto del diagrama 6, los diagramas 2, 5, 7, 8 y 9 y la tabla final conservan el diseño y la corrida v4, retirada el 2026-11-01. El flujo vigente está en `docs/architecture/runbook.md`.

# Arquitectura y Flujo de Trabajo — MADRL CityLearn v3
## Sustentacion de Tesis

**Proyecto:** Multi-agente de aprendizaje por refuerzo profundo para gestion coordinada de
flexibilidad energetica, emisiones de carbono y eficiencia economica en comunidades inteligentes.

**Caso de estudio:** 14 edificios reales de Iquitos, Peru (`Building_0..13`, 2023-2025), cada uno con su propio horario y sus facturas medidas en todo el periodo (dataset `iquitos_v6_trial31`, construido el 2026-12-15).

**Resultado principal:** pendiente; `factura_v30` aún no se ha entrenado. La corrida v4 (MATD3 primero,
Kruskal-Wallis p = 0.0459) se retiró el 2026-11-01 y no es evidencia vigente.

---

## Diagrama 1 — Vision General del Proyecto (inicio a fin)

Este diagrama es la lectura completa del proyecto de izquierda a derecha: desde el problema de
investigacion hasta la determinacion del mejor algoritmo MADRL.

```mermaid
flowchart LR
    subgraph ORIGEN["① Origen del proyecto"]
        direction TB
        PROB(["Problema de investigacion\n¿Que MADRL optimiza mejor\nflexibilidad + CO2 + costos\nen comunidades inteligentes?"])
        OBJ["Objetivos especificos\nOE1 Flexibilidad\nOE2 Emisiones CO2\nOE3 Costos energeticos"]
        PROB --> OBJ
    end

    subgraph DATOS["② Dataset Iquitos"]
        direction TB
        RAW["Facturas electricas medidas\n14 edificios (sin los tres con datos modelados)\nD-V6-62"]
        PIPE["Pipeline destilacion\nNSL residual + EV + BESS\ntools/dataset/build_fresh_campaign_dataset.py"]
        DS[("data/campaigns/iquitos_v6_trial31\nsplits/*/schema.json\nconstruido")]
        RAW --> PIPE --> DS
    end

    subgraph SIM["③ Simulador"]
        direction TB
        V2["CityLearn v2 base\nFisica edificios\nBESS + PV + EV\nKPIs oficiales"]
        V3["CityLearn v3 propuesto\nDec-POMDP 14 agentes\nCTDE: critic centralizado\nRecompensa thesis_indicators_v9"]
        V2 -->|"se extiende con\ncapa experimental"| V3
    end

    subgraph MADRL_BLOQUE["④ Entrenamiento MADRL"]
        direction TB
        ALGS["3 algoritmos (factura_v30)\nHAPPO · MATD3 · MAAC"]
        EJES["3 escenarios\nE1 Flex · E2 CO2 · E3 Costo"]
        GPU["Colab · CLI unica · tutorial\npiloto + compuerta de aprendizaje\ncribado E1 semilla 901 · HPO\nconfirmacion · sensibilidad\nuna fase: HAPPO+MATD3+MAAC (D-M3-27)"]
        ALGS --> EJES --> GPU
    end

    subgraph EVAL["⑤ Evaluacion y seleccion"]
        direction TB
        KPIS["KPIs CityLearn\npeak_average\ncarbon_emissions\nelectricity_cost"]
        STAT["Pruebas estadisticas\nShapiro-Wilk · Friedman\nWilcoxon pareado con Holm\n3 pares x 3 ejes\ncontrastes de una muestra 3 x 3"]
        RANK["Seleccion del ganador\nwinner inferencial o hipervolumen\nEfecto: Cliff delta · Bootstrap CI"]
        KPIS --> STAT --> RANK
    end

    subgraph RESULT["⑥ Resultado"]
        direction TB
        MEJOR(["Un solo ganador (D-M3-24)\nwinner inferencial o mayor\nhipervolumen medio en validacion\npendiente de entrenamiento"])
        TESIS["Evidencia para tesis\nTablas + graficas + conclusiones\ntools/eval/build_campaign_statistical_report.py"]
        MEJOR --> TESIS
    end

    ORIGEN --> DATOS
    DATOS --> SIM
    SIM --> MADRL_BLOQUE
    MADRL_BLOQUE --> EVAL
    EVAL --> RESULT

    classDef origen fill:#fef3c7,stroke:#d97706,color:#1c1917,stroke-width:2px
    classDef datos fill:#dbeafe,stroke:#2563eb,color:#1c1917,stroke-width:2px
    classDef sim fill:#e0e7ff,stroke:#4f46e5,color:#1c1917,stroke-width:2px
    classDef madrl fill:#fae8ff,stroke:#a21caf,color:#1c1917,stroke-width:2px
    classDef eval fill:#dcfce7,stroke:#16a34a,color:#1c1917,stroke-width:2px
    classDef result fill:#ffedd5,stroke:#ea580c,color:#1c1917,stroke-width:3px

    class ORIGEN origen
    class DATOS datos
    class SIM sim
    class MADRL_BLOQUE madrl
    class EVAL eval
    class RESULT result
```

---

## Diagrama 2 — Pipeline del Dataset Iquitos 2023-2025

> Vigente (2026-12-15): dataset `data/campaigns/iquitos_v6_trial31` de `factura_v30` (construido, 22/22 puertas), con los 14 edificios del sitio (`Building_0..13`; los tres edificios con datos modelados salieron, SPEC-016 D-V6-62). Las cifras del dataset (kWp, kWh, tomas, VE, dimensiones) se leen de su `dataset_build_manifest.json` y de su `schema.json`; este diagrama no fija ninguna.

```mermaid
flowchart TD
    subgraph INSUMOS["Insumos primarios (raw/ del dataset)"]
        FAC["Facturas electricas medidas\nBuilding_0..Building_13 (14 edificios)\nkWh punta / fuera de punta 2023-2025"]
        MET["Clima\nraw/weather"]
        TAR["Pliegos tarifarios Osinergmin\ny tipo de cambio BCRP\nraw/osinergmin, raw/fx"]
        INV["Inventario del sitio\nbuilding.csv (solo filas del sitio)"]
    end

    subgraph PIPELINE["Constructor (tools/dataset/)"]
        BUILD["build_fresh_campaign_dataset.py\nconfigs/dataset/*.yaml\nun bloque de operacion por edificio, sin tipo (D-V6-76)"]
    end

    subgraph DATASET["data/campaigns/iquitos_v6_trial31"]
        direction LR
        SPLITS["train_2023 / validation_2024 / test_2025\nschema.json + Building_0..13"]
        PROV["provenance.json\ndataset_acceptance.json"]
        SPLITS --- PROV
    end

    subgraph EDIFICIOS["14 edificios del sitio, un agente cada uno"]
        B["Building_0..13\nnombre real en raw/buildingcsv/building.csv"]
    end

    FAC --> BUILD
    MET --> BUILD
    TAR --> BUILD
    INV --> BUILD
    BUILD --> DATASET
    DATASET --> EDIFICIOS

    classDef ins fill:#fef3c7,stroke:#d97706,color:#1c1917
    classDef pipe fill:#e0f2fe,stroke:#0284c7,color:#1c1917
    classDef ds fill:#dbeafe,stroke:#2563eb,color:#1c1917
    classDef edif fill:#f0fdf4,stroke:#16a34a,color:#1c1917
    class INSUMOS ins
    class PIPELINE pipe
    class DATASET ds
    class EDIFICIOS edif
```

---

## Diagrama 3 — Arquitectura Dec-POMDP y CTDE de los 14 Agentes

```mermaid
flowchart TD
    subgraph ENV["Entorno CityLearn v3 (simulacion horaria)"]
        direction LR
        ED1["Edificio 1\nBESS + PV + VE + A/C"]
        ED2["Edificio 2\nBESS + PV + VE + A/C"]
        EDN["... Edificio 14\nBESS + PV + VE + A/C"]
        GRID(["Red electrica\nElectro Oriente\nSistema aislado diesel"])
        ED1 --- ED2 --- EDN
        ED1 & ED2 & EDN --> GRID
    end

    subgraph OBS["Observaciones locales oᵢ(t) — dimension dₒᵢ por edificio"]
        direction LR
        TIME["Tiempo\nmes hora tipo_dia"]
        PHYS["Edificio y confort\ncarga_no_desplazable generacion_solar\ntemperatura interior consigna ocupantes"]
        BESS_OBS["Estado BESS\nSOC accion_previa"]
        EV_OBS["Estado EV\nSOC_k salida_k\nSOC_req_k llegada_k"]
        SIG["Senales globales\ncarbono precio\nGHI T_amb HR"]
    end

    subgraph POLICY["Politicas descentralizadas (ejecucion)"]
        P1["π₁(a₁|o₁)\nred neuronal\nedificio 1"]
        P2["π₂(a₂|o₂)\nred neuronal\nedificio 2"]
        PN["π₁₄(a₁₄|o₁₄)\nred neuronal\nedificio 14"]
    end

    subgraph ACTIONS["Acciones locales aᵢ(t)"]
        A1["a₁: BESS carga/descarga\ncarga VE por toma\naire acondicionado\n(5 niveles por equipo)"]
        A2["a₂: BESS · VE · A/C"]
        AN["a₁₄: BESS · VE · A/C"]
    end

    subgraph CRITIC["Critico centralizado (solo en entrenamiento CTDE)"]
        STATE["Estado global s = concat(o₁,...,o₁₄)\nV(s) o Q(s,a) centralizado"]
        REWARD["Pago comun team_mean\nr = mean(r₁,...,r₁₄) para todos\njuego de interes identico"]
        STATE --> REWARD
    end

    subgraph UPDATE["Actualizacion de politicas (CTDE)"]
        GRAD["Gradiente con informacion global\nHAPPO: secuencial con trust region\nMATD3: TD3 con critico centralizado\nMAAC: attention sobre Q"]
    end

    ENV -->|"emite oᵢ(t)"| OBS
    OBS --> POLICY
    POLICY -->|"accion aᵢ"| ACTIONS
    ACTIONS -->|"aplica en entorno"| ENV
    ENV -->|"estado global\nsolo entrenamiento"| CRITIC
    CRITIC --> UPDATE
    UPDATE -->|"actualiza pesos"| POLICY

    classDef env fill:#f0fdf4,stroke:#16a34a,color:#1c1917
    classDef obs fill:#dbeafe,stroke:#2563eb,color:#1c1917
    classDef pol fill:#fae8ff,stroke:#a21caf,color:#1c1917
    classDef crit fill:#fef3c7,stroke:#d97706,color:#1c1917
    classDef act fill:#ffedd5,stroke:#ea580c,color:#1c1917
    class ENV env
    class OBS obs
    class POLICY,ACTIONS pol
    class CRITIC,UPDATE crit
```

---

## Diagrama 4 — Algoritmos MADRL: Taxonomia y Diferencias (HAPPO, MATD3, MAAC)

```mermaid
flowchart LR
    subgraph HAPPO_BOX["HAPPO — Heterogeneous-Agent PPO"]
        direction TB
        HAPPO_T["Tipo: On-policy\nActualizacion secuencial\nTrust region por agente"]
        HAPPO_C["Critico: Centralizado V(s)\nActor: π(a|o) local\nBackend: HARL/external/HARL"]
        HAPPO_P["Parametros (SPEC-015 D-M3-24)\nnum_mini_batch=4\nlr 5e-4 / 1e-3\nhidden 128 / 256 · gamma 0.99 / 0.999"]
    end

    subgraph MATD3_BOX["MATD3 — Multi-Agent TD3"]
        direction TB
        MATD3_T["Tipo: Off-policy\nDoble critico (anti-overest)\nPolicy delay + target noise"]
        MATD3_C["Critico: Par Q₁ Q₂ centralizado\nActor: μ(o) deterministico\nBackend: off-policy/external"]
        MATD3_P["Parametros (SPEC-015 D-M3-24)\nbatch_size=256 · train_interval=1\nbuffer_size=613 200 (43 800 por politica)\nruido 0.25 · 3 ep de calentamiento\nlr 3e-4 / 5e-4"]
    end

    subgraph MAAC_BOX["MAAC — Multi-Agent Attention Critic"]
        direction TB
        MAAC_T["Tipo: Off-policy\nAtencion sobre agentes\nSAC con Q de atencion"]
        MAAC_C["Critico: Attention SAC Q(s,a)\nActor: π(a|o) estocastico\nBackend: MAAC/external/MAAC"]
        MAAC_P["Parametros (sin cambios D-M3-24)\nbatch_size=1024\nbuffer_length=1M\nsteps_per_update=100 · num_updates=4\nlr 5e-4 / 1e-3"]
    end

    HAPPO_BOX --> COMP(["Comparacion\nKPIs CityLearn\npor escenario"])
    MATD3_BOX --> COMP
    MAAC_BOX --> COMP

    COMP -->|"un solo ganador"| WINNER(["winner (D-M3-24)\ninferencial o mayor hipervolumen\nmedio en validacion (winner_basis)"])

    classDef happo fill:#dbeafe,stroke:#2563eb,color:#1c1917,stroke-width:2px
    classDef matd3 fill:#dcfce7,stroke:#16a34a,color:#1c1917,stroke-width:2px
    classDef maac fill:#fef3c7,stroke:#d97706,color:#1c1917,stroke-width:2px
    classDef winner fill:#ffedd5,stroke:#ea580c,color:#1c1917,stroke-width:3px
    class HAPPO_BOX happo
    class MATD3_BOX matd3
    class MAAC_BOX maac
    class WINNER winner
```

---

## Diagrama 5 — Flujo de Entrenamiento: 12 Corridas (two_phase_happo_masac_v3)

> Histórico: protocolo de la corrida v4, retirada el 2026-11-01. El flujo vigente de `factura_v30` (una fase, `[[HAPPO, MATD3, MAAC]]`, D-M3-27; cada MADRL recorre su cadena de etapas por su cuenta, SPEC-018 D-18.29) está en `docs/architecture/runbook.md`.

```mermaid
flowchart TD
    START(["Colab A100-SXM4-80GB · protocolo two_phase_happo_masac_v3\ncolab_a100_official_launcher.py --execution-mode two_phase_happo_masac\n--scenario ALL --episodes 50 --episode-time-steps 8760\n438 000 steps/corrida · --skip-completed · OOM retry"])

    subgraph PHASE1["FASE 1 — HAPPO + MASAC (6 jobs en paralelo, sin stagger) · ~10 h"]
        direction LR
        subgraph P1_H["HAPPO x3 (on-policy)"]
            H_E1["E1 flex\nw: 0.60/0.15/0.25"]
            H_E2["E2 CO2\nw: 0.25/0.60/0.15"]
            H_E3["E3 costo\nw: 0.15/0.25/0.60"]
        end
        subgraph P1_M["MASAC x3 (off-policy, buffer GPU)"]
            M_E1["E1\nbuf 8 ep · 11 GiB"]
            M_E2["E2\ncuda_frac 0.26"]
            M_E3["E3\npreload cuda"]
        end
    end

    subgraph PHASE2["FASE 2 — MATD3 + MAAC (6 jobs en paralelo, tras Fase 1) · ~10 h"]
        direction LR
        subgraph P2_T["MATD3 x3"]
            T_E1["E1\nbatch 1024"]
            T_E2["E2\nbuf 2M"]
            T_E3["E3\nhidden 1024"]
        end
        subgraph P2_A["MAAC x3"]
            A_E1["E1\nbatch 1024"]
            A_E2["E2\nbuf 1M"]
            A_E3["E3\nupdates 16"]
        end
    end

    subgraph ARTEFACTOS["Artefactos por corrida (algorithm-first layout)"]
        direction LR
        PATH["outputs/<ts>/<algo>/<Escenario>_seed_0/"]
        CHK["checkpoints/\nmodelos .pt"]
        DATA["data/\nresults.json · timeseries.csv\ntrace.csv · training_summary.json"]
        FIG["figures/\n13 graficas PNG"]
        LOG["logs/\nE?_algo.log · stderr"]
        PATH --- CHK --- DATA --- FIG --- LOG
    end

    subgraph STATUS["Protocolo, estado y monitoreo"]
        G1["colab_protocol_guard.py\nbloquea layout legacy 9+3"]
        S1["official_full_status.json\nofficial_full_manifest.json"]
        S2["live_progress.json\nepisodio · paso · reward · GPU"]
        MON["colab_a100_live_monitor.py\nprotocol=two_phase_happo_masac_v3"]
        G1 --- S1 --- S2 --- MON
    end

    START --> PHASE1
    PHASE1 -->|"6/6 completados"| PHASE2
    PHASE2 --> ARTEFACTOS
    PHASE1 & PHASE2 -->|"escribe en tiempo real"| STATUS

    classDef p1 fill:#dbeafe,stroke:#2563eb,color:#1c1917
    classDef p2 fill:#dcfce7,stroke:#16a34a,color:#1c1917
    classDef art fill:#f8fafc,stroke:#64748b,color:#1c1917
    classDef stat fill:#fff7ed,stroke:#ea580c,color:#1c1917
    class PHASE1,P1_H,P1_M p1
    class PHASE2,P2_T,P2_A p2
    class ARTEFACTOS art
    class STATUS stat
```

---

## Diagrama 6 — Recompensa Multiobjetivo por Escenario

```mermaid
flowchart LR
    subgraph REW_FUNC["CityLearnV3MADRLRewardFunction"]
        direction TB
        COMP1["Componente FLEX\npeak_penalty + ramping_penalty\n+ load_factor + ev_service"]
        COMP2["Componente CO2\ncarbon_emissions\n* carbon_intensity_signal"]
        COMP3["Componente COSTO\nelectricity_cost\n* price_signal"]
        COMP4["Componente EV\nEV SOC deficit\n* urgencia_salida\n1 / horas_restantes"]
        COMP5["Componente BESS v4\nC-rate penalty\nArrhenius LiFePO4\ndegradacion ciclica"]
    end

    subgraph PESOS["Pesos por escenario (w_eje)"]
        direction TB
        PE1["E1 Flexibilidad\nflex=0.60 co2=0.15 cost=0.25"]
        PE2["E2 CO2\nflex=0.25 co2=0.60 cost=0.15"]
        PE3["E3 Costos\nflex=0.15 co2=0.25 cost=0.60"]
    end

    subgraph MIX["Pago comun (CTDE)"]
        TEAM["team_mean = mean(r₁...r₁₄)\npago comun (interes identico)"]
        MIXED["ejes normalizados por la corrida sin control\nsin control cada eje aporta su peso (D-M3-25)"]
        TEAM --> MIXED
    end

    subgraph PERFILES["Perfil comun vigente"]
        PV8["thesis_indicators_v9\nmismo perfil para HAPPO, MATD3 y MAAC"]
    end

    REW_FUNC --> PESOS
    PESOS --> MIX
    MIX --> PERFILES

    PERFILES -->|"mismos pesos base\ndiferente backend"| TRAIN(["Entrenamiento\nuniforme y comparable\npara todos los algoritmos"])

    classDef rw fill:#fef3c7,stroke:#d97706,color:#1c1917
    classDef pe fill:#e0e7ff,stroke:#4f46e5,color:#1c1917
    classDef mx fill:#fae8ff,stroke:#a21caf,color:#1c1917
    classDef pf fill:#f0fdf4,stroke:#16a34a,color:#1c1917
    class REW_FUNC rw
    class PESOS pe
    class MIX mx
    class PERFILES pf
```

---

## Diagrama 7 — Pipeline de Evaluacion y Seleccion del Mejor MADRL

> Histórico: evaluación de la corrida v4, retirada el 2026-11-01. En `factura_v30` la selección nombra un solo `winner` (SPEC-015 D-M3-24): el ganador inferencial si las pruebas lo detectan; si no, el de mayor hipervolumen medio en validación, con `winner_basis` declarado.

```mermaid
flowchart TD
    subgraph ARTIFACTS_IN["Entrada: artefactos de 12 corridas (50 ep · two_phase)"]
        direction LR
        R_J["results.json\npor cada algo/escenario"]
        TS["timeseries.csv\npor cada algo/escenario"]
        TR["trace.csv\npor cada algo/escenario"]
    end

    subgraph BENCHMARK["Benchmark CityLearn v2 (linea base)"]
        direction TB
        RBC["Agente RBC\nRule-Based Control\noriginal CityLearn v2"]
        SAC_V2["SAC v2\noriginal CityLearn v2"]
        BENCH_OUT["baseline_kpis.csv\npor escenario"]
        RBC & SAC_V2 --> BENCH_OUT
    end

    subgraph KPIS_CALC["Calculo de KPIs por escenario"]
        direction TB
        E1_KPI["E1 KPIs (OE1)\npeak_average\nramping_average\n1-load_factor_average"]
        E2_KPI["E2 KPIs (OE2)\ncarbon_emissions_total\ncarbon_emissions_from_elec"]
        E3_KPI["E3 KPIs (OE3)\nelectricity_cost_total\nelectricity_cost_from_elec"]
    end

    subgraph DELTA["Gain relativo vs baseline"]
        GAIN["gain_i = (KPI_v2 - KPI_v3) / abs(KPI_v2)\nvalor positivo = mejora\npor cada KPI, escenario y algoritmo"]
    end

    subgraph STAT_TEST["Suite de pruebas estadisticas (4 tests)"]
        direction LR
        SW["Shapiro-Wilk\n¿Distribucion normal?\npor algoritmo y eje"]
        KW["Kruskal-Wallis\n¿Diferencia global?\n4 grupos simultaneos"]
        MWU["Mann-Whitney U\n¿Cual par difiere?\nmuestras independientes\n+ Cliff delta + Hedges g"]
        WC["Wilcoxon SR\n¿Diferencia sistematica?\nmuestras pareadas"]
        SW --> KW --> MWU --> WC
    end

    subgraph RANKING["Ranking inter-algoritmo"]
        direction TB
        SCORE_E1["Score E1\nponderado por KPIs flex"]
        SCORE_E2["Score E2\nponderado por KPIs CO2"]
        SCORE_E3["Score E3\nponderado por KPIs costo"]
        GLOBAL["Score global\nHAPPO MASAC MATD3 MAAC"]
        SCORE_E1 & SCORE_E2 & SCORE_E3 --> GLOBAL
    end

    subgraph RESULT_BOX["Resultado final corrida v4"]
        direction TB
        MATD3_WIN["MATD3 es el mejor MADRL global\nE1=0.7486 E2=0.7515 E3=0.7333\nKW p=0.0459 → Significativo α=0.05"]
        PAIRS["Diferencias significativas\nMATD3 vs HAPPO: MWU p=0.0182\nMATD3 vs HAPPO: Wilcoxon p=2.62e-6"]
        MATD3_WIN --> PAIRS
    end

    ARTIFACTS_IN --> KPIS_CALC
    BENCHMARK --> KPIS_CALC
    KPIS_CALC --> DELTA
    DELTA --> STAT_TEST
    STAT_TEST --> RANKING
    RANKING --> RESULT_BOX

    subgraph OUTPUT_FILES["Archivos de salida (outputs/thesis_objective_evidence/)"]
        OF1["analisis_estadistico_madrl.csv\nSW + KW por eje"]
        OF2["comparaciones_mwu_madrl.csv\nMWU + effect sizes"]
        OF3["comparaciones_wilcoxon_madrl.csv\nWilcoxon SR pareado"]
        OF4["hipotesis_estadisticas_madrl.csv\n4 tests unificados"]
        OF5["scores_kpi_algoritmo_madrl.csv\nranking final"]
    end

    RESULT_BOX --> OUTPUT_FILES

    classDef inp fill:#dbeafe,stroke:#2563eb,color:#1c1917
    classDef bench fill:#f0fdf4,stroke:#16a34a,color:#1c1917
    classDef kpi fill:#e0e7ff,stroke:#4f46e5,color:#1c1917
    classDef stat fill:#fae8ff,stroke:#a21caf,color:#1c1917
    classDef rank fill:#fef3c7,stroke:#d97706,color:#1c1917
    classDef res fill:#ffedd5,stroke:#ea580c,color:#1c1917,stroke-width:3px
    classDef out fill:#f8fafc,stroke:#64748b,color:#1c1917
    class ARTIFACTS_IN inp
    class BENCHMARK bench
    class KPIS_CALC,DELTA kpi
    class STAT_TEST stat
    class RANKING rank
    class RESULT_BOX res
    class OUTPUT_FILES out
```

---

## Diagrama 8 — Infraestructura de Despliegue: Local, Colab A100 y AWS EC2 (histórico)

> Histórico: Colab A100 y AWS EC2 son la infraestructura de las corridas v3/v4, retiradas. El entrenamiento vigente corre en Colab H100 con la CLI nativa (`docs/architecture/runbook.md`); AWS está retirado.

> Histórico (2026-12-03): infraestructura de la corrida v4. La campaña vigente entrena solo en Colab, en una H100, con la CLI `uc3m.application.training.cli` (`docs/architecture/runbook.md`).

```mermaid
flowchart LR
    subgraph COLAB["Colab A100 Pro+ (canal oficial de entrenamiento)"]
        direction TB
        BADGE["Open in Colab\nMac-Tapia/CityLearn\nfix/iquitos-distillation-madrl-docs"]
        SYNC["Celda 1.2 hard sync\n/content/MADRLCitytleranflexresdr"]
        LAUNCH_C["colab_a100_official_launcher.py\ntwo_phase_happo_masac_v3\n50 ep · 12 jobs"]
        DRIVE["Google Drive outputs\nMADRLCitytleranflexresdr/outputs"]
        MON_C["colab_a100_live_monitor.py\ncolab_protocol_guard.py"]
        BADGE --> SYNC --> LAUNCH_C --> DRIVE
        LAUNCH_C --> MON_C
    end

    subgraph DEV["Desarrollo local (Windows — RTX 4060)"]
        direction TB
        CODE["Codigo fuente\nCityLearn/ + uc3m/\nscripts/ + tools/"]
        VENV["Entorno .venv39-citylearn-v3\nPyTorch 2.8.0+cu126"]
        PS["Launcher local PS1\nsmoke test rapido"]
        MON_L["monitor_citylearn_v3_official_training.ps1"]
        CODE --> VENV --> PS --> MON_L
    end

    subgraph GIT["Repositorio GitHub"]
        REPO_P["Mac-Tapia/MADRLCitytleranflexresdr\nfix/madrl-traceability-docs"]
        REPO_CL["Mac-Tapia/CityLearn\nfix/iquitos-distillation-madrl-docs"]
        REPO_P --- REPO_CL
    end

    subgraph AWS["Produccion AWS EC2 (opcional)"]
        direction TB
        DOCKER["Docker madrl-training\nrun_aws_training.sh"]
        VOL["bind mount outputs/"]
        DOCKER --> VOL
    end

    DEV -->|"git push"| GIT
    GIT -->|"clone + submodule"| COLAB
    GIT -->|"clone --recurse-submodules"| AWS
    COLAB -->|"artefactos Drive"| DEV

    classDef colab fill:#e0e7ff,stroke:#4f46e5,color:#1c1917
    classDef dev fill:#e0f2fe,stroke:#0284c7,color:#1c1917
    classDef git fill:#f0fdf4,stroke:#16a34a,color:#1c1917
    classDef aws fill:#fef3c7,stroke:#d97706,color:#1c1917
    class COLAB colab
    class DEV dev
    class GIT git
    class AWS aws
```

---

## Diagrama 9 — Estructura de Capas del Software

> Histórico (2026-12-03): capas y scripts de la corrida v4. La evidencia estadística vigente sale de `tools/eval/build_campaign_statistical_report.py`; el flujo vigente está en `docs/architecture/runbook.md`.

```mermaid
flowchart TD
    subgraph L1["Capa 1: Simulador base (CityLearn v2)"]
        direction LR
        CL2["CityLearn/citylearn/*.py\nFisica edificios + BESS + PV + EV\nKPIs oficiales del challenge"]
    end

    subgraph L2["Capa 2: Extension experimental (CityLearn v3 propuesto)"]
        direction LR
        ENV3["CityLearn/citylearn/v3/\nDec-POMDP environment\nObjectives + Config + Reward"]
        COMM["CityLearn/scripts/\ncitylearn_v3_training_common.py\nresolve_output_dir() + ensure_artifact_layout()"]
        ENV3 --- COMM
    end

    subgraph L3["Capa 3: aplicacion UC3M (sobre CityLearn v3, D-V6-115)"]
        direction LR
        UC3M_C["uc3m/application/training/cli.py\nCampana: prepare + 5 etapas"]
        UC3M_D["uc3m/application/dataset\nsplits + normalizador congelado"]
        UC3M_A["uc3m/adapters/citylearn\nmake_citylearn_v3_simulator"]
        UC3M_K["uc3m/application/evaluation\n26 KPI + estadistica"]
        UC3M_C --- UC3M_D --- UC3M_A --- UC3M_K
    end

    subgraph L4["Capa 4: Backends MADRL externos"]
        direction LR
        HARL["external/HARL/\nHAPPO: on-policy\nsequential trust region"]
        OFFP["external/off-policy/\nMATD3: doble critico TD3"]
        MAAC_B["external/MAAC/\nMAAC: attention critic SAC"]
        HARL --- OFFP --- MAAC_B
    end

    subgraph L5["Capa 5: Launchers y orquestacion"]
        direction LR
        TRAIN_S["CityLearn/scripts/train_citylearn_v3_*.py\n4 scripts de entrenamiento\nuno por algoritmo"]
        COLAB_L["CityLearn/scripts/colab_a100_official_launcher.py\ncolab_a100_live_monitor.py\ncolab_protocol_guard.py · two_phase_happo_masac_v3"]
        LAUNCH["scripts/\nLaunchers locales\nMonitoreo + checkpointing"]
        TRAIN_S --- COLAB_L --- LAUNCH
    end

    subgraph L6["Capa 6: Evaluacion y evidencia"]
        direction LR
        GEN["CityLearn/scripts/generate_thesis_objective_evidence.py\nKPIs + estadisticas + figuras"]
        BENCH["CityLearn/scripts/benchmark_citylearn_v2_agents.py\nLinea base RBC + SAC v2"]
        COMP["CityLearn/scripts/compare_citylearn_v2_vs_v3_madrl.py\nDelta + ranking + HPHI"]
        GEN --- BENCH --- COMP
    end

    L1 -->|"extiende"| L2
    L2 -->|"wrap universal"| L3
    L3 -->|"conecta"| L4
    L4 -->|"invocado por"| L5
    L5 -->|"genera artefactos para"| L6

    classDef l1 fill:#f1f5f9,stroke:#64748b,color:#1c1917
    classDef l2 fill:#e0e7ff,stroke:#4f46e5,color:#1c1917
    classDef l3 fill:#dbeafe,stroke:#2563eb,color:#1c1917
    classDef l4 fill:#fae8ff,stroke:#a21caf,color:#1c1917
    classDef l5 fill:#fef3c7,stroke:#d97706,color:#1c1917
    classDef l6 fill:#dcfce7,stroke:#16a34a,color:#1c1917
    class L1 l1
    class L2 l2
    class L3 l3
    class L4 l4
    class L5 l5
    class L6 l6
```

---

## Tabla de Resultados v4 — Corrida retirada el 2026-11-01 (histórica, no vigente)

| Algoritmo | OE1 Flex Score | OE2 CO2 Score | OE3 Costo Score | Score Global | Rango |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **MATD3** | **0.7486** | **0.7515** | **0.7333** | **0.7445** | **1 (mejor)** |
| MASAC | 0.74 | 0.74 | 0.72 | ~0.73 | 2 |
| MAAC | 0.72 | 0.72 | 0.73 | ~0.72 | 3 |
| HAPPO | 0.70 | 0.70 | 0.70 | ~0.70 | 4 |

**Pruebas estadisticas (OE global):**

| Test | Resultado | p-valor | Conclusion |
|---|---|:---:|---|
| Shapiro-Wilk | Algunos grupos no normales | — | Justifica tests no parametricos |
| Kruskal-Wallis | Diferencia entre algoritmos | **0.0459** | **Significativo α=0.05** |
| Mann-Whitney U: MATD3 vs HAPPO | MATD3 superior | **0.0182** | Significativo |
| Wilcoxon SR: MATD3 vs HAPPO | Diferencia sistematica | **2.62e-6** | Muy significativo |

---

## Archivos de Documentacion y Referencia

| Documento | Contenido |
|---|---|
| `docs/architecture/defensa.md` | Este documento — 9 diagramas Mermaid |
| `docs/architecture/runbook.md` | Flujo vigente de la campaña |
| `docs/architecture/coordinacion.md` | Dec-POMDP y CTDE detallado |
| `docs/architecture/flujo.md` | Arquitectura profesional completa |
| `docs/chapters/cap1_objetivos.md` | Ejes OE1/OE2/OE3 |
