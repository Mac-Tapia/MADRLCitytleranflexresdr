# CityLearn v3 MADRL para comunidades inteligentes

<div align="justify">

Proyecto de coordinación de flexibilidad energética, emisiones de CO2 y costo energético en 14 edificios de Iquitos mediante HAPPO, MATD3 y MAAC. Un cuarto algoritmo se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26, con su auditoría bibliográfica fechada en `docs/audits/`) y queda como trabajo futuro.

CityLearn aporta el simulador base y el fork incorpora la capa experimental v3; no son dos instalaciones separadas. El núcleo propio mantiene un monolito modular con dominio, casos de uso, puertos, adaptadores y una CLI nativa. Colab es cliente de esa CLI.

</div>

## Estado vigente

<div align="justify">

La implementación y sus verificaciones actuales se registran en las especificaciones ([estado](specs/STATUS.md)) y en la [trazabilidad de decisiones](governance/decision_traceability.yaml); los informes de remediación de 2026-11 se retiraron del árbol el 2026-12-06 y siguen en el historial de Git.

Corte documental: 2026-12-24. **Campaña vigente:** `factura_v31` (`fresh_iquitos_20261217_factura_v31`, alias `iquitos_factura_v31`, SPEC-018 D-18.33) sobre `data/campaigns/iquitos_v6_trial31` (hash `47430227…`, 22/22 puertas), preparada el 2026-12-17 con sus cinco etapas autorizadas y **en entrenamiento** en Colab H100 desde el 2026-12-17/18. El 2026-12-22 a las 06:35 (hora de Perú), Drive guardaba 120 intentos terminados (9 del piloto, 72 del cribado, 25 de la HPO de MAAC y 14 de la de HAPPO) y 16 en curso; cada intento cortado se reanuda desde su último episodio verificado (SPEC-018 D-18.35 a D-18.37). Desde la sesión siguiente el planificador da prioridad a la cadena con más trabajo pendiente (MATD3, unos 2 pasos/s por intento), con un mínimo de 3 intentos por cadena, y guarda 12 GiB de reserva de disco (D-18.39). El 2026-12-23 la restauración rechazó los 11 intentos terminados de `confirm` de MAAC en E1 por el orden de sus opciones fijas; la comprobación las acepta ahora en cualquier orden con los mismos valores (D-18.40) y las copias de Drive siguen intactas. El 2026-12-24 el disco de Colab tenía 172 de 236 GB ocupados con 164 intentos terminados y limitaba los intentos simultáneos: desde la sesión siguiente cada intento terminado se restaura sin su traza, sus modelos por episodio ni su caché, que quedan solo en Drive, verificados byte a byte (D-18.41). El 2026-12-26, en una sesión nueva, MAAC pidió turno cuando HAPPO y MATD3 ya habían reservado casi toda la RAM y sus cinco intentos cortados quedaron en cola: desde la sesión siguiente el planificador guarda a cada cadena el sitio de sus 3 intentos mínimos aunque pida turno más tarde (D-18.42). Es `factura_v30` con tres correcciones: el entorno mantiene el confort y la carga de salida de los VE bajo cualquier política (SPEC-016 D-V6-140), la promoción a la HPO no detiene una cadena con candidatos válidos (SPEC-015 D-M3-73) y HAPPO hace 40 iteraciones PPO por año (D-M3-74). `factura_v30` se lanzó el 2026-12-16 y sus cadenas de HAPPO y MAAC se detuvieron el 2026-12-17 al entrar en la HPO, porque los 48 intentos evaluados del cribado daban peor servicio que no controlar; queda como evidencia. **No existe ningún resultado vigente.**

Historial: `factura_v30` (`fresh_iquitos_20261215_factura_v30`, alias `iquitos_factura_v30`, [SPEC-018](specs/018-campana-factura-v22/spec.md) D-18.30, cadenas independientes D-18.29, confirmación desde cero SPEC-015 D-M3-71) sobre el dataset `iquitos_v6_trial31` (hash `47430227…`, 22/22 puertas; SPEC-016 D-V6-133..138; trial30 arrancaba los BESS bajo su mínimo y queda como evidencia sin usar, D-V6-138), con el perfil de recompensa `thesis_indicators_v9` y las cinco etapas autorizadas; lanzada en Colab H100 el 2026-12-16 desde el ZIP `iquitos_factura_v30_e7165fb7_colab_modular_overlay.zip` (rama `fix/v30-shared-pool-fair-share`: `42f43589` más el reparto justo del planificador compartido, SPEC-018 D-18.32, por enmienda de fuente con el mismo ID de campaña), detenida en la promoción a la HPO el 2026-12-17. `factura_v28` sobre `iquitos_v6_trial29` queda como evidencia retirada. El piloto de `factura_v26` (2026-12-07) no superó la compuerta: MAAC y MATD3 aprendían en las 3 semillas y HAPPO en 1; `factura_v27` decide la compuerta por la tendencia (SPEC-015 D-M3-55), evalúa el piloto en paralelo (D-M3-54) y, tras el análisis de los resultados del piloto de `factura_v26` (2026-12-08), entrena 6 episodios de piloto con los tres algoritmos (D-M3-59), registra en la traza la hora recién simulada (D-M3-57), guarda el desglose y los KPI de la evaluación del piloto (D-M3-58), corrige el KPI de salida de VE (D-V6-126) y registra antes de la confirmación si alguna configuración congelada supera a la referencia sin control (D-M3-60); esa regla y la compuerta del piloto son informativas y ninguna detiene la campaña (SPEC-015 D-M3-67 y D-M3-68). `factura_v24` se detuvo en su piloto el 2026-12-06: HAPPO y MAAC cerraron sus 6 intentos y MATD3 avanzaba a ~0,7 pasos/s por intento; `factura_v26` repite el piloto con MATD3 corregido: la misma cuenta copiando menos (SPEC-015 D-M3-52) y una ronda de actualización cada 25 pasos, las mismas rondas por intento que MAAC (D-M3-53). `factura_v25` se retiró sin lanzarse. `factura_v23` (dataset `iquitos_v6_trial24`) se retiró sin lanzarse el 2026-12-06 tras la auditoría del 2026-12-05 (SPEC-016 D-V6-104 a D-V6-114); `factura_v22` y `factura_v21` también se retiraron sin lanzarse. **No se acredita todavía un modelo ganador ni operación física.** Los resultados históricos retirados no son evidencia de la campaña nueva.

