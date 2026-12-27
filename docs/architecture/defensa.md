<div align="justify">

> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

> **Situación vigente (2026-12-24).** La campaña vigente es `factura_v31` (`fresh_iquitos_20261217_factura_v31`, alias `iquitos_factura_v31`, SPEC-018 D-18.33) sobre `data/campaigns/iquitos_v6_trial31` (hash `47430227…`, 22/22 puertas), preparada el 2026-12-17 con sus cinco etapas autorizadas y **en entrenamiento** en Colab H100 desde el 2026-12-17/18. El 2026-12-22 a las 06:35 (hora de Perú), Drive guardaba 120 intentos terminados (9 del piloto, 72 del cribado, 25 de la HPO de MAAC y 14 de la de HAPPO) y 16 en curso; cada intento cortado se reanuda desde su último episodio verificado (SPEC-018 D-18.35 a D-18.37). Desde la sesión siguiente el planificador da prioridad a la cadena con más trabajo pendiente (MATD3, unos 2 pasos/s por intento), con un mínimo de 3 intentos por cadena, y guarda 12 GiB de reserva de disco (D-18.39). El 2026-12-23 la restauración rechazó los 11 intentos terminados de `confirm` de MAAC en E1 por el orden de sus opciones fijas; la comprobación las acepta ahora en cualquier orden con los mismos valores (D-18.40) y las copias de Drive siguen intactas. El 2026-12-24 el disco de Colab tenía 172 de 236 GB ocupados con 164 intentos terminados y limitaba los intentos simultáneos: desde la sesión siguiente cada intento terminado se restaura sin su traza, sus modelos por episodio ni su caché, que quedan solo en Drive, verificados byte a byte (D-18.41). El 2026-12-26, en una sesión nueva, MAAC pidió turno cuando HAPPO y MATD3 ya habían reservado casi toda la RAM y sus cinco intentos cortados quedaron en cola: desde la sesión siguiente el planificador guarda a cada cadena el sitio de sus 3 intentos mínimos aunque pida turno más tarde (D-18.42). Es `factura_v30` con tres correcciones: el entorno mantiene el confort y la carga de salida de los VE bajo cualquier política (SPEC-016 D-V6-140), la promoción a la HPO no detiene una cadena con candidatos válidos (SPEC-015 D-M3-73) y HAPPO hace 40 iteraciones PPO por año (D-M3-74). `factura_v30` se lanzó el 2026-12-16 y sus cadenas de HAPPO y MAAC se detuvieron el 2026-12-17 al entrar en la HPO, porque los 48 intentos evaluados del cribado daban peor servicio que no controlar; queda como evidencia. **No existe ningún resultado vigente.**
>
> **Situación anterior (2026-12-16).** La campaña vigente y definitiva (decisión del propietario) es `factura_v30` (`fresh_iquitos_20261215_factura_v30`, alias `iquitos_factura_v30`, SPEC-018 D-18.30; cadenas independientes por MADRL, D-18.29; cinco etapas autorizadas; lanzada en Colab H100 el 2026-12-16 desde el ZIP `iquitos_factura_v30_e7165fb7_colab_modular_overlay.zip` (rama `fix/v30-shared-pool-fair-share`: `42f43589` más el reparto justo del planificador compartido, SPEC-018 D-18.32, por enmienda de fuente con el mismo ID de campaña), **piloto en curso, sin resultados todavía**) sobre el dataset `data/campaigns/iquitos_v6_trial31` (construido, hash `47430227…`, 22/22 puertas). Las entradas de la campaña quedan congeladas desde `42f43589` (D-18.31), salvo el planificador compartido (D-18.32). Los VE hacen V2B de día y V2G solo en la punta 18–23 h (SPEC-016 D-V6-133); el término de red de la recompensa y `dso_excess` son solo de importación (D-V6-135); seis KPI de salud de la batería con su sentido declarado (D-V6-137, D-V6-139); cada BESS arranca en su mínimo, 1 − DoD (D-V6-138).

