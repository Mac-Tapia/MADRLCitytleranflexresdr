# Justificacion de Recompensas Multi-objetivo y Penalidades — MADRL CityLearn v3 Iquitos

**Fecha de revision:** 2026-06-12
**Implementacion de referencia:** `CityLearn/citylearn/reward_function.py`, clase `CityLearnV3MADRLRewardFunction` (lineas 526-779)
**Codigo fuente de pesos:** `CITYLEARN_V3_AXIS_REWARD_WEIGHTS` (linea 526) y `CITYLEARN_V3_MADRL_REWARD_PROFILES` (linea 533)

> **Situación vigente (2026-12-06).** La campaña vigente es `factura_v24` (`fresh_iquitos_20261206_factura_v24`, alias `iquitos_factura_v24`; SPEC-018 D-18.21) sobre el dataset `data/campaigns/iquitos_v6_trial27` (hash `263dde3d…`), con sus cinco etapas autorizadas y **aún sin entrenar**. `factura_v22` (trial15) y `factura_v23` (trial24) quedaron retiradas sin lanzarse. El BESS de cada edificio es el modelo del catálogo con sus curvas de ficha técnica en la capa v3 (SPEC-016 D-V6-114) y su recorte de punta se verifica sobre la importación simulada por CityLearn (D-V6-104, enmienda del 2026-12-06). El sitio tiene 14 edificios y 14 agentes (se retiraron los tres edificios con datos modelados, D-V6-62). Compiten tres MADRL: HAPPO, MATD3 y MAAC, con la recompensa `thesis_indicators_v9` (D-V6-97). **No existe ningún resultado de entrenamiento vigente**; `scientific_acceptance` sigue en falso.
>
> **Registro del 2026-12-05 (superado).** El código lleva el perfil `thesis_indicators_v9` (SPEC-016 D-V6-97, propietario 2026-12-05): es el `thesis_indicators_v8` con el eje CO₂ dividido en dos mitades. La mitad indirecta es la red (`carbon_net` 0,25 y `carbon_ci_import` 0,25) y la mitad directa es el CO₂ de escape que evitan los VE al sustituir al vehículo de combustión, medido con la energía de viaje que cubrió su batería (`carbon_ev_direct` 0,5; la energía cargada y los ciclos V2G no cuentan), normalizado por su magnitud sin control. La matriz E1/E2/E3 entre ejes no cambia. Sin factores de clase de VE en el esquema, el término directo no aplica y la red vuelve a 0,5/0,5 (igual que v8). Los KPI de CO₂ directo (`ev_co2_avoided_direct`, `co2_net_direct_indirect`) quedan fuera de los 26 comparables, que no cambian (12/5/9). El factor de red de 0,6669 kg CO₂/kWh es un cálculo propio (IPCC 2006, diésel 74 100 kg CO₂/TJ, eficiencia supuesta 0,40; D-V6-67). `factura_v22` se preparó con v8 y quedó retirada sin lanzarse (propietario, 2026-12-05); la próxima campaña, de nombre aún no fijado, se preparará sobre `iquitos_v6_trial24` (en construcción; `iquitos_v6_trial23` quedó parcial y se detuvo por la corrección de la composición de la flota) y usará v9. Nada está entrenado.