El propietario decidió conservar el contrato **v1** y documentar sus diferencias con el PT. La fuente metodológica vigente es el [registro de contrato v1](docs/decisions/contrato_v1_pt.md), junto con la configuración ejecutable. Las medidas del adaptador, los controles activos y las variantes de acciones por backend deben declararse: no hay equivalencia automática de capacidad entre los métodos.

- [Plan integrado y criterios de cierre](docs/plans/remediacion_integrada.md).
- [Estado de las especificaciones](specs/STATUS.md): distinguir antecedentes de evidencia nueva, y contratos de aceptación nativa/científica.

La lectura mecánica del árbol no equivale a revisión semántica de cada archivo. Las pruebas focales y sus JUnit se conservan por tarea; no sustituyen una suite integral estable, el ensayo real de Colab ni las etapas experimentales pendientes.

</div>

## Contrato experimental

<div align="justify">

La campaña se declara en [iquitos.yaml](configs/experiments/iquitos.yaml): `factura_v31` sobre `data/campaigns/iquitos_v6_trial31` (14 edificios y 14 agentes, `Building_0..13`; SPEC-016 D-V6-62 y D-V6-109; 22/22 puertas, hash `47430227…`). Antes, `factura_v27` sobre `iquitos_v6_trial29` (21/21 puertas, hash `70fb7806…`). Novedades de trial27 respecto de trial24 (SPEC-016, auditoría del 2026-12-05):

- **BESS:** se dimensiona por el balance de energía del bloque de punta (D-V6-104) y se simula con las curvas de la ficha del catálogo, no con las curvas genéricas de CityLearn (D-V6-114, `CityLearn/citylearn/v3/battery.py`).
- **Pico horario:** nunca supera la máxima demanda facturada (D-V6-105, Osinergmin Res. 206-2013-OS/CD).
- **CO₂ de la red:** el medido del sistema aislado de Iquitos con el combustible y la producción del MINEM (D-V6-106).
- **Tipo de cambio:** el mensual del BCRP, serie PN01210PM (D-V6-107).
- **ACS:** Building_3 y Building_8 tienen tanque de agua caliente con acción (D-V6-108).
- **Observaciones:** cotas de la factura congeladas en train (D-V6-110), 4 valores por toma de VE (D-V6-111) y el tiempo restante del episodio (D-V6-112).

</div>

### Precios, costos y emisiones del dataset (SPEC-016 D-V6-121 a D-V6-123, 2026-12-06)

<div align="justify">

Cada dato de construcción del dataset queda en `audit/provenance.json` con su valor, origen (medido, citado, supuesto o regla de diseño), fuente y motivo. La tesis lo reproduce completo en el cuadro de parámetros de [cap3.md §3.4](docs/chapters/cap3.md). Los tres datos revisados el 2026-12-06 son estos:

