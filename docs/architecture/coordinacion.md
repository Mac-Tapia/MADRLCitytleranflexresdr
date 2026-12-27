<div align="justify">

> **Resultados históricos retirados (propietario, 2026-11-01).** Las cifras inferenciales de este documento (p-valores, ganadores, rankings) vienen de corridas anteriores que ya no cuentan. La única fuente válida de cifras estadísticas será `tools/eval/build_campaign_statistical_report.py` sobre la campaña nueva (SPEC-009, módulo 4); hasta entonces no se citan.

> **Situación vigente (2026-12-24).** La campaña vigente es `factura_v31` (`fresh_iquitos_20261217_factura_v31`, alias `iquitos_factura_v31`, SPEC-018 D-18.33) sobre `data/campaigns/iquitos_v6_trial31` (hash `47430227…`, 22/22 puertas), preparada el 2026-12-17 con sus cinco etapas autorizadas y **en entrenamiento** en Colab H100 desde el 2026-12-17/18. El 2026-12-22 a las 06:35 (hora de Perú), Drive guardaba 120 intentos terminados (9 del piloto, 72 del cribado, 25 de la HPO de MAAC y 14 de la de HAPPO) y 16 en curso; cada intento cortado se reanuda desde su último episodio verificado (SPEC-018 D-18.35 a D-18.37). Desde la sesión siguiente el planificador da prioridad a la cadena con más trabajo pendiente (MATD3, unos 2 pasos/s por intento), con un mínimo de 3 intentos por cadena, y guarda 12 GiB de reserva de disco (D-18.39). El 2026-12-23 la restauración rechazó los 11 intentos terminados de `confirm` de MAAC en E1 por el orden de sus opciones fijas; la comprobación las acepta ahora en cualquier orden con los mismos valores (D-18.40) y las copias de Drive siguen intactas. El 2026-12-24 el disco de Colab tenía 172 de 236 GB ocupados con 164 intentos terminados y limitaba los intentos simultáneos: desde la sesión siguiente cada intento terminado se restaura sin su traza, sus modelos por episodio ni su caché, que quedan solo en Drive, verificados byte a byte (D-18.41). El 2026-12-26, en una sesión nueva, MAAC pidió turno cuando HAPPO y MATD3 ya habían reservado casi toda la RAM y sus cinco intentos cortados quedaron en cola: desde la sesión siguiente el planificador guarda a cada cadena el sitio de sus 3 intentos mínimos aunque pida turno más tarde (D-18.42). Es `factura_v30` con tres correcciones: el entorno mantiene el confort y la carga de salida de los VE bajo cualquier política (SPEC-016 D-V6-140), la promoción a la HPO no detiene una cadena con candidatos válidos (SPEC-015 D-M3-73) y HAPPO hace 40 iteraciones PPO por año (D-M3-74). `factura_v30` se lanzó el 2026-12-16 y sus cadenas de HAPPO y MAAC se detuvieron el 2026-12-17 al entrar en la HPO, porque los 48 intentos evaluados del cribado daban peor servicio que no controlar; queda como evidencia. **No existe ningún resultado vigente.**
>
> **Situación anterior (2026-12-16).** La campaña vigente y definitiva (decisión del propietario) es `factura_v30` (`fresh_iquitos_20261215_factura_v30`, alias `iquitos_factura_v30`, SPEC-018 D-18.30; cadenas independientes por MADRL, D-18.29; cinco etapas autorizadas; lanzada en Colab H100 el 2026-12-16 desde el ZIP `iquitos_factura_v30_e7165fb7_colab_modular_overlay.zip` (rama `fix/v30-shared-pool-fair-share`: `42f43589` más el reparto justo del planificador compartido, SPEC-018 D-18.32, por enmienda de fuente con el mismo ID de campaña), piloto en curso, sin resultados todavía) sobre el dataset `data/campaigns/iquitos_v6_trial31` (construido, hash `47430227…`, 22/22 puertas). Las entradas de la campaña quedan congeladas desde `42f43589` (D-18.31); solo el planificador compartido cambia por D-18.32: cada intento conserva su requisito más una parte igual del sobrante, y las tres cadenas entrenan a la vez. Recompensa `thesis_indicators_v9` con el término de red solo de importación (SPEC-016 D-V6-135); 26 KPI comparables (12/5/9) más los seis de salud de la batería (D-V6-137, D-V6-139). Los VE hacen V2B de día y V2G solo en la punta 18–23 h (D-V6-133); cada BESS arranca en su mínimo, 1 − DoD (D-V6-138). La coordinación entre los 14 agentes no cambia respecto del registro siguiente.