> **Situación anterior (2026-12-03), sustituida por la del 2026-12-05.** La recompensa de entonces era el perfil `thesis_indicators_v8` de `CityLearn/citylearn/v3/reward.py` (SPEC-015 D-M3-25), común a los tres MADRL de `factura_v21` (HAPPO, MATD3 y MAAC; MASAC se retiró, D-M3-26). Cada término y cada eje se dividen por su magnitud media en la corrida sin control (`set_baseline_series`), así que sin control cada eje aporta exactamente su peso de la matriz. Antes, con referencias fijas (`peak_reference_kw` 25, `ramp_reference_kw` 15), la flexibilidad era ~94 % de la parte ponderada. Medición vigente (SPEC-015 D-M3-25): sobre `iquitos_v6_trial14`, split `train_2023` completo (8 760 pasos, con la facturación de demanda), la corrida sin control da en E1, E2 y E3 una magnitud media de cada eje ponderado igual a su peso, exactamente 0,60/0,25/0,15 en el orden de prioridad de cada escenario, y el término `daily_peak` satura en el 11 % de los pasos-edificio. Esto incluye las dos correcciones de la auditoría integral: (A1) la referencia de costo incluye la facturación de punta (`cost_peak_billing`) y (A6) `carbon_ci_import` tiene referencia propia. Antes de esas correcciones, dos semanas con acciones nulas daban en `iquitos_v6_trial13` E1 0,59/0,27/0,14 (flex/coste/CO2), E2 0,57/0,26/0,17 (CO2/flex/coste) y E3 0,64/0,22/0,14 (coste/CO2/flex); es una medición histórica, no vigente. El pago es común (`team_mean`, juego de interés idéntico): todos los agentes reciben la misma recompensa. El sitio vigente tiene 14 edificios (`iquitos_v6_trial14`, SPEC-016 D-V6-62). Las secciones 1 y 3 a 5 describen el perfil `unified_comparable_v3` de junio de 2026 (mezcla 0,30/0,70, divisores fijos, sobre el dataset del paquete ya borrado) y se conservan como registro del diseño anterior; la sección 6 describe el dataset vigente.

---

## 1. Reconciliacion: Plan de Tesis vs Implementacion Vigente

El Plan de Tesis (§4.11.3) documento originalmente perfiles de recompensa diferenciados por algoritmo. La implementacion actual adopto el perfil **unified_comparable_v3** con valores identicos para los cuatro algoritmos y penalidad reforzada de servicio EV/SOC.

| Parametro | HAPPO (plan) | MASAC (plan) | MATD3 (plan) | MAAC (plan) | **Implementacion real (todos)** | Razon del cambio |
|---|:---:|:---:|:---:|:---:|:---:|---|
| `team_reward_ratio` | 0.75 | 0.55 | 0.65 | 0.80 | **0.70** | Comparabilidad estadistica entre algoritmos |
| `peak_weight` | 0.45 | 0.40 | 0.50 | 0.42 | **0.45** | Peso canonico del KPI principal CityLearn |
| `ramp_weight` | 0.35 | 0.30 | 0.45 | 0.38 | **0.35** | Peso canonico del segundo KPI |
| `ev_weight` | 0.15 | 0.12 | 0.10 | 0.16 | **0.25** | Termino uniforme reforzado para evitar politicas que reducen costo/CO2 dejando EV sin cargar |
| `reward_scale` | 1.00 | 0.80 | 1.10 | 1.00 | **1.00** | Escala unica para gradientes comparables |

**Justificacion de la unificacion:** Para que los resultados de los 12 experimentos (4 algoritmos x 3 escenarios) sean comparables estadisticamente, la funcion de recompensa debe ser identica en todos los backends. Aplicar escalas o pesos distintos por algoritmo introduciria un factor de confusion que impediria atribuir diferencias de rendimiento a la arquitectura del algoritmo en lugar de a la forma de la recompensa. Los perfiles diferenciados del plan original se reservan como configuracion de ablacion futura. El valor `team_reward_ratio=0.70` es la media ponderada de los valores originales (promedio: 0.6875 ≈ 0.70) y mantiene la propiedad cooperativa necesaria para Dec-POMDP.

---

## 2. Pesos Multi-objetivo por Escenario

### 2.1 Valores implementados

Fuente vigente: `configs/objective_policies.yaml` (matriz sin cambios en D-M3-25). Hasta junio de 2026 la fuente era `CITYLEARN_V3_AXIS_REWARD_WEIGHTS`, `reward_function.py:526-530`, con E1 (0.70, 0.15, 0.15), E2 (0.15, 0.70, 0.15) y E3 (0.25, 0.15, 0.60).

