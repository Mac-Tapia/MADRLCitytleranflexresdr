# Guía de puesta en funcionamiento y réplica del método en el Perú

<div align="justify">

> SPEC-019, FR-019.5 (D-19.4), con D-19.1, D-19.2, D-19.5, D-19.6 y FR-019.1 a FR-019.11. Documento operativo, no un resultado: el único caso aplicado de la tesis es Iquitos con sus 14 edificios (D-19.3). Nada de esta guía afirma una habilitación legal, un protocolo acordado con los operadores ni un desempeño en campo.

</div>

## 0. Qué cubre y qué no

| Cubre | Queda fuera (SPEC-019, «Fuera de alcance») |
|---|---|
| Configurar otro sitio del Perú con la plantilla y comprobar sus datos antes de construir | Controlador de campo con medidores reales, comunicaciones industriales y certificación eléctrica |
| Dividir una concesión en equipos MADRL por punto de conexión y planificar su cómputo | Construir, entrenar o publicar otro sitio dentro de la tesis |
| Usar la política congelada con su capa de seguridad y la coordinación con la red | Constitución y habilitación de una concesionaria nueva (D-19.5d) |
| Monitoreo de KPI y comisionamiento por etapas | Protocolo de comunicación con la distribuidora y el COES (OpenADR, IEEE 2030.5, IEC 61850 u otro) |

<div align="justify">

La cadena es la misma para cualquier sitio; solo cambian la configuración del sitio y sus datos (D-19.1, SPEC-017 FR-017.1).

</div>

## 1. Configuración del sitio (FR-019.1, FR-019.7, D-19.1)

<div align="justify">

1. Copiar `configs/sites/_plantilla_peru.yaml` a `configs/sites/<sitio>.yaml`.
2. Sustituir cada `A_COMPLETAR` por el valor del sitio, con `origin` (`measured`, `cited`, `design_rule`, `assumption`, `assumption_pending_user_verification` o `implementation_rule`) y `source` con enlace o ruta del repositorio. Borrar la línea `to_provide`.
3. Comprobar: `python tools/deployment/validate_site_config.py configs/sites/<sitio>.yaml`. Sale con 0 solo si no queda ningún marcador, cada valor tiene su origen y cada valor citado o medido tiene una fuente comprobable. Cada falta se imprime con el campo y lo que le falta (`uc3m/application/deployment/site_template.py`).

Campos y su equivalente en Iquitos. Para Iquitos solo se citan valores que ya están en el repositorio con su fuente:

</div>

