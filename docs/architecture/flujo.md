# Arquitectura profesional y flujo de trabajo CityLearn v3 MADRL

<div align="justify">

Proyecto: **Multi-agente de aprendizaje por refuerzo profundo para gestion coordinada de flexibilidad energética, emisiones de carbono y eficiencia económica en comunidades inteligentes**.

Este documento describe la arquitectura **real implementada** en el repositorio actual. No representa una arquitectura conceptual independiente: cada bloque apunta a rutas, scripts, backends, salidas y flujos existentes en el proyecto.

Fuente operativa vigente: `docs/architecture/runbook.md`, `docs/workflow_manifest.json` y `specs/018-campana-factura-v22/spec.md`. La campaña escribe sus artefactos en la raíz de la CLI, `outputs/campaigns/<storage_alias>/`, y copia cada intento verificado a Drive. En las secciones históricas 1 a 19, `<OutputRoot>` era la raíz de salida del lanzador retirado.

> **Situación vigente (2026-12-24).** La campaña vigente es `factura_v31` (`fresh_iquitos_20261217_factura_v31`, alias `iquitos_factura_v31`, SPEC-018 D-18.33) sobre `data/campaigns/iquitos_v6_trial31` (hash `47430227…`, 22/22 puertas), preparada el 2026-12-17 con sus cinco etapas autorizadas y **en entrenamiento** en Colab H100 desde el 2026-12-17/18. El 2026-12-22 a las 06:35 (hora de Perú), Drive guardaba 120 intentos terminados (9 del piloto, 72 del cribado, 25 de la HPO de MAAC y 14 de la de HAPPO) y 16 en curso; cada intento cortado se reanuda desde su último episodio verificado (SPEC-018 D-18.35 a D-18.37). Desde la sesión siguiente el planificador da prioridad a la cadena con más trabajo pendiente (MATD3, unos 2 pasos/s por intento), con un mínimo de 3 intentos por cadena, y guarda 12 GiB de reserva de disco (D-18.39). El 2026-12-23 la restauración rechazó los 11 intentos terminados de `confirm` de MAAC en E1 por el orden de sus opciones fijas; la comprobación las acepta ahora en cualquier orden con los mismos valores (D-18.40) y las copias de Drive siguen intactas. El 2026-12-24 el disco de Colab tenía 172 de 236 GB ocupados con 164 intentos terminados y limitaba los intentos simultáneos: desde la sesión siguiente cada intento terminado se restaura sin su traza, sus modelos por episodio ni su caché, que quedan solo en Drive, verificados byte a byte (D-18.41). El 2026-12-26, en una sesión nueva, MAAC pidió turno cuando HAPPO y MATD3 ya habían reservado casi toda la RAM y sus cinco intentos cortados quedaron en cola: desde la sesión siguiente el planificador guarda a cada cadena el sitio de sus 3 intentos mínimos aunque pida turno más tarde (D-18.42). Es `factura_v30` con tres correcciones: el entorno mantiene el confort y la carga de salida de los VE bajo cualquier política (SPEC-016 D-V6-140), la promoción a la HPO no detiene una cadena con candidatos válidos (SPEC-015 D-M3-73) y HAPPO hace 40 iteraciones PPO por año (D-M3-74). `factura_v30` se lanzó el 2026-12-16 y sus cadenas de HAPPO y MAAC se detuvieron el 2026-12-17 al entrar en la HPO, porque los 48 intentos evaluados del cribado daban peor servicio que no controlar; queda como evidencia. **No existe ningún resultado vigente.**
>
> **Situación anterior (2026-12-16).** La campaña vigente y definitiva (decisión del propietario) es `factura_v30` (`fresh_iquitos_20261215_factura_v30`, alias `iquitos_factura_v30`, SPEC-018 D-18.30, cadenas independientes D-18.29), declarada en `configs/experiments/iquitos.yaml` sobre `data/campaigns/iquitos_v6_trial31` (construido, hash `47430227…`, 22/22 puertas), con las cinco etapas autorizadas. Se lanzó en Colab H100 el 2026-12-16 desde el ZIP `iquitos_factura_v30_42f43589_colab_modular_overlay.zip`; desde `42f43589` las entradas de la campaña quedan congeladas (SPEC-018 D-18.31). En el piloto solo entraba HAPPO: el planificador compartido daba a los primeros intentos todo lo libre. Lo corrige SPEC-018 D-18.32 (cada intento conserva su requisito más una parte igual del sobrante; un intento por CPU) y la campaña sigue desde el ZIP `iquitos_factura_v30_e7165fb7_colab_modular_overlay.zip` (rama `fix/v30-shared-pool-fair-share`: `42f43589` más el reparto justo del planificador compartido, SPEC-018 D-18.32, por enmienda de fuente con el mismo ID de campaña), con el anterior en `MADRL_campaigns/_retired/`. Piloto en curso, **sin resultados todavía**. Sitio: 14 edificios y 14 agentes, `Building_0..13`. Compiten HAPPO, MATD3 y MAAC con la recompensa `thesis_indicators_v9` y los 26 KPI comparables (12/5/9). Cambios de esta versión: de día los VE solo hacen V2B y la V2G se limita a la punta 18–23 h sobre la carga del viaje (SPEC-016 D-V6-133); el término de la red en la recompensa y el KPI `dso_excess` son solo de importación, máx(0, P_distrito − L_imp) (D-V6-135); seis KPI de salud de la batería con su sentido declarado (D-V6-137, D-V6-139); cada BESS arranca el episodio en su mínimo, 1 − DoD, y en reposo pierde la autodescarga de su ficha (D-V6-138). `factura_v28` (trial29) y trial30 quedan como evidencia sin usar.