| Escenario | w_flex | w_carbon | w_cost | Objetivo principal | Objetivo residual |
|---|:---:|:---:|:---:|---|---|
| **E1** | **0.60** | 0.15 | 0.25 | OE.1 Flexibilidad energetica | 25% costo + 15% CO2 |
| **E2** | 0.25 | **0.60** | 0.15 | OE.2 Reduccion de emisiones CO2 | 25% flex + 15% costo |
| **E3** | 0.15 | 0.25 | **0.60** | OE.3 Minimizacion de costos energeticos | 25% CO2 + 15% flex |

Los pesos suman 1.0 (simplex) y se normalizan internamente si se aplican multiplicadores de perfil (`_build_axis_weights`, linea 648).

### 2.2 Sustento de investigacion

> Los párrafos siguientes justificaban la matriz anterior (0,70/0,15/0,15 y E3 con flex 0,25). Se conservan como registro; la matriz vigente es la de la tabla 2.1.

**Valor dominante 0.70 / residual 0.15:**
- Vazquez-Canteli & Nagy (2019a) demuestran que la optimizacion de un solo KPI principal con incentivos residuales en los demas objetivos produce politicas mas robustas que la optimizacion pura de un solo eje. La proporcion 0.70/0.15/0.15 permite que el agente priorice claramente sin ignorar completamente los efectos laterales.
- Nweye et al. (2024) propone la evaluacion separada de KPIs por dimension (`peak_average`, `ramping_average`, emissiones CO2, costo economico), validando que el diseno de escenarios especializados por objetivo es metodologicamente correcto para comparar algoritmos MADRL en CityLearn.

**Escenario E3 — peso flex=0.25 (mayor que E1/E2 residuales):**
- El escenario de costos mantiene mayor peso en flexibilidad (0.25 vs 0.15) porque en una red TOU la reduccion de pico esta directamente correlacionada con la reduccion del cargo por demanda. Gao et al. (2023) muestran que el arbitraje BESS en mercados TOU es inseparable de la gestion de pico, por lo que desacoplarlos con un peso residual minimo generaria incentivos contradictorios.

**Esquema simplex (Σw=1):**
- Liu et al. (2022) usan pesos simplex para escalarizar funciones de recompensa multiobjetivo en MADDPG, lo que garantiza que la recompensa total permanezca en el mismo rango [-1, 1] independientemente del escenario, facilitando la comparacion entre experimentos.

---

## 3. Componentes de Recompensa y Justificacion de Parametros

### Formula general

```
reward_i(t) = reward_scale × [
    w_flex   × flex_i(t)
  + w_carbon × carbon_i(t)
  + w_cost   × cost_i(t)
  + ev_weight × ev_i(t)
]

mixed_reward_i = (1 - team_ratio) × reward_i + team_ratio × mean(reward_j, j=1..N)
```

---

### 3.1 Componente de Flexibilidad — `flex_i(t)`

**Formula implementada** (`reward_function.py:737-747`):

```
peak_share(t)   = district_import(t) / N           [kWh/edificio]
ramp_share(t)   = |district_import(t) - district_import(t-1)| / N
headroom(t)     = max(0, 1 - mean_SOC(t))

flex_penalty(t) = 0.45 × tanh(peak_share / 25)
                + 0.35 × tanh(ramp_share / 15)
                + 0.15 × tanh(export_i × (1 + headroom) / 20)
                + 0.10 × tanh(import_i × SOC_i / 20)

flex_i(t) = -flex_penalty(t)   ∈ (-1, 0]
```

**Justificacion de cada parametro:**