> **Registro del 2026-12-06 (superado).** La campaña vigente era `factura_v24` (`fresh_iquitos_20261206_factura_v24`, alias `iquitos_factura_v24`, SPEC-018 D-18.21; cinco etapas autorizadas, **sin entrenamiento**, `scientific_acceptance` falso), sobre el dataset `data/campaigns/iquitos_v6_trial27` (construido, hash `ea3ee5ef…`). `factura_v22` (`iquitos_v6_trial15`) y `factura_v23` (`iquitos_v6_trial24`) se retiraron sin lanzarse, como antes `factura_v21` (`iquitos_v6_trial14`). Todo entorno se crea con el constructor único v3 `citylearn.dec_pomdp.make_citylearn_v3_simulator` (SPEC-016 D-V6-115); la batería usa las curvas de su ficha en `citylearn/v3/battery.py` (D-V6-114) y el BESS de cada edificio es el óptimo del LP de MicroGrids con la batería del catálogo PowerPlus LiFe2433P, sin regla de diseño (D-V6-116, que sustituye a D-V6-104). Recompensa `thesis_indicators_v9`; 26 KPI. Sitio: 14 edificios y 14 agentes (`Building_0..13` = Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13); los tres edificios con datos modelados salen del sitio (SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO (*on-policy*), MATD3 (*off-policy* determinista) y MAAC (*off-policy* estocástico de entropía máxima). MASAC se evaluó hasta `factura_v20` y se retiró (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`); queda como trabajo futuro. La campaña termina con un solo ganador (D-M3-24). Los diagramas 1, 3 y 4 y los bloques de pago y perfil del diagrama 6 muestran el estado vigente; el resto del diagrama 6, los diagramas 2, 5, 7, 8 y 9 y la tabla final conservan el diseño y la corrida v4, retirada el 2026-11-01. El flujo vigente está en `docs/architecture/runbook.md`.

</div>

# Arquitectura y Flujo de Trabajo — MADRL CityLearn v3

## Sustentación de Tesis

<div align="justify">

**Proyecto:** Multi-agente de aprendizaje por refuerzo profundo para la gestión coordinada de
flexibilidad energética, emisiones de carbono y costos energéticos en comunidades inteligentes.

**Caso de estudio:** 14 edificios reales de Iquitos, Perú (`Building_0..13`, 2023-2025), cada uno con su propio horario y sus facturas medidas en todo el periodo (dataset `iquitos_v6_trial31`, construido el 2026-12-15).

**Resultado principal:** pendiente; `factura_v31` aún no se ha entrenado. La corrida v4 (MATD3 primero,
Kruskal-Wallis p = 0.0459) se retiró el 2026-11-01 y no es evidencia vigente.

</div>

---

## Diagrama 1 — Visión general del Proyecto (inicio a fin)

<div align="justify">

Este diagrama es la lectura completa del proyecto de arriba abajo: desde el problema de
investigación hasta la determinación del mejor algoritmo MADRL.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph ORIGEN["① Origen del proyecto"]
        direction LR
        PROB(["Problema de investigación<br/>¿Qué MADRL gestiona mejor<br/>flexibilidad + CO2 + costos<br/>en comunidades inteligentes?"])
        OBJ["Objetivos específicos<br/>OE1 Flexibilidad<br/>OE2 Emisiones CO2<br/>OE3 Costos energéticos"]
        PROB --> OBJ
    end

    subgraph DATOS["② Dataset de la campaña nueva"]
        direction LR
        RAW["Fuentes primarias auditadas<br/>facturas e inventario (buildingcsv) · clima NASA POWER<br/>tipo de cambio mensual BCRP · pliegos Osinergmin<br/>14 edificios · perfiles horarios modelados"]
        PIPE["Construcción + splits<br/>tools/dataset/build_fresh_campaign_dataset.py<br/>tools/dataset/split_campaign.py"]
        DS[("data/campaigns/iquitos_v6_trial31/<br/>train_2023 · validation_2024 · test_2025<br/>8760 / 8784 / 8760 h")]
        RAW --> PIPE --> DS
    end

    subgraph SIM["③ Simulador"]
        direction LR
        V2["CityLearn v2 base<br/>Física edificios<br/>BESS + PV + EV"]
        V3["CityLearn v3<br/>Dec-POMDP 14 agentes<br/>CTDE: crítico centralizado<br/>Recompensa por ejes<br/>Servicio mínimo: confort y carga de VE (D-V6-140)"]
        V2 -->|"se extiende con<br/>capa experimental"| V3
    end

    subgraph MADRL_BLOQUE["④ Campaña de entrenamiento"]
        direction LR
        ALGS["3 algoritmos<br/>HAPPO · MATD3 · MAAC"]
        EJES["3 escenarios<br/>E1 Flex · E2 CO2 · E3 Costo"]
        CLI["python -m uc3m.application.training.cli<br/>pilot → hpo_screen → hpo → confirm → sensitivity<br/>cada MADRL recorre su propia cadena (D-18.29)<br/>un intento cortado sigue desde su último episodio (D-M3-14)"]
        ALGS --> EJES --> CLI
    end

    subgraph EVAL["⑤ Evaluación congelada"]
        direction LR
        KPIS["KPIs desde trazas físicas<br/>configs/evaluation/kpis.yaml<br/>prueba test_2025 vs RBC"]
        STAT["Estadística por semilla<br/>Friedman · Wilcoxon · Holm<br/>IC 95% bootstrap · n = 12 semillas"]
        KPIS --> STAT
    end

    subgraph RESULT["⑥ Resultado"]
        direction LR
        DEC(["Un solo ganador (D-M3-24)<br/>inferencial si domina los 3 ejes<br/>si no, mayor hipervolumen en validación"])
        TESIS["Entrega con hashes<br/>pipeline deliver + puerta de software"]
        DEC --> TESIS
    end

    ORIGEN --> DATOS
    DATOS --> SIM
    SIM --> MADRL_BLOQUE
    MADRL_BLOQUE --> EVAL
    EVAL --> RESULT

    classDef entrada fill:#fef3c7,stroke:#b45309,color:#0f172a,stroke-width:2px
    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef simulador fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px
    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    classDef resultado fill:#ffedd5,stroke:#c2410c,color:#0f172a,stroke-width:2px
    class ORIGEN entrada
    class DATOS datos
    class SIM simulador
    class MADRL_BLOQUE agente
    class EVAL evaluacion
    class RESULT resultado
```

---

## Diagrama 2 — Pipeline del Dataset de la Campaña (iquitos_v6_trial31)

<div align="justify">

> Vigente (2026-12-17): dataset `data/campaigns/iquitos_v6_trial31` de `factura_v31` (el mismo de `factura_v30`; construido, 22/22 puertas), con los 14 edificios del sitio (`Building_0..13`; los tres edificios con datos modelados salieron, SPEC-016 D-V6-62). Las cifras del dataset (kWp, kWh, tomas, VE, dimensiones) se leen de su `dataset_build_manifest.json` y de su `schema.json`; este diagrama no fija ninguna.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph INSUMOS["Fuentes primarias aprobadas"]
        FAC["Facturas e inventario por edificio (buildingcsv)<br/>clima NASA POWER · tipo de cambio mensual BCRP<br/>pliegos Osinergmin · perfiles horarios modelados"]
        RAWC["Copia congelada de entradas<br/>data/campaigns/iquitos_v6_trial31/raw/<br/>buildingcsv · weather · fx · osinergmin"]
        FAC --> RAWC
    end

    subgraph BUILD["Construcción (T2)"]
        GEN["tools/dataset/build_fresh_campaign_dataset.py<br/>procedencia + balance mensual<br/>quality_flags.csv"]
        ACC["dataset_acceptance.json<br/>dataset_verified · dataset_hash"]
        GEN --> ACC
    end

    subgraph SPLIT["Splits y normalizador congelados (T3)"]
        SPL["tools/dataset/split_campaign.py<br/>split_manifest.json"]
        TR["train_2023<br/>8760 h"]
        VA["validation_2024<br/>8784 h"]
        TE["test_2025<br/>8760 h"]
        NORM["normalizer.json<br/>límites ajustados solo con 2023"]
        SPL --> TR & VA & TE
        TR --> NORM
    end

    RAWC --> GEN
    ACC --> SPL

    classDef entrada fill:#fef3c7,stroke:#b45309,color:#0f172a,stroke-width:2px
    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    class INSUMOS entrada
    class BUILD proceso
    class SPLIT datos
```

---

## Diagrama 3 — Arquitectura Dec-POMDP y CTDE de los 14 Agentes

<div align="justify">

Cada edificio es un agente con su observación local y su red. El crítico ve el estado global solo durante el entrenamiento. Antes de aplicar cada acción, el entorno asegura el servicio mínimo: el confort de los ambientes ocupados y la carga con la que cada vehículo debe salir (SPEC-016 D-V6-140).

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph ENV["Entorno CityLearn v3 (simulación horaria)"]
        direction LR
        A0["Agente 0 · Building_0 (MUNICIPALIDAD DISTRITAL DE SAN JUAN BAUTISTA)<br/>BESS + PV + VE + A/C"]
        A1["Agente 1 · Building_1 (AEROPUERTO INTERNACIONAL)<br/>BESS + PV + VE + A/C"]
        AN["... Agente 13 · Building_13 (ASOCIACION CIVIL SELVA AMAZONICA)<br/>BESS + PV + VE + A/C"]
        GRID(["Red eléctrica<br/>Electro Oriente<br/>Sistema aislado diésel"])
        IDS["Un solo código, SPEC-016 D-V6-118 (trial31)<br/>Building_0 ... Building_13 con su nombre (name)<br/>en el schema y audit/building_id_map.json"]
        A0 & A1 & AN --> GRID
        GRID ~~~ IDS
    end

    subgraph OBS["Observaciones locales oᵢ(t) — heterogéneas por edificio"]
        direction LR
        TIME["Tiempo<br/>mes · hora · tipo de día"]
        PHYS["Edificio y confort<br/>carga no desplazable · generación solar<br/>temperatura interior · consigna · ocupantes"]
        BESS_OBS["Estado BESS<br/>SOC"]
        EV_OBS["Estado VE por clase de vehículo<br/>fracción ocupada · SOC medio · kWh pendientes<br/>horas a la próxima salida · fracción entrante"]
        SIG["Señales globales<br/>carbono · precio<br/>clima"]
        BILL_OBS["Factura<br/>pico del mes en el bloque 18-23 h<br/>hora dentro del bloque · cargo por demanda"]
        TIME ~~~ PHYS ~~~ BESS_OBS
        SIG ~~~ BILL_OBS ~~~ EV_OBS
    end

    subgraph POLICY["Políticas descentralizadas (ejecución)"]
        direction LR
        PNOTE["Una red por edificio<br/>en HAPPO, MATD3 y MAAC"]
        P1["π₀(a₀|o₀)<br/>red neuronal<br/>Building_0"]
        P2["π₁(a₁|o₁)<br/>red neuronal<br/>Building_1"]
        PN["π₁₃(a₁₃|o₁₃)<br/>red neuronal<br/>Building_13"]
        PNOTE ~~~ P1 ~~~ P2 ~~~ PN
    end

    subgraph ACTIONS["Acciones locales aᵢ(t)"]
        direction LR
        ACT0["a₀: BESS carga/descarga<br/>carga VE por toma<br/>aire acondicionado<br/>(5 niveles por equipo)"]
        ACT1["a₁: BESS · VE · A/C"]
        ACT13["a₁₃: BESS · VE · A/C"]
        ACT0 ~~~ ACT1 ~~~ ACT13
    end

    subgraph CRITIC["Crítico centralizado (solo en entrenamiento CTDE)"]
        STATE["Estado global s = concat(o₀,...,o₁₃)<br/>+ 3 extras diarios del crítico (HAPPO y MATD3, D-M3-33)<br/>V(s) o Q(s,a) centralizado"]
        REWARD["Recompensa de equipo<br/>reward_aggregation = team_mean<br/>mismo pago común para los 14 agentes"]
        STATE --> REWARD
    end

    subgraph UPDATE["Actualización de políticas (CTDE)"]
        GRAD["Gradiente con información global<br/>HAPPO: secuencial con trust region<br/>MATD3: TD3 con crítico centralizado<br/>MAAC: atención sobre Q"]
    end

    subgraph GUARD["Servicio mínimo del entorno (D-V6-140)"]
        MIN["Sube el aire acondicionado al mínimo de confort<br/>y carga cada VE hasta el SOC que exige su salida<br/>antes de aplicar la acción"]
    end

    ENV -->|"emite oᵢ(t)"| OBS
    OBS --> POLICY
    POLICY -->|"acción aᵢ"| ACTIONS
    ENV -->|"estado global<br/>solo entrenamiento"| CRITIC
    ACTIONS --> GUARD
    CRITIC --> UPDATE
    %% Lazos de retroalimentacion sin flecha para no crear ciclos en el layout
    ENV -.-|"▲ la acción resultante<br/>se aplica en t+1"| GUARD
    POLICY -.-|"▲ actualiza<br/>pesos πᵢ"| UPDATE

    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef simulador fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px
    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    class ENV,GUARD simulador
    class OBS datos
    class POLICY,ACTIONS agente
    class CRITIC,UPDATE proceso
```

---

## Diagrama 4 — Los 3 Algoritmos MADRL de factura_v31

<div align="justify">

Los tres algoritmos comparten entorno, recompensa, rejilla de acciones y presupuesto; cambian la forma de aprender y el crítico. Los parámetros se leen de `configs/algorithms/native.yaml`.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph HAPPO_BOX["HAPPO — Heterogeneous-Agent PPO"]
        direction TB
        HAPPO_T["Tipo: On-policy<br/>Actualización secuencial<br/>Trust region por agente<br/>40 iteraciones por año (D-M3-74)"]
        HAPPO_C["Crítico: Centralizado V(s)<br/>Actor: π(a|o) local<br/>Backend: external/HARL"]
        HAPPO_T --- HAPPO_C
    end

    subgraph MATD3_BOX["MATD3 — Multi-Agent TD3"]
        direction TB
        MATD3_T["Tipo: Off-policy determinista<br/>Doble crítico (anti-overest)<br/>1 ronda cada 25 pasos (D-M3-53) · actor cada 2<br/>TD3 (D-M3-29) · ruido 0,25"]
        MATD3_C["Crítico: Par Q₁ Q₂ centralizado<br/>Actor: μ(o) determinista<br/>Backend: external/off-policy"]
        MATD3_T --- MATD3_C
    end

    subgraph MAAC_BOX["MAAC — Multi-Agent Attention Critic"]
        direction TB
        MAAC_T["Tipo: Off-policy de entropía máxima<br/>Atención sobre agentes<br/>1 ronda cada 25 pasos de media (4 cada 100)<br/>entropía por rama (D-M3-32)"]
        MAAC_C["Crítico: SAC con atención Q(s,a)<br/>Actor: π(a|o) categórico por equipo<br/>Backend: external/MAAC"]
        MAAC_T --- MAAC_C
    end

    HPS["Hiperparámetros<br/>configs/algorithms/native.yaml<br/>rejilla lr · hidden · gamma (8 por algoritmo)<br/>cribado E1 · semillas 901-903 · 7 ep → 3 mejores 20 ep<br/>selección en validation_2024 · un solo ganador"]

    HAPPO_BOX --> HPS
    MATD3_BOX --> HPS
    MAAC_BOX --> HPS

    HPS -->|"configuración congelada"| COMP(["Confirmación<br/>12 semillas 1001-1012<br/>evaluación congelada test_2025"])

    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    class HAPPO_BOX,MATD3_BOX,MAAC_BOX agente
    class HPS proceso
    class COMP evaluacion
```

---

## Diagrama 5 — Flujo de Entrenamiento: Etapas de la Campaña Nueva

<div align="justify">

Cada MADRL recorre sus etapas por su cuenta (SPEC-018 D-18.29). La compuerta del piloto informa y no detiene la campaña (SPEC-015 D-M3-67). Si ningún candidato del cribado pasa la marca de servicio, siguen los mejores válidos (D-M3-73). El detalle operativo está en `docs/architecture/runbook.md`.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    START(["python -m uc3m.application.training.cli<br/>--config configs/experiments/iquitos.yaml <br/>--stage &lt;etapa&gt;<br/>sin opción execute: solo plan · con execute: solo etapas autorizadas"])

    PREP["prepare<br/>campaign_manifest.json + stages/*.json<br/>presupuesto de pasos · no entrena"]
    PILOT["pilot<br/>3 algoritmos · E1 · semillas 901-903 (9 intentos)<br/>6 episodios x 8 760 pasos · mide RAM/VRAM/tiempo"]
    GATE{"Compuerta informativa<br/>(D-M3-36, D-M3-55, D-M3-67)<br/>mejora > ruido entre episodios"}
    SCREEN["hpo_screen<br/>8 candidatos por algoritmo · E1 · semillas 901-903<br/>72 intentos · 7 episodios x 8760 pasos"]
    PROMO["Al empezar hpo: evaluar el cribado en validación 2024<br/>promover los 3 mejores de 8 por algoritmo<br/>si ninguno pasa la marca de servicio, siguen los mejores válidos (D-M3-73)<br/>hpo_promotion.json con hash (D-M3-12)"]
    HPO["hpo<br/>solo los promovidos · semillas 901-903<br/>20 episodios x 8760 pasos<br/>selección en validation_2024"]
    FREEZE["configuration_freezes.json<br/>configuración congelada por algoritmo"]
    CONF["confirm<br/>3 algoritmos x 3 escenarios<br/>12 semillas 1001-1012 · 20 x 8760 pasos"]
    SENS["sensitivity<br/>dominancia p = 0.55 / 0.65<br/>semillas 1001-1003 · catálogos derivados con hash"]

    PILOT_EVAL["Evaluar piloto en validación 2024 · 8.3"]
    HPO_EVAL["7.2 evalúa los candidatos HPO en validación 2024 (8.3)"]
    CONF_EVAL["7.2: validación 2024 · análisis y un solo ganador (8.3 y 9.2)"]
    SENS_EVAL["7.2: validación 2024 · análisis por variante (8.3 y 9.2)"]
    TEST["7.2: prueba 2025 · evaluación y análisis tras la selección (8.3 y 9.2)"]
    DELIVERY["Entrega en Drive · 10.1"]

    START --> PREP --> PILOT --> GATE -->|"aprenda o no, 7.2 sigue sin cortar"| SCREEN --> PROMO --> HPO --> HPO_EVAL --> FREEZE
    PILOT -.->|"después, en 8.3"| PILOT_EVAL
    FREEZE -->|"7.2 sigue sin cortar (D-18.16)"| CONF --> SENS --> CONF_EVAL --> SENS_EVAL --> TEST
    TEST -.->|"9.2b y 10.1"| DELIVERY

    subgraph POOL["Un solo pool para las tres cadenas (D-18.29)"]
        direction TB
        ORDER["HAPPO, MATD3 y MAAC avanzan cada uno por su cadena<br/>cada cadena mantiene al menos 3 intentos corriendo<br/>y su sitio se guarda aunque pida turno tarde (D-18.42)<br/>por encima, entra primero la de más trabajo pendiente (D-18.39)<br/>disco: 12 GiB de reserva más lo que aún escriben (D-18.35, D-18.39)"]
        CEIL["cada intento retiene su reserva más una parte igual del sobrante<br/>con los huecos sin pedir (SPEC-018 D-18.32)<br/>más 0,6 GiB de contexto CUDA (D-M3-13)<br/>suma <= capacidad medida - 12 GiB del sistema<br/>reservas del piloto v20: 4 · 10 · 5 GiB (D-M3-27)<br/>tras el piloto: reserva >= 1,10 x su pico medido (D-M3-21)"]
        ORDER --- CEIL
    end
    PREP -.->|"pilot, hpo_screen, hpo, confirm<br/>y sensitivity entrenan aquí"| POOL

    subgraph ATTEMPT["Cada intento: si se corta, sigue desde su último episodio (D-M3-14)"]
        direction TB
        PATH["outputs/campaigns/iquitos_factura_v31/<br/>&lt;etapa&gt;/&lt;algoritmo&gt;/&lt;escenario&gt;/<br/>[config_NN | weight_NN/]seed_&lt;s&gt;/try_&lt;NN&gt;/"]
        FILES["attempt.json · child.log · interruptions.jsonl<br/>learning_evidence.json (pico RAM del árbol) · supervision.json<br/>trace.csv en disco, nunca en memoria (D-M3-20)<br/>completion.json (nunca por un kill)"]
        PATH --- FILES
    end

    POOL -->|"intento fallido se conserva;<br/>relanzar crea try nuevo"| ATTEMPT

    classDef entrada fill:#fef3c7,stroke:#b45309,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    classDef resultado fill:#ffedd5,stroke:#c2410c,color:#0f172a,stroke-width:2px
    classDef neutro fill:#f1f5f9,stroke:#475569,color:#0f172a,stroke-width:2px
    class START entrada
    class PREP,PILOT,SCREEN,PROMO,HPO,FREEZE,CONF,SENS proceso
    class GATE,PILOT_EVAL,HPO_EVAL,CONF_EVAL,SENS_EVAL,TEST evaluacion
    class DELIVERY resultado
    class ATTEMPT,POOL neutro
```

---

## Diagrama 6 — Recompensa Multiobjetivo por Escenario

<div align="justify">

Los tres escenarios usan los mismos términos y cambian el peso de cada eje. Todos los agentes reciben el mismo pago de equipo.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph REW_FUNC["CityLearnV3MADRLRewardFunction · indicadores de tesis v9"]
        direction LR
        COMP1["Flexibilidad<br/>Pico diario, rampa, factor de carga<br/>y exceso sobre el límite de conexión (dso_excess)"]
        COMP2["CO₂<br/>Emisiones netas, importación × intensidad<br/>y CO₂ directo evitado por los VE (crédito repartido, D-V6-125)"]
        COMP3["Costo<br/>Costo neto (exportación al precio en barra con tope, D-V6-121)<br/>y cargo por potencia en punta repartido (D-V6-75)"]
    end

    NORM["Escala sin control (D-M3-25)<br/>cada término y cada eje / su magnitud media<br/>en la corrida sin control del tramo cargado<br/>sin control: cada eje aporta su peso"]

    subgraph PENAL["Penalizaciones fuera del vector ponderado"]
        direction LR
        EV["Servicio de VE<br/>(la carga de salida la asegura el entorno, D-V6-140)"]
        BESS["Ciclado del BESS"]
        COMFORT["Confort térmico en ocupación<br/>(la banda la asegura el entorno, D-V6-140)"]
    end

    subgraph PESOS["Pesos por escenario (configs/objective_policies.yaml)"]
        direction LR
        PE1["E1 Flexibilidad > costo > CO₂<br/>flex=0.60 cost=0.25 co2=0.15"]
        PE2["E2 CO₂ > flexibilidad > costo<br/>co2=0.60 flex=0.25 cost=0.15"]
        PE3["E3 Costo > CO₂ > flexibilidad<br/>cost=0.60 co2=0.25 flex=0.15"]
    end

    subgraph TEAM["Agregación de equipo"]
        MEAN["reward_aggregation = team_mean<br/>pago común para los 14 agentes"]
    end

    REW_FUNC --> NORM --> PESOS
    PESOS --> TEAM
    PENAL --> TEAM
    TEAM --> SUP(["Supervisión por intento<br/>supervision.json registra la proporción<br/>de penalizaciones frente a los ejes"])

    classDef entrada fill:#fef3c7,stroke:#b45309,color:#0f172a,stroke-width:2px
    classDef simulador fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px
    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    class REW_FUNC,NORM entrada
    class PESOS proceso
    class PENAL simulador
    class TEAM agente
    class SUP evaluacion
```

---

## Diagrama 7 — Evaluación congelada y un Solo Ganador

<div align="justify">

La selección nombra un solo `winner` (SPEC-015 D-M3-24): el ganador inferencial si las pruebas lo detectan; si no, el de mayor hipervolumen medio en validación, con `winner_basis` declarado.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph IN["Entrada: intentos verificados de la campaña"]
        direction LR
        LE["learning_evidence.json<br/>actualizaciones reales + checkpoint recargable"]
        RES["stages/&lt;etapa&gt;_result.json<br/>tratamientos completos"]
    end

    subgraph KPI["KPIs desde trazas físicas por paso"]
        direction TB
        CAT["configs/evaluation/kpis.yaml<br/>primarios: pico diario, rampa,<br/>1 - factor de carga, CO2 total,<br/>costo de la factura (energía + cargo por potencia en punta)"]
        BASE["Línea base RBC<br/>uc3m/application/evaluation/baselines.py"]
        GAIN["Ganancia por eje vs RBC<br/>análisis y selección en validation_2024<br/>test_2025 se abre tras la selección: informe confirmatorio"]
        CAT --> GAIN
        BASE --> GAIN
    end

    SERV["Compuerta de servicio (D-M3-64)<br/>confort y VE no peores que sin control"]

    subgraph STAT["Estadística por semilla (fresh_analysis)"]
        direction TB
        CI["IC 95% bootstrap<br/>10000 remuestreos · semilla 7001"]
        FAM["Familias separadas<br/>Friedman por eje · Wilcoxon pareado<br/>Wilcoxon vs RBC · Holm por familia"]
        HV["Hipervolumen con referencia común → pipeline select<br/>TOPSIS 1/3 · 1/3 · 1/3 solo descriptivo (9b.2)"]
        CI --> FAM --> HV
    end

    subgraph DEC["Decisión"]
        D1(["un solo ganador: winner (D-M3-24)<br/>inferencial si domina los 3 ejes<br/>si no, mayor hipervolumen en validación<br/>winner_basis declarado"])
    end

    IN --> KPI --> SERV --> STAT --> DEC

    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    classDef resultado fill:#ffedd5,stroke:#c2410c,color:#0f172a,stroke-width:2px
    class IN datos
    class KPI proceso
    class STAT evaluacion
    class DEC resultado
    class SERV evaluacion
```

---

## Diagrama 8 — Infraestructura: Local para preparar, Colab para entrenar

<div align="justify">

El equipo local prepara y comprueba; el entrenamiento corre solo en Colab, en una H100, con la CLI `uc3m.application.training.cli` (`docs/architecture/runbook.md`).

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph DEV["Desarrollo local (Windows)"]
        direction TB
        CODE["Código fuente<br/>uc3m/ · configs/ · tools/<br/>CityLearn/ y external/ protegidos"]
        VENV["Entorno virtual<br/>.venv39-citylearn-v3"]
        PREP["CLI: etapa prepare<br/>manifiestos + presupuesto"]
        ZIP["ZIP de la campaña<br/>build_colab_bundle · commit fijado<br/>publish_bundle_to_drive"]
        CODE --> VENV --> PREP --> ZIP
    end

    subgraph GIT["Repositorio GitHub"]
        REPO_P["Mac-Tapia/MADRLCitytleranflexresdr<br/>submódulos en commits fijados"]
    end

    subgraph COLAB["Google Colab (entrenamiento)"]
        direction TB
        NB["Tutorial MADRL CityLearn v3<br/>1.1b-1.2: checkout del commit del ZIP<br/>+ overlay + verify_checkout<br/>1.5b: aparta la copia de GitHub"]
        RUN["CLI: etapa con execute<br/>solo etapas autorizadas · un pool por etapa"]
        DRIVE["Google Drive<br/>MADRL_campaigns/iquitos_factura_v31/<br/>fresh_iquitos_20261217_factura_v31/outputs"]
        NB --> RUN
    end

    DEV -->|"git push"| GIT
    ZIP -->|"MADRL_campaigns/"| DRIVE
    GIT -->|"clone + checkout del commit<br/>+ submódulos fijados"| NB
    DRIVE -->|"ZIP verificado"| NB
    DRIVE -->|"2.1: restaura 8 intentos a la vez<br/>cada copia verificada con su huella<br/>y con su plan: opciones fijas en cualquier orden (D-18.40)<br/>sin traza ni modelos por episodio: quedan en Drive (D-18.41)"| RUN
    RUN -->|"intentos terminados y checkpoints en curso (sync)<br/>un checkpoint se libera solo con completion verificada"| DRIVE

    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef neutro fill:#f1f5f9,stroke:#475569,color:#0f172a,stroke-width:2px
    class DEV proceso
    class GIT neutro
    class COLAB agente
```

---

## Diagrama 9 — Estructura de Capas del Software

<div align="justify">

Las capas van del simulador a la entrega. La evidencia estadística sale de `tools/eval/build_campaign_statistical_report.py`.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    subgraph L1["Capa 1: Simulador base (CityLearn v2)"]
        direction LR
        CL2["CityLearn/citylearn/<br/>Física edificios + BESS + PV + EV"]
    end

    subgraph L2["Capa 2: Extensión experimental (CityLearn v3)"]
        direction LR
        ENV3["CityLearn/citylearn/v3/ (recompensa, configuración)<br/>CityLearn/citylearn/v3/service_guard.py (servicio mínimo, D-V6-140)<br/>CityLearn/citylearn/dec_pomdp.py (Dec-POMDP, constructor único)"]
    end

    subgraph L3["Capa 3: Dominio y recompensa del proyecto"]
        direction LR
        DOM["uc3m/domain/campaigns.py<br/>identidad y hash de campaña"]
        REW["uc3m/reward/<br/>ejes y telemetría de términos"]
        DOM --- REW
    end

    subgraph L4["Capa 4: Backends MADRL externos"]
        direction LR
        HARL["external/HARL/<br/>HAPPO"]
        OFFP["external/off-policy/<br/>MATD3"]
        MAAC_B["external/MAAC/<br/>MAAC"]
        HARL --- OFFP --- MAAC_B
    end

    subgraph L5["Capa 5: Lanzamiento único de la campaña"]
        direction LR
        CLI["uc3m/application/training/cli.py<br/>único punto de entrada"]
        CAMP["uc3m/application/training/fresh_campaign.py<br/>Etapas · intentos con reanudación exacta"]
        POOL["uc3m/application/training/phases.py<br/>pool común · techos de RAM/VRAM"]
        CHAINS["uc3m/application/training/chains.py<br/>una cadena por MADRL (D-18.29)"]
        NAT["uc3m/adapters/algorithms/native.py<br/>native_entrypoint.py<br/>puente al backend y control de recursos"]
        CLI --- CAMP --- CHAINS
        POOL --- NAT
    end

    subgraph L6["Capa 6: Evaluación, aceptación y entrega"]
        direction TB
        KPI["uc3m/application/evaluation/kpi_contract.py<br/>KPIs desde trazas"]
        AN["uc3m/application/evaluation/fresh_analysis.py<br/>estadística por semilla"]
        ACC["uc3m/application/training/fresh_acceptance.py<br/>puerta de aceptación"]
        KPI --- AN --- ACC
    end

    L1 -->|"extiende"| L2
    L2 -->|"usa"| L3
    L3 -->|"recompensa y supervisión"| L5
    L5 -->|"lanza"| L4
    L5 -->|"genera intentos para"| L6

    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef simulador fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px
    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    class L1,L2 simulador
    class L3 datos
    class L4 agente
    class L5 proceso
    class L6 evaluacion
```

---

## Tabla de Resultados v4 — Corrida retirada el 2026-11-01 (histórica, no vigente)

| Algoritmo | OE1 Flex Score | OE2 CO2 Score | OE3 Costo Score | Score Global | Rango |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **MATD3** | **0.7486** | **0.7515** | **0.7333** | **0.7445** | **1 (mejor)** |
| MASAC | 0.74 | 0.74 | 0.72 | ~0.73 | 2 |
| MAAC | 0.72 | 0.72 | 0.73 | ~0.72 | 3 |
| HAPPO | 0.70 | 0.70 | 0.70 | ~0.70 | 4 |

<div align="justify">

**Pruebas estadísticas (OE global):**

</div>

| Test | Resultado | p-valor | Conclusión |
|---|---|:---:|---|
| Shapiro-Wilk | Algunos grupos no normales | — | Justifica tests no paramétricos |
| Kruskal-Wallis | Diferencia entre algoritmos | **0.0459** | **Significativo α=0.05** |
| Mann-Whitney U: MATD3 vs HAPPO | MATD3 superior | **0.0182** | Significativo |
| Wilcoxon SR: MATD3 vs HAPPO | Diferencia sistemática | **2.62e-6** | Muy significativo |

---

## Archivos de Documentación y Referencia

| Documento | Contenido |
|---|---|
| `docs/architecture/defensa.md` | Este documento: los 9 diagramas del tutorial (`tools/figures/diagram_style.py`) |
| `docs/architecture/runbook.md` | Flujo vigente de la campaña |
| `docs/architecture/coordinacion.md` | Dec-POMDP y CTDE detallado |
| `docs/architecture/flujo.md` | Arquitectura profesional completa |
| `docs/chapters/cap1_objetivos.md` | Ejes OE1/OE2/OE3 |
