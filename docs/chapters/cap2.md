# Capítulo 2. Marco Teórico

> **Situación vigente (2026-12-05).** No hay campaña vigente. `factura_v21` (preparada, nunca lanzada) quedó retirada el 2026-12-04; `factura_v22` (SPEC-018), preparada el 2026-12-05 sobre `e13ac711` con el dataset `data/campaigns/iquitos_v6_trial15` (15/15 puertas, hash `c427cd73…`) y el perfil `thesis_indicators_v8`, quedó **retirada sin lanzarse** por decisión del propietario del 2026-12-05 (SPEC-016 D-V6-76). La próxima campaña, de nombre aún no fijado, se preparará sobre el dataset `iquitos_v6_trial24`, en construcción (`iquitos_v6_trial23` quedó parcial y se detuvo por la corrección de la composición de la flota, D-V6-95). Las cifras de trial15 que cita el capítulo describen ese dataset y se volverán a medir sobre trial24. El sitio tiene 14 edificios y 14 agentes (B01, B06 y B11 salen por tener datos modelados, SPEC-016 D-V6-62). Compiten tres MADRL: HAPPO, MATD3 y MAAC (MASAC se retiró, SPEC-015 D-M3-26, y queda como trabajo futuro), en un diseño 3 algoritmos × 3 escenarios (E1/E2/E3) con 12 semillas de confirmación. En trial15 la FV llena el techo útil de los 14 edificios (D-V6-73) y los edificios se renumeran Building_0 … Building_13 con su ID original (D-V6-74). La recompensa vigente en el código es el perfil `thesis_indicators_v9` (SPEC-016 D-V6-97): el `thesis_indicators_v8` revisado el 2026-12-04 (D-V6-64: rampa lineal, `carbon_delta` y `cost_delta` con peso 0 y tres acumuladores diarios en el crítico) con el eje CO₂ dividido en una mitad indirecta de red y una mitad directa de los VE, con pago común `team_mean`. El descuento se busca en γ ∈ {0,99; 0,999}. **No existe ningún resultado de entrenamiento vigente**; los resultados de corridas anteriores que cite el capítulo están retirados.

> **Documento de tesis — borrador integral alineado para Perplexity.** Basado en la matriz bibliográfica de 50 antecedentes del Plan de Tesis UNI (organizada en Eje 1 flexibilidad, Eje 2 CO₂, Eje 3 costos y Eje transversal MADRL) y en las bases teóricas del proyecto (Dec-POMDP, CTDE y los tres MADRL de la tesis, con sus backends reales en `external/`). Las referencias se resuelven en `referencias.md` / generadores Word sin inventar DOIs.

---

## ░░ PROMPT PARA PERPLEXITY (versión final) ░░

**Rol / Contexto:** Eres un investigador experto en MADRL y gestión energética de edificios. Pules el **Capítulo 2 (Marco teórico)** del informe doctoral UNI sobre MADRL + CityLearn v3 propuesto en el SEAI Iquitos (HAPPO/MATD3/MAAC; ejes OE.1 flexibilidad, OE.2 CO₂, OE.3 costos).

**Objetivo del prompt:** Llevar el borrador a versión final académica en español con:
1. Estado del arte actualizado y crítico (no solo enumerativo): agrupar por ejes, contrastar métodos y resaltar la brecha que motiva la tesis.
2. **Citas APA** consistentes con `referencias.md` (sin inventar volumen/DOI).
3. Bases teóricas rigurosas: definiciones formales de Dec-POMDP y CTDE, descripción técnica precisa de HAPPO, MATD3 y MAAC, **adecuaciones de cada backend al dominio eléctrico** (OE.1/OE.2/OE.3; wrappers del proyecto), e **integración teórica de la capa CityLearn v3 propuesto** (§2.2.5) tal como está implementada en `CityLearn/citylearn/v3/` (no afirmar que exista una CityLearn v3 oficial externa).
4. Cerrar con una **tabla de trabajos relacionados** y un párrafo explícito de *gap analysis*.

**Instrucciones específicas:** (a) verificar primeros autores reales de papers arXiv; (b) homogenizar nomenclatura (MARLlib ≠ MARL); (c) no eliminar las cifras de mejora reportadas por la literatura (~15-25 %); (d) mantener la distinción CityLearn v2 (oficial) vs CityLearn v3 propuesto (extensión experimental de tesis); (e) anclar la capa v3 a rutas reales del repositorio.

---

## 2.1 Estado del arte actualizado

La revisión sistemática del proyecto (Módulo A) comprende 50 investigaciones verificadas, organizadas en cuatro ejes alineados con los objetivos.

### 2.1.1 Eje 1 — Flexibilidad energética con MADRL

El entorno base proviene de la línea CityLearn: Vázquez-Canteli, Kämpf et al. (2019) introducen CityLearn v1.0 como entorno OpenAI Gym para respuesta a la demanda multiedificio, mostrando que SAC supera al control basado en reglas con reducción de pico de ~20 %. Vázquez-Canteli et al. (2020) estandarizan los KPIs `peak_average`, `ramping_average` y `one_minus_load_factor_average`. Nweye et al. (2024) consolidan **CityLearn v2** integrando EV/V2G, intensidad de carbono dinámica, BESS, PV y confort, constituyendo la base tecnológica directa de CityLearn v3 propuesto. Nweye et al. (2022) identifican nueve desafíos del MARL en edificios *grid-interactive* (generalización, escalabilidad, observabilidad parcial, no-estacionariedad) que motivan la formulación Dec-POMDP. Sobre esa línea, Pinto et al. (2021) coordinan con DRL la gestión energética de un grupo de edificios, Pigott et al. (2022, GridLearn) añaden restricciones de la red de distribución al control multiagente y Savino et al. (2025) escalan el control MARL con atención a distritos residenciales grandes en CityLearn. Los *CityLearn Challenges* (2020–2023) y los barrios de referencia del paquete (p. ej. Quebec, Alameda, Travis, Chittenden) forman el **ecosistema de benchmarking** de esa línea; en esta tesis se conservan en el árbol local del submódulo como contexto y reproducibilidad (Cap. 3 §3.4.6), mientras el contraste empírico propio se ejecuta sobre el SEAI Iquitos.

Aplicaciones de coordinación: Nweye et al. (2023a, MERLIN) demuestran MARL offline/transfer en **17 edificios reales**, escala comparable al SEAI (14 edificios en la campaña vigente); Nweye et al. (2023b) aplican HAPPO en CityLearn a 17 edificios heterogéneos; Yao et al. (2023, LSD-MADDPG) obtienen reducciones de pico ~15 % y costo ~18 %; Xie et al. (2023) muestran que la atención en MARL supera a MADDPG en coordinación DR (~25 %); Hribar et al. (2025) mejoran la autonomía energética de distritos de energía positiva ~20 % frente a reglas.

### 2.1.2 Eje 2 — Reducción de emisiones de CO₂ con MADRL

Liu et al. (2022) aplican MADDPG en edificios PV+BESS logrando reducción de costos ~20 % y CO₂ ~15 %. Ye et al. (2025) y Ma et al. (2025) proponen MARL seguro con restricciones de carbono para redes de distribución y multi-microgrids. Sarkar et al. (2024) reducen la huella de carbono en centros de datos mediante desplazamiento temporal de carga hacia periodos de baja intensidad, técnica que en Iquitos no tiene efecto propio: el dataset usa una intensidad de carbono constante de 0,6669 kgCO₂/kWh en las 8 760 horas, cálculo propio (IPCC 2006, diésel 74 100 kg CO₂/TJ, eficiencia supuesta 0,40; no existe un factor publicado para Iquitos), porque no hay un modelo horario con fuente (SPEC-016 D-V6-67). Por eso la mitad indirecta (de red) del eje de CO₂ es proporcional a la energía neta e importada; la mitad directa (D-V6-97) depende de la energía entregada a los VE de cada clase, y E2 se distingue por los pesos.

### 2.1.3 Eje 3 — Optimización de costos energéticos con MADRL

Yao et al. (2023) y Shojaeighadikolaei et al. (2022) reportan reducciones de costo ~18-22 % con esquemas cooperativos. Gao et al. (2023) validan **MASAC** multi-microgrid para programación colaborativa con respuesta a precios. Xiong et al. (2024) y Kim et al. (2025) aplican DRL/MARL con tarifas horarias; en Iquitos la señal de costo es la factura medida de cada edificio (energía más cargo por potencia en el bloque de punta 18:00-23:00, SPEC-016 D-V6-8). Zhang et al. (2023) y Chen et al. (2024) abordan coordinación V2G jerárquica con restricciones SOC y degradación, pertinentes a las tomas de VE del dataset Iquitos: desde el 2026-12-04 las camionetas bidireccionales de los 14 edificios hacen V2G **con exportación** a la red (D-18.4, D-18.5; SPEC-016 D-V6-63) y motos y mototaxis solo cargan (G2V). La exportación se paga solo con el componente de generación, 0,3335 S/kWh (D-18.9; SPEC-016 D-V6-69), y es un **supuesto de diseño sin base legal vigente**: el Reglamento de Generación Distribuida sigue siendo un proyecto (RM 439-2024-MINEM/DM).

### 2.1.4 Brecha (gap analysis)

