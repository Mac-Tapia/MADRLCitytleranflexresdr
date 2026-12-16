# SPEC-017 — Universalidad: cualquier edificio, cualquier lugar y cualquier MADRL

**Estado:** `implemented` (2026-12-15; FR-017.1 a FR-017.6, criterios 1 a 5 y reglas P-017-1 a P-017-6 confirmadas por el propietario, D-017-1) · **Origen:** instrucción del propietario, 2026-11-07
**Ámbito:** `D:\MADRLCitytleranflexresdr` · **Exclusión:** `D:\madrl_lima`
**Estado conciliado:** [STATUS](../STATUS.md) · **Plan:** [implementacion_completa.md](../../docs/plans/implementacion_completa.md)

## Instrucción del propietario (2026-11-07)

> Todo lo que el propietario indique debe estar plasmado en el spec respectivo y en el código; nada lo inventa la implementación. Cada vez que se crea un dataset debe quedar operativo. La capa CityLearn v3 es universal: en ella se debe poder entrenar cualquier MADRL. El proyecto debe poder usarse en cualquier edificio y en cualquier lugar.

## Propósito

Que `iquitos_v6` sea una instancia de un proyecto general y no el proyecto mismo. Lo específico de un sitio (normas, tarifas, clima, inventario, horarios, flota) vive en la configuración del sitio. La capa v3 acepta cualquier backend MADRL que cumpla su contrato. Todo dataset construido pasa una puerta de operatividad antes de darse por creado.

## Hallazgos que motivan el spec

- **Constantes de Iquitos en el código:**
  - el bloque de potencia de 18:00 a 23:00 es una constante (`uc3m/application/dataset/construction.py`, `PEAK_HOURS`);
  - el mapa de tipos de vehículo es un diccionario en el código (`ev_sizing.TOKEN_CLASS`);
  - los nombres y docstrings de los módulos nuevos dicen `iquitos_v6`.
- **Backends cerrados:** los MADRL (hoy HAPPO, MATD3 y MAAC, SPEC-015 D-M3-26) entran por adaptadores escritos para cada uno (`CityLearn/scripts/citylearn_v3_training_common.py`). No hay un contrato declarado que un backend adicional a los tres de la tesis pueda cumplir.
- **Sin puerta de operatividad:** un dataset se acepta con sus puertas de datos (`dataset_acceptance.json`), sin comprobar que el entorno v3 lo carga y que los MADRL dan pasos con él.

## Requisitos funcionales

- **FR-017.1 — Configuración del sitio.** Todo valor específico del lugar se lee de una configuración de sitio versionada, no del código:
  - clima y elevación;
  - normas de climatización y de estacionamiento;
  - tarifas de energía y potencia, con su bloque horario;
  - factor de emisión;
  - inventario y horarios de los edificios;
  - flota, clases de vehículo y factores de penetración y de demanda.

  Iquitos es la primera configuración. Una prueba exige que los módulos de `uc3m/application/dataset/` no contengan constantes de sitio.
- **FR-017.2 — Cualquier edificio.** El constructor acepta de 1 a N edificios de cualquier tipo declarado en la configuración. Un tipo sin norma o sin horario se rechaza con su nombre, nunca se rellena.
  - **Enmienda por SPEC-016 D-V6-76 (propietario, 2026-12-05):** ningún edificio se clasifica por tipo. Cada edificio opera con su propio horario, inferido de sus facturas medidas, y con sus datos del inventario; un edificio sin facturas medidas o sin horario se rechaza con su nombre. El uso declarado en el inventario solo lo lee la capa de VE para los puntos de carga (PC) del piloto (SPEC-016 D-V6-85) y se reporta como descripción de la muestra (SPEC-019 D-19.3(c)); ninguna norma, horario ni política se elige por tipo.
- **FR-017.3 — Contrato universal de backend en v3.**
  - **Contrato:** la capa v3 (`CityLearn/citylearn/dec_pomdp.py`, `CityLearn/citylearn/v3/`) declara un contrato de backend MADRL, con espacios por agente, observación local y estado global, acciones continuas o discretas con máscara, recompensa por agente o de equipo, estado de entrenamiento y mapa acción → equipo.
  - **Sobre los backends actuales:** HAPPO, MATD3 y MAAC lo cumplen sin perder su capacidad nativa (SPEC-015 D-M3-5). La interfaz MARLlib (`marllib_env.py`) es una vía más de ese contrato.
  - **Backend nuevo:** se registra sin editar la capa, y una prueba lo demuestra con un backend mínimo de referencia.