- **Precio de exportación = precio en barra efectivo de Iquitos (D-V6-121).**
  - *Base legal.* Iquitos es un sistema aislado. Su precio en barra es el costo medio eficiente de generación y transmisión (Ley 28832 art. 30; RLCE art. 130).
  - *Compensación.* El Sistema Típico E de Iquitos se abastece con Residual N.º 6. El Mecanismo de Compensación para Sistemas Aislados (DS 069-2006-EM; Res. 167-2007-OS/CD; RM 071-2026-MEM/DM) lo baja al precio efectivo. Osinergmin, Informe N.º 216-2026-GRT, sec. 6, pp. 74–85: Electro Oriente MT pasa de 77,73 ctm S/kWh antes de la compensación a 33,35 ctm S/kWh.
  - *Serie horaria.* Cada hora toma el precio efectivo punta o fuera de punta de la hoja mensual PBA en vigor ([busbar_electro_oriente.csv](data/tariffs/osinergmin/busbar_electro_oriente.csv)), convertido con el tipo de cambio BCRP del mes. No hay valor fijo de respaldo. El crédito nunca supera el precio de energía de compra del edificio en esa hora (D-V6-121(e), regla de D-V6-69): en 2023 varias hojas ponen el precio efectivo, hasta 40,83 ctm S/kWh, sobre el cargo de energía, y sin el tope el LP compraba y revendía energía de la red sin límite. Las horas topadas por edificio quedan en `audit/export_tariff.json`. Medias: 36,23 (2023), 29,03 (2024) y 32,76 (2025) ctm S/kWh.
  - *Un solo precio.* Desde SPEC-016 D-V6-131 el BESS nunca exporta y de día la descarga de las camionetas es solo V2B; con D-V6-133 (2026-12-15) la camioneta puede exportar por V2G solo en el bloque punta 18-23 h, sin bajar de la energía de su próximo viaje. Ese precio paga el excedente FV y esa descarga en punta. El LP de dimensionamiento de FV y BESS acredita la misma serie.
  - *Eje de costo.* `cost_net`, `cost_refs` y `cost_delta` liquidan la importación a la tarifa de compra y la exportación a este precio. Los pesos por eje no cambian: el peso del costo es 0,25, 0,15 y 0,60 en E1, E2 y E3 ([objective_policies.yaml](configs/objective_policies.yaml)).
  - Configuración: [export_tariff_periods.yaml](tools/dataset/export_tariff_periods.yaml).