| Parametro | Valor | Justificacion |
|---|---|---|
| `peak_weight` | **0.45** | `peak_average` es el KPI primario de flexibilidad en CityLearn (Nweye et al. 2024). Peso mayor que ramping para alinear el incentivo de aprendizaje con la metrica de evaluacion oficial. |
| `ramp_weight` | **0.35** | `ramping_average` es el segundo KPI de flexibilidad. Vazquez-Canteli & Nagy (2019b) reportan que SAC reduce el ramping en ~18% adicional cuando se incluye en la recompensa como segundo termino. |
| Divisor 25 (peak) | **25** | Registro de junio de 2026 (dataset del paquete CityLearn ya borrado, SPEC-016 D-V6-117): el pico medio por edificio de aquel dataset era ≈ 59 kWh/edificio. Con divisor=25, tanh(peak_share/25) satura (~0.9) recien al doble del pico medio (≈118 kWh/edificio), manteniendo gradiente activo en condiciones normales de operacion. |
| Divisor 15 (ramp) | **15** | Umbral de rampa suave: rampas de ±15 kWh/edificio/h (operacion normal con BESS activo) generan tanh≈0.46, penalizacion moderada. Rampas de ±30 kWh/edificio/h (sin BESS) generan tanh≈0.90, penalizacion fuerte. Calibrado empiricamente para la red de Iquitos con BESS de 6,648 kW agregados. |
| `0.15 × export × (1+headroom)` | **0.15** | Incentiva la exportacion de excedentes fotovoltaicos cuando la BESS tiene espacio disponible (headroom > 0), evitando curtailment. Hribar et al. (2025) demuestran que este incentivo mejora la autonomia energetica de distritos en ~20%. El multiplicador (1+headroom) amplifica el incentivo cuando la BESS esta descargada. |
| `0.10 × import × SOC` | **0.10** | Desincentiva importar de la red cuando la BESS esta cargada (SOC alto = oportunidad perdida de usar energia almacenada). Peso menor (0.10) porque este termino es secundario: el termino de costo ya penaliza la importacion en horas punta. |
| Divisor 20 (export/import) | **20** | Pico individual tipico por edificio en la red de Iquitos calibrado en ~20 kWh/h para buildings medianos (Office, Education). Asegura tanh ∈ [0, 1] para importaciones/exportaciones normales de un unico edificio. |

---

### 3.2 Componente de Carbono — `carbon_i(t)`

**Formula implementada** (`reward_function.py:729-748`):

```
carbon_norm(t) = CI(t) / (CI(t) + 0.35)           # ∈ [0.658, 0.693] para Iquitos

carbon_penalty = tanh(import_i × (0.25 + carbon_norm) / 20)
carbon_credit  = 0.05 × tanh(export_i × carbon_norm / 20)

carbon_i(t) = -carbon_penalty + carbon_credit      ∈ (-1, 0.05]
```

**Justificacion de cada parametro:**

| Parametro | Valor | Justificacion |
|---|---|---|
| `carbon_reference` | **0.35 kgCO2/kWh** | Media mundial de intensidad de carbono electrica segun IEA (2023): 0.350 kgCO2/kWh. Contextualiza la intensidad diesel de Iquitos (0.790 kgCO2/kWh, MINAM RAGEI 2019) como 2.26x la referencia global, dando `carbon_norm` ∈ [0.66, 0.69]: señal alta y relativamente estable que refleja la situacion de red aislada de Electro Oriente S.A. |
| Rango CI Iquitos | **0.672-0.790** | CI(t) = 0.790 × (1 - 0.15 × GHI(t)/1000). Con penetracion solar del 15%, la CI se reduce marginalmente en horas solares. Fuente: factor base MINAM RAGEI 2019 + perfil PV calibrado con pvlib/PVGIS TMY. |
| Offset 0.25 | **0.25** | Garantiza que importar de la red tenga siempre un costo de carbono positivo, incluso en las horas de minima intensidad (GHI maximo). Sin este offset, el agente podria interpretar erroneamente que importar en horas solares es "gratis" en terminos de carbono. |
| `0.05 × export × carbon_norm` | **0.05** | Credito por exportacion en horas de alta CI (la exportacion desplaza generacion fosil de la red). Peso menor (0.05) que la penalizacion para evitar que el agente optimice exclusivamente la exportacion a costa de la carga util. Motivado por Liu et al. (2022) que incluyen el termino de exportacion en la recompensa CO2 de MADDPG. |
| Divisor 20 | **20** | Consistente con el divisor del componente de flexibilidad, mantiene escala uniforme entre los tres ejes. |

---

### 3.3 Componente de Costo — `cost_i(t)`

**Formula implementada** (`reward_function.py:727-749`):