| Campo de la plantilla | Qué declara | Iquitos (fuente en el repositorio) |
|---|---|---|
| `location` | Latitud, longitud, zona IANA | −3,7491; −73,2538; `America/Lima` (`configs/sites/iquitos.yaml`, punto NASA POWER) |
| `time_zone` | Desfase UTC | UTC−5 sin horario de verano (`configs/sites/iquitos.yaml`; la plantilla lo cita de la base IANA) |
| `elevation_m` | Altitud | 115,02 m, medida (`configs/sites/iquitos.yaml`) |
| `campaign_years` | Años de los splits | 2023, 2024, 2025 (`configs/sites/iquitos.yaml`) |
| `peak_block` | Bloque de punta | 18:00–23:00, supuesto declarado (P-017-2, `configs/sites/iquitos.yaml`) |
| `electrical_system` | SEIN o aislado y su operador | Aislado («SA», «NO COES» en el Anuario del MINEM 2023 y 2024, Anexos 7 y 9; `configs/dataset/grid_emissions.yaml`). Operador: el coordinador del sistema aislado, que el MINEM puede encargar al COES (D-19.6g) |
| `grid_emission_factor` | Intensidad de carbono de la red | Combustible medido sobre producción de las centrales del sistema (`configs/dataset/grid_emissions.yaml`, SPEC-016 D-V6-106) |
| `distribution_company` | Distribuidora | Electro Oriente (`data/tariffs/osinergmin/busbar_electro_oriente.csv`; Osinergmin, Informe N.º 216-2026-GRT) |
| `tariff_sheet` | Pliego de Osinergmin por edificio y mes | `data/tariffs/osinergmin/bill_tariffs.csv` y `data/tariffs/osinergmin/pliegos/` |
| `export_price` | Precio en barra efectivo (componente de generación) | Electro Oriente MT, hoja PBA mensual en vigor (`tools/dataset/export_tariff_periods.yaml`, SPEC-016 D-V6-69 y D-V6-121). Supuesto de diseño sin base legal vigente (D-19.6h) |
| `climate` | Serie horaria y estación | NASA POWER con corrección de la estación NOAA 84377099999 (`configs/dataset/weather_station_correction.yaml`) |
| `bioclimatic_zone` | Zona EM.110 y límites de envolvente | Maynas, zona 9 tropical húmedo (EM.110, Anexo 1A), límites en `tools/dataset/thermal_envelope_bounds.yaml` (SPEC-016 D-V6-65) |
| `holidays` | Feriados nacionales y regionales | Nacionales: `configs/dataset/peru_holidays.yaml` (DL 713, art. 6). Regionales: no modelados (declarado en ese archivo) |
| `grid_connection` | Puntos de conexión, distribuidora, sistema y límites | Un punto. Importación 2 655,5 kW = suma de la máxima demanda facturada de 2023 (SPEC-016 D-V6-103, `uc3m/application/dataset/grid_connection.py`). Sin límite de exportación (SPEC-016 D-V6-135) |
| `building_connection_points` | Punto de cada edificio | Los 14 edificios en el punto `iquitos_district`, el mismo equipo que entrena la campaña; las facturas no traen número de suministro (D-19.7, FR-019.10) |
| `building_data` | Inventario y facturas | `CityLearn/data/buildingcsv/building.csv` y `Building_<k>.csv` |

<div align="justify">

`configs/sites/iquitos.yaml` es anterior a la plantilla (SPEC-017) y no se modifica: entra en la huella de construcción de `iquitos_v6_trial31` y en la campaña congelada `factura_v30`. La declaración de despliegue `configs/sites/iquitos_despliegue.yaml` lo extiende (`extends`) con todos los campos de la tabla anterior, cada uno con su fuente; la distribuidora es Electro Oriente S.A.A. (propietario, 2026-12-15) y el límite de importación es el que calcula `uc3m/application/dataset/grid_connection.py` sobre trial31. `python tools/deployment/validate_site_config.py configs/sites/iquitos_despliegue.yaml` la da por válida (SPEC-019 D-19.7; prueba: `tests/deployment/test_iquitos_deployment.py`). El constructor del dataset no lee ese archivo.

</div>

## 2. Datos mínimos de cada edificio (FR-019.2, D-19.2)

<div align="justify">

Antes de construir el dataset:

</div>

```
python tools/deployment/check_building_data.py <carpeta con building.csv y <ID>.csv>
python tools/deployment/check_building_data.py --site configs/sites/<sitio>.yaml
```

| Dato | Dónde | Regla |
|---|---|---|
| Facturas mensuales medidas | `<ID>.csv` | Al menos un mes con energía en punta y fuera de punta; un edificio sin facturas se rechaza |
| Máxima demanda | columna de máxima demanda o factor de carga | Si solo hay factor de carga, la máxima demanda es E / (FC × horas del mes), como SPEC-016 D-V6-103; un factor fuera de (0, 1] no la da |
| Área techada | `Area_Techada_m2` | > 0 m² |
| Área de estacionamiento | `Area_Estacionamiento_m2` | ≥ 0 m² (0 se declara, no se deja vacío) |
| Climatización | `Sistemas_Refrigeracion_Grandes`, `Cant_Est_Unidades_Autonomas_Split` | Declarados (`None` si no hay sistemas grandes; un entero ≥ 0 de unidades split) |

<div align="justify">