> **Registro del 2026-12-06 (superado).** La campaña vigente era `factura_v24` (`fresh_iquitos_20261206_factura_v24`, alias `iquitos_factura_v24`, SPEC-018 D-18.21; cinco etapas autorizadas, sin entrenamiento, `scientific_acceptance` falso) sobre el dataset `data/campaigns/iquitos_v6_trial27` (construido, hash `ea3ee5ef…`). `factura_v22` (`iquitos_v6_trial15`) y `factura_v23` (`iquitos_v6_trial24`) se retiraron sin lanzarse, como antes `factura_v21` (`iquitos_v6_trial14`). Recompensa `thesis_indicators_v9`; 26 KPI. El estado del crítico (CTDE) es la concatenación de las observaciones locales más 3 acumuladores diarios `critic_day_*` (`citylearn/dec_pomdp.py`). El BESS de cada edificio es el óptimo del LP de MicroGrids con la batería del catálogo PowerPlus LiFe2433P (SPEC-016 D-V6-116, que sustituye a D-V6-104), con las curvas de su ficha en `citylearn/v3/battery.py` (D-V6-114).
>
> **Registro del 2026-12-05 (superado).** La campaña entonces vigente era `factura_v22` (`fresh_iquitos_20261204_factura_v22`, SPEC-018; preparada el 2026-12-05 sobre `e13ac711`, sin entrenamiento), sobre el dataset `data/campaigns/iquitos_v6_trial15` (15/15 puertas, hash `c427cd73…`); `factura_v21` (`iquitos_v6_trial14`) se retiró el 2026-12-04 sin lanzarse. Sitio: 14 edificios y 14 agentes (Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13). Los tres edificios con datos modelados salen del sitio (SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO, MATD3 y MAAC. MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26) y queda como trabajo futuro (`docs/audits/retiro_masac_literatura_20261203.md`): su mezclador lineal y monótono no representa el acoplamiento del pico coincidente. El pago es común (`team_mean`, juego de interés idéntico) y el perfil `thesis_indicators_v8` normaliza cada término y cada eje por su magnitud media sin control (D-M3-25); la mezcla 0,30/0,70 del diseño anterior se retiró y las cuotas de la §3.3 son un esquema de ese diseño. La campaña termina con un solo ganador (D-M3-24): el `winner` inferencial o, si las pruebas no lo detectan, el de mayor hipervolumen medio en validación (`winner_basis`). Score_OG, Borda y Kruskal-Wallis de la §5 describen el diseño anterior.

</div>

# Cooperación, Coordinación y Control Distrital MADRL

<div align="justify">

**Fecha:** 2026-06-12
**Proyecto:** MADRLCitytleranflexresdr
**Sección tesis:** Capítulo III §3.2.4, §3.2.5, §3.3.2, §3.3.3

</div>

---

## 1. KPIs por Escenario de Entrenamiento

<div align="justify">

Cada escenario evalúa **todos los KPIs** del entorno CityLearn al final del episodio, aunque el entrenamiento priorice uno. Los KPIs son computados a nivel **distrital** (suma o promedio sobre los 14 edificios y 8 760 pasos del episodio), no por edificio individual. Los nombres exactos de los KPIs corresponden a los definidos en la API oficial de CityLearn v2 (Nweye et al., 2024) y empleados como estándar de benchmarking en el CityLearn Challenge (Nweye et al., 2023).

</div>