- **Inversión FV = central de Iquitos (D-V6-122).**
  - 0,7025 USD/Wp con IGV: presupuesto de la Central Solar Planta Fotovoltaica Milagros, 16 861 120,18 USD para 24 MWdc. Fuente: MINEM, Informe N.º 004-2024-MINEM/DGE-DCE, anexo de la [RD N.º 0001-2024-MINEM/DGE](https://cdn.www.gob.pe/uploads/document/file/5727754/5086144-rd-0001-2024-minem-dge.pdf), sec. 3.6.
  - Es una cota inferior para FV en techo. La sensibilidad de ±30 % cubre 0,49–0,91 USD/Wp.
  - Contraste: la central Rubí costó 0,92 USD/Wp (Osinergmin, *La industria de la electricidad en el Perú*, 2019, pp. 86–87).
  - Configuración: [der_economics.yaml](configs/dataset/der_economics.yaml).
- **La tesis y el artículo se actualizan solos (D-V6-124).** `docs/tesis.docx` y `docs/articulo.docx` salen de [build_thesis_docx.py](tools/thesis/build_thesis_docx.py); `docs/thesis_build_stamp.json` guarda la huella de lo que contienen, el constructor del dataset ejecuta `--refresh` al terminar y la prueba de la tesis falla si quedan desfasados.
- **Diésel B5 en el CO₂ indirecto y en el directo (D-V6-123).**
  - El Diésel B5 (95 % Diésel N.º 2 + 5 % biodiésel) es obligatorio desde 2011 (DS 021-2007-EM y sus modificatorias). El CO₂ biogénico se informa aparte (IPCC 2006, vol. 2, cap. 1, sec. 1.4.2.1).
  - *Red (CO₂ indirecto).* El 97–99 % del combustible de las centrales de Iquitos es Residual N.º 6, sin biodiésel (MINEM, Anuario 2023 y 2024, Anexo 9). El 5 % solo se descuenta del diésel. Factores: 0,6937 kg CO₂/kWh (2023) y 0,7065 (2024 y 2025); antes eran 0,6945 y 0,7069 ([grid_emissions.yaml](configs/dataset/grid_emissions.yaml)).
  - *VE (CO₂ directo).* El mismo criterio rige el factor de escape de la camioneta diésel, 0,2366 kg/km ([ev_v6.yaml](configs/dataset/ev_v6.yaml)).
  - Así, el eje CO₂ (directo e indirecto) y el eje de costo comparten el mismo combustible y el mismo precio de la red de Iquitos en las tres prioridades E1/E2/E3.

Lo que ya traía trial15 y se conserva:

- **FV:** llena el techo útil de cada edificio, con el perfil horario de pvlib (D-V6-73). El excedente se almacena en el BESS o se exporta, pagado al precio en barra efectivo del pliego vigente (D-V6-69, D-V6-121; ver abajo).
- **Referencia sin control:** incluye la carga de VE sin gestión (D-V6-70).
- **Cola de VE:** deja al menos una hora fuera entre sesiones (D-V6-72).
- **Nombres:** los edificios se llaman `Building_0` … `Building_13` en el orden del inventario, el mismo código de las fuentes (D-V6-118) y el mapa `audit/building_id_map.json` (D-V6-74).
- **Cargo por potencia:** el cargo del mes se reparte en los pasos siguientes, como mucho 10 veces la referencia del edificio por paso; su deuda pendiente es una observación local (D-V6-75).
- **CO₂ directo:** el escape evitado por los VE se cuenta en el paso del viaje servido, un impulso que llegaba a 331 veces su media; se reparte con la misma regla, con su crédito pendiente como observación local (`ev_direct_co2_credit`), y `term_bound` baja de 662 a 46,8 en trial27 (D-V6-125).

</div>

### Capa de vehículos eléctricos del dataset (SPEC-016, decisiones del 2026-12-05)

<div align="justify">

La capa de VE de `iquitos_v6_trial31` es un **piloto**, porque Iquitos no tiene VE hoy. La metodología completa, con sus fuentes, está en [cap3.md §3.4.7](docs/chapters/cap3.md). La tabla de decisión → código → GitHub → prueba está en [SPEC-016](specs/016-iquitos-v6/spec.md) («Nueva construcción del dataset»).

- **Penetración (PE) por clase, igual en todo edificio (D-V6-94):**
  - camioneta: 5 %, de la meta oficial de la NDC (medida ECM30: 171 359 vehículos livianos eléctricos a 2030) y MINEM/GIZ 2023;
  - moto y mototaxi: 1 %, **supuesto declarado del propietario**. Ninguna norma peruana fija meta para la categoría L; el valor extrapola el escenario tendencial nacional del 1 % a 2030 de Robinson et al. (2022, para el Banco Mundial y Osinergmin), que no cubre motos ni mototaxis.
- **Composición de clases (D-V6-95):** las cuotas del parque terrestre de Iquitos calculadas con la tabla 6 de CONAM (2006, p. 16): de los 47 107 «vehículos» del documento, 570 son embarcaciones fluviales (171 motonaves y 399 embarcaciones mayores); los 46 537 terrestres son 29 342 motos (0,6305), 12 780 mototaxis (0,2746) y 4 415 vehículos mayores (autos, camionetas, camiones, combis, ómnibus), contados como camionetas (0,0949). El documento es incoherente consigo mismo (su texto da 46 125 terrestres e imprime 62,29 % y 27,37 % sobre el total con embarcaciones), así que se usan los conteos terrestres de su tabla y la discrepancia queda declarada; una versión anterior contaba las embarcaciones como camionetas (auditoría del 2026-12-05). Las mismas cifras de motos y mototaxis están en el PDUS de Iquitos 2011-2021 (Municipalidad Provincial de Maynas, 2011, Tomo I, cuadro 58, p. 104). Sustituye el reparto 80/20 por tipo predominante.
- **Puntos de carga (PC) por uso declarado (D-V6-85):** EPBD 2024 art. 14(1); 1 por cada 2 plazas en oficinas y 1 por cada 5 en el resto. Es un tope de infraestructura, no la cantidad instalada.
- **VE y llegadas (D-V6-83, D-V6-86):**
  - VE = plazas × ocupación pico 0,85 (Shoup 2005) × Σ (cuota de clase × PE).
  - Las llegadas varían por día (Poisson), cada VE llega con su propio SOC y se conecta solo bajo su umbral de carga (Franke y Krems 2013; D-V6-84).
- **Tomas instaladas (D-V6-87, D-V6-88):**
  - Por turnos: ⌈energía diaria según SOC ÷ (potencia de la clase × horas abiertas × FC)⌉, en equipos de dos tomas.
  - FC es el factor de demanda del D.S. 036-2023-EM art. 13.3.1, que vale 1 por debajo de 100 kW.
  - Todo edificio tiene al menos 1 VE y 2 tomas (D-V6-89).
- **Cálculo previo** (14 edificios, antes de construir), con la composición corregida:
  - antes de añadir las camionetas bidireccionales de D-V6-63: 19 motos, 4 mototaxis y 10 camionetas con la composición terrestre de CONAM (las versiones anteriores, con embarcaciones o con los porcentajes impresos, daban 18/6/10 y 18/5/10);
  - en el dataset `iquitos_v6_trial24` (construido el 2026-12-05, retirado y borrado el 2026-12-06; el vigente es `iquitos_v6_trial31`): 19 motos, 4 mototaxis y 16 camionetas (las 6 de D-V6-63 incluidas), 64 tomas en 32 equipos y 1,2 % de sesiones sin atender en la estimación sin control del constructor (cap3, tabla 3.4.7).
- **Lo que decide cada MADRL (en implementación, D-V6-90 a D-V6-93, D-V6-96):**
  - una cola en línea en CityLearn v3 asigna los VE en espera;
  - el agente decide cuánto carga cada toma y cuándo opera una toma bidireccional;
  - la toma se libera cuando el VE ya no la requiere;
  - los agentes observan la cola por clase;
  - KPI de servicio: sesiones atendidas y sin toma, horas de espera, energía no entregada y uso de cargadores.
- **CO₂ directo (D-V6-97):** CO₂ de escape evitado al sustituir el vehículo de combustión = energía de viaje que cubrió la batería del VE ÷ kWh/km × kg CO₂/km del vehículo de combustión; la energía cargada y los ciclos V2G no cuentan.
  - Factores de combustible: RAGEI 2019 (MTC/MINAM, valores por defecto IPCC 2006).
  - Por clase: moto 0,0481 (UPME); mototaxi 0,0831 (*Enfoque UTE* 2024, evidencia débil declarada); camioneta 0,249 kg/km (Toyota, WLTP).
  - Se suma al CO₂ indirecto de la red en el eje CO₂ con KPI nuevos (`ev_co2_avoided_direct`, `co2_net_direct_indirect`) que quedan fuera de los 26 comparables; los 26 no cambian (12/5/9).
  - El factor de red ya no es el 0,6669 kg CO₂/kWh de diésel con eficiencia supuesta: es el medido de las centrales de Iquitos (D-V6-106) con el criterio B5 (D-V6-123), detallado abajo.
  - El factor de la camioneta diésel en el esquema es 0,249 × 0,95 = 0,2366 kg/km: solo cuenta el diésel fósil del Diésel B5 (D-V6-123). Moto y mototaxi a gasolina cuentan al 100 % (supuesto declarado).
  - En la recompensa, el eje CO₂ se reparte en dos mitades: indirecta (red, 0,25 + 0,25) y directa (VE, 0,5). Los pesos E1/E2/E3 entre ejes no cambian (perfil `thesis_indicators_v9`).

Código: [ev_v6.yaml](configs/dataset/ev_v6.yaml), [ev_pilot_by_use.yaml](configs/dataset/ev_pilot_by_use.yaml), [ev_sizing.py](uc3m/application/dataset/ev_sizing.py), [ev_queue.py](uc3m/application/dataset/ev_queue.py), [write_ev_v6.py](tools/dataset/write_ev_v6.py) y, en el fork de CityLearn, [`citylearn/v3/ev_queue.py`](https://github.com/Mac-Tapia/CityLearn/blob/fix/iquitos-distillation-madrl-docs/citylearn/v3/ev_queue.py) (visible en GitHub cuando se publique el submódulo), que extiende [`electric_vehicle_charger.py`](https://github.com/citylearn-project/CityLearn/blob/599a970669daf77f8409ce970aca79e9f03d9047/citylearn/electric_vehicle_charger.py) del CityLearn original.

La campaña usa splits `train_2023`, `validation_2024`, `test_2025` y normalizador ajustado en entrenamiento. Las prioridades E1/E2/E3 proceden exclusivamente de [objective_policies.yaml](configs/objective_policies.yaml); son compensatorias. La tarifa de [scenarios.yaml](configs/scenarios.yaml) es media plana, por lo que no se anuncian resultados de arbitraje TOU.

La formulación distingue estado latente, observación local, información del crítico, distribución inicial, acciones físicas y decodificación específica de backend. El pago común `team_mean` corresponde al perfil `thesis_indicators_v9`: cada término y cada eje se normalizan por su magnitud media en la corrida sin control, de modo que sin control cada eje aporta su peso de la matriz (SPEC-015 D-M3-25). Desde el 2026-12-04 la rampa es lineal, `carbon_delta` y `cost_delta` pesan 0, y el crítico centralizado recibe los acumuladores diarios (SPEC-016 D-V6-64). La representación discreta de MAAC restringe combinaciones frente a los actores continuos. Las diferencias con el PT y los límites de interpretación quedan explícitos en el contrato.

HPO selecciona en validación. La unidad de réplica estadística es la semilla de entrenamiento independiente; horas, edificios, episodios y KPI no añaden réplicas. La campaña termina con un solo ganador (SPEC-015 D-M3-24): el `winner` inferencial si las pruebas lo detectan; si no, el de mayor hipervolumen medio en validación, con `winner_basis` declarado. Un estudio completo puede no detectar diferencias.

</div>

## Árbol por responsabilidad

| Ruta | Responsabilidad |
|---|---|
| `uc3m/domain/` | Identidades, objetivos y contratos puros |
| `uc3m/application/` | Campaña, integridad, evaluación, análisis, evidencia y entrega |
| `uc3m/adapters/` | Integración CityLearn, backends nativos y políticas congeladas |
| `configs/` | Dataset, escenarios, algoritmos, presupuesto y KPI |
| `tests/` | Contratos, integración, perfil fresh y comprobaciones nativas |
| `tools/` | Herramientas de dataset, auditoría, tesis y clientes Colab |
| `scripts/` | Guardas y puntos de entrada de mantenimiento/calidad |
| `governance/` | Layout, nombres, licencias y políticas de artefactos |
| `docs/` y `specs/` | Diseño, decisiones, trazabilidad y evidencia documental |
| `CityLearn/` y `external/` | Dependencias protegidas; cambios requieren encargo explícito |

<div align="justify">

Los inventarios completos y sus fronteras están en la auditoría. Carpetas vacías, igualdad de bytes o ausencia de una referencia textual no autorizan eliminar datos, scripts manuales, evidencia o dependencias.

</div>

## Flujo de trabajo

<div align="justify">

Desde la raíz verificada y con el entorno canónico existente:

</div>

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify_project_context.ps1
.\.venv39-citylearn-v3\Scripts\python.exe -B -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage prepare
```

<div align="justify">

Preparar produce un DAG y manifiestos; no entrena. Una campaña preparada nunca se sobrescribe. Cambiar fuentes, datos o protocolo exige identidad y verificación coherentes. `resource_authorization.authorized_stages` permanece vacío hasta autorización expresa de etapas y recursos; el presupuesto preparado no es trabajo ejecutado.

El cliente es el único cuaderno de entrenamiento, [el tutorial Colab](examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb); piloto, cribado (`hpo_screen`), HPO, confirmación y sensibilidad cambian solo `RUN_STAGE` en su celda 7.2. `tools/colab/build_colab_bundle.py` genera el ZIP que aplica la celda 1.2. El [runbook](docs/architecture/runbook.md) detalla las etapas; su aceptación de desconexión/restauración real sigue separada de las pruebas locales.

Después del entrenamiento autorizado, `python -m uc3m.application.pipeline` ofrece `status`, `freeze`, `evaluate`, `analyze` y `deliver` con manifiesto explícito. Evaluación fallida o rechazo devuelve salida no cero. La entrega recibe `--gate-report` y `--analysis-manifest`; conserva análisis y hashes, y declara el alcance de sus archivos. Un paquete de metadatos no equivale a exportación ONNX ni a control de planta.

</div>

## Validación

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B tools/skills/validate_skills.py
.\.venv39-citylearn-v3\Scripts\python.exe -B -m pytest tests/contract/test_spec_kit_consistency.py -q -p no:cacheprovider
powershell -ExecutionPolicy Bypass -File scripts/quality/run_fresh_training_gates.ps1 -CampaignManifest outputs/campaigns/iquitos_factura_v31/campaign_manifest.json
```

<div align="justify">

La última orden ejecuta el perfil fresh completo (el manifiesto citado es el de la campaña vigente `factura_v31`, que existe solo después de `--stage prepare`), incluidos microaprendizajes nativos; usarla sobre un corte estable y con sus dependencias reales. El reporte vincula campaña, especificación, commit, código, pruebas y JUnit. Una omisión, alteración o evidencia incompleta impide promover. La aceptación científica exige además cobertura y análisis verificables de la campaña; los contratos sintéticos son pruebas del verificador.

El entrenamiento nativo requiere checkout fijado y dependencias locales declaradas. Los namespaces genéricos de los backends se resuelven en su contexto de importación; no deben instalarse paquetes homónimos de PyPI. La instalación del wheel del núcleo y la aceptación nativa se verifican por separado. Python 3.9 conserva la compatibilidad heredada; su fin de soporte y la migración pendiente se documentan en el plan, sin actualización silenciosa del entorno.

</div>

## Historial de campañas

<div align="justify">

Cada versión de la campaña (`factura_vNN`) tiene una identidad nueva en [iquitos.yaml](configs/experiments/iquitos.yaml) y su propio ZIP de Colab. Esta tabla recoge por qué se sustituyó cada una; el detalle normativo está en las specs que se citan.

</div>

| Versión | Commit | Estado | Motivo y cambios |
| --- | --- | --- | --- |
| `factura_v31` | el del ZIP publicado | preparada el 2026-12-17, sin lanzar (vigente) | `factura_v30` con el servicio mínimo mantenido por el entorno (SPEC-016 D-V6-140), la promoción que no detiene cadenas con candidatos válidos (SPEC-015 D-M3-73) y 40 iteraciones PPO por año en HAPPO (D-M3-74). Mismo dataset, semillas, etapas y pesos (SPEC-018 D-18.33). |
| `factura_v30` | `42f43589`; `e7165fb7` (D-18.32) | lanzada el 2026-12-16; HAPPO y MAAC detenidas al entrar en la HPO el 2026-12-17 (evidencia) | Dataset nuevo `iquitos_v6_trial31` (SPEC-016 D-V6-133..138): la camioneta hace V2B de día sin exportar y V2G solo en el bloque punta 18-23 h, sale con su mínimo recomendado más la ida y vuelta, el punto de conexión limita solo la importación, una composición de flota de toda la ciudad (MTC 2023), KPI de salud de batería y BESS con profundidad de descarga 0,8 de su ficha. Cadenas independientes (D-18.29); confirmación y sensibilidad desde cero (SPEC-015 D-M3-71); SPEC-018 D-18.30. Planificador compartido con reparto justo del sobrante: las tres cadenas entrenan a la vez (D-18.32). |
| `factura_v28` | `559768d8` (ZIP del lanzamiento) | retirada como evidencia (2026-12-15, D-18.30) | Diseño de `factura_v27` con la traza de entrenamiento de cada intento terminado guardada entera y comprimida con gzip junto a sus resultados, verificada byte a byte (SPEC-015 D-M3-70, SPEC-018 D-18.28). |
| `factura_v28` con orquestación `factura_v29` | `ddf73b26`..`5fc38311` (D-18.29) | sin lanzarse sobre `factura_v28`; la orquestación pasa a `factura_v30` (D-18.30) | Cada MADRL recorre la campaña entera en su propia cadena, sin esperar a los otros, con turnos justos en la GPU; la comparación y la selección quedan al final. Entra por una enmienda de fuente verificada que solo admite archivos del orquestador (SPEC-018 D-18.29). |
| `factura_v27` | por confirmar (commit del lanzamiento en Colab) | detenida en su cribado (2026-12-12) | Piloto completo en la H100 (9/9 intentos; MAAC ~52 min, HAPPO ~85 min y MATD3 ~2 h 18 min por intento). En el cribado el disco local bajaba 0,44 GiB por minuto: las trazas de la campaña sumaban unos 550 GiB frente a 224 GiB (D-18.28). Diseño de `factura_v26` con la compuerta del piloto decidida por la tendencia y el control frente a la referencia sin control solo registrado (SPEC-015 D-M3-55), las 12 evaluaciones del piloto en paralelo (D-M3-54), 6 episodios de piloto para los tres (D-M3-59), la traza de la hora simulada (D-M3-57), el desglose de la evaluación (D-M3-58), el KPI de salida de VE corregido (D-V6-126) y la regla previa a la confirmación (D-M3-60), informativa como la compuerta del piloto (D-M3-67 y D-M3-68); cinco etapas autorizadas (SPEC-018 D-18.26 y su enmienda del 2026-12-08). |
| `factura_v26` | `8469df21` (ZIP del piloto) | piloto sin superar la compuerta (2026-12-07) | Piloto en la H100: HAPPO ~38 min, MAAC ~22 min y MATD3 ~62 min por intento (MATD3 a ~13 pasos/s). MAAC y MATD3 aprendían en 3/3 semillas y HAPPO en 1/3; ninguno superaba aún a la referencia sin control (−0,432 por agente y paso; MAAC −0,461). Diseño de `factura_v25` con MATD3 a `train_interval` 25: unas 1 051 rondas de actualización por intento de 3 episodios, las mismas que MAAC (4 cada 100 pasos), en lugar de las ~26 280 de `train_interval` 1 (SPEC-015 D-M3-53, SPEC-018 D-18.25). |
| `factura_v25` | `0013c805` (ZIP publicado) | retirada sin lanzarse (2026-12-06) | Mismo dataset, etapas, semillas y compuerta que `factura_v24`. MATD3 copia del réplay solo los campos que lee cada actualización y mantiene las acciones objetivo en la GPU; la cuenta es idéntica bit a bit (SPEC-015 D-M3-52, SPEC-018 D-18.24). |
| `factura_v24` | `3baa7556` (ZIP del piloto) | detenida en el piloto (2026-12-06) | Piloto lanzado el 2026-12-06 en la H100: HAPPO cerró sus 3 intentos en ~105 min (~4,2 pasos/s) y MAAC en ~90 min (~4,9 pasos/s); MATD3 avanzaba a ~0,7 pasos/s por intento con `train_interval` 1, unas 10 h por intento. Se detuvo para corregir MATD3 (SPEC-018 D-18.24). Sobre `iquitos_v6_trial29` (hash `70fb7806…`, 21/21 puertas). Corrige la auditoría del 2026-12-05 (SPEC-016 D-V6-104 a D-V6-114): BESS por balance de energía y con las curvas de su ficha, pico acotado por la factura, CO₂ medido, tipo de cambio mensual del BCRP, tanque de ACS, cotas congeladas en train, 4 observaciones por toma y tiempo restante. Mismas etapas, semillas y compuerta que `factura_v23` (SPEC-018 D-18.21). |
| `factura_v23` | — | retirada sin lanzarse (2026-12-06) | Sobre `iquitos_v6_trial24` (hash `03012dfa…`): horarios propios por edificio (D-V6-76), capa de VE por clase con cola en línea (D-V6-90 a D-V6-96) y perfil `thesis_indicators_v9` (D-V6-97). Retirada por la auditoría del 2026-12-05 (SPEC-018 D-18.21). |
| `factura_v22` | `e13ac711` (preparación) | retirada sin lanzarse (2026-12-05) | Retirada por decisión del propietario del 2026-12-05 (SPEC-016 D-V6-76: ningún edificio se clasifica por tipo; dataset nuevo). Corrige todos los hallazgos de las seis auditorías del 2026-12-04 ([SPEC-018](specs/018-campana-factura-v22/spec.md)). **Algoritmos:** MATD3 es TD3, con actor y objetivos cada 2 actualizaciones del crítico, acción acotada con tanh y ruido del objetivo recortado (SPEC-015 D-M3-29). El fin del split es un límite de tiempo (D-M3-30). HAPPO hace 12 iteraciones PPO por año, 240 pasos de gradiente (D-M3-31). MAAC pondera la entropía por rama (D-M3-32). La salida continua se reescala a los límites de cada canal y γ = 0,99 (D-M3-33). Un punto de control con otras huellas de corrida o de código no se reanuda (D-M3-35). **Entorno y dataset `iquitos_v6_trial15`:** FV por techo con pvlib (SPEC-016 D-V6-73), camionetas con V2G en los 14 edificios (D-V6-63), tarifa de exportación (D-V6-69), referencia sin control con los VE sin gestión (D-V6-70), edificios `Building_0..13` con `original_id` (D-V6-74) y cargo por potencia repartido en la recompensa con su deuda como observación (D-V6-75). **Protocolo:** el piloto entrena las semillas 901-903 (9 intentos) con compuerta robusta (D-M3-36) y el cribado usa las mismas 3 semillas (72 intentos, SPEC-018 D-18.3). |
| `factura_v21` | `50d28535` | retirada sin lanzarse (2026-12-04) | Las auditorías del 2026-12-04 confirmaron fallos de algoritmo, física y robustez. Había introducido las correcciones de aprendizaje D-M3-24: MATD3 actualiza en cada paso, con ruido de medio nivel de la rejilla y 3 episodios de calentamiento; HAPPO usa 4 minilotes. También la recompensa normalizada por eje con la corrida sin control (D-M3-25), la estadística por hipervolumen con IC bootstrap y referencia sin control (D-M3-28), los 3 MADRL HAPPO, MATD3 y MAAC (D-M3-26) y la salida de los tres edificios con datos modelados (SPEC-016 D-V6-62, dataset `iquitos_v6_trial14`). El ZIP de su primera preparación se borró de Drive el 2026-12-04 por decisión del propietario. |
| `factura_v20` | `595b62bb` | detenida en el cribado | No aprendía: un algoritmo, retirado después, tenía recompensa plana en 7 años y un coste 48 % mayor que no controlar, y HAPPO hacía 5 pasos de gradiente por año. Había sido una auditoría de raíz (D-M3-22, D-M3-23): la cola no se para por un fallo ni por una copia a medias de Drive; un candidato rechazado por criterio científico queda infactible; un guardado fallido no tira el intento; los agentes ven el SOC real de los VE y la temperatura que deja su aire acondicionado; la HPO exige confort y servicio VE no peores que la RBC. Sus datos y su ZIP se borraron de Drive el 2026-12-04; las evidencias de piloto y cribado están en [docs/audits/factura_v20_evidencia/](docs/audits/factura_v20_evidencia/) (`index.json` con el sha256 de cada archivo). |
| `factura_v19` | `7f819400` | detenida en el cribado | El cribado dejó la H100 sin actividad (corregido en la v20). Había corregido la falta de RAM de la v18: el trace queda en disco (D-M3-20); un intento matado desde fuera continúa desde su checkpoint; el pool deja 12 GiB al sistema y cada algoritmo reserva su pico medido × 1,10 (D-M3-21). |
| `factura_v18` | `3be3b608` | cortada por RAM | El adaptador guardaba en memoria cada fila del trace (unos 6 GiB más por episodio) y el kernel mató tres intentos. Había fijado R = 20 episodios para HPO, confirmación y sensibilidad y 7 para el cribado (D-M3-17); cada intento de la HPO conserva su último punto de control (D-M3-19); reservas = pico medido en la v17 × 1,10 (D-M3-16). |
| `factura_v17` | — | sustituida | Introdujo la reanudación exacta de un intento cortado desde su último episodio completo (D-M3-14). |
| `factura_v16` | `08f14c8a` | nunca lanzada | HPO por *successive halving* (D-M3-12): el cribado entrena las 8 configuraciones y la HPO solo el tercio mejor de cada algoritmo. Cada intento reserva lo medido y el pool cuenta el contexto CUDA (D-M3-13). |
| `factura_v15` | `d2cc673b` | detenida a los 30 min del piloto | Su memoria CUDA medida superaba una H100 (D-M3-11). Había corregido el pool de la v14: retiene el techo concedido a cada intento y calcula la fracción de CUDA sobre la VRAM total. |
| `factura_v14` | `a9a21de7` | nunca lanzada | Introdujo el pool por etapa. Medía la VRAM libre al entrar cada intento, así que un MAAC podía ser rechazado y detener la etapa. |
| `factura_v13` | `16308e83` | nunca lanzada | Dejaba la fase 1 en serie. MATD3 conserva el calentamiento de su autor (6 episodios aleatorios, declarados en el presupuesto). |
| `factura_v12` | `89c0ee79` | nunca lanzada | No declaraba el calentamiento de MATD3. |
| `factura_v11` | `4f9664ed` | nunca lanzada | Adoptó las reglas de los autores (`configs/algorithms/native.yaml`). Con la razón conjunta prod de HAPPO sobre las 44 salidas, 7 actores del sitio anterior a D-V6-62 dejaban de aprender; desde entonces prod se aplica solo a los equipos reales. |
| `factura_v10` | `4088e4d4` | retirada | Usaba valores propios de los lanzadores: MATD3 actualizaba en cada paso en vez de cada 100, recorte de gradiente 1 en vez de 10, HAPPO con mean en vez de prod y MAAC con escala de recompensa 10 sin normalizar en vez de 100 normalizada. Su piloto no es comparable. |

## Tesis, historia y fuentes

<div align="justify">

- [PT_TAPIA_ZAMBRANO original](docs/thesis/PT_TAPIA_ZAMBRANO_v6_Iquitos_2.docx).
- [Diseño del entrenamiento](docs/plans/entrenamiento_diseno.md).
- [Observaciones del jurado](data/audits/jury_observations_manifest.json).
- [Política de componentes y licencias](governance/open_source_policy.yaml).

La metodología se fundamenta en la [tesis de maestría de Costea](https://webthesis.biblio.polito.it/40396/), la [tesis doctoral de Charbonnier](https://ora.ox.ac.uk/objects/uuid%3A4acf19ee-76b3-4e71-a424-259cd9e2d6f5) y los criterios de [reproducibilidad de Pineau et al.](https://www.jmlr.org/papers/v22/20-303.html). Estas fuentes no certifican este repositorio, los coeficientes exactos o un supuesto ganador; la matriz bibliográfica y sus límites están en el plan integrado.

</div>