A pesar de la riqueza de antecedentes, **ningún trabajo compara HAPPO, MATD3 y MAAC bajo condiciones idénticas** (mismo Dec-POMDP, mismo CTDE, misma función de recompensa multiobjetivo y mismo dataset) para los tres ejes simultáneamente. Además, los backends originales **no** fueron preparados ni entrenados ni aplicados *out-of-the-box* al dominio eléctrico de flexibilidad, CO₂ y costos (§2.2.4.1–2.2.4.4). La contribución central de la tesis es, por tanto, triple: (1) las **adecuaciones** de cada MADRL al problema energético SEAI; (2) la **capa CityLearn v3 propuesto** (§2.2.5) que formaliza e implementa ese contrato experimental sobre CityLearn v2; y (3) el **benchmark unificado** en el SEAI Iquitos (Caps. 4–5). `[Pendiente: añadir 2-3 referencias 2025-2026 de benchmarks comparativos de MADRL para reforzar la novedad.]`

---

## 2.2 Bases teóricas

### 2.2.1 Aprendizaje por refuerzo y multiagente

El RL se formaliza como un MDP ⟨S, A, T, R, γ⟩ (Sutton & Barto, 2018). SAC (Haarnoja et al., 2018) introduce maximización de entropía off-policy, base conceptual de MAAC. En entornos multiagente, el aprendizaje independiente sufre **no-estacionariedad** porque la política de cada agente cambia el entorno percibido por los demás.

### 2.2.2 Dec-POMDP

El **Decentralized Partially Observable Markov Decision Process** (Oliehoek & Amato, 2016) modela la decisión cooperativa bajo observabilidad parcial. En esta tesis se escribe como la tupla

$$
\mathcal{M}=\langle\mathcal{I},\mathcal{S},\{\mathcal{A}_i\}_{i\in\mathcal{I}},\mathcal{T},R,\{\mathcal{O}_i\}_{i\in\mathcal{I}},\Omega,\gamma,H,b_0\rangle
$$

con el objetivo cooperativo

$$
J(\boldsymbol\pi)=\mathbb{E}_{s_0\sim b_0,\;\mathbf{a}_t\sim\boldsymbol\pi,\;s_{t+1}\sim\mathcal{T}}\Big[\sum_{t=0}^{H-1}\gamma^{t}R(s_t,\mathbf{a}_t)\Big],\qquad \boldsymbol\pi=(\pi_1,\ldots,\pi_N),\;\pi_i(a_i\mid o_i),
$$

donde \(\mathcal{I}=\{1,\ldots,N\}\) son los agentes, \(\mathcal{S}\) el estado, \(\mathcal{A}_i\) las acciones locales (\(\mathcal{A}=\prod_i\mathcal{A}_i\)), \(\mathcal{T}(s'\mid s,\mathbf{a})\) la transición, \(R\) la recompensa común, \(\mathcal{O}_i\) las observaciones locales, \(\Omega(\mathbf{o}\mid s',\mathbf{a})\) la función de observación, \(\gamma\) el descuento, \(H\) el horizonte y \(b_0\) la distribución inicial.

**Instanciación en el código** (`CityLearn/citylearn/dec_pomdp.py`, `CityLearnDecPOMDPEnv`, `central_agent=False`):

| Componente | Implementación | Valor |
|---|---|---|
| \(\mathcal{I}\), \(N\) | Un agente por edificio (SPEC-016 D-V6-12, D-V6-62) | \(N=14\) (B02–B05, B07–B10, B12–B17; en trial15, Building_0 … Building_13 en el orden del inventario, con `original_id`, SPEC-016 D-V6-74) |
| \(\mathcal{S}\) | Estado físico completo del simulador (CityLearn v2 + capa v3); el crítico recibe \(s^{\mathrm{c}}=\)`state()`, ver abajo | \(d_{s^{\mathrm c}}=\sum_i d_{o_i}+3\) |
| \(\mathcal{O}_i\) | `observation_names(agent)`: 18 observaciones no ligadas a tomas, 5 por clase de vehículo, 3 de factura y la deuda del cargo por potencia (`bill_demand_charge_debt`, SPEC-016 D-V6-75) | \(d_{o_i}=18+5c_i+3+1=22+5c_i\) |
| \(\Omega\) | Determinista: \(o_i\) es una función del estado (sin ruido); las predicciones meteorológicas y de precio están desactivadas en los *splits* (`uc3m/application/dataset/splits.py`) | — |
| \(\mathcal{A}_i\) | BESS + aire acondicionado + una acción por toma de VE, cada una redondeada a una rejilla de 5 niveles | \(d_{a_i}=2+n_i^{\mathrm{ch}}\) |
| \(\mathcal{T}\) | Física horaria de CityLearn v2 y de la capa v3 (5R1C, VE, BESS, factura), con exógenos leídos del dataset | Δt = 1 h |
| \(R\) | `CityLearnV3MADRLRewardFunction` (`v3/reward.py`) agregada con `team_mean` (§2.2.5) | común a los 14 agentes |
| \(\gamma\) | Rejilla de la HPO (`configs/algorithms/native.yaml`; los lanzadores usan 0,99 por defecto, D-M3-33(7)) | 0,99 o 0,999 |
| \(H\) | Un *split* anual horario; su fin es un **límite de tiempo**, no un estado absorbente (D-M3-30) | 8 760 pasos |
| \(b_0\) | `reset` del schema del *split* (SOC iniciales del schema; la semilla fija los generadores) | determinista dado el schema y la semilla |

**Observación local.** Con `c_i` el número de clases de vehículo del edificio (moto, mototaxi, camioneta), las observaciones son: (a) 18 no ligadas a tomas, `month`, `day_type`, `hour`, `outdoor_dry_bulb_temperature`, `outdoor_relative_humidity`, `diffuse_solar_irradiance`, `direct_solar_irradiance`, `carbon_intensity`, `indoor_dry_bulb_temperature`, `average_unmet_cooling_setpoint_difference`, `indoor_relative_humidity`, `non_shiftable_load`, `solar_generation`, `electrical_storage_soc`, `net_electricity_consumption`, `electricity_pricing`, `indoor_dry_bulb_temperature_cooling_set_point` y `occupant_count`; (b) por clase, `ev_<clase>_occupied_fraction`, `_soc_mean`, `_pending_kwh`, `_next_departure_h` e `_incoming_fraction` (`v3/charger_aggregate.py`, SPEC-016 D-V6-49: cada toma sigue siendo una acción); (c) el estado de la factura, `bill_month_block_peak_kw`, `bill_in_peak_block` y `bill_demand_usd_kw_month` (`v3/bill.py`, D-V6-8); y (d) la deuda normalizada del cargo por potencia, `bill_demand_charge_debt` (SPEC-016 D-V6-75). Como en CityLearn oficial, el agente observa los exógenos de la hora *t* (clima, precio, carbono y ocupación) al decidir la acción de *t* (SPEC-016 D-V6-68). La consigna observada y de confort es max(23, θ sin control − 2) °C, distinta a propósito de la consigna de 24 °C de la dinámica (D-V6-68). Las observaciones se normalizan con `normalizer.json`, ajustado solo con `train_2023` y congelado para validación y prueba (`uc3m/adapters/citylearn/fresh_observations.py`).

**Cola de VE (SPEC-016 D-V6-90 y D-V6-91, fork `e76fcbd1`; implementado y probado sin entrenamiento; el dataset que la usa es trial24).** Con la cola en línea, cada agente observa además, por clase, los VE en espera y la energía pendiente de su edificio. El número de VE atendidos deja de ser un dato del dataset y pasa a ser un resultado del control (§3.4.7).

**Estado del crítico.** `state()` concatena las 14 observaciones y añade 3 valores **solo para el crítico** (`CRITIC_EXTRA_NAMES`): `critic_day_max_abs_power` y `critic_day_mean_abs_power` (máx\|P\| y media\|P\| del distrito en lo que va del día, divididos por el pico diario medio sin control) y `critic_day_step_fraction` (fracción del día transcurrida), con cotas inferiores 0 y superiores 10, 10 y 1. Son los acumuladores de los términos diarios de flexibilidad; sin ellos la recompensa no sería markoviana en el estado del crítico (SPEC-016 D-V6-64(6)). Desde D-V6-99 (propietario, 2026-12-05: «la red pública es observación») cada agente observa además el punto de conexión del distrito: `grid_district_net_power` (potencia neta del paso anterior, referencia de la rampa), `grid_day_max_abs_power` y `grid_day_mean_abs_power`, con la misma unidad, tal como los leerá la recompensa del paso siguiente (0 al abrir un día). Así el actor, y el crítico de MAAC, que se construye sobre las observaciones, ven aquello de lo que dependen el pico, la rampa y el factor de carga; en campo los mide un medidor en el punto de conexión (SPEC-019 D-19.6).

**Valores medidos.** Con el código de CityLearn `15195a9d` (2026-12-05) sobre `iquitos_v6_trial24/splits/train_2023` (hash del dataset `03012dfa…`, 21/21 puertas; Tabla 2.A), con las observaciones normalizadas del entrenamiento (mes, tipo de día y hora en seno y coseno): \(c_i\in\{2,3\}\), \(d_{o_i}\in\{43,50\}\), \(\sum_i d_{o_i}=630\), \(d_{s^{\mathrm c}}=633\), \(d_{a_i}\in\{6,8\}\), \(\sum_i d_{a_i}=92\). Respecto de trial15 (503, 506 y 178), cada observación suma la cola en línea por clase (D-V6-91), el precio de exportación (D-V6-98) y el punto de conexión con la red pública (D-V6-99), y las tomas pasan de 150 a 64 (32 unidades de 2 tomas, D-V6-95).