| Escenario | OE | w_eje | KPI primario de evaluación | KPIs secundarios evaluados |
| --------- | -- | :---: | -------------------------- | -------------------------- |
| **E1** | OE.1 Flexibilidad | 0.60 | `peak_average` · `ramping_average` · `1−load_factor_average` | costo 0.25 · CO₂ 0.15 |
| **E2** | OE.2 Emisiones CO₂ | 0.60 | `carbon_emissions_total` · `carbon_emissions_from_electrical_consumption` | flexibilidad 0.25 · costo 0.15 |
| **E3** | OE.3 Costos | 0.60 | `electricity_cost_total` · `electricity_cost_from_electrical_consumption` | CO₂ 0.25 · flexibilidad 0.15 |

<div align="justify">

> **Distinción crítica:** los KPIs de evaluación son los del entorno CityLearn (computados independientemente de la función de recompensa), no las componentes del reward. Esta separación garantiza comparabilidad entre escenarios aunque los pesos de entrenamiento sean distintos (Vázquez-Canteli et al., 2020; Nweye et al., 2024).

</div>

### KPI de recompensa (seguimiento de entrenamiento, no de evaluación)

<div align="justify">

Extraídos de `live_progress.json` y `trace.csv` durante el entrenamiento:

</div>

```
reward_mean           ← retorno promedio del episodio
flex_component_mean   ← componente flex de la recompensa
co2_component_mean    ← componente carbono
cost_component_mean   ← componente costo
ev_component_mean     ← componente EV
team_reward_mean      ← promedio distrital de recompensas
```

<div align="justify">

Estos se usan para seguimiento de convergencia, no para el ranking inter-algoritmo final.

</div>

---

## 2. Qué ES el MADRL — Definición Operativa

```
Edificio (agente)  ≠  MADRL

Edificio  →  quién decide (la entidad que actúa)
MADRL     →  cómo aprendió a decidir, y cómo los 14 aprenden coordinadamente
```

<div align="justify">

El **edificio es el agente**: tiene una red neuronal πᵢ que mapea su observación local a su acción local. En ejecución, solo corre esa política — MADRL ya no "corre". Esta propiedad corresponde al paradigma de Proceso de Decisión de Markov Parcialmente Observable Descentralizado (Dec-POMDP), donde la ejecución es descentralizada aunque el entrenamiento puede ser centralizado (Oliehoek & Amato, 2016).

El **MADRL es el framework algorítmico** que entrena las 14 políticas simultáneamente con mecanismos de coordinación bajo el paradigma CTDE — Centralized Training with Decentralized Execution (Lowe et al., 2017). Cuando el entrenamiento termina, MADRL produjo 14 redes neuronales calibradas para trabajar juntas.

</div>

### Qué tiene cada edificio-agente

```
Observación local oᵢ(t):
  [mes, hora, tipo_día, T_interior, demanda_enfriamiento, DHW,
   carga_no_desplazable, generación_solar,
   BESS_SOC, P_BESS_acción,
   EV_estado_k, EV_salida_k, EV_SOC_requerido_k, EV_llegada_estimada_k,
   intensidad_carbono, precio_electricidad,
   GHI, T_ambiente, HR]
  → dimensión dₒᵢ por edificio: depende de sus equipos; las observaciones de las tomas se
    agregan por clase de vehículo (SPEC-016 D-V6-49)

Acción local aᵢ(t):
  [P_BESS ∈ [−P_max, +P_max] kW,
   aire_acondicionado (cooling_device),
   P_EV_cargador_k por toma]
  → dimensión dₐᵢ = 2 + nᵢᶜʰ (BESS, aire acondicionado y una acción por toma);
    5 niveles comunes por equipo (SPEC-015 D-M3-7)

Red neuronal πᵢ: oᵢ → aᵢ   (MLP o RNN según el backend)
```

### Qué añade MADRL sobre 14 DRL independientes

| Problema sin MADRL | Solución MADRL |
| ------------------ | -------------- |
| Todos los edificios descargan BESS al mismo tiempo (misma señal de precio) → pico de exportación | Crítico centralizado aprende que la acción individual es mala cuando el distrito está en ese estado |
| Agente que mejora localmente puede perjudicar al distrito | Pago común `team_mean`: todos los agentes reciben `R = (1/N) Σᵢ rᵢ` (juego de interés idéntico); la mezcla 0,30/0,70 anterior se retiró porque no tenía efecto bajo `team_mean` (`CityLearn/citylearn/v3/reward.py`) |
| Sin garantía de que mejoras individuales sean compatibles | HAPPO: actualización secuencial garantiza mejora monótona de la política conjunta (Kuba et al., 2021) |
| Sin ponderación de influencia entre agentes | MAAC: atención aprende cuánto influye cada edificio en el valor distrital (Iqbal & Sha, 2019) |

