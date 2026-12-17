# Tupla Dec-POMDP de CityLearn v3: modelo universal e instancia de la campaña

<div align="justify">

> Generado por `tools/thesis/dec_pomdp_tuple.py` (SPEC-016 D-V6-102); no editar a mano. Dataset `data/campaigns/iquitos_v6_trial31`, split `train_2023`, sha256 del schema `e108a9595194…`, observaciones normalizadas, tarifa registrada y cotas de train (la ruta del entrenamiento).

</div>

## 1. Modelo universal

<div align="justify">

CityLearn v2 (Nweye et al., 2024) simula los edificios y su física, pero no define un juego multiagente: cada edificio es una caja de observaciones y acciones sin recompensa cooperativa ni estado del crítico. La capa v3 (`CityLearn/citylearn/dec_pomdp.py` y `citylearn/v3/`) añade ese juego para cualquier schema de CityLearn v2:

</div>

$$\mathcal{M}=\langle\mathcal{I},\mathcal{S},\{\mathcal{A}_i\},\mathcal{T},R,\{\mathcal{O}_i\},\Omega,\gamma,H,b_0\rangle$$

| Elemento | Definición universal (cualquier schema) | Código |
|---|---|---|
| \(\mathcal{I}\) | Un agente por edificio del schema | `CityLearnDecPOMDPEnv.possible_agents` |
| \(\mathcal{S}\) | Estado físico de CityLearn v2 y de la capa v3 (SOC, VE, 5R1C, factura, acumuladores del día) | simulador; el crítico recibe `state()` |
| \(\mathcal{A}_i\) | BESS, aire acondicionado y una acción por toma de VE del edificio, cada canal en una rejilla de 5 niveles | `v3/action_grid.py` |
| \(\mathcal{T}\) | Física horaria de v2 y v3 con exógenos leídos del dataset | `citylearn.py`, `v3/` |
| \(R\) | Recompensa multiobjetivo de tres ejes (flexibilidad, CO₂, costo) más penalidades; pago común `team_mean` | `v3/reward.py` |
| \(\mathcal{O}_i\) | Bloques: calendario, meteorología, edificio, señales exógenas, VE por clase, VE por toma, red pública, factura, deuda, crédito de CO₂ directo (D-V6-125), tiempo restante | `CityLearnDecPOMDPEnv.observation_names` |
| \(\Omega\) | Determinista: \(o_i\) es función del estado; sin predicciones en los splits | `uc3m/application/dataset/splits.py` |
| \(\gamma\) | Rejilla de la HPO | `configs/algorithms/native.yaml` |
| \(H\) | Un split anual horario; su fin es un límite de tiempo | `episode_time_steps` |
| \(b_0\) | `reset` del schema del split con su semilla | `make_citylearn_v3_env` |

<div align="justify">

Dimensiones universales: \(d_{o_i}=b_i+7c_i+4s_i+|G|+|F|+2+k\), con \(b_i\) los valores propios del edificio (21 normalizados, porque mes, tipo de día y hora pasan a seno y coseno, más el SOC del tanque de ACS donde lo hay, D-V6-108), \(c_i\) las clases de vehículo del edificio, \(s_i\) sus tomas (conectado, SOC, energía pendiente y horas a la salida de cada una, D-V6-111), \(|G|\) los campos de la red pública, \(|F|\) los de la factura, 2 la deuda del cargo por potencia y el tiempo restante del episodio (D-V6-112), y \(k=1\) el crédito pendiente del CO₂ directo cuando el término directo se aplica en el sitio (D-V6-125); \(d_{a_i}=2+n_i^{\mathrm{ch}}+h_i\), con \(h_i=1\) si el edificio tiene tanque de ACS; \(d_{s^{\mathrm c}}=\sum_i d_{o_i}+|E|\), con \(E\) los acumuladores solo del crítico.

</div>

## 2. Instancia para los agentes del sitio

<div align="justify">

\(N=14\), \(d_{o_i}\in\{62, 77, 85, 93\}\), \(\sum_i d_{o_i}=1103\), \(d_{a_i}\in\{6, 8, 10, 12\}\), \(\sum_i d_{a_i}=120\), \(d_{s^{\mathrm c}}=1106\) (más 3 valores solo del crítico: `critic_day_max_abs_power`, `critic_day_mean_abs_power`, `critic_day_step_fraction`). \(H=8760\) pasos, \(\gamma\in\{0.99, 0.999\}\).

</div>