El **problema de formulación** que motiva Dec-POMDP (no un MDP centralizado ni 14 MDP independientes) es triple: (i) cada edificio solo observa \(o_i\) (observabilidad parcial); (ii) la calidad de la política conjunta depende del pico, la rampa, las emisiones y el costo **distritales**, no solo del edificio; (iii) las tipologías son heterogéneas (\(d_{o_i}\) y \(d_{a_i}\) varían con las clases de vehículo y el número de tomas). La solución operativa es CTDE (§2.2.3).

### 2.2.3 CTDE

El esquema **Centralized Training, Decentralized Execution** (Lowe et al., 2017) entrena un crítico con información conjunta, mientras cada actor \(\pi_i(a_i\mid o_i)\) ejecuta solo con su observación local; tras el entrenamiento el crítico se descarta y no hay comunicación entre edificios. La entrada del crítico difiere por backend:

| Backend | Crítico | Entrada |
|---|---|---|
| HAPPO (`external/HARL`) | \(V\) centralizado, estado EP del autor | `state()` con los 3 extras (D-M3-33(5)) |
| MATD3 (`external/off-policy`) | Par \(Q_1,Q_2\) centralizado por política | `state()` con los 3 extras y la acción conjunta (D-M3-33(5)) |
| MAAC (`external/MAAC`) | \(Q_i\) con atención por agente (Iqbal & Sha, 2019) | observación y acción de cada agente más atención sobre las codificaciones de los demás; **no** lee `state()` ni los 3 extras (D-M3-32, declarado) |

La Figura 2.1 sintetiza la formalización teórica precedente: el entorno físico CityLearn v2 (edificio, DER, red y comunidad), la interfaz de control Actor–Crítico bajo CTDE y la tupla Dec-POMDP cooperativa instanciada en el SEAI Iquitos.

![Figura 2.1. Control por edificio CityLearn v3 propuesto](../architecture/control.png)

**Figura 2.1.** Control por edificio CityLearn v3 propuesto (simbología CityLearn v2): comunidad inteligente Iquitos (14 edificios: B02–B05, B07–B10 y B12–B17), red pública/SEAI, Actor–Crítico CTDE y formulación Dec-POMDP.

*Nota.* Adaptación de la Fig. 1 de CityLearn v2 (Nweye et al., 2024) a la capa CityLearn v3 propuesto de esta tesis. Se conserva la simbología oficial (energía eléctrica = línea verde punteada; energía térmica = azul discontinua; señal de control = rojo dash-dot con P/C/D; interacción del ocupante = morada punteada; observaciones = naranja long-dash). El edificio representado es Building_0 (ID original B02; ningún edificio se clasifica por tipo, SPEC-016 D-V6-76); sus dimensiones \(d_o\) y \(d_a\) están en la Tabla 2.A. B01, que antes ocupaba ese lugar, salió del sitio (D-V6-62). La comunidad corresponde al dataset `iquitos_v6_trial15`. En CONTROL, el Actor \(\pi_i(a_i\mid o_i)\) ejecuta de forma descentralizada y el Crítico \(V/Q\) opera solo en entrenamiento CTDE (HAPPO y MATD3 con `state()`, \(\mathbb{R}^{506}\) en trial15, Tabla 2.A; MAAC con atención sobre observaciones y acciones, §2.2.3). Acciones MADRL activas en `iquitos_v6_trial15`: `electrical_storage`, `electric_vehicle_storage` y `cooling_device` (las lavadoras controladas salieron del dataset, D-V6-1); el resto del bloque térmico v2 se mantiene como física (acciones heating/DHW inactivas en el schema Iquitos). La figura se genera a partir de `docs/architecture/control.svg`. Fuente: elaboración propia a partir de Nweye et al. (2024), Oliehoek y Amato (2016), Lowe et al. (2017) y artefactos del proyecto.

### 2.2.4 Los tres algoritmos MADRL de la tesis

| Algoritmo | Tipo | Característica central | Crítico | Backend real del proyecto |
|---|---|---|---|---|
| **HAPPO** | On-policy | Actualización **secuencial** por agente con *trust region* recortada tipo PPO (Schulman et al., 2017); la mejora monótona está demostrada para la actualización exacta (Kuba et al., 2022; Zhong et al., 2024), no para la implementación con aproximaciones | V centralizado sobre `state()` | `external/HARL` (PKU-MARL) |
| **MATD3** | Off-policy | TD3 multiagente (Fujimoto et al., 2018): **doble crítico**, actor retardado cada 2 actualizaciones y ruido del objetivo recortado (D-M3-29) | Par Q₁/Q₂ centralizado sobre `state()` y acción conjunta | `external/off-policy` (marlbenchmark) |
| **MAAC** | Off-policy | Actor-Attention-Critic: **atención multi-cabeza** que selecciona qué agentes atender (Iqbal & Sha, 2019), entropía máxima tipo SAC (Haarnoja et al., 2018) | Q por agente con atención; no lee `state()` | `external/MAAC` (shariqiqbal2810) |

**Familias cubiertas.** Los tres MADRL de la tesis cubren las tres familias: HAPPO (*on-policy*), MATD3 (*off-policy* determinista) y MAAC (*off-policy* estocástico de entropía máxima). MASAC se evaluó hasta `factura_v20` y se retiró (SPEC-015 D-M3-26; `docs/audits/retiro_masac_literatura_20261203.md`): era mSAC (Pu et al., 2021, preprint), con un mezclador lineal y monótono que no representa el acoplamiento del pico coincidente (Rashid et al., 2020), y en `factura_v20` no aprendió. Queda como trabajo futuro (Cap. 7).

- **HAPPO** (Heterogeneous-Agent PPO): la teoría de Kuba et al. (2022) y Zhong et al. (2024) garantiza la mejora monótona del retorno conjunto para la actualización secuencial **exacta** (con la divergencia KL acotada y la ventaja verdadera). La implementación usa la razón recortada de PPO, ventajas estimadas con GAE, un crítico aproximado y minilotes, así que esa garantía **no** se transfiere a la práctica; es la motivación del método, no una propiedad de las corridas. Con la configuración vigente (definida para `factura_v22`, retirada sin lanzarse) HAPPO hace 12 iteraciones PPO por año simulado (fragmentos de 730 pasos, D-M3-31).
- **MATD3**: hereda de TD3 (Fujimoto et al., 2018) los dos críticos, el actor retardado y el suavizado del objetivo (ruido N(0; 0,2) recortado a ±0,5), con actor acotado por tanh; backend `external/off-policy` por compatibilidad con Python 3.9 (sustituye a `MATD3implementation`). El autor no avanzaba el contador de actualizaciones y el actor no se retardaba; la corrección es una desviación declarada (D-M3-29).
- **MAAC**: la atención permite coordinación selectiva entre los 14 agentes, relevante porque cada edificio tiene su propio horario, tamaño, cargas y flota (sin clasificarlo por tipo, SPEC-016 D-V6-76). Con la cabeza multidiscreta (*action branching*, Tavakoli et al., 2018) la entropía se pondera por rama: log π se divide entre el número de ramas K (Christodoulou, 2019); la temperatura por rama es α = 1/`reward_scale` = 1/100 sobre recompensas estandarizadas y la conjunta de un agente es 1/(`reward_scale`·K), distinta entre agentes con distinto número de equipos (D-M3-32).

#### 2.2.4.1 Premisa de adecuación: los originales no son “listos” para electricidad

Los backends se pinchan desde repositorios oficiales en `external/`: HARL, off-policy y MAAC. En su forma **original** fueron diseñados, validados y entrenados predominantemente en dominios de referencia multiagente (p. ej. entornos tipo SMAC/StarCraft, MPE u otros *benchmarks* de MARL), **no** como controladores de comunidad eléctrica con DER, EV/V2G y señales horarias de precio e intensidad de carbono. En consecuencia, **no** llegan preparados, ni entrenados, ni aplicados *out-of-the-box* al problema de esta tesis: **flexibilidad energética (OE.1), emisiones de CO₂ (OE.2) y costos económico-energéticos (OE.3)** sobre el SEAI Iquitos.

La contribución teórica de la tesis no consiste en reinventar HAPPO/MATD3/MAAC, sino en **adecuarlos** —vía la capa CityLearn v3 propuesto (§2.2.5), el adaptador común `citylearn_v3_training_common.py` y wrappers tipados— a un Dec-POMDP cooperativo de 14 edificios heterogéneos, recompensa multiobjetivo unificada (`CityLearnV3MADRLRewardFunction`, perfil `thesis_indicators_v9` con pago común `team_mean`) y evaluación con KPIs oficiales `evaluate_v2`. El Cap. 4 documenta la implementación; aquí se fija el **sustento teórico de cada adecuación**.

#### 2.2.4.2 Capa común de adecuación (los MADRL de la campaña)