---

## 3. Cooperación, Coordinación y Comunicación — Dónde Ocurre Cada Cosa

### 3.1 Durante entrenamiento — aquí está TODA la cooperación real

| Mecanismo | Qué hace | Algoritmo |
| --------- | -------- | --------- |
| **Crítico centralizado** `Q(s, a₁,…,a₁₄)` o `V(s)` | Ve estado global `s = [o₁,…,o₁₄]` — evalúa si la acción conjunta es buena para el distrito (Lowe et al., 2017) | HAPPO, MATD3, MAAC |
| **team_reward** `= (1/N) Σᵢ reward_i` (`team_mean`) | Recompensa común: cada agente recibe la misma señal colectiva del distrito; perfil `thesis_indicators_v9`, con cada término y eje normalizados por su magnitud sin control (D-M3-25) | Todos |
| **Actualización secuencial (HAPPO)** | Actualiza π₁, luego π₂ condicionado al nuevo π₁, ..., π₁₄ al final. Garantiza que ninguna actualización individual deteriora la política conjunta (Kuba et al., 2021; Hu et al., 2023) | HAPPO |
| **Mecanismo de atención (MAAC)** | Crítico de cada agente pondera contribuciones de los otros 13 con 4 cabezas de atención (Iqbal & Sha, 2019) | MAAC |

### 3.2 Durante ejecución — NO hay comunicación

```
Ejecución: πᵢ(aᵢ | oᵢ)  ←  solo observación local del edificio i
```

<div align="justify">

Los 14 agentes actúan **completamente independientes** en tiempo de inferencia. No hay red de comunicación, no hay mensajes entre edificios, no hay acceso al estado de otros agentes. La coordinación fue **internalizada** en los pesos de la red neuronal durante el entrenamiento CTDE (Lowe et al., 2017; Oliehoek & Amato, 2016).

Esta propiedad es la que hace el sistema desplegable en edificios reales sin infraestructura de comunicación especial.

</div>

### 3.3 Coordinación implícita a través del entorno físico

<div align="justify">

Tres fuentes de coordinación que no requieren mensajes explícitos:

1. **Señales compartidas**: todos los edificios observan el mismo `electricity_price(t)` y `carbon_intensity(t)`. En hora punta todos tienen incentivo a descargar BESS → reducción colectiva sin coordinación explícita.

2. **Internalización CTDE**: durante los episodios de entrenamiento (8 760 pasos cada uno) el crítico centralizado evaluó miles de combinaciones de acciones conjuntas. La política aprendida tiene codificado implícitamente "qué hacen los otros en este contexto de precio/clima".

3. **Física del entorno** (único canal implícito en ejecución):

</div>

```
district_import(t) = Σᵢ max(0, net_load_i(t))
peak_share(t)      = district_import(t) / N
ramp_share(t)      = |district_import(t) − district_import(t−1)| / N
```

<div align="justify">

Esquema del diseño anterior (dividía por el número de edificios del sitio anterior a D-V6-62); el perfil vigente `thesis_indicators_v9` normaliza con referencias por edificio y por la corrida sin control (D-M3-23, D-M3-25).
Si 13 edificios descargan BESS y reducen `district_import(t)`, el edificio restante recibe menor penalización flex vía `team_reward`. Este es el único "mensaje" entre agentes en ejecución: el estado compartido de la red eléctrica.

</div>

---

## 4. Control a Nivel Distrito — Cómo los 14 Agentes Producen Control Emergente

### 4.1 No existe un agente distrital

<div align="justify">

No hay controlador central, no hay maestro enviando setpoints, no hay jerarquía de control. El control distrital es un **comportamiento emergente** de los 14 agentes descentralizados actuando en el mismo entorno físico.