Cada mensaje nombra el edificio y el dato (`uc3m/application/deployment/data_checklist.py`). No se pide horario ni tipo de edificio: el horario se infiere de las facturas (SPEC-016 D-V6-76) y un horario declarado por la entidad lo sustituye. El lector del constructor convierte un área vacía en 0 sin aviso, por eso esta comprobación va antes. Construir solo cuando la orden sale con 0. Con las entradas de Iquitos, la lista da 14 edificios, 0 errores y 0 avisos.

</div>

## 3. Concesión con muchos edificios: equipos por punto de conexión (FR-019.10, FR-019.11, D-19.6)

<div align="justify">

**Partición.** La concesión se divide por punto de conexión a la red de distribución (subestación de distribución o alimentador). Cada punto tiene su equipo MADRL CTDE, con un agente por edificio y su propio crítico de distrito. Para armar los schemas por equipo a partir de un schema ya construido, sin reconstruir el dataset:

</div>

```
python tools/deployment/partition_schema.py <schema.json> --out <carpeta fuera de data/ y outputs/> --site configs/sites/<sitio>.yaml
```

<div align="justify">

Cada schema de equipo conserva la configuración de simulación, sus edificios y los vehículos que llegan a ellos, y lee los CSV de la carpeta original. Sin asignación declarada, todos los edificios quedan en un punto pendiente. Con `--site configs/sites/iquitos_despliegue.yaml`, Iquitos sale con su asignación declarada: 1 equipo de 14 agentes y 363 vehículos, el mismo que entrena la campaña. Un vehículo pertenece al punto del edificio cuya tabla de llegadas lo nombra, y uno que llega a dos puntos se rechaza (P-19-5). Un edificio nuevo reentrena solo el equipo de su punto (`uc3m/application/deployment/partition.py`).

**Cómputo.** El tamaño máximo de un equipo y el costo de la concesión salen del costo por agente medido en el piloto H100, nunca de un número fijo:

</div>

```
python tools/deployment/compute_plan.py --records <carpeta de intentos del piloto> --team P1=14 --episodes <N> \
    --memory-budget-gib <memoria del dispositivo> --memory-budget-source "<fuente>"
```

<div align="justify">

Lee `train_wall_clock_s`, `ram_peak_gib`, `cuda_peak` y `completed_episodes` de cada `learning_evidence.json` (SPEC-015 D-M3-50). Horas del equipo = segundos por agente y episodio × agentes × episodios; memoria = memoria por agente × agentes; equipo máximo = presupuesto de memoria / memoria por agente; costo de la concesión = suma de sus equipos. El escalado lineal por agente es la regla P-19-4, confirmada por el propietario. Sin registros, la orden falla y lo dice (`uc3m/application/deployment/compute_plan.py`). El plan de Iquitos está en `docs/audits/plan_computo_concesion_iquitos.json`: 9 registros del piloto H100 de `factura_v26` con su sha256, 1 806 episodios por algoritmo y 94,97 GiB de la H100 de Colab dan, para el equipo de 14 agentes, MAAC 217,9 h, HAPPO 385,7 h y MATD3 621,4 h, y el equipo cabe en una H100 con los tres. Con el piloto de `factura_v30` se recalcula con la misma orden.

</div>

## 4. Política congelada e inferencia por edificio (D-19.4a)

<div align="justify">

1. La política es la que eligió la selección en validación: `model_selection.json` de la campaña (`uc3m/application/evaluation/model_selection.py`). `winner` siempre nombra un algoritmo; `superiority_claim` dice si hay superioridad estadística o si es «seleccionado para despliegue, sin superioridad estadística» (D-19.6c).
2. Se congela el actor de cada edificio de su punto de checkpoint. En operación corre solo el actor: inferencia descentralizada, un actor por edificio con su propia observación. El crítico de distrito no se usa en campo.
3. Antes de cada acción, la observación se normaliza con las cotas de entrenamiento del dataset (`normalizer.json` de la campaña), las mismas que vio el actor.

</div>

## 5. Datos de cada paso y su origen en campo (D-19.4b)

<div align="justify">