- **FR-017.4 — Puerta de operatividad del dataset.** Cada construcción termina con una puerta que:
  - carga el dataset en el entorno v3;
  - da un episodio corto con cada backend registrado;
  - comprueba el cierre de energía, los espacios de acción y las máscaras.

  Si falla, el dataset no queda como creado (`dataset_verified=false`).
- **FR-017.5 — Trazabilidad de cada valor.**
  - **Origen obligatorio:** cada valor de configuración declara su origen: `measured`, `cited` (con fuente), `design_rule` (decisión del propietario, con su ID) o `assumption`.
  - **Origen `implementation_rule`:** distingue las reglas que puso la implementación, como las P-V6 de SPEC-016. Ninguna cuenta como decisión del propietario.
  - **Prueba:** rechaza un valor sin origen.
- **FR-017.6 — Entorno de entrenamiento universal, como CityLearn v2 (propietario, 2026-12-05).** «El entorno de entrenamiento MADRL debe ser versátil, universal para entrenar cualquier cantidad de MADRL y de edificios, como su original CityLearn v2; debe ser uno que se pueda usar en cualquier lugar y que cualquiera lo pueda usar.»
  - **Sin límites cerrados:** ningún número de edificios, de agentes, de algoritmos ni de escenarios queda fijo en la capa v3 ni en la capa de entrenamiento; la tesis compara HAPPO, MATD3 y MAAC en E1–E3 (SPEC-015 D-M3-26) como una configuración, no como un límite del entorno.
  - **Hallazgo 2026-12-05 (a):** `uc3m/application/training/layout.py` (`treatment_path`) rechaza todo algoritmo distinto de HAPPO, MATD3 y MAAC y todo escenario distinto de E1–E3. Debe aceptar los backends registrados en el contrato v3 (FR-017.3) y los escenarios declarados en la configuración de la campaña, sin dejar de rechazar nombres que no sean seguros como ruta. **Corregido el 2026-12-05:** acepta cualquier nombre que sea una etiqueta corta segura (`storage_label`); prueba `tests/fresh_training/test_short_layout.py`.
  - **Hallazgo 2026-12-05 (b):** `CityLearn/citylearn/v3/thermal.py` (`update_heating_demand`) no controla la calefacción porque Iquitos no la tiene. Un sitio frío del Perú (sierra y altiplano) la necesita: el modelo térmico debe tratar calefacción y refrigeración según lo que declare el edificio, y una prueba debe cubrir un sitio con calefacción. **Corregido el 2026-12-05:** `ISO13790Building.update_heating_demand` controla la calefacción en modo calefacción (hvac_mode 2 o 3) con un termostato en consigna + banda de confort, simétrico a la refrigeración, y el 5R1C recibe ese calor sensible; sin equipo de calefacción controlado (Iquitos) el comportamiento no cambia. Prueba `tests/unit/test_v3_heating.py`.
  - **Prueba de aceptación** (datos internos de la prueba, nunca un ejemplo publicado; el único caso aplicado es Iquitos con 14 edificios, SPEC-019 D-19.3): un sitio sintético con un número de edificios distinto de 14 y con calefacción, y un backend mínimo de referencia más allá de los tres de la tesis, dan un episodio en v3 sin editar la capa (une los criterios 1 y 2). **Cumplida el 2026-12-05:** `tests/fresh_training/test_v3_universal_site.py`, 3 edificios ISO 13790 con calefacción a 2 °C exteriores y el backend `REFERENCE_UNIVERSAL`.

## Reglas de la implementación (confirmadas o resueltas el 2026-12-15, D-017-1)