> **Registro del 2026-12-06 (superado).** La campaña vigente era `factura_v24` (`fresh_iquitos_20261206_factura_v24`, alias `iquitos_factura_v24`, SPEC-018 D-18.21), declarada en `configs/experiments/iquitos.yaml` sobre `data/campaigns/iquitos_v6_trial27` (construido, hash `ea3ee5ef…`), con las cinco etapas autorizadas y **sin ningún entrenamiento** (`scientific_acceptance` falso). `factura_v22` (trial15) y `factura_v23` (trial24) se retiraron sin lanzarse. Sitio: 14 edificios y 14 agentes, `Building_0..13` (Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13); se retiraron los tres edificios con datos modelados (D-V6-62). Compiten HAPPO, MATD3 y MAAC con la recompensa `thesis_indicators_v9` y 26 KPI. Todo entorno se crea con `citylearn.dec_pomdp.make_citylearn_v3_simulator` (SPEC-016 D-V6-115); la batería usa las curvas de su ficha en `citylearn/v3/battery.py` (D-V6-114) y el BESS de cada edificio es el óptimo del LP de MicroGrids con la batería del catálogo PowerPlus LiFe2433P, sin regla de diseño (D-V6-116, que sustituye a D-V6-104). El 2026-12-06 se borraron `uc3m/env` (UC3MEnv, BACT), `uc3m/algorithms`, `uc3m/kpis`, `uc3m/reward/axes.py` y `uc3m/reward/hphi.py` con sus pruebas.
>
> **Registro del 2026-12-05 (superado).** `factura_v21` (preparada, nunca lanzada) quedó retirada el 2026-12-04 y la sustituye `factura_v22` (SPEC-018), preparada el 2026-12-05 sobre `e13ac711` y publicada en Drive, **sin ningún entrenamiento**. Usa `data/campaigns/iquitos_v6_trial15`, verificado con 15/15 puertas (hash `c427cd73…`; D-18.7, D-18.9, D-18.10), declarado en `configs/experiments/iquitos.yaml`. El sitio tiene 14 edificios y 14 agentes: los tres edificios con datos modelados salen (SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO, MATD3 y MAAC; MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26) y queda como trabajo futuro. Las camionetas de los 14 edificios hacen V2G con exportación, pagada al precio en barra efectivo de la hoja mensual de Osinergmin vigente, el mismo del excedente FV y del BESS (D-18.4, D-18.5, D-V6-121; supuesto de diseño sin base legal vigente). Se entrena con la CLI `uc3m.application.training.cli` desde el tutorial de Colab, por etapas (`pilot`, `hpo_screen`, `hpo`, `confirm`, `sensitivity`), con el piloto y el cribado sobre 3 semillas y una compuerta robusta entre ellos (D-18.3); ver `docs/architecture/runbook.md`. El plano maestro (§0) muestra la campaña vigente. Las antiguas secciones 1 a 19 (lanzador local, dataset del paquete y corridas v3/v4) se retiraron el 2026-12-06 (sección 2).

</div>

## 0. Plano maestro de seguimiento del proyecto

<div align="justify">