La observación de cada edificio sigue el orden de `CityLearnDecPOMDPEnv.observation_names`. La lista completa por edificio y su dimensión está en `docs/architecture/tupla_dec_pomdp.md` (generado). Origen en campo de cada bloque:

</div>

| Bloque | Observaciones | Origen en campo |
|---|---|---|
| Calendario | `month_cos`, `month_sin`, `day_type_cos`, `day_type_sin`, `hour_cos`, `hour_sin` | Reloj del controlador en hora local (zona del sitio) y calendario de feriados del sitio |
| Meteorología | `outdoor_dry_bulb_temperature`, `outdoor_relative_humidity`, `diffuse_solar_irradiance`, `direct_solar_irradiance` | Estación meteorológica del sitio (o servicio con la misma definición de la serie de entrenamiento) |
| Señal exógena | `carbon_intensity`, `electricity_pricing` | Intensidad de la red del archivo del sitio; precio de energía del pliego vigente del edificio |
| Edificio | `indoor_dry_bulb_temperature`, `average_unmet_cooling_setpoint_difference`, `indoor_relative_humidity`, `non_shiftable_load`, `solar_generation`, `electrical_storage_soc`, `net_electricity_consumption`, `indoor_dry_bulb_temperature_cooling_set_point`, `occupant_count` | Sensores de temperatura y humedad de la zona climatizada; medidor de la carga no desplazable; inversor FV; sistema de gestión del BESS (SOC); medidor del suministro (neto); consigna del termostato; ocupación del horario del edificio |
| VE por clase | `ev_<clase>_occupied_fraction`, `_soc_mean`, `_pending_kwh`, `_next_departure_h`, `_incoming_fraction`, `_queue_count`, `_queue_pending_kwh` | Sistema de gestión de los cargadores (sesiones activas, SOC informado por el vehículo, energía pedida y hora de salida declarada) y cola de llegadas |
| VE por toma | `ev_socket_<toma>_connected`, `_soc`, `_pending_kwh`, `_departure_h` | Cada cargador (estado de conexión y sesión) |
| Red pública | `grid_district_net_power`, `grid_day_max_abs_power`, `grid_day_mean_abs_power`, `grid_import_headroom` | Un medidor en el punto de conexión; máximos y medias del día acumulados por el controlador del punto; holgura = límite de importación del punto − potencia neta |
| Factura | `bill_month_block_peak_kw`, `bill_in_peak_block`, `bill_demand_usd_kw_month`, `bill_export_usd_kwh` | Máxima demanda del mes en el bloque de punta del medidor del edificio; bloque de punta del sitio; cargo de potencia del pliego; precio en barra de exportación del sitio |
| Deuda y crédito | `bill_demand_charge_debt`, `ev_direct_co2_credit` | Calculados por el controlador con la misma fórmula del entrenamiento (`CityLearn/citylearn/v3/reward.py`) a partir del medidor del edificio y de los viajes servidos |
| Tiempo | `episode_remaining_fraction` | Fracción restante del año calendario, igual que en el entrenamiento: (T − 1 − t)/(T − 1), con t las horas transcurridas desde el 1 de enero a las 00:00 hora local (UTC−5) y T las horas del año (8 760, u 8 784 en un año bisiesto), según `citylearn/dec_pomdp.py` (SPEC-016 D-V6-112); se calcula del reloj del controlador |

<div align="justify">

Si un dato falta, no es finito o sale del rango del normalizador, la capa de seguridad pasa el edificio al RBC (sección 6).

</div>

## 6. Capa de seguridad y coordinación con la red (D-19.4c, D-19.6f-g, FR-019.4, FR-019.8, FR-019.9)

<div align="justify">

Por edificio (`uc3m/application/deployment/safety_layer.py`, `guard_building`): cada acción se recorta a los límites físicos del equipo; el edificio vuelve a la acción de su RBC si falta un dato, si una observación sale del rango del normalizador (sin tolerancia salvo `range_tolerance` declarada, P-19-3), si se viola el confort o el servicio de VE (compuerta de servicio de SPEC-015 D-M3-23), si una señal de servicio es desconocida o si la acción no es finita o no tiene el tamaño esperado.