| Agente | Nombre | Clases VE | Tomas | \(d_{o_i}\) | \(d_{a_i}\) | Bloques de \(o_i\) |
|---|---|---|---:|---:|---:|---|
| Building_0 | MUNICIPALIDAD DISTRITAL DE SAN JUAN BAUTISTA | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_1 | AEROPUERTO INTERNACIONAL | moto, mototaxi, pickup | 10 | 93 | 12 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 40, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_2 | HIPERMERCADOS TOTTUS ORIENTE SAC | moto, mototaxi, pickup | 8 | 85 | 10 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 32, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_3 | HOTEL PLAZA S.A. | moto, pickup | 4 | 62 | 6 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 14, vehiculos_por_toma 16, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_4 | UNAP-FACULTAD DE BIOLOGIA-AULAS | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_5 | PNP- ESCUELA TECNICA SUPERIOR-IQUITOS | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_6 | GOBIERNO REGIONAL DE LORETO - COER | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_7 | GOBIERNO REGIONAL DE LORETO | moto, mototaxi, pickup | 8 | 85 | 10 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 32, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_8 | SEGURO SOCIAL DE SALUD - ESSALUD | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_9 | UNAP-FACULTAD DE CIENCIAS AD..CONTABLES Y ECO | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_10 | AUTORIDAD PORTUARIA NACIONAL | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_11 | DREL- COLEGIO NACIONAL DE IQUITOS | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_12 | SIMA - IQUITOS S.R.LTDA | moto, mototaxi, pickup | 8 | 85 | 10 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 32, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |
| Building_13 | ASOCIACION CIVIL SELVA AMAZONICA | moto, mototaxi, pickup | 6 | 77 | 8 | calendario 6, meteorologia 4, senal_exogena 2, edificio 9, vehiculos_por_clase 21, vehiculos_por_toma 24, red_publica 4, factura 4, deuda_cargo_potencia 1, credito_co2_directo 1, tiempo_restante 1 |

<div align="justify">

Observaciones de Building_0 en orden (77, normalizadas en [0, 1]): `month_cos`, `month_sin`, `day_type_cos`, `day_type_sin`, `hour_cos`, `hour_sin`, `outdoor_dry_bulb_temperature`, `outdoor_relative_humidity`, `diffuse_solar_irradiance`, `direct_solar_irradiance`, `carbon_intensity`, `indoor_dry_bulb_temperature`, `average_unmet_cooling_setpoint_difference`, `indoor_relative_humidity`, `non_shiftable_load`, `solar_generation`, `electrical_storage_soc`, `net_electricity_consumption`, `electricity_pricing`, `indoor_dry_bulb_temperature_cooling_set_point`, `occupant_count`, `ev_moto_occupied_fraction`, `ev_moto_soc_mean`, `ev_moto_pending_kwh`, `ev_moto_next_departure_h`, `ev_moto_incoming_fraction`, `ev_moto_queue_count`, `ev_moto_queue_pending_kwh`, `ev_mototaxi_occupied_fraction`, `ev_mototaxi_soc_mean`, `ev_mototaxi_pending_kwh`, `ev_mototaxi_next_departure_h`, `ev_mototaxi_incoming_fraction`, `ev_mototaxi_queue_count`, `ev_mototaxi_queue_pending_kwh`, `ev_pickup_occupied_fraction`, `ev_pickup_soc_mean`, `ev_pickup_pending_kwh`, `ev_pickup_next_departure_h`, `ev_pickup_incoming_fraction`, `ev_pickup_queue_count`, `ev_pickup_queue_pending_kwh`, `ev_socket_Building_0_moto_unit_01_socket_1_connected`, `ev_socket_Building_0_moto_unit_01_socket_1_soc`, `ev_socket_Building_0_moto_unit_01_socket_1_pending_kwh`, `ev_socket_Building_0_moto_unit_01_socket_1_departure_h`, `ev_socket_Building_0_moto_unit_01_socket_2_connected`, `ev_socket_Building_0_moto_unit_01_socket_2_soc`, `ev_socket_Building_0_moto_unit_01_socket_2_pending_kwh`, `ev_socket_Building_0_moto_unit_01_socket_2_departure_h`, `ev_socket_Building_0_mototaxi_unit_01_socket_1_connected`, `ev_socket_Building_0_mototaxi_unit_01_socket_1_soc`, `ev_socket_Building_0_mototaxi_unit_01_socket_1_pending_kwh`, `ev_socket_Building_0_mototaxi_unit_01_socket_1_departure_h`, `ev_socket_Building_0_mototaxi_unit_01_socket_2_connected`, `ev_socket_Building_0_mototaxi_unit_01_socket_2_soc`, `ev_socket_Building_0_mototaxi_unit_01_socket_2_pending_kwh`, `ev_socket_Building_0_mototaxi_unit_01_socket_2_departure_h`, `ev_socket_Building_0_pickup_unit_01_socket_1_connected`, `ev_socket_Building_0_pickup_unit_01_socket_1_soc`, `ev_socket_Building_0_pickup_unit_01_socket_1_pending_kwh`, `ev_socket_Building_0_pickup_unit_01_socket_1_departure_h`, `ev_socket_Building_0_pickup_unit_01_socket_2_connected`, `ev_socket_Building_0_pickup_unit_01_socket_2_soc`, `ev_socket_Building_0_pickup_unit_01_socket_2_pending_kwh`, `ev_socket_Building_0_pickup_unit_01_socket_2_departure_h`, `grid_district_net_power`, `grid_day_max_abs_power`, `grid_day_mean_abs_power`, `grid_import_headroom`, `bill_month_block_peak_kw`, `bill_in_peak_block`, `bill_demand_usd_kw_month`, `bill_export_usd_kwh`, `bill_demand_charge_debt`, `ev_direct_co2_credit`, `episode_remaining_fraction`.