</div>

### 4.2 Loop de control distrital en cada paso horario t

```
1. Cada edificio i observa oᵢ local
2. πᵢ(aᵢ | oᵢ) → acción local (BESS, aire acondicionado, tomas VE)
3. Entorno ejecuta las 14 acciones simultáneamente
4. Entorno computa:
     net_load_i(t)       = import_i(t) − export_i(t)
     district_import(t)  = Σᵢ max(0, net_load_i(t))   ← señal distrital
5. reward_function computa reward_i(t) (thesis_indicators_v9)
     → el eje de flexibilidad usa el pico y la rampa del distrito,
       normalizados por la corrida sin control (D-M3-25)  ← efecto distrital entra aquí
6. team_reward(t) = mean(reward_i(t))                  ← promedia los 14 (team_mean)
7. [entrenamiento] gradiente actualiza πᵢ usando team_reward
8. t+1: cada edificio actúa de nuevo
```

### 4.3 Mecanismo distrital por algoritmo

<div align="justify">

**HAPPO — garantía matemática de mejora distrital:**

El Surrogate Objective garantiza `J(π_new) ≥ J(π_old)` sobre la política **conjunta** (Kuba et al., 2021; Hu et al., 2023). Cada actualización individual de πᵢ está condicionada a que no deteriore el rendimiento conjunto mediante el ratio de importancia por secuencia de agentes. El crítico centralizado `V(s)` donde `s = [o₁,...,o₁₄]` evalúa el valor del estado completo del distrito.

**MATD3 — doble crítico conjunto:**

Dos críticos `Q1(s, a₁,...,a₁₄)` y `Q2(s, a₁,...,a₁₄)` evalúan la acción conjunta de los 14 edificios, extendiendo el paradigma de doble crítico de TD3 (Fujimoto et al., 2018) al entorno multiagente con estado global compartido (Hu et al., 2023). El estimador pesimista `min(Q1, Q2)` evita sobreestimar el valor distrital. El gradiente del actor de cada edificio i es:

</div>

```
∇_{θᵢ} J = E[ ∇_{aᵢ} Q1(s, a₁,...,aᵢ,...,a₁₄) · ∇_{θᵢ} πᵢ(oᵢ) ]
```

<div align="justify">

El edificio i aprende a mejorar el Q **distrital**, no su Q individual.

**MAAC — atención distrital dinámica:**

</div>

```
Vᵢ = f( encode(oᵢ, aᵢ),  attention-pool({ encode(oⱼ, aⱼ) : j≠i }) )
```

<div align="justify">

El crítico de cada edificio aprende a ponderar la influencia de los otros 13 mediante mecanismos de auto-atención multi-cabeza (Iqbal & Sha, 2019). Edificios con mayor impacto distrital (por ejemplo, los de más tomas o mayor BESS; §6.4) recibirán mayor peso de atención de los demás, reflejando su contribución relativa a la dinámica del distrito.

</div>

### 4.4 Comportamiento distrital emergente

```
Sin MADRL (baseline):                    Con MADRL entrenado:
  Pico = Σᵢ pico_i (todos sincronizan)   Pico < Σᵢ pico_i (descarga escalonada)
  Ramping violento (14 sinc)             Ramping suavizado
  EV carga al llegar                     EV carga en valle / solar disponible
  BESS reactivo                          BESS anticipa pico distrital

Por escenario:
  E1 → crítico penaliza peak_share      → agentes aprenden a coordinar descarga en punta
  E2 → crítico penaliza import × CI     → agentes aprenden a importar cuando CI es baja
  E3 → crítico penaliza import × precio → agentes aprenden arbitraje TOU
```

---

## 5. Determinación del Mejor MADRL Global (O.G.)

### 5.1 Problema de la determinación global

<div align="justify">

Los escenarios E1/E2/E3 entrenan con vectores de peso distintos. El algoritmo que "gana" E1 fue entrenado para maximizar flex — no es un ganador justo en los otros ejes. La determinación de O.G. requiere un método de agregación inter-eje que no favorezca el eje de entrenamiento de ningún algoritmo.

</div>

### 5.2 Score_OG — ranking integrado multiobjetivo