| Elemento de adecuación | Implementación en el proyecto | Rol frente a OE.1 / OE.2 / OE.3 |
|---|---|---|
| Contrato Dec-POMDP/CTDE | `CityLearn/citylearn/v3/`, `CityLearnV3BackendAdapter` | Observabilidad parcial por edificio; crítico de HAPPO y MATD3 con \(s\in\mathbb{R}^{\sum_i d_{o_i}+3}\) (3 acumuladores diarios, D-V6-64(6)) |
| Heterogeneidad \(d_{o_i},d_{a_i}\) | *Padding* / *policy mapping* a dims máximas; slice antes del `step` físico | Admite las tipologías de los 14 edificios (Tabla 2.A) |
| Recompensa multiobjetivo | `CityLearnV3MADRLRewardFunction` + escenarios E1/E2/E3 | Escalariza flex/CO₂/costo con penalizaciones de VE, BESS y confort; pago común `team_mean` |
| Dataset y física | `iquitos_v6_trial15` (verificado, 15/15 puertas, hash `c427cd73…`) sobre CityLearn v2 | BESS (regla D-V6-30), PV dimensionada por el techo útil, `Area_Techada_m2` × 0,63, sin cota de carga (D-V6-73), tomas de VE con G2V y V2G con exportación, factura medida, precio de exportación (D-V6-69), intensidad de carbono constante (D-V6-67) |
| Evaluación comparable | `evaluate_v2`, KPI-gains, `best_madrl` | Mide flexibilidad, CO₂ y costo frente a baseline RBC/v2 |
| Orquestación 3×3 | CLI `uc3m.application.training.cli` (`configs/experiments/iquitos.yaml`) | Etapas piloto, cribado, HPO, confirmación (3 × 3 × 12 semillas) y sensibilidad bajo el mismo contrato experimental |

Sin esa capa, cada backend permanecería acoplado a su API de *benchmark* original y no podría optimizar simultáneamente los tres ejes eléctricos bajo condiciones idénticas.

#### 2.2.4.3 Adecuación por algoritmo (sustento en implementación)