Acciones de Building_0: `electrical_storage`, `cooling_device`, `electric_vehicle_storage_Building_0_moto_unit_01_socket_1`, `electric_vehicle_storage_Building_0_moto_unit_01_socket_2`, `electric_vehicle_storage_Building_0_mototaxi_unit_01_socket_1`, `electric_vehicle_storage_Building_0_mototaxi_unit_01_socket_2`, `electric_vehicle_storage_Building_0_pickup_unit_01_socket_1`, `electric_vehicle_storage_Building_0_pickup_unit_01_socket_2`.

</div>

## 3. Recompensa y penalidades

<div align="justify">

Perfil `thesis_indicators_v9`, agregación `team_mean` (los 14 agentes reciben la media), cota de término 4, reparto del cargo por potencia c = 10.

</div>

| Escenario | Flexibilidad | CO₂ | Costo |
|---|---:|---:|---:|
| E1 | 0.6 | 0.15 | 0.25 |
| E2 | 0.25 | 0.6 | 0.15 |
| E3 | 0.15 | 0.25 | 0.6 |

| Término | Eje | KPI | Estado | Subpeso |
|---|---|---|---|---:|
| `daily_peak` | flex | `peak_average` | defined | 0.25 |
| `ramp` | flex | `ramping_average` | defined | 0.25 |
| `load_factor` | flex | `one_minus_load_factor_average` | defined | 0.25 |
| `dso_excess` | flex | `dso_excess` | defined | 0.25 |
| `carbon_net` | carbon | `carbon_emissions_total` | defined | 0.25 |
| `carbon_delta` | carbon | `carbon_emissions_delta` | defined | 0 |
| `carbon_ci_import` | carbon | `ci_weighted_consumption` | defined | 0.25 |
| `carbon_ev_direct` | carbon | `ev_co2_avoided_direct` | defined | 0.5 |
| `cost_net` | cost | `electricity_cost_total` | defined | 0.5 |
| `cost_delta` | cost | `electricity_cost_delta` | defined | 0 |
| `cost_peak_billing` | cost | `peak_billing` | defined | 0.5 |
| `cost_price_signal` | cost | `price_signal_deviation` | pending_owner | 0 |

<div align="justify">

Penalidades, fuera de los ejes ponderados:

</div>

| Penalidad | Peso |
|---|---:|
| ev_service_and_violation | 0.25 |
| bess_cycling | 0.1 |
| thermal_comfort | 0.25 |

## 4. Punto de conexión con la red pública

<div align="justify">

Límite de importación 2655.5 kW (suma de la máxima demanda facturada de 2023 de los 14 edificios, SPEC-016 D-V6-103). La exportación no tiene límite: el sitio forma parte de la distribuidora y exporta todo el excedente (SPEC-016 D-V6-135, propietario 2026-12-15). Sin control, el exceso medio sobre el límite de importación es 0.0 kW. El límite es una señal de la recompensa (`dso_excess`) y una observación (`grid_import_headroom`); no recorta nada: el excedente FV se guarda en el BESS, carga los VE y el resto se exporta completo a la red pública.

</div>