<div align="justify">

**Paso 1 — Extracción de KPIs por eje y algoritmo:**

</div>

```
KPI_flex(a)  ← peak_average            de a/E1_seed_0/data/results.json   (↓ mejor)
KPI_co2(a)   ← carbon_emissions_total  de a/E2_seed_0/data/results.json   (↓ mejor)
KPI_cost(a)  ← electricity_cost_total  de a/E3_seed_0/data/results.json   (↓ mejor)
```

<div align="justify">

**Paso 2 — Normalización min-max inter-algoritmo (invirtiendo a "mayor = mejor"):**

</div>

```
KPI_flex_norm(a) = 1 − [KPI_flex(a) − min_a KPI_flex] / [max_a KPI_flex − min_a KPI_flex]
KPI_co2_norm(a)  = 1 − [KPI_co2(a)  − min_a KPI_co2]  / [max_a KPI_co2  − min_a KPI_co2]
KPI_cost_norm(a) = 1 − [KPI_cost(a) − min_a KPI_cost] / [max_a KPI_cost − min_a KPI_cost]
```

<div align="justify">

**Paso 3 — Score global con pesos iguales [1/3, 1/3, 1/3]:**

</div>

```
Score_OG(a) = (1/3)·KPI_flex_norm(a) + (1/3)·KPI_co2_norm(a) + (1/3)·KPI_cost_norm(a)
```

<div align="justify">

Justificación de pesos iguales: el O.G. exige gestión *coordinada* sin preferencia a priori por ningún eje (Roijers et al., 2013, JAIR; Felten et al., 2024, JAIR arXiv:2311.12495).

</div>

### 5.3 Análisis de dominancia de Pareto (complementario)

<div align="justify">

El algoritmo `a` **domina de Pareto** al algoritmo `b` si:

</div>

```
KPI_flex_norm(a) ≥ KPI_flex_norm(b)  Y
KPI_co2_norm(a)  ≥ KPI_co2_norm(b)   Y
KPI_cost_norm(a) ≥ KPI_cost_norm(b)  Y
∃ eje k : KPI_k_norm(a) > KPI_k_norm(b)
```

<div align="justify">

Si existe un algoritmo no dominado → es el ganador inequívoco de O.G. (Roijers et al., 2013). Si ninguno domina (frente de Pareto, lo que ocurre cuando ningún algoritmo es mejor en todos los ejes simultáneamente) → el Score_OG con pesos iguales decide.

</div>

### 5.4 Ranking de Borda (verificación no paramétrica)

<div align="justify">

Para cada eje e, asignar rango r_e(a) ∈ {1,2,3,4} donde rango 1 = mejor KPI:

</div>

```
Borda(a) = r_flex(a) + r_co2(a) + r_cost(a)
```

<div align="justify">

El algoritmo con menor Borda score es el mejor coordinado (O.G.). El ranking de Borda es un método de votación por posición ampliamente utilizado en optimización multiobjetivo para sintetizar múltiples criterios sin necesidad de asignar pesos explícitos, lo que lo hace adecuado como verificación no paramétrica del Score_OG (Roijers et al., 2013; Felten et al., 2024). El ranking Borda y el Score_OG deben coincidir; si divergen, reportar ambos y discutir en §3.4.

</div>

### 5.5 Protocolo estadístico para O.G

<div align="justify">

- **Kruskal-Wallis** sobre Score_OG de los 5 episodios por algoritmo: H₀ = todos equivalentes; si p < 0.05 existe diferencia significativa global (Kruskal & Wallis, 1952). Prueba no paramétrica adecuada dado que no se asume normalidad en los retornos de RL.
- **Mann-Whitney U** par-a-par (6 pares) sobre Score_OG con corrección Bonferroni α' = 0.05/6 = 0.0083 (Mann & Whitney, 1947). La corrección Bonferroni controla el error tipo I ante comparaciones múltiples.
- **Effect size** ε² (eta-cuadrado de Kruskal-Wallis): pequeño ≥0.01, mediano ≥0.06, grande ≥0.14. El effect size complementa el p-valor indicando la magnitud práctica de la diferencia, no solo su significancia estadística.