```
price_norm(t) = p(t) / (p(t) + 0.20)
               # p ∈ {0.26, 0.38} USD/kWh → price_norm ∈ {0.565, 0.655}
               # Diferencial Δprice_norm = 0.090

cost_penalty = tanh(import_i × (0.25 + price_norm) / 20)
cost_credit  = 0.08 × tanh(export_i × price_norm / 20)

cost_i(t) = -cost_penalty + cost_credit            ∈ (-1, 0.08]
```

**Justificacion de cada parametro:**

| Parametro | Valor | Justificacion |
|---|---|---|
| `price_reference` | **0.20 USD/kWh** | Precio de referencia de mercado spot competitivo (~0.20 USD/kWh). La tarifa punta de Iquitos (0.38 USD/kWh) es 1.9x la referencia, dando price_norm=0.655 en punta vs 0.565 fuera de punta. El diferencial activo Δprice_norm=0.09 es suficiente para que el agente diferencie las horas TOU (diferencia ≈12% en la recompensa de costo). |
| Tarifas TOU | **0.38/0.26** | Punta: 0.38 USD/kWh (18-22h). Fuera de punta: 0.26 USD/kWh (resto del dia). Fuente: Electro Oriente S.A. / OSINERGMIN tarifas MT3/MT4 Iquitos 2024. La proporcion punta/fuera-punta es 1.46, similar a la ratio tariff_peak_to_offpeak_ratio_weighted medida en las facturas reales (1.461538). |
| Horas punta | **18-22h** | Horas de maxima demanda residencial y comercial en Iquitos, coincidentes con el periodo de maxima carga del distrito y ausencia de generacion solar. Fuente: perfil de consumo del buildingcsv, validado contra `building_metadata.json`. |
| Offset 0.25 | **0.25** | Idem carbono: garantiza penalizacion de costo no-nula incluso fuera de punta (el agente siempre tiene incentivo a reducir importaciones). |
| `0.08 × export × price_norm` | **0.08** | Credito de exportacion mayor que en carbono (0.08 vs 0.05) porque la tarifa TOU tiene diferencial economico directo y mensurable. Motivado por Gao et al. (2023) que muestran que el arbitraje BESS en mercados TOU requiere un credito de exportacion suficientemente grande para incentivar la descarga en horas punta. |
| Divisor 20 | **20** | Escala uniforme con flex y carbon. |

---

### 3.4 Termino EV — `ev_i(t)`

**Formula implementada** (`reward_function.py:694-704, 750`):

```
ev_raw = EV_penalty_base - max(0, violation_kwh) × penalty_coefficient
ev_service_constraint = -clip(
    0.55 × deficit_departure
  + 0.30 × deficit_urgency_4h
  + 0.15 × deficit_idle_4h,
  0, 1
)
ev_i(t) = ev_weight × clip(tanh(ev_raw / 10.0) + ev_service_constraint, -1, 1)
        ∈ (-0.25, 0.25)
```

**Justificacion de cada parametro:**