Por punto de conexión (`uc3m/application/deployment/grid_coordination.py`): se aplica el más estricto entre los límites contratados del punto (FR-019.7) y la envolvente vigente de la distribuidora; si la condición del sistema que envía el operador (COES en el SEIN o el coordinador del sistema aislado) no es `normal`, falta o está vencida, todo el punto pasa al RBC acordado con los operadores (P-19-2). Si la suma de los edificios excede el límite, `project_point` reduce hacia el reposo los términos controlables que lo causan, en proporción a cada edificio (P-19-1), y reporta a la distribuidora el residuo que la flexibilidad no absorbe. La capa nunca inventa una respuesta a una emergencia.

</div>

## 7. Monitoreo de KPI (D-19.4d)

<div align="justify">

Se comparan cada día y cada mes los KPI de los tres ejes contra la referencia sin control calculada con los mismos datos medidos:

- Flexibilidad: pico diario, rampa, factor de carga y exceso sobre el límite de importación del punto.
- CO₂: emisiones netas con la intensidad de la red del sitio y CO₂ directo evitado por los km de viaje servidos (SPEC-016 D-V6-97).
- Costo: factura con el pliego vigente, incluido el cargo por potencia en el bloque de punta, y la exportación al precio en barra.

Además se registra la proporción de pasos en RBC por motivo, el residuo reportado a la distribuidora y las violaciones de confort y de servicio de VE. Una degradación sostenida frente a la referencia devuelve el punto a la etapa anterior del comisionamiento.

</div>

## 8. Comisionamiento por etapas (D-19.4e)

| Etapa | Qué hace la política | Procedimiento | Criterio para avanzar |
|---|---|---|---|
| 1. Sombra | Calcula acciones, no actúa; operan el RBC y la operación actual | Comprobar el origen en campo de cada observación (sección 5), registrar las acciones propuestas, los motivos de la capa de seguridad y los KPI que habría dado | Todas las observaciones presentes y dentro del rango; proporción de pasos en RBC y diferencias con la referencia revisadas por el operador |
| 2. Operación con supervisión | Actúa con la capa de seguridad y la coordinación de red; un operador puede volver al RBC en cualquier momento | Ventanas de operación acordadas con la distribuidora; revisión diaria de KPI, confort, servicio de VE y residuo reportado | Sin violaciones de confort ni de servicio atribuibles a la política; KPI no peores que la referencia en el periodo acordado |
| 3. Operación | Actúa de forma continua, con monitoreo | Monitoreo de KPI (sección 7) y reentrenamiento del equipo del punto cuando cambian sus edificios | Regresa a la etapa 2 ante degradación sostenida o cambio del sitio |

<div align="justify">

Umbrales de cada criterio (SPEC-019 D-19.7): para avanzar, el 100 % de las observaciones presentes y dentro del rango del normalizador (o de la `range_tolerance` que declare el sitio, P-19-3), 0 violaciones de confort o de servicio de VE atribuibles a la política y los KPI de los tres ejes no peores que la referencia sin control, durante al menos un mes de facturación completo por etapa, la unidad en que se mide el costo. El operador del sitio puede exigir más, nunca menos.

</div>

## 9. Pruebas que respaldan la guía

| Requisito | Prueba |
|---|---|
| FR-019.1, FR-019.7 | `tests/deployment/test_site_template.py` |
| FR-019.2 | `tests/deployment/test_data_checklist.py` |
| FR-019.3 | `tests/deployment/test_universality.py` (sitio sintético frío de 5 edificios, calefacción, dos puntos de conexión y un backend de referencia) |
| FR-019.4, FR-019.8, FR-019.9 | `tests/unit/test_deployment_safety_and_grid.py` |
| FR-019.10 | `tests/deployment/test_partition.py` |
| FR-019.11 | `tests/deployment/test_compute_plan.py` |