</div>

---

## 6. Desagregación por Edificio — Control Individual y Contribución al Distrito

### 6.1 KPIs por edificio i

<div align="justify">

Extraídos de `{algo}/{scenario}_seed_0/data/timeseries.csv`:

</div>

```
peak_i        = max_t ( net_load_i(t) )
co2_i         = Σ_t max(0, import_i(t)) · CI(t)
cost_i        = Σ_t max(0, import_i(t)) · p(t)
self_suff_i   = 1 − Σ_t import_i(t) / Σ_t non_shiftable_load_i(t)
bess_util_i   = Σ_t |P_bess_i(t)| / (T · P_bess_max_i)
ev_served_i   = Σ_t EV_sessions_completed_i(t) / EV_sessions_total_i
```

### 6.2 Métricas de coordinación distrital

```
district_import(t) = Σᵢ max(0, net_load_i(t))
peak_district      = max_t district_import(t)
peak_share_i(t)    = net_load_i(t) / district_import(t)
ramp_district(t)   = |district_import(t) − district_import(t−1)|
```

### 6.3 Contribución individual — análisis counterfactual

```
Δpeak_i  = peak_district_sin_i − peak_district_con_i
Δco2_i   = co2_district_sin_i  − co2_district_con_i
Δcost_i  = cost_district_sin_i − cost_district_con_i
```

<div align="justify">

"sin_i" = política ganadora con el agente i en modo pasivo (sin BESS, sin control EV). Cuantifica cuánto aporta cada edificio a la coordinación distrital. Este análisis contrafactual es análogo al baseline contrafactual propuesto en COMA para cuantificar la contribución individual de cada agente en MADRL (Foerster et al., 2018).

</div>

### 6.4 Edificios críticos para la coordinación

<div align="justify">

Edificios con mayor Δpeak_i esperado por tamaño de DER. **Registro histórico (2026-12-05):** cifras leídas del `schema.json` de `iquitos_v6_trial15` (`splits/train_2023`; BESS por la regla D-V6-30 sobre la FV por techo, D-V6-73), dataset de `factura_v22`, retirada sin lanzarse. No son cifras vigentes: en `iquitos_v6_trial27` el BESS sale del LP de MicroGrids (SPEC-016 D-V6-116) y sus tamaños y tomas se leen de su `dataset_build_manifest.json`. Los tres edificios con datos modelados salen del sitio (D-V6-62).

</div>

| Edificio | BESS kWh | EV tomas | Factor crítico |
| -------- | :------: | :------: | -------------- |
| Building_5 (escuela policial) | 15 562,8 | 10 | BESS más grande del sitio en trial15 |
| Building_10 (autoridad portuaria) | 13 325,4 | 12 | Segundo BESS del sitio |
| Building_8 (establecimiento de salud) | 10 197,0 | 6 | Tercer BESS; operación de 24 h |
| Building_1 (aeropuerto) | 3 273,6 | 24 | Mayor número de tomas VE |

---

## 7. Resumen Conceptual

```
ENTRENAMIENTO (donde ocurre la cooperación):
  Crítico centralizado  → ve s = [o₁,...,o₁₄, critic_day_* ×3]
  team_reward           → señal colectiva del distrito
  Actualiz. secuencial  → HAPPO garantiza mejora conjunta
  Atención (MAAC)       → ponderación dinámica de agentes

EJECUCIÓN (donde NO hay comunicación):
  πᵢ(aᵢ | oᵢ)          → solo observación local
  Coordinación          → internalizada durante CTDE

ENTORNO (canal físico siempre activo):
  district_import(t)    → única "señal" compartida en ejecución
  team_reward           → propaga efecto colectivo a gradientes individuales

PREGUNTA DE TESIS:
  ¿Cuál algoritmo (HAPPO/MATD3/MAAC) produce las 14 políticas
  que mejor coordinan flexibilidad, CO₂ y costos de forma simultánea?
  → Un solo ganador (D-M3-24): winner inferencial o, si no se detecta,
    mayor hipervolumen medio en validación (winner_basis)
```

---

## 8. Referencias Académicas

<div align="justify">