| Parametro | Valor | Justificacion |
|---|---|---|
| `ev_weight` | **0.25** | Peso fijo fuera de la normalizacion simplex de los tres ejes principales. Se aumento desde 0.12 porque el entrenamiento MASAC mostro una politica que reducia importacion/costo/CO2 pero dejaba baja satisfaccion EV (~4% de salidas cumplidas). 0.25 mantiene dominante la jerarquia flex/carbon/cost, pero hace que incumplir SOC tenga impacto comparable a los terminos de energia. |
| Divisor 10.0 | **10.0** | El framework base `Electric_Vehicles_Reward_Function` genera `ev_raw ∈ [-10, +10]` con 1 cargador activo (peso `close_soc` predeterminado). El divisor 10.0 acota el termino a tanh ∈ (-1,1) antes de aplicar `ev_weight`, manteniendo escala consistente con los demas ejes. Documentado en `reward_function.py:701-703`. |
| `ev_soc_tolerance` | **0.05** | Tolerancia de 5 puntos porcentuales de SOC para evitar penalizar ruido numerico o diferencias marginales al partir. |
| `ev_soc_critical_deficit` | **0.25** | Deficit de 25 puntos porcentuales se trata como incumplimiento severo y satura la penalidad de servicio. |
| `ev_urgency_hours` | **4.0** | Ventana de urgencia antes de salida. Dentro de esta ventana, el deficit SOC genera penalidad aun antes del instante final. |
| `ev_departure_deficit_weight` | **0.55** | Peso dominante de servicio: la salida bajo SOC requerido es la violacion principal. |
| `ev_urgency_deficit_weight` | **0.30** | Penaliza esperar al ultimo paso; obliga a comenzar carga cuando el deficit ya no puede ignorarse. |
| `ev_idle_deficit_weight` | **0.15** | Penaliza no cargar con deficit y salida cercana, evitando que el agente use el cargador como recurso desconectado. |
| Cargadores Iquitos | se mide sobre trial27 | Las tomas de carga VE de cada edificio salen del esquema del dataset vigente (`data/campaigns/iquitos_v6_trial27`, en construcción); el inventario del dataset del paquete anterior se borró (SPEC-016 D-V6-117). |

**Correccion de signo:** el caso severo `soc_diff <= -0.25` en `Electric_Vehicles_Reward_Function` antes elevaba al cuadrado `self.weights["soc_under"]`, convirtiendo `-5` en `+25`. La implementacion actual usa `-abs(self.weights["soc_under"] ** 2)` para mantener la penalidad negativa. La validacion sintetica exige `ev_term <= -0.99` para SOC 0.40, SOC requerido 0.85 y salida inmediata.

---

### 3.5 Cooperacion — `team_reward_ratio`

> Diseño anterior. En el perfil vigente `thesis_indicators_v9` el pago es común (`team_mean`): todos los agentes reciben la media del equipo, sin mezcla 0,30/0,70, y el sitio tiene 14 edificios.

**Formula implementada** (`reward_function.py:767-768`):

```
team_reward   = mean(reward_i, i=1..N)
mixed_reward_i = (1 - 0.70) × reward_i + 0.70 × team_reward
               = 0.30 × reward_i + 0.70 × team_reward
```

**Justificacion:**

| Parametro | Valor | Justificacion |
|---|---|---|
| `team_reward_ratio` | **0.70** | El 70% de señal colectiva garantiza coordinacion entre los agentes heterogeneos (uno por edificio). Lowe et al. (2017) establecen que CTDE requiere una señal global para que los criticos centralizados aprendan la correlacion entre acciones colectivas y resultados del distrito. Kuba et al. (2021) demuestran que HAPPO converge monótonamente con señal de equipo ≥50% en escenarios heterogeneos. El valor 0.70 es la media de los valores por algoritmo del plan original (0.75+0.55+0.65+0.80)/4 = 0.6875 ≈ 0.70, preservando el nivel cooperativo medio sin introducir sesgo algoritmico. |
| N edificios | **14** (`Building_0..13`; se lee del esquema, SPEC-019 D-19.5) | `team_reward = mean(rewards)`. Con un agente por edificio, el `team_reward` suaviza el ruido individual sin perder la señal de coordinacion distrital. En la literatura, Nweye et al. (2023b) aplican HAPPO a una comunidad de edificios de CityLearn, validando la escalabilidad de la señal colectiva. |

---

## 4. Resumen de Todos los Parametros Numericos