| ID | Regla | Dónde está |
|---|---|---|
| P-017-1 | Declaración de los backends incorporados: HAPPO y MATD3 con acciones continuas; MAAC con acciones discretas con máscara; los 3 con recompensa por agente y estado global (CTDE). Hasta SPEC-015 D-M3-26 (2026-12-03) se declaraba también MASAC, con acciones discretas con máscara y recompensa de equipo | `CityLearn/citylearn/v3/backend_contract.py` |
| P-017-2 | El bloque de punta de 18:00 a 23:00 está citado: la norma «Opciones Tarifarias y Condiciones de Aplicación de las Tarifas a Usuario Final» (Resolución Osinergmin N.º 206-2013-OS/CD), modificada por la Resolución N.º 116-2023-OS/CD (El Peruano, 3 de junio de 2023, numeral 4.9, b.1 y b.2, https://busquedas.elperuano.pe/dispositivo/NL/2183859-1), define las horas fuera de punta en base como «el periodo comprendido entre las 23:00 y las 8:00 horas de cada día de todos los meses del año» y en media de 8:00 a 18:00; la punta es el bloque restante, 18:00–23:00, todos los días. `configs/sites/iquitos.yaml` conserva `origin: assumption` porque entra en la huella de trial31 y en la campaña congelada; la declaración de despliegue `configs/sites/iquitos_despliegue.yaml` lo declara citado | `configs/sites/iquitos.yaml`, `configs/sites/iquitos_despliegue.yaml` |
| P-017-3 | La temperatura exterior de referencia de 28 °C del COP se fijó en `7a73c299` sin fuente registrada; queda como `implementation_rule` | `configs/dataset/building_operation.yaml` (`building_types.yaml` se eliminó con D-V6-76; D-V6-78 sustituye los 28 °C por 35 °C citados, AHRI 340/360 vía ASHRAE 90.1, `reference_outdoor_temperature_c`) |
| P-017-4 | La sensibilidad de ±30 % del capex y el umbral de 10 % de cambio material se fijaron en `7a73c299` sin fuente registrada; quedan como `implementation_rule` | `configs/dataset/der_economics.yaml` |
| P-017-5 | Equivalencias del vocabulario antiguo: `user_decision` es `design_rule`; `delegated_recommendation` (elegida bajo delegación del propietario) es `implementation_rule`; el `status: repository_example` es `assumption`, como ya lo registra el constructor | `uc3m/application/dataset/site.py` |
| P-017-6 | La altitud del modelo FV es la elevación medida del sitio (115.02 m) y no los 106 m que tenía `fix_solar_pvlib.py` sin fuente | `tools/dataset/fix_solar_pvlib.py` |

**Confirmadas por el propietario el 2026-11-08:** P-017-1 a P-017-6, tal como están implementadas.

**D-017-1 (propietario, 2026-12-15: «nada debe quedar abierto»).** Confirma P-017-1 (backends HAPPO y MATD3 continuos, MAAC discreto con máscara, los tres con recompensa por agente y estado global), P-017-4 (sensibilidad del capex ±30 % y cambio material desde el 10 %) y P-017-5 (equivalencias del vocabulario antiguo). P-017-2 pasa a citado (Resolución Osinergmin N.º 116-2023-OS/CD), P-017-3 quedó resuelto por SPEC-016 D-V6-78 (35 °C citados) y P-017-6 es la elevación medida del sitio. El criterio 1 se cierra con las pruebas de universalidad actuales, sin construir un dataset de otro sitio. Prueba de la declaración: `tests/deployment/test_iquitos_deployment.py`.

## Estado en el código (2026-11-07)

| Requisito | Estado |
|---|---|
| FR-017.1 Configuración de sitio | Implementado: `configs/sites/iquitos.yaml`, `uc3m/application/dataset/site.py`; ninguna copia del bloque horario ni mapa de vehículos queda en el código (`tests/fresh_training/test_site_config.py`) |
| FR-017.3 Contrato de backend | Implementado: `CityLearn/citylearn/v3/backend_contract.py` (registro, verificación del contrato y episodio de humo); un backend de referencia se registra y da un episodio sin editar la capa (`tests/fresh_training/test_v3_backend_contract.py`) |
| FR-017.4 Puerta de operatividad | Implementado: `operational_gate` en `backend_contract.py` carga el dataset en v3, verifica el contrato y da pasos con el adaptador nativo de cada backend registrado; el constructor (`tools/dataset/build_fresh_campaign_dataset.py`) la añade a sus puertas (`v3_operational`, registro en `audit/v3_operational_gate.json`) y `dataset_verified` depende de ella. Probado sobre `iquitos_v5`; falla cerrada con un dataset roto |
| FR-017.5 Trazabilidad | Implementado: `undeclared_values`, `unknown_origins` y `declared_origin` en `uc3m/application/dataset/site.py`; una prueba recorre cada número de `configs/dataset/*.yaml` y `configs/sites/*.yaml` y exige un origen propio, del padre o de una clave hermana `<clave>_origin`, dentro del vocabulario permitido. Se declararon los 4 valores que no lo tenían (P-017-3, P-017-4; el piloto EV inicial, de un edificio que salió del sitio en SPEC-016 D-V6-62, como decisión del propietario; la conversión kWh–MJ como definición SI) |
| FR-017.2 Cualquier edificio | Implementado en el constructor v6 (`tools/dataset/build_fresh_campaign_dataset.py`): los años (`campaign_years`) y el lugar (`location`) salen de `configs/sites/iquitos.yaml`; el conjunto de edificios sale del registro de operación del sitio, sin tipo de uso: cada edificio tiene su propio bloque de operación inferido de sus facturas (SPEC-016 D-V6-76), y un edificio con tipo, grupo o horario compartido, o sin bloque válido, se rechaza por su nombre; el índice horario cuenta los años bisiestos. Prueba: `tests/fresh_training/test_any_building.py`. Con `iquitos_v6_trial31` el constructor pasa 22/22 puertas |
| FR-017.6 Entorno universal | Implementado. Hallazgo (a) corregido el 2026-12-05 (`storage_label` en `uc3m/application/training/layout.py`, `tests/fresh_training/test_short_layout.py`). Hallazgo (b) corregido el 2026-12-05: calefacción por termostato en `CityLearn/citylearn/v3/thermal.py` (`update_heating_demand`), prueba `tests/unit/test_v3_heating.py`. Prueba de aceptación del 2026-12-05: `tests/fresh_training/test_v3_universal_site.py` (sitio sintético frío de 3 edificios con calefacción eléctrica y un backend de referencia registrado dan un episodio en v3 sin editar la capa) |
| Criterio 1 (sitio sintético) | Cerrado por decisión del propietario (2026-12-15, D-017-1): la universalidad se demuestra con datos sintéticos internos de las pruebas, sin red, en el entorno v3 (3 edificios fríos con calefacción y un backend de referencia, `tests/fresh_training/test_v3_universal_site.py`, FR-017.6) y en toda la cadena de despliegue (5 edificios con calefacción, dos puntos de conexión, plantilla, datos, partición y episodio v3 por equipo, `tests/deployment/test_universality.py`, SPEC-019 FR-019.3). El constructor, que descarga NASA POWER, los pliegos y el tipo de cambio, se prueba con Iquitos en cada construcción (22/22 puertas); no se construye un dataset de otro sitio (SPEC-019 D-19.3) |
| Auxiliares del constructor | `tools/dataset/fix_solar_pvlib.py` (FV con pvlib) lee del sitio el lugar, la zona horaria y los años, y cuenta los bisiestos con el calendario. `dimension_ev_chargers.py` (piloto VE del edificio retirado) se borró el 2026-12-06 (SPEC-016 D-V6-117): los cargadores salen de la capa de VE del constructor v6. La altitud de pvlib pasó de 106 m, sin fuente registrada, a la elevación medida del sitio (115.02 m); el efecto sobre la FV solo aparece al reconstruir el dataset (P-017-6) |

## Fuera de alcance

- Entrenar: el entrenamiento es el módulo 8.
- Crear configuraciones o ejemplos de otros sitios distintos de Iquitos. La generalidad se demuestra solo dentro de las pruebas automáticas, con datos internos; el único ejemplo aplicado es Iquitos con sus 14 edificios (propietario, 2026-12-05, SPEC-019 D-19.3).

## Criterios de aceptación

1. Un sitio sintético de prueba, con otro clima y otro número de edificios, da un episodio en v3 y pasa la cadena de despliegue sin tocar el código; el constructor se prueba con Iquitos en cada construcción (reformulado por el propietario el 2026-12-15, D-017-1).
2. Un backend mínimo de referencia se registra y da un episodio en v3 sin editar la capa.
3. Ninguna constante de sitio queda en `uc3m/application/dataset/`.
4. Cada construcción de `iquitos_v6` termina con la puerta FR-017.4 en verde.
5. Puerta `-Scope Repository` y CI en verde.