**HAPPO → `CityLearnHARLEnv` + `external/HARL`.** El HAPPO original (Kuba et al., 2022; Zhong et al., 2024) aporta actualización secuencial con *trust region* para agentes heterogéneos, pero su stack HARL espera un `ShareVecEnv` con observaciones compartidas de juegos multiagente, no setpoints BESS/EV. La adecuación: (i) wrapper `CityLearnHARLEnv` exporta observación local continua y `share_observation_space` = estado CTDE repetido; (ii) acciones **continuas** en \([-1,1]^{d_{a_i}}\) (BESS + aire acondicionado + tomas VE) que el adaptador reescala a las unidades de cada canal, \(a'=\mathrm{low}+\tfrac{a+1}{2}(\mathrm{high}-\mathrm{low})\), y redondea a la rejilla común de 5 niveles (D-M3-7, D-M3-33(1)); (iii) la recompensa común `team_mean` del perfil `thesis_indicators_v9` sustituye la recompensa de *benchmark*; (iv) script `train_citylearn_v3_happo.py`. Teóricamente, HAPPO es el candidato on-policy a heterogeneidad tipológica del SEAI.

**MATD3 → `CityLearnOffPolicyVecEnv` + `external/off-policy`.** El repositorio autor (`external/MATD3implementation`, TF1/Python 3.6) **no** es el stack de entrenamiento: se adecúa vía backend PyTorch `marlbenchmark/off-policy` (clases `MATD3` / `R_MATD3`). La adecuación: (i) wrapper vectorizado de un hilo compatible con el *runner* off-policy; (ii) acciones **continuas** con el mismo reescalado \(a'\) y la misma rejilla que HAPPO (doble crítico, actor retardado y ruido del objetivo recortado, D-M3-29); (iii) `policy_mapping_fn` y *padding* para 14 políticas heterogéneas; (iv) `train_citylearn_v3_matd3.py`. Teóricamente, MATD3 es el candidato determinístico off-policy a control continuo distrital.

**MAAC → `CityLearnMAACVecEnv` + `external/MAAC`.** MAAC (Iqbal & Sha, 2019) introduce atención multi-cabeza en el crítico, pensada para dominios donde la relevancia entre agentes cambia; no trae de fábrica recompensa de pico/rampa/CO₂/TOU. La adecuación: (i) wrapper que expone observaciones por agente al mecanismo de atención; (ii) cabeza multidiscreta que **muestrea** un nivel por equipo directamente en la rejilla común de 5 niveles, sin reescalado continuo (D-M3-7, D-M3-9, D-M3-10), con la entropía ponderada por rama (D-M3-32); (iii) atención sobre los 14 edificios heterogéneos bajo la recompensa `thesis_indicators_v9`; (iv) `train_citylearn_v3_maac.py`. Teóricamente, MAAC operacionaliza coordinación **selectiva** (p. ej. entre edificios con horarios, tamaños y cargas distintos, sin clasificarlos por tipo) sin comunicación en ejecución.

#### 2.2.4.4 Lectura hacia el problema de tesis

| Algoritmo original (dominio típico) | Adecuación clave en este proyecto | Capacidad resultante para OE.1–OE.3 |
|---|---|---|
| HAPPO / HARL (MARL heterogéneo genérico) | `CityLearnHARLEnv`; acción continua; CTDE share-obs | On-policy cooperativo sobre DER/EV heterogéneos |
| MATD3 (paper TF1 → off-policy PyTorch) | `CityLearnOffPolicyVecEnv`; backend `external/off-policy` | Off-policy determinístico continuo BESS/EV |
| MAAC (atención multiagente genérica) | `CityLearnMAACVecEnv`; atención + rejilla de 5 niveles | Coordinación atencional bajo flex/CO₂/costo |

En síntesis: los MADRL **originales** no resuelven por sí solos el problema eléctrico multiobjetivo; las **adecuaciones** del proyecto (wrappers + Dec-POMDP/CTDE + recompensa `thesis_indicators_v9` + dataset Iquitos + `evaluate_v2`) son la condición de posibilidad teórica y operativa del cuasiexperimento 3×3 (Caps. 3–5).

### 2.2.5 CityLearn v3 propuesto — capa experimental MADRL (formalización teórica)

Esta sección integra en el marco teórico la **capa CityLearn v3 propuesto** exactamente como la documentan los skills del proyecto (`agent-skills/madrl-citylearn-thesis-plan` Módulo D; `agent-skills/madrl-citylearn-thesis-integrated`; `CityLearn/CITYLEARN_V3_MADRL.md`) y la arquitectura operativa (`docs/architecture/flujo.md`). **No** se afirma que exista una CityLearn v3 oficial fuera de esta tesis: v3 es la extensión experimental que conserva CityLearn v2 como verdad física y de KPIs (`evaluate_v2`).

#### Propósito teórico de la capa

CityLearn v2 (Nweye et al., 2024) provee el simulador multiedificio, DER, EV y la superficie de KPIs. La capa v3 aporta el **contrato científico** que permite: (i) formular la comunidad como Dec-POMDP cooperativo; (ii) entrenar bajo CTDE; (iii) conectar backends MADRL oficiales en `external/` sin reinventar algoritmos; (iv) escalarizar tres ejes (OE.1/OE.2/OE.3) con una recompensa multiobjetivo comparable; (v) conservar la evaluación v2. El Cap. 4 implementa este contrato; el Cap. 5 reportará los resultados de la campaña `factura_v22`, que aún no se ha entrenado.

#### Anclaje a módulos reales (`CityLearn/citylearn/v3/`)

| Módulo / clase | Ruta | Función teórica |
|---|---|---|
| Entorno v3 / fábrica Dec-POMDP | `v3/environment.py`, `make_citylearn_v3_*` | Instancia el juego parcialmente observable sobre cualquier schema CityLearn v2 |
| Objetivos OE.1–OE.3 | `v3/objectives.py` | Define ejes, KPIs y métrica de proyecto por escenario |
| Configuración | `v3/config.py` | Parámetros de escenario, CTDE y perfiles de recompensa |
| Backends / adaptadores | `v3/backends.py`, wrappers en `citylearn_v3_training_common.py` | Puente tipado hacia HAPPO/MATD3/MAAC |
| Referencia MARLlib | `v3/marllib_env.py`, `external/MARLlib` | Compatibilidad/framework de referencia (Hu et al., 2023); **no** sustituye la CLI de la campaña |
| Recompensa cooperativa | `CityLearnV3MADRLRewardFunction` en `v3/reward.py` | Escalarización flex/CO₂/costo con penalizaciones de VE, BESS y confort, perfil `thesis_indicators_v9` |

Wrappers por algoritmo (Cap. 4 §4.5): `CityLearnHARLEnv` (HAPPO), `CityLearnOffPolicyVecEnv` (MATD3), `CityLearnMAACVecEnv` (MAAC).

#### Sustento UC3M (7 ejes) frente a la capa v3 ejecutada (3 ejes)

El sustento formal `agent-skills/madrl-sustento-doc-capa v3/madrl-modeladomatematico.md` y el paquete `uc3m/` definen un **meta-Dec-POMDP** con operador holístico de **siete** ejes (CO₂, costo, flexibilidad, confort térmico, degradación BESS, resiliencia, ACS) y métricas HPHI/BACT. Ese material se axiomatiza en §§2.2.6–2.2.9 como **sustento teórico-arquitectural**.

La capa CityLearn v3 **ejecutada** en la campaña operacionaliza **solo tres ejes** (OE.1/OE.2/OE.3) vía `CityLearnV3MADRLRewardFunction` / `v3/objectives.py`. Mapeo explícito: ejes UC3M 1–3 ↔ OE.2/OE.3/OE.1; ejes UC3M 4–7 (confort, degradación, resiliencia, ACS) **no** son resultados empíricos de esta tesis. Cap. 4 implementa el contrato de 3 ejes; Cap. 5 reporta evidencia solo sobre OE.1–OE.3.

#### Formalización Dec-POMDP en la capa v3 — distrito vs edificio

La capa materializa la tupla de §2.2.2. **No existe un agente-distrito** que emita setpoints: el control distrital es **emergente** de 14 políticas locales bajo pago común `team_mean` y crítico CTDE.

**Nivel edificio (agente \(i\))** — decisión descentralizada:

- Observación \(o_i\in\mathbb{R}^{d_{o_i}}\), \(d_{o_i}=22+5c_i\): las 18 observaciones no ligadas a tomas, 5 por clase de vehículo (D-V6-49), 3 de factura (D-V6-8) y la deuda del cargo por potencia (D-V6-75), con los exógenos de la hora *t* (D-V6-68); nombres en §2.2.2.
- Acción \(a_i\): `electrical_storage` (BESS) + `cooling_device` (aire acondicionado) + `electric_vehicle_storage` × \(n_i^{\mathrm{ch}}\) ⇒ \(d_{a_i}=2+n_i^{\mathrm{ch}}\) (Tabla 2.A). Cada canal se redondea a 5 niveles: el BESS a −1/−0,25/0/0,25/1 de su potencia nominal (SPEC-016 D-V6-66, `v3/action_grid.py`, `BESS_LEVELS`), que da resolución cerca de 0 y la potencia plena para la punta; aire acondicionado y tomas a niveles uniformes en su rango. HAPPO y MATD3 emiten \(a\in[-1,1]\) y el adaptador aplica \(a'=\mathrm{low}+\tfrac{a+1}{2}(\mathrm{high}-\mathrm{low})\) antes de la rejilla (D-M3-33(1)); sin ese reescalado, en los canales [0, 1] la mitad del rango caía en el nivel 0. MAAC muestrea el nivel en discreto. La RBC y la referencia sin control dan acciones ya en las unidades del canal y no pasan por el reescalado (D-M3-42).
- Política \(\pi_i(a_i\mid o_i)\); en ejecución **no** ve \(o_j\) ni el estado del crítico.

**Nivel distrito (comunidad SEAI / crítico CTDE)** — coordinación en entrenamiento y evaluación:

- Estado del crítico \(s^{\mathrm c}=[o_1,\ldots,o_{14},x^{\mathrm{día}}]\in\mathbb{R}^{\sum_i d_{o_i}+3}\) (`state()`, §2.2.2), usado por HAPPO y MATD3; MAAC no lo usa.
- Agregados físicos usados por recompensa y KPI: \(P(t)=\sum_i P_i^{\mathrm{net}}(t)\) en kW (energía del paso ÷ horas del paso, D-V6-64(1)), pico diario de \(|P|\), rampa \(|P(t)-P(t-1)|\) en ambos sentidos, emisiones y costo (`evaluate_v2` con los KPI del fork, que usan \(|P|\), D-V6-64(5)).
- Recompensa común \(R=\tfrac{1}{N}\sum_i r_i\), la misma para todos los agentes (`reward_aggregation="team_mean"`, juego de interés idéntico). La mezcla 0,30/0,70 del diseño anterior se retiró.
- \(\gamma\in\{0{,}99;\,0{,}999\}\) (rejilla de la HPO), \(H=8\,760\); 20 episodios por intento en HPO, confirmación y sensibilidad (`configs/experiments/iquitos.yaml`).

#### Recompensa implementada (`CityLearn/citylearn/v3/reward.py`; SPEC-015 D-M3-25 y SPEC-016 D-V6-64 y D-V6-97)

Para cada edificio \(i\) y paso \(t\), con \(\mathrm{clip}_b(x)=\max(-b,\min(b,x))\):

$$
r_i(t)=\kappa\Big[w_F\,F(t)+w_C\,\omega^{C}_i\,C_i(t)+w_{\$}\,\omega^{\$}_i\,K_i(t)+0{,}25\,\mathrm{EV}_i(t)-0{,}10\,B_i(t)-0{,}25\,\Theta_i(t)\Big],\qquad \kappa=\texttt{reward\_scale}=1,
$$

$$
F(t)=-\frac{1}{\rho_F}\sum_{k\in\{\mathrm{pico},\mathrm{rampa},\mathrm{fc}\}}\tfrac13\,\mathrm{clip}_b\!\Big(\frac{x_k(t)}{\rho_k}\Big),\quad
C_i(t)=-\frac{1}{\rho_{C,i}}\Big[\tfrac14\,\mathrm{clip}_b\!\Big(\frac{P_i\xi}{c_i}\Big)+\tfrac14\,\mathrm{clip}_b\!\Big(\frac{\max(P_i,0)\,\xi}{m_i}\Big)-\tfrac12\,\mathrm{clip}_b\!\Big(\frac{D_i(t)}{e_i}\Big)\Big],
$$

$$
K_i(t)=-\frac{1}{\rho_{K,i}}\Big[\tfrac12\,\mathrm{clip}_b\!\Big(\frac{\kappa^{\$}_i(t)}{p_i}\Big)+\tfrac12\,\mathrm{clip}_b\!\Big(\frac{d_i(t)\,\Delta\hat P_i(t)}{p_i}\Big)\Big],\qquad
\kappa^{\$}_i(t)=\begin{cases}P_i\,\lambda^{\mathrm{imp}}(t)&P_i\ge0\\ P_i\,\lambda^{\mathrm{exp}}(t)&P_i<0\end{cases}
$$

- **Flexibilidad** (compartida por todos los edificios): \(x_{\mathrm{pico}}\) es el incremento del máximo diario de \(|P|\), \(x_{\mathrm{rampa}}=|P(t)-P(t-1)|\) (lineal) y \(x_{\mathrm{fc}}\) el incremento diario de \(1-\overline{|P|}/\max|P|\); subpesos de un tercio. `dso_excess` tiene peso 0 porque no hay un límite del punto de conexión con fuente.
- **CO₂** (perfil `thesis_indicators_v9`, SPEC-016 D-V6-97): mitad indirecta de red, neto \(P_i\xi\) (`carbon_net`, 0,25) e importación ponderada \(\max(P_i,0)\xi\) (`carbon_ci_import`, 0,25), y mitad directa de los VE, \(D_i(t)\) (`carbon_ev_direct`, 0,5): el CO₂ de escape evitado en el paso, energía de viaje servida por la batería ÷ kWh/km × kg CO₂/km del vehículo de combustión de su clase, normalizado por su magnitud media sin control \(e_i\). Sin factores de clase en el esquema el término no aplica y las dos mitades de red vuelven a ½ y ½ (como en `thesis_indicators_v8`). \(\xi\) es constante, 0,6669 kgCO₂/kWh, cálculo propio (IPCC 2006, eficiencia supuesta 0,40; D-V6-67).
- **Costo**: neto con la importación al precio de compra y la exportación al precio de exportación \(\lambda^{\mathrm{exp}}\) (D-V6-69; nunca al de compra), y cargo por potencia \(d_i\,\Delta\hat P_i\): tarifa de demanda × aumento del pico del mes en el bloque de punta, en moneda, sobre la misma referencia \(p_i\) (D-V6-64(3)), repartido en pasos de como máximo \(10\,p_i\) con la deuda pendiente observada (D-V6-75), ½ y ½. Sin tarifa de factura en el schema el cargo no se aplica y su peso pasa al neto.
- **Términos delta** (`carbon_delta`, `cost_delta`): se calculan y siguen como KPI, pero tienen **peso 0**: con la referencia exógena, \(\xi(P-P^{b})=\xi P-\)constante, y solo duplicaban el peso del término neto (D-V6-64(2)).
- **Normalización por la referencia sin control** (`set_baseline_series`): cada término se divide por su magnitud media en la corrida sin control del *split* cargado (\(\rho_{\mathrm{pico}}\) = pico diario medio sin control, \(\rho_{\mathrm{rampa}}\) = rampa media, \(c_i,m_i,e_i,p_i\) = medias de cada edificio) y cada eje por su magnitud media sin control (\(\rho_F,\rho_{C,i},\rho_{K,i}\)). Así, sin control, cada eje ponderado aporta en media exactamente su peso. La corrida sin control incluye la carga de VE sin gestión, a potencia nominal desde la llegada hasta llenarse o hasta la salida, sin V2G (D-18.10; SPEC-016 D-V6-70).
- **Cota** \(b=\) `term_bound` \(=\max(4,\;2\times\) mayor término normalizado sin control\()\), de modo que la corrida sin control no satura (D-V6-64(4)).
- **Peso de distrito por edificio**: \(\omega^{C}_i=N\,c_i/\sum_j c_j\) y \(\omega^{\$}_i=N\,p_i/\sum_j p_j\), así la media `team_mean` sigue a los KPI del distrito (D-V6-64(7)).
- **Restricciones fuera de los ejes**: \(\mathrm{EV}_i\le0\) suma tres penalizaciones en [0, 1] (déficit de servicio en kWh normalizado por la capacidad de la flota del edificio, violación de carga y energía de viaje no servida); \(B_i=\min(1,\,|\Delta\mathrm{SOC}|\cdot\mathrm{cap}/(P_{\mathrm{nom}}\Delta t))\) es la energía movida por el BESS como fracción de lo que puede mover en un paso; \(\Theta_i=\min(b,\max(0,T_{\mathrm{int}}-(T_{\mathrm{sp}}+2))/2)\) en horas con al menos un ocupante (D-V6-64(8)).
- **Pesos de los escenarios** (\(w_F/w_C/w_{\$}\), `configs/objective_policies.yaml`, leídos por `scenario_catalog_axis_weights`): E1 0,60/0,15/0,25; E2 0,25/0,60/0,15; E3 0,15/0,25/0,60.

Esta recompensa es el **objetivo de entrenamiento**. La **selección del modelo** es otro criterio y no se optimiza durante el entrenamiento (SPEC-015 D-M3-28): una compuerta de servicio excluye y registra a los candidatos que no la pasan (`excluded_by_service_gate`; en la HPO, factible significa confort y servicio de VE no peores que la RBC), y entre los demás se ordena por el hipervolumen del punto de medias de ganancia por eje en validación; TOPSIS y AHP son solo descriptivos.

**Fin del episodio.** CityLearn no tiene estado absorbente: el fin del *split* es un límite de tiempo, y los tres backends lo tratan como truncamiento, no como terminal (Pardo et al., 2018; D-M3-30). MATD3 y MAAC guardan la observación final real con `done` = 0; HAPPO usa `use_proper_time_limits` del autor, que anula la ventaja de esa transición en lugar de hacer *bootstrap* desde el estado final (limitación declarada).

**Tabla 2.A — Dimensiones Dec-POMDP por edificio.** Medidas el 2026-12-05 con el código vigente (CityLearn `15195a9d`, `make_citylearn_v3_env` con `normalize_observations=True`, `observation_space` y `action_space` de cada agente, sin dar pasos) sobre `iquitos_v6_trial24/splits/train_2023/schema.json` (hash del dataset `03012dfa…`, 21/21 puertas). \(c_i\) es el número de clases de vehículo del edificio; \(d_{o_i}=29+7c_i\) (21 valores propios, 7 por clase, 3 del punto de conexión, 4 de factura y 1 de deuda) y \(d_{a_i}=2+n_i^{\mathrm{ch}}\). Sin normalizar, mes, tipo de día y hora ocupan 1 valor cada uno y \(d_{o_i}=26+7c_i\). Las cifras de trial15 (503, 506 y 178) quedan sustituidas. Los edificios se nombran Building_0 … Building_13 con su ID original (SPEC-016 D-V6-74).

| Índice trial24 | ID original | Edificio | Tomas \(n_i^{\mathrm{ch}}\) | \(c_i\) | \(d_{o_i}\) | \(d_{a_i}\) |
|---|---|---|---:|---:|---:|---:|
| Building_0 | B02 | Munic. San Juan Bautista | 4 | 2 | 43 | 6 |
| Building_1 | B03 | Aeropuerto Internacional | 6 | 3 | 50 | 8 |
| Building_2 | B04 | Hipermercados Tottus | 6 | 3 | 50 | 8 |
| Building_3 | B05 | Hotel Plaza S.A. | 4 | 2 | 43 | 6 |
| Building_4 | B07 | UNAP Biología | 4 | 2 | 43 | 6 |
| Building_5 | B08 | PNP Escuela Técnica | 4 | 2 | 43 | 6 |
| Building_6 | B09 | GORE Loreto COER | 4 | 2 | 43 | 6 |
| Building_7 | B10 | Gobierno Regional Loreto | 6 | 3 | 50 | 8 |
| Building_8 | B12 | EsSalud | 4 | 2 | 43 | 6 |
| Building_9 | B13 | UNAP Cs. Económicas | 4 | 2 | 43 | 6 |
| Building_10 | B14 | Autoridad Portuaria | 4 | 2 | 43 | 6 |
| Building_11 | B15 | DREL Colegio Nacional | 4 | 2 | 43 | 6 |
| Building_12 | B16 | SIMA Iquitos | 6 | 3 | 50 | 8 |
| Building_13 | B17 | Asoc. Civil Selva Amazónica | 4 | 2 | 43 | 6 |
| **Distrito** | | \(\sum_i\) | **64** | — | **630** (+3 extras = **633** en `state()`) | **92** |

La operacionalización por escenario (pesos flex/carbon/cost E1/E2/E3) pertenece al diseño metodológico (Cap. 3–4); la **teoría multiobjetivo** (Roijers et al., 2013; Felten et al., 2024) justifica políticas separadas bajo esos vectores sin cambiar la física v2 ni la tupla Dec-POMDP.

#### Lectura hacia Cap. 4 y Cap. 5

| Concepto teórico (Cap. 2) | Desarrollo (Cap. 4) | Evidencia empírica (Cap. 5) |
|---|---|---|
| Dec-POMDP / CTDE | §§4.3–4.5 | Pendiente (`factura_v22`, sin entrenar); la evidencia de las corridas anteriores está retirada |
| Capa v3 (3 ejes) + UC3M (7 ejes, sustento) | §§4.1, 4.3–4.4 | §§5.1–5.2 (OE→E); sin HPHI 7-D ejecutado |
| Tres backends MADRL de la campaña | §§4.5–4.6, pasos 8–9 | §§5.3–5.5 por OE; un solo ganador (D-M3-24), pendiente |
| Evaluación v2 + multi-semilla (diseño) | §§4.7–4.8, pasos 10–13 | §5.2 Shapiro→no paramétrico; confirmación con 12 semillas, pendiente |

### 2.2.6 Formalización matemática del Meta-Dec-POMDP UC3M

Fuente: `agent-skills/madrl-sustento-doc-capa v3/madrl-modeladomatematico.md` (adaptado a numeración Cap. 2). El framework **Universal CityLearn v3 Modified (UC3M)** formaliza un meta-Dec-POMDP cooperativo multiobjetivo sobre el motor físico CityLearn v2/v3 y la fachada `uc3m/`. En esta tesis, la axiomatización 7-D es **sustento**; la evidencia empírica operacionaliza el subvector de tres ejes OE.1–OE.3 (§2.2.5).

#### 2.2.6.1 Tupla universal generalizada

Sea $\mathbb{B}$ el conjunto de edificaciones admisibles y $\mathcal{C}\subset\mathbb{B}$ una comunidad finita con $|\mathcal{C}|=N\in\mathbb{N}^+$. El **Meta-Dec-POMDP UC3M** es la tupla 11-aria

$$
\mathcal{M}_{\mathrm{UC3M}}=\langle\mathcal{I},\mathcal{S},\mathcal{A},\mathcal{O},\mathcal{T},\mathcal{R},\mathcal{Z},\gamma,H,b_0,\boldsymbol{\Lambda}\rangle
$$

siguiendo y extendiendo Oliehoek y Amato (2016):

- $\mathcal{I}=\{1,\ldots,N\}$ — agentes-edificio (Iquitos: $N=14$);
- $\mathcal{S}$ — estado del simulador; el crítico de HAPPO y MATD3 recibe `state()`, de dimensión $\sum_i d_{o_i}+3=633$ en trial24 (Tabla 2.A) (oculto en ejecución);
- $\mathcal{A}=\prod_{i\in\mathcal{I}}\mathcal{A}_i$ — acciones conjuntas, cada canal en una rejilla de 5 niveles, $d_{a_i}=2+n_i^{\mathrm{ch}}\in\{6,8\}$ en trial24 (Tabla 2.A);
- $\mathcal{O}=\prod_{i\in\mathcal{I}}\mathcal{O}_i$ — observaciones parciales, $d_{o_i}=22+5c_i\in\{32,37\}$ en trial15;
- $\mathcal{T}:\mathcal{S}\times\mathcal{A}\to\Delta(\mathcal{S})$ — núcleo de transición (física CityLearn v2);
- $\mathcal{R}=(r^{(1)},\ldots,r^{(7)})$ — vector de recompensas por eje (sustento 7-D);
- $\mathcal{Z}:\mathcal{S}\times\mathcal{A}\to\Delta(\mathcal{O})$ — emisión de observaciones (parcial por edificio);
- $\gamma\in[0,1)$ — descuento (campaña vigente: $\gamma\in\{0{,}99;\,0{,}999\}$, rejilla de la HPO);
- $H\in\mathbb{N}^+$ — horizonte ($H=8\,760$ h/año);
- $b_0\in\Delta(\mathcal{S})$ — distribución inicial (reset del schema Iquitos);
- $\boldsymbol{\Lambda}=(\lambda_1,\ldots,\lambda_7)\in\Delta^{6}$ — simplex de ponderaciones.

La novedad respecto al Dec-POMDP escalar (Bernstein et al., 2002; Oliehoek y Amato, 2016) es reemplazar $R$ por el vector $\mathcal{R}$ y añadir $\boldsymbol{\Lambda}$, transformando el problema en un **MO-Dec-POMDP** cooperativo. En ejecución, el perfil `thesis_indicators_v9` (el `thesis_indicators_v8` de `factura_v22`, retirada sin lanzarse, más la mitad directa de CO₂ de los VE, SPEC-016 D-V6-97) restringe $\boldsymbol{\Lambda}$ al subsimplex de tres ejes (OE.1/OE.2/OE.3) con pago común `team_mean`, sin mezcla local/equipo (SPEC-015 D-M3-25); el perfil `unified_comparable_v4` y su mezcla 0,70 son históricos.

#### 2.2.6.2 Building-Asset-Climate Tensor (BACT)

**Definición 2.1 (BACT).** Para $N$ edificios,

$$
\mathcal{B}\in\mathbb{R}^{N\times K_a\times K_c\times K_b},
$$

donde $K_a$ indexa tipos de activos (PV, BESS, EV, HP, ACS, …), $K_c$ el descriptor climático del sitio y $K_b$ el descriptor constructivo. Implementación: `uc3m/env/bact.py`. El BACT es el descriptor que permite tipologías y climas heterogéneos bajo la misma tupla $\mathcal{M}_{\mathrm{UC3M}}$.

#### 2.2.6.3 Observaciones y acciones (valores reales Iquitos)

Cada agente \(i\) recibe en \(t\) el vector parcial estructurado por bloques del `schema.json` activo (las observaciones de las tomas VE se agregan por clase de vehículo, D-V6-49, de modo que \(d_{o_i}=29+7c_i\) no crece con el número de cargadores; Tabla 2.A):

$$
o_{i,t}=\big(o_{i,t}^{\mathrm{cal}},o_{i,t}^{\mathrm{met}},o_{i,t}^{\mathrm{ld}},o_{i,t}^{\mathrm{th}},o_{i,t}^{\mathrm{gen}},o_{i,t}^{\mathrm{stor}},o_{i,t}^{\mathrm{ev,clase}},o_{i,t}^{\mathrm{tar}},o_{i,t}^{\mathrm{emi}}\big)\in\mathbb{R}^{d_{o_i}},
$$

con \(\sum_{i=1}^{14}d_{o_i}=630\) en trial24 (Tabla 2.A). Bloques: calendario (`month`, `day_type`, `hour`); meteorología de la hora *t* (las predicciones están desactivadas en los *splits*); carga no desplazable; térmica interior y consigna; generación PV; SOC del BESS; neto del edificio; tomas VE agregadas por clase de vehículo, con su cola en línea (D-V6-49 y D-V6-91); punto de conexión con la red pública (potencia del distrito del paso anterior, máx\|P\| y media\|P\| del día, D-V6-99); estado de la factura y precio de exportación (D-V6-75 y D-V6-98); precio de compra; intensidad de carbono (constante, D-V6-67).

Las acciones del schema vigente son exactamente tres familias:

$$
a_{i,t}=\big(a_i^{\mathrm{BESS}}(t),\,a_i^{\mathrm{AC}}(t),\,a_{i,1}^{\mathrm{EV}}(t),\ldots,a_{i,n_i^{\mathrm{ch}}}^{\mathrm{EV}}(t)\big)\in[-1,1]^{d_{a_i}},\quad d_{a_i}=2+n_i^{\mathrm{ch}}.
$$

Además de la batería y las tomas, el agente controla el aire acondicionado (`cooling_device`); no se usan como grados de libertad la calefacción ni el ACS (quedan en el sustento UC3M genérico §2.2.8). La heterogeneidad \(d_{o_i},d_{a_i}\) se gestiona por *policy mapping* / padding en wrappers Cap. 4; el crítico de HAPPO y MATD3 ve `state()`, \(\mathbb{R}^{\sum_i d_{o_i}+3}\), y el de MAAC las observaciones y acciones por agente (§2.2.3). Desglose edificio a edificio: Tabla 2.A (§2.2.5).

#### 2.2.6.4 Compacidad, medibilidad y núcleo factorizado

**Proposición 2.1.** $\mathcal{S}$ es compacto en $\mathbb{R}^{d_s}$ porque cada componente está físicamente acotada (temperaturas, SoC $\in[0,1]$, radiaciones, precios y factores de emisión).

**Lema 2.2.** Si cada $r^{(k)}$ es continua, la recompensa escalarizada $R=-\sum_k\lambda_k r^{(k)}$ es Borel-medible y acotada.

El núcleo se factoriza en componente exógena (clima/red) y endógena por edificio:

$$
\mathcal{T}(s'\mid s,\mathbf{a})=P_{\mathrm{ex}}(s'_{\mathrm{clim}},s'_{\mathrm{grid}}\mid s_{\mathrm{clim}},s_{\mathrm{grid}})\prod_{i=1}^{N}P_i^{\mathrm{loc}}(s_i^{\prime\mathrm{loc}}\mid s_i^{\mathrm{loc}},a_i,s'_{\mathrm{clim}}).
$$

### 2.2.7 Operador de recompensa holístico, Pareto y convergencia

#### 2.2.7.1 Operador holístico escalarizado

**Definición 2.2.** Para cada agente $i$,

$$
R_i(s,\mathbf{a})=-\sum_{k=1}^{7}\lambda_k\,\tilde r_i^{(k)}(s,\mathbf{a}),\quad\lambda_k\geq 0,\quad\sum_{k=1}^{7}\lambda_k=1,
$$

con normalización a la base RBC $\tilde r_i^{(k)}=r_i^{(k)}/r_i^{(k),\mathrm{base}}$.

**Teorema 2.3 (Consistencia).** Si cada $r^{(k)}_i$ es acotada y medible, el valor descontado $V_\pi(s_0)$ existe, es finito y $|V_\pi|\leq M/(1-\gamma)$.

**Proposición 2.4 (Lipschitz).** Si cada $r^{(k)}$ es $L_k$-Lipschitz, entonces $R$ es $L$-Lipschitz con $L=\sum_k\lambda_k L_k$.

En la campaña vigente, el operador se instancia como `CityLearnV3MADRLRewardFunction` sobre $k\in\{\mathrm{flex},\mathrm{carbon},\mathrm{cost}\}$ (más penalizaciones de VE, BESS y confort), no sobre el simplex 7-D completo.

#### 2.2.7.2 Frontera de Pareto y HPHI

El problema multiobjetivo es $\min_{\pi}\mathbf{J}(\pi)=(J_1(\pi),\ldots,J_7(\pi))$. **Definición 2.3 (Pareto):** $\pi^\star\preceq_P\pi'$ si $J_k(\pi^\star)\leq J_k(\pi')$ $\forall k$ con al menos una desigualdad estricta.

**Teorema 2.5 (Existencia).** Si $\Pi$ es compacto y las $J_k$ continuas, $\mathbf{J}(\mathcal{P})\neq\emptyset$. La escalarización lineal barre la envolvente convexa al variar $\boldsymbol\lambda$ (Roijers et al., 2013).

**Definición 2.4 (HPHI).** Sea $\mathcal{F}$ una aproximación empírica de la frontera y $\mathbf{z}^{\mathrm{nadir}}$, $\mathbf{z}^{\mathrm{ideal}}$ los puntos nadir e ideal:

$$
\mathrm{HPHI}(\mathcal{F})=\frac{\mathrm{HV}(\mathcal{F};\mathbf{z}^{\mathrm{nadir}})}{\prod_{k=1}^{7}(z_k^{\mathrm{nadir}}-z_k^{\mathrm{ideal}})}\in[0,1].
$$

Implementación de referencia: `uc3m/reward/hphi.py`. **Esta tesis no ejecuta HPHI 7-D** en Cap. 5; la frontera empírica reportada es la de tres ejes OE (TOPSIS / ranking `best_madrl`).

#### 2.2.7.3 Equilibrios de Nash y no-estacionariedad CTDE

En régimen cooperativo ($R_i\equiv R$), una política conjunta $\boldsymbol\pi^\star$ es equilibrio de Nash si $V_i(\boldsymbol\pi^\star)\geq V_i(\pi_i,\boldsymbol\pi_{-i}^\star)$ $\forall\pi_i$. Bajo las hipótesis de Zhong et al. (2024) y el *Multi-Agent Advantage Decomposition* (Kuba et al., 2022), la actualización secuencial **exacta** de HATRPO/HAPPO garantiza mejora monótona del valor conjunto. La implementación usada (razón recortada, ventajas GAE, crítico aproximado, minilotes) no conserva esa garantía; el aprendizaje de cada corrida se comprueba empíricamente con la compuerta del piloto (SPEC-015 D-M3-24(6)).

**Proposición 2.6 (Mitigación CTDE).** Condicionar el crítico sobre $(s,\mathbf{a})$ elimina la no-estacionariedad desde la perspectiva del optimizador (Lowe et al., 2017). Condiciones suficientes genéricas: tasas Robbins–Monro, replay/rollout adecuados, regularización entrópica (MAAC) o trust region (HAPPO), suavizado de política objetivo (MATD3) y atención selectiva (MAAC).

### 2.2.8 Modelado físico-matemático de los ejes operacionales

Los siete ejes del sustento UC3M se resumen a continuación. Solo los tres primeros se operacionalizan empíricamente (mapeo OE).

#### 2.2.8.1 Ejes ejecutados (OE.2 / OE.3 / OE.1)

**Eje UC3M-1 / OE.2 — CO₂.** Balance de emisiones:

$$
\dot E_{\mathrm{CO}_2}^{(i)}(t)=\xi_t^{\mathrm{marg}}\max(0,P_i^{\mathrm{net}}(t))-\xi_t^{\mathrm{disp}}\max(0,-P_i^{\mathrm{net}}(t))-\xi^{\mathrm{ff}}E_i^{\mathrm{ev,disp}}(t),
$$

con $P_i^{\mathrm{net}}$ del balance de Kirchhoff del edificio. En Iquitos $\xi$ es constante, 0,6669 kgCO₂/kWh, cálculo propio (IPCC 2006, diésel 74 100 kg CO₂/TJ, eficiencia supuesta 0,40; SPEC-016 D-V6-67), porque no existe un factor publicado para Iquitos ni un modelo horario con fuente, y la exportación desplaza CO₂ con la misma intensidad. La forma implementada es la de §2.2.5.

**Reducción directa de CO₂ por los VE (SPEC-016 D-V6-97, fork `e76fcbd1`; KPI y término de recompensa implementados y probados sin entrenamiento).** El eje CO₂ suma a la reducción indirecta de la red el CO₂ de escape que evitan los VE al sustituir al vehículo de combustión en los km que recorren con su batería, $E^{\mathrm{dir}}=\sum_c (E^{\mathrm{VE}}_c/\eta_c)\,f_c$, con $E^{\mathrm{VE}}_c$ la energía de viaje que la batería cubrió (la energía cargada y los ciclos V2G no cuentan), con $\eta_c$ en kWh/km y $f_c$ en kg CO₂/km del vehículo de combustión de la clase. Los factores y sus fuentes están en §3.4.7. Se evalúa como KPI (`ev_co2_avoided_direct`, `co2_net_direct_indirect`), fuera de los 26 comparables, y entra en la recompensa como la mitad directa del eje CO₂ (`carbon_ev_direct`, peso 0,5; la red, mitad indirecta: `carbon_net` 0,25 y `carbon_ci_import` 0,25; perfil `thesis_indicators_v9`). Los pesos E1/E2/E3 entre ejes no cambian (propietario, 2026-12-05).

**Eje UC3M-2 / OE.3 — Costo.**

$$
\dot C^{(i)}(t)=p_t^{\mathrm{imp}}\max(0,P_i^{\mathrm{net}}(t))-p_t^{\mathrm{exp}}\max(0,-P_i^{\mathrm{net}}(t))+p^{\mathrm{pot}}\max_t P_i^{\mathrm{net}},
$$

En la implementación, $p^{\mathrm{imp}}$ es el precio de compra de la factura medida de cada edificio, $p^{\mathrm{exp}}$ el componente de generación (precio en barra efectivo de Electro Oriente, 0,3335 S/kWh; D-18.9, SPEC-016 D-V6-69), nunca el precio de compra, y el cargo por potencia se aplica al pico del mes en el bloque 18:00-23:00 con la tarifa de demanda de cada edificio (D-V6-8, D-V6-64(3)).

**Eje UC3M-3 / OE.1 — Flexibilidad.** Con $P^{\mathrm{com}}(t)=\sum_i P_i^{\mathrm{net}}(t)$,

$$
r^{(3)}(t)=\beta_1\big(P^{\mathrm{com}}(t)-P^{\mathrm{com}}(t-1)\big)^2+\beta_2\max\big(0,P^{\mathrm{com}}(t)-P^{\mathrm{lim}}_{\mathrm{DSO}}\big)^2.
$$

KPIs CityLearn: `peak_average`, `ramping_average`, `one_minus_load_factor_average`, PAR, DPR. La forma implementada difiere de este sustento (la rampa cuadrática quedó superada el 2026-12-04, D-V6-64(4)): la rampa es lineal, normalizada por la rampa media sin control, $|\Delta P|$ en ambos sentidos, el pico es el incremento del máximo diario de $|P|$ y el término $\beta_2$ del límite DSO tiene peso 0 porque no hay un $P^{\mathrm{lim}}_{\mathrm{DSO}}$ con fuente (§2.2.5; D-V6-64, D-V6-68).

#### 2.2.8.2 Ejes de sustento (no ejecutados empíricamente)

| Eje UC3M | Contenido formal | Estado en esta tesis |
|---|---|---|
| 4 — Confort | Penalización cuadrática fuera de banda; modelo adaptativo De Dear–Brager para climas tropicales | Sustento; no KPI Cap. 5 |
| 5 — Degradación BESS | Arrhenius–SEI calendaria + Peukert cíclica; SoH | Parcialmente en física v2/fork; no eje de reward de la campaña |
| 6 — Resiliencia | Déficit de potencia crítica en isla; CCI, LOLP | Sustento (módulo outage CityLearn v2 disponible, no barrido Cap. 5) |
| 7 — ACS | Balance térmico del tanque + pérdidas $UA$; anti-Legionella | Sustento |

Balance de potencia (todos los ejes):

$$
P_i^{\mathrm{net}}(t)=P_i^{\mathrm{load,fix}}+P_i^{\mathrm{HP}}+P_i^{\mathrm{EH}}+P_i^{\mathrm{BESS}}+P_i^{\mathrm{EV}}-P_i^{\mathrm{PV}}-P_i^{\mathrm{wind}}.
$$

### 2.2.9 Arquitectura MARLlib-CTDE y universalidad algorítmica (sustento)

**MARLlib** (Hu et al., 2023) provee wrapper Gymnasium/PettingZoo, implementación a nivel de agente y *policy mapping*. El UC3M define un **plugin algorítmico** $\mathcal{P}=\langle\Theta,\Phi,\mathcal{L}_{\mathrm{actor}},\mathcal{L}_{\mathrm{critic}},\mathcal{U}_{\mathrm{step}},\mathcal{B}\rangle$ y afirma universalidad vía `AlgorithmFactory` (`uc3m/`).

En CTDE:

$$
\pi_i(a_i\mid o_i;\theta_i):\mathcal{O}_i\to\Delta(\mathcal{A}_i),\qquad
Q^{\mathrm{centr}}(s,a_1,\ldots,a_N;\phi)\approx\mathbb{E}\!\left[\sum_t\gamma^t R(s_t,\mathbf{a}_t)\mid s,\mathbf{a}\right].
$$

Los algoritmos de esta tesis (§2.2.4) son instancias concretas de ese contrato: HAPPO (ventaja secuencial), MATD3 (doble crítico + *target smoothing*) y MAAC (atención multi-cabeza). La CLI de la campaña **no** pasa por MARLlib/`UC3MEnv`, sino por wrappers en `CityLearn/scripts/` + backends `external/`; UC3M/MARLlib permanecen como fachada de diseño y referencia teórica.

### 2.2.10 Herramientas de soporte teórico

- **MARLlib** (Hu et al., 2023): biblioteca unificada de >20 algoritmos MARL; referencia técnica de integración (no es la vía de entrenamiento de la campaña).
- **Optuna** (Akiba et al., 2019): HPO basado en TPE; previsto como mejora experimental posterior (trabajo futuro).
- **CityLearn v2** (Nweye et al., 2024): simulador base y KPIs oficiales.
- **CityLearn v3 propuesto** (§2.2.5): extensión experimental Dec-POMDP/CTDE/recompensa multiobjetivo sobre v2.
- **UC3M** (`uc3m/`, §§2.2.6–2.2.9): meta-Dec-POMDP, BACT, HPHI y ejes 1–7 como sustento; validado por `tests/uc3m/`.

### 2.2.11 Bases teóricas de los ejes ejecutados (OE.1–OE.3)

- **Flexibilidad (OE.1 / UC3M-3):** capacidad de modificar la curva de demanda vía desplazamiento de cargas, BESS, autoconsumo PV y carga/descarga EV. KPIs: `peak_average`, `ramping_average`, `one_minus_load_factor_average`, autoconsumo, autosuficiencia.
- **CO₂ (OE.2 / UC3M-1):** en Iquitos la intensidad de carbono es constante (D-V6-67), así que la mitad indirecta del eje mide la energía neta e importada; la mitad directa mide el CO₂ de escape que evitan los VE por clase (D-V6-97). KPIs de emisiones totales, emisiones de control frente a la línea base y delta; los KPI de CO₂ directo (`ev_co2_avoided_direct`, `co2_net_direct_indirect`) quedan fuera de los 26 comparables.
- **Costos (OE.3 / UC3M-2):** factura medida (energía más cargo por potencia) y exportación al componente de generación (D-V6-69); KPIs de costo total, costo de control frente a la línea base y factura.

---

## 2.3 Trabajos relacionados (síntesis)

| Trabajo | Método | Entorno/Escala | Eje principal | Mejora reportada |
|---|---|---|---|---|
| Vázquez-Canteli, Kämpf et al. (2019) | SAC | CityLearn v1, multiedificio | Flexibilidad | ~20 % pico |
| Nweye et al. (2023a) MERLIN | MARL offline/transfer | 17 edificios reales | Flex/ocupante | Viabilidad a escala |
| Nweye et al. (2023b) | HAPPO | CityLearn, 17 edif. heterog. | Flexibilidad | Primer HAPPO en CityLearn |
| Yao et al. (2023) | LSD-MADDPG | Comunidad PV+BESS+EV | Flex/Costo | ~15 % pico, ~18 % costo |
| Xie et al. (2023) | Attention MARL | Edificios DR | Flexibilidad | ~25 % vs MADDPG |
| Liu et al. (2022) | MADDPG | Edificios PV+BESS | CO₂/Costo | ~15 % CO₂, ~20 % costo |
| Gao et al. (2023) | MASAC | Multi-microgrid | Costo | Programación colaborativa |
| Hribar et al. (2025) | MADRL | Distritos energía positiva | CO₂/Autonomía | ~20 % |
| **Esta tesis** | **HAPPO/MATD3/MAAC** | **CityLearn v3, 14 edif. SEAI Iquitos** | **Flex+CO₂+Costo (3 ejes)** | **Comparación unificada (Cap. 5)** |

---

### Estado del capítulo
**Actualizado el 2026-12-05** (`factura_v22` retirada sin lanzarse; la próxima campaña se preparará sobre `iquitos_v6_trial24`) con **adecuaciones de HAPPO/MATD3/MAAC** al dominio eléctrico (§§2.2.4.1–2.2.4.4), capa CityLearn v3 propuesto (§2.2.5) con la recompensa implementada, **tupla Dec-POMDP ⟨𝓘, 𝒮, {𝒜ᵢ}, 𝒯, R, {𝒪ᵢ}, Ω, γ, H, b₀⟩ con el objetivo J** (§2.2.2 + Tabla 2.A, medida el 2026-12-05 con el código vigente sobre `iquitos_v6_trial15`; se volverá a medir sobre `iquitos_v6_trial24`) y axiomatización UC3M en §§2.2.6–2.2.9 (Meta-Dec-POMDP, operador holístico/Pareto/HPHI, ejes físicos, MARLlib-CTDE), con distinción explícita 7 ejes (sustento) vs 3 ejes ejecutados (§§2.2.10–2.2.11). Referencias resueltas en generadores Word sin marcadores pendientes.