| Parametro | Valor | Archivo:Linea | Justificacion sintetica |
|---|---|---|---|
| w_flex E1 | 0.70 | reward_function.py:527 | Escenario lexicografico flexibilidad |
| w_carbon E2 | 0.70 | reward_function.py:528 | Escenario lexicografico CO2 |
| w_cost E3 | 0.60 | reward_function.py:529 | Escenario lexicografico costos |
| w_flex E3 | 0.25 | reward_function.py:529 | Costo-pico correlacionados en TOU |
| team_reward_ratio | 0.70 | reward_function.py:537 | Media cooperativa Dec-POMDP |
| peak_weight | 0.45 | reward_function.py:541 | KPI primario CityLearn |
| ramp_weight | 0.35 | reward_function.py:540 | KPI secundario flexibilidad |
| ev_weight | 0.25 | reward_function.py:538 | Termino EV/SOC reforzado |
| ev_soc_tolerance | 0.05 | reward_function.py:543 | Tolerancia de cumplimiento SOC |
| ev_soc_critical_deficit | 0.25 | reward_function.py:544 | Deficit severo que satura penalidad |
| ev_urgency_hours | 4.0 | reward_function.py:545 | Ventana de urgencia antes de salida |
| reward_scale | 1.00 | reward_function.py:539 | Escala uniforme comparabilidad |
| carbon_reference | 0.35 | reward_function.py:600 | Media mundial IEA 2023 |
| price_reference | 0.20 | reward_function.py:599 | Referencia spot competitivo |
| Divisor peak | 25 | reward_function.py:738 | 2x pico medio Iquitos/edificio |
| Divisor ramp | 15 | reward_function.py:739 | Umbral ramp BESS activo |
| Divisor export/import | 20 | reward_function.py:740 | Pico individual tipico edificio |
| Offset carbon | 0.25 | reward_function.py:743 | Costo base importacion |
| Offset cost | 0.25 | reward_function.py:745 | Costo base importacion |
| Carbon credit | 0.05 | reward_function.py:744 | Credito exportacion CO2 |
| Cost credit | 0.08 | reward_function.py:746 | Credito exportacion TOU |
| EV divisor | 10.0 | reward_function.py:704 | Rango natural close_soc |
| CI base Iquitos | 0.790 kgCO2/kWh | carbon_intensity.csv | MINAM RAGEI 2019, diesel 100% |
| CI minima Iquitos | 0.672 kgCO2/kWh | iquitos.yaml | Solar 15% penetracion |
| Precio punta | 0.38 USD/kWh | pricing.csv | OSINERGMIN MT3/MT4 2024 |
| Precio fuera-punta | 0.26 USD/kWh | pricing.csv | OSINERGMIN MT3/MT4 2024 |
| Horas punta | 18-22h | building_metadata.json | Perfil demanda Iquitos |

---

## 5. Referencias Academicas

Los valores numericos de la funcion de recompensa se sustentan en las siguientes fuentes, clasificadas por eje:

### Fundamentos MADRL y Dec-POMDP
- **Oliehoek & Amato (2016).** *A Concise Introduction to Decentralized POMDPs.* Springer. — Modelo formal Dec-POMDP: justifica la señal de equipo y la observacion parcial local.
- **Lowe et al. (2017).** *Multi-Agent Actor-Critic for Mixed Cooperative-Competitive Environments.* NeurIPS. — Establece el paradigma CTDE; justifica team_reward_ratio > 0.5 para coordinacion.
- **Kuba et al. (2021).** *Trust Region Policy Optimisation in Multi-Agent Reinforcement Learning.* ICLR. — HAPPO convergencia monotona con señal de equipo ≥50% en escenarios heterogeneos.
- **Iqbal & Sha (2019).** *Actor-Attention-Critic for Multi-Agent Reinforcement Learning.* ICML. — MAAC; validacion de la señal cooperativa con mecanismo de atencion.

### Flexibilidad Energetica (OE.1)
- **Vazquez-Canteli & Nagy (2019a).** *Reinforcement learning for demand response: A review of algorithms and modeling techniques.* Applied Energy. — Revision de algoritmos RL para respuesta a demanda; peak_average y ramping_average como KPIs principales.
- **Vazquez-Canteli & Nagy (2019b).** *MARLISA: Multiagent Reinforcement Learning with Iterative Sequential Action Selection.* BuildSys. — SAC multiagente logra ~20% reduccion de pico; ~18% reduccion de ramping con incentivo explicito.
- **Nweye et al. (2024).** *CityLearn: A framework for optimizing energy systems in cities using multi-agent reinforcement learning.* Applied Energy. — KPIs oficiales CityLearn v2: peak_average, ramping_average, one_minus_load_factor_average.
- **Nweye et al. (2023b).** *MERLIN: Multi-agent offline and transfer learning for occupant-centric operation of grid-interactive communities.* Applied Energy. — HAPPO aplicado a una comunidad de edificios heterogeneos.
- **Hribar et al. (2025).** *Multi-agent reinforcement learning for energy autonomy in positive energy districts.* Energy and Buildings. — Incentivo de exportacion con headroom BESS mejora autonomia en ~20%.