Este plano es la lectura principal del proyecto. Se sigue de arriba abajo: empieza en el problema de tesis y el dataset, pasa por CityLearn v2, la capa CityLearn v3, los tres MADRL que compiten en `factura_v31`, los tres ejes, la compuerta informativa del piloto, los artefactos de entrenamiento, la evaluación, las líneas base (sin control y RBC) y termina en los resultados comparativos para la tesis.

</div>

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', 'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, 'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 50, 'padding': 8}}}%%
flowchart TD
    START([Inicio del proyecto<br/>problema de investigación])
    PLAN["Plan de tesis y diagnóstico<br/>Plan_Tesis_MADRL_Diagnostico_v17.pdf<br/>docs/chapters/cap1_objetivos.md"]
    DATA["Dataset factura_v31<br/>data/campaigns/iquitos_v6_trial31<br/>(construido, 22/22 puertas)<br/>14 edificios Iquitos + VE G2V, V2B y V2G en punta"]
    V2["CityLearn v2 base<br/>CityLearn/citylearn<br/>simulador + KPIs v2"]
    V3["CityLearn v3 implementado<br/>CityLearn/citylearn/v3<br/>environment + objectives + service_guard"]
    REW["Reward v3 MADRL<br/>perfil thesis_indicators_v9 (D-V6-97)<br/>pesos por eje + pago común team_mean"]
    ADAPT["Adaptador MADRL común<br/>citylearn_v3_training_common.py<br/>Dec-POMDP + CTDE: state() con 3 extras del crítico"]
    ALGS["3 MADRL en factura_v31<br/>HAPPO, MATD3, MAAC"]
    LAUNCH{"CLI de campaña<br/>uc3m.application.training.cli<br/>piloto, cribado, HPO, confirmación"}
    GATE{"Compuerta informativa del piloto (D-M3-67)<br/>3 semillas, sin calentamiento,<br/>evaluación determinista vs sin control<br/>stages/pilot_learning_gate.json"}

    E1["OE1 / E1<br/>Flexibilidad energética<br/>KPIs: peak, ramping, load factor,<br/>PV, batería, EV"]
    E2["OE2 / E2<br/>Emisiones de CO₂<br/>KPIs: carbon_emissions,<br/>control, baseline, delta"]
    E3["OE3 / E3<br/>Costos energéticos<br/>KPIs: electricity_cost,<br/>cost_peak, price deviation"]

    TRAIN["Entrenamiento GPU<br/>PyTorch CUDA<br/>episodios + checkpoints"]
    MON["Monitor del tutorial<br/>celdas 7.2 y 7.6<br/>intentos, RAM, VRAM, GPU, CPU"]
    ART["Artefactos por intento<br/>outputs/campaigns/&lt;storage_alias&gt;<br/>attempt.json, learning_evidence.json,<br/>completion.json, data/trace.csv, checkpoints"]
    EVAL["Evaluación congelada determinista<br/>KPIs por eje + figuras<br/>traza por paso en confirm y sensitivity<br/>step_trace_*.npz (D-18.6)"]
    B2["Líneas base<br/>sin control + RBC<br/>uc3m/application/evaluation/baselines.py"]
    CMP["Selección del modelo<br/>un solo winner (D-M3-24)<br/>inferencial o mayor hipervolumen"]
    FIN([Fin del flujo<br/>evidencia para tesis<br/>tablas + gráficas + conclusiones])

    START -->|1. define alcance| PLAN
    PLAN -->|2. selecciona datos| DATA
    DATA -->|3. alimenta simulador| V2
    V2 -->|4. se conserva y extiende| V3
    V3 -->|5. expone entorno multiagente| REW
    REW -->|6. entrega recompensa específica| ADAPT
    ADAPT -->|7. conecta wrappers| ALGS
    ALGS -->|8. invoca scripts| LAUNCH
    LAUNCH -->|8b. piloto E1 x 3 semillas| GATE
    GATE -->|9a. sigue siempre: cribado y HPO| E1
    GATE -->|9b. sigue siempre| E2
    GATE -->|9c. sigue siempre| E3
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

    classDef entrada fill:#fef3c7,stroke:#b45309,color:#0f172a,stroke-width:2px
    classDef datos fill:#dbeafe,stroke:#2563eb,color:#0f172a,stroke-width:2px
    classDef simulador fill:#ccfbf1,stroke:#0f766e,color:#0f172a,stroke-width:2px
    classDef agente fill:#ede9fe,stroke:#7c3aed,color:#0f172a,stroke-width:2px
    classDef proceso fill:#e0e7ff,stroke:#4f46e5,color:#0f172a,stroke-width:2px
    classDef evaluacion fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
    classDef resultado fill:#ffedd5,stroke:#c2410c,color:#0f172a,stroke-width:2px
    classDef neutro fill:#f1f5f9,stroke:#475569,color:#0f172a,stroke-width:2px
    class START,FIN neutro
    class PLAN entrada
    class DATA datos
    class V2,V3,REW,ADAPT simulador
    class ALGS,E1,E2,E3 agente
    class LAUNCH,TRAIN,MON,ART proceso
    class GATE,EVAL,B2 evaluacion
    class CMP resultado