- Felten, F., Alegre, L. N., Nowe, A., Bazzan, A. L. C., Talbi, E.-G., Danoy, G., & Majeri, P. (2024). A toolkit for reliable benchmarking and research in multi-objective reinforcement learning. *Journal of Artificial Intelligence Research*. arXiv:2311.12495.
- Foerster, J., Farquhar, G., Afouras, T., Nardelli, N., & Whiteson, S. (2018). Counterfactual multi-agent policy gradients. *Proceedings of the AAAI Conference on Artificial Intelligence, 32*(1). [COMA — baseline contrafactual multiagente]
- Fujimoto, S., van Hoof, H., & Meger, D. (2018). Addressing function approximation error in actor-critic methods. *Proceedings of the 35th International Conference on Machine Learning (ICML 2018)*, PMLR 80:1587–1596. [TD3 — base de MATD3]
- Hu, J., Zhu, Y., Wang, H., Bhatt, A., Garg, A., & Wen, Y. (2023). HARL: Heterogeneous-agent reinforcement learning. *Journal of Machine Learning Research*. arXiv:2304.09870. [HAPPO y MATD3 implementación multiagente]
- Iqbal, S., & Sha, F. (2019). Actor-attention-critic for multi-agent reinforcement learning. *Proceedings of the 36th International Conference on Machine Learning (ICML 2019)*, PMLR 97:2961–2970. [MAAC]
- Kruskal, W. H., & Wallis, W. A. (1952). Use of ranks in one-criterion variance analysis. *Journal of the American Statistical Association, 47*(260), 583–621. [Prueba Kruskal-Wallis]
- Kuba, J. G., Chen, R., Wen, M., Wen, Y., Sun, F., Wang, J., & Yang, Y. (2021). Trust region policy optimisation in multi-agent reinforcement learning. arXiv:2109.11251. [HAPPO]
- Lowe, R., Wu, Y., Tamar, A., Harb, J., Abbeel, P., & Mordatch, I. (2017). Multi-agent actor-critic for mixed cooperative-competitive environments. *Advances in Neural Information Processing Systems, 30*. [MADDPG/CTDE paradigma]
- Mann, H. B., & Whitney, D. R. (1947). On a test of whether one of two random variables is stochastically larger than the other. *The Annals of Mathematical Statistics, 18*(1), 50–60. [Prueba Mann-Whitney U]
- Nweye, K., Sankaranarayanan, S., & Nagy, Z. (2023). MARTINI: Multi-agent reinforcement learning-based intelligent control for residential buildings. *Proceedings of the NeurIPS 2022 Competitions and Demonstrations Track*, PMLR 220:85–103. [CityLearn Challenge KPI standard]
- Nweye, K., Sankaranarayanan, S., & Nagy, Z. (2024). CityLearn v2: Energy-flexible, resilient, and occupant-centric control of grid-interactive communities. *Journal of Building Performance Simulation*. arXiv:2405.03848. [CityLearn v2 KPI API oficial]
- Oliehoek, F. A., & Amato, C. (2016). *A concise introduction to decentralized POMDPs*. Springer. [Dec-POMDP formalismo]
- Rashid, T., Samvelyan, M., de Witt, C. S., Farquhar, G., Foerster, J., & Whiteson, S. (2018). QMIX: Monotonic value function factorisation for deep multi-agent reinforcement learning. *Proceedings of the 35th International Conference on Machine Learning (ICML 2018)*, PMLR 80:4295–4304. [QMIX, propiedad IGM]
- Roijers, D. M., Vamplew, P., Whiteson, S., & Farquhar, R. (2013). A survey of multi-objective sequential decision-making. *Journal of Artificial Intelligence Research, 48*, 67–113.
- Vázquez-Canteli, J. R., Kämpf, J., Henze, G., & Nagy, Z. (2020). CityLearn v1.0: An OpenAI gym environment for demand response with deep reinforcement learning. *Proceedings of the 6th ACM International Conference on Systems for Energy-Efficient Buildings, Cities and Transportation* (BuildSys 2019), 356–357. [CityLearn KPIs baseline, separación evaluación/recompensa]

</div>