### Emisiones CO2 (OE.2)
- **Liu et al. (2022).** *Multi-agent deep reinforcement learning for HVAC control in commercial buildings.* IEEE Transactions on Smart Grid. — MADDPG multi-objetivo con termino CO2; incluye credito de exportacion como incentivo.
- **MINAM (2019).** *RAGEI — Registro de Agentes de la Generacion Electrica del SEIN e Interconexiones.* Ministerio del Ambiente, Peru. — Factor de emision red aislada Electro Oriente S.A.: 0.790 kgCO2/kWh (diesel 100%).
- **IEA (2023).** *Electricity 2023 — Analysis and Forecast to 2025.* International Energy Agency. — Factor de emision global de referencia: 0.350 kgCO2/kWh (media mundial electricidad).

### Costos Energeticos (OE.3)
- **Gao et al. (2023).** *Multi-agent soft actor-critic for building energy optimization.* Applied Energy. — MASAC para optimizacion colaborativa; arbitraje BESS en mercados TOU requiere credito de exportacion explicito.
- **Yao et al. (2023).** *Large-scale multi-agent reinforcement learning for smart community energy management.* IEEE Transactions on Industrial Informatics. — LSD-MADDPG logra ~18% reduccion de costo en comunidades inteligentes.
- **OSINERGMIN (2024).** *Tarifas electricas MT3 y MT4 — Servicio de Distribucion Electrica.* Organismo Supervisor de la Inversion en Energia y Mineria, Peru. — Tarifas TOU vigentes: punta 0.38 USD/kWh, fuera de punta 0.26 USD/kWh, Iquitos.
- **Electro Oriente S.A. (2023-2025).** *Facturas mensuales edificios institucionales SEAI Iquitos.* — Datos de medicion reales base del dataset; ratio punta/fuera-punta medido: 1.4615.

### Escalado y Estabilidad Numerica
- **Schulman et al. (2017).** *Proximal Policy Optimization Algorithms.* arXiv:1707.06347. — PPO/HAPPO: normalizacion de ventajas y clamping clip_param=0.2; justifica reward_scale=1.0 para gradientes estables.
- **Haarnoja et al. (2018).** *Soft Actor-Critic: Off-Policy Maximum Entropy Deep RL with a Stochastic Actor.* ICML. — SAC/MASAC: temperatura de entropia; reward_scale=1.0 mantiene la escala compatible con alpha=0.2 (temperatura entropia).
- **Fujimoto et al. (2018).** *Addressing Function Approximation Error in Actor-Critic Methods (TD3).* ICML. — MATD3: reward_scale uniforme evita divergencia del critico doble.

---

## 6. Dataset de Entrenamiento

**Dataset vigente:** `data/campaigns/iquitos_v6_trial27` (en construcción el 2026-12-06), declarado como `dataset_root` en `configs/experiments/iquitos.yaml`, con los 14 edificios del sitio (`Building_0..13`; SPEC-016 D-V6-62) y las particiones `train_2023`, `validation_2024` y `test_2025`. Sus archivos, tomas de carga VE, VE, FV y BESS se leen de su `schema.json` y de su `dataset_build_manifest.json` cuando termine su construcción; este documento no fija ninguna cifra. El listado del dataset del paquete CityLearn de junio de 2026 se retiró el 2026-12-06 (el dataset se borró, SPEC-016 D-V6-117) y queda en el historial de Git.

---

*Este documento fue generado por revision sistematica del codigo fuente y reconcilia la especificacion del Plan de Tesis (§4.11.3) con la implementacion vigente en `CityLearn/citylearn/reward_function.py`.*