```

### Seguimiento verificable por etapa

| Paso | Caja del flujo | Archivo o ruta que confirma la etapa | Resultado esperado |
|---|---|---|---|
| 1 | Plan y diagnostico | `Plan_Tesis_MADRL_Diagnostico_v17.pdf`, `docs/chapters/cap1_objetivos.md` | Objetivos y tres ejes definidos. |
| 2 | Dataset | `data/campaigns/iquitos_v6_trial31/` (construido, hash `47430227…`; `dataset_acceptance.json` con 22/22 puertas, incluida `every_building_g2v_and_v2g`, FR-018.3) | 14 edificios reales de Iquitos con facturas medidas + VE con G2V, V2B de día y V2G solo en la punta 18–23 h (D-V6-133); cada BESS arranca en su mínimo (D-V6-138). |
| 3 | CityLearn v2 base | `CityLearn/citylearn` | Simulador y KPIs v2 conservados. |
| 4 | CityLearn v3 | `CityLearn/citylearn/v3/objectives.py`, `CityLearn/citylearn/v3/environment.py` | Objetivos OE1/OE2/OE3 y entorno v3. |
| 5 | Reward v3 | `CityLearn/citylearn/v3/reward.py` | Perfil `thesis_indicators_v9`, común a los MADRL, con términos y ejes normalizados por la corrida sin control (D-M3-25) y la revisión de D-V6-64 (delta con peso 0, cargo por potencia en moneda, `term_bound`, peso de distrito); v9 añade el CO2 directo evitado por los VE (D-V6-97) y `cost_delta` liquida la exportación a su precio (D-V6-121). |
| 6 | Adaptador Dec-POMDP/CTDE | `CityLearn/citylearn/dec_pomdp.py`, `CityLearn/scripts/citylearn_v3_training_common.py` | Observación y estado del crítico con las dimensiones que genera `tools/thesis/dec_pomdp_tuple.py` en [tupla_dec_pomdp.md](tupla_dec_pomdp.md), rejilla de 5 niveles (BESS −1/−0,25/0/0,25/1), reescalado a′ de HAPPO y MATD3, trazas y artefactos. |
| 7 | 3 MADRL | `uc3m/adapters/algorithms/native_entrypoint.py`, `configs/algorithms/native.yaml` | Compiten HAPPO, MATD3 y MAAC (D-M3-26), con las correcciones declaradas D-M3-29 a D-M3-33. |
| 8 | CLI de campaña | `uc3m/application/training/cli.py`, `configs/experiments/iquitos.yaml` | Etapas `pilot` (E1 × 3 semillas), `hpo_screen` (72 intentos), `hpo`, `confirm` y `sensitivity`; una sola fase `[[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27; D-18.3). |
| 8b | Compuerta informativa del piloto | `uc3m/application/training/pilot_gate.py`, `stages/pilot_learning_gate.json` | Tendencia sin calentamiento con ruido estimado entre semillas y evaluación determinista frente a la referencia sin control; es informativa y no detiene la campaña (D-M3-24(6), D-M3-36, D-M3-67). |
| 9 | Monitor | Celdas 7.2 y 7.6 de `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb` | Estado de los intentos y uso de RAM, VRAM, GPU y CPU. |
| 10 | Artefactos | `outputs/campaigns/<storage_alias>/` (raíz de la CLI, copiada a Drive) | `campaign_manifest.json`, `stages/`, y por intento `attempt.json`, `learning_evidence.json`, `completion.json`, trace y checkpoints. |
| 10b | Traza de evaluación por paso | `evaluation_manifest.json["step_traces"]`, `step_trace_<candidato>.npz` + `.schema.json` | Solo en `confirm` y `sensitivity` (`evaluation.step_trace_stages`): por paso y candidato (3 MADRL, RBC, sin control) SOC, potencia por toma, cargas, FV, clima interior, precio, acción pedida/enviada/aplicada y recompensa por término; sha256 verificado al leer (D-18.6, estado `revisión`). |
| 11 | Líneas base | `uc3m/application/evaluation/baselines.py`, `uc3m/adapters/citylearn/policy_inference.py` | Sin control (con la carga de VE sin gestión, D-18.10) y RBC sobre el mismo dataset, actuando en las unidades del canal (D-M3-42). |
| 12 | Selección | `uc3m/application/evaluation/model_selection.py` | Un solo `winner` (D-M3-24): inferencial o, si no se detecta, mayor hipervolumen medio en validación (`winner_basis`). |
| 13 | Fin | `outputs/campaigns/<storage_alias>/`, `tools/eval/build_campaign_statistical_report.py` | Evidencia final para tesis (aún no existe: `factura_v31` no se ha entrenado). |

## 1. Aportes originales al motor de simulación (2026-06-13)

<div align="justify">

El fork `github.com/Mac-Tapia/CityLearn.git` incorpora cuatro extensiones originales al núcleo físico de simulación (commit `54b1938e` del submódulo CityLearn). A2, A3 y A4 son retrocompatibles; A1 no lo es en magnitud (f_crate < 1 por debajo de 1C). Registro histórico de `factura_v22` y `factura_v21` (retiradas sin lanzarse); desde `factura_v24`, y en la vigente `factura_v31`, la batería sigue las curvas de su ficha en la capa v3 (`citylearn/v3/battery.py`, SPEC-016 D-V6-114); el uso de A1 a A4 se verificó sobre trial27 (registro del 2026-12-06). En aquellas campañas solo A1 actuaba: el BESS se degrada con la temperatura exterior de cada paso. A2 queda inactivo por diseño, porque la generación PV del dataset ya incluye la pérdida térmica (pvlib SAPM, D-V6-9); A3 equivale al original en datos horarios (el cargo por potencia lo modela `citylearn/v3/bill.py`); A4 no se usa: el dataset aplica un factor de carbono constante de 0,6669 kgCO₂/kWh. Detalle en `docs/thesis/aportes.md`.

</div>

| # | Aporte | Archivo | Método / Clase | Modelo |
| --- | ------ | ------- | -------------- | ------ |
| A1 | Degradación BESS C-rate + Arrhenius (LiFePO4) | `energy_model.py` | `Battery.degrade(temperature_celsius)`; la temperatura la pasa `Building.update_electrical_storage` | `ΔC = base × C_rate^0.55 × exp[Ea/R × (1/T_ref−1/T)]` |
| A2 | Corrección PV temperatura tropical (IEC 61215) | `energy_model.py` | `PV.get_generation(dry_bulb_temperature, ghi)` | `T_cell = T_amb + (NOCT−20)/800×G`; `P(T) = P_STC[1+γ(T_cell−25)]` |
| A3 | KPI pico con ventana de facturación configurable | `cost_function.py` | `CostFunction.peak(billing_window_steps=1)` | Máximo rodante antes de agrupación diaria; OSINERGMIN MT-3/MT-4 |
| A4 | Intensidad de carbono dinámica diesel+PV | `energy_model.py` | `CarbonIntensityModel(base_ci=0.790, pv_factor=0.15)` | `CI(t) = 0.790 × (1−0.15×min(GHI/1000,1))` |

<div align="justify">

Documentación completa: `docs/thesis/aportes.md` (17 referencias, 2019–2024).

</div>

## 2. Secciones retiradas

<div align="justify">

Las antiguas secciones 1 a 4 y 5 a 19 describían el lanzador local `-Scenario ALL`, el dataset horario del paquete CityLearn ya borrado (SPEC-016 D-V6-117), los 4 MADRL con MASAC y las corridas v3/v4 retiradas el 2026-11-01. Se retiraron de este documento el 2026-12-06 por orden del propietario y quedan en el historial de Git (revisión `87856d69`). El estado vigente es la sección 0 y `docs/architecture/runbook.md`: `factura_v31` sobre `data/campaigns/iquitos_v6_trial31`, con los 14 edificios del sitio (`Building_0..13`) y un agente por edificio.

</div>
