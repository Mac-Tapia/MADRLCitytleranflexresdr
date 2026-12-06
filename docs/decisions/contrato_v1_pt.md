# Contrato v1 y conciliación con PT_TAPIA_ZAMBRANO

Fecha: 2026-11-01. Resolución del propietario en esta sesión: **«Conservar el contrato actual v1 y documentar explícitamente sus diferencias con el PT»**. Resuelve D01–D04 del plan integrado. Este registro no autoriza etapas largas ni acredita resultados científicos.

## Contrato que se conserva

La configuración canónica es `configs/experiments/iquitos.yaml`. Al 2026-12-06 declara la campaña `fresh_iquitos_20261206_factura_v24` (alias `iquitos_factura_v24`), dataset `data/campaigns/iquitos_v6_trial27` (estado y hash en `specs/STATUS.md`), 14 edificios/agentes (Building_0, Building_1, Building_2, Building_3, Building_4, Building_5, Building_6, Building_7, Building_8, Building_9, Building_10, Building_11, Building_12, Building_13), tres backends HAPPO/MATD3/MAAC y escenarios E1/E2/E3. En el corte del 2026-11-01 eran `fresh_iquitos_20261101_v1`, `data/campaigns/iquitos_v1`, los edificios del sitio anterior a D-V6-62 y cuatro backends; antes, `factura_v21` usó `iquitos_v6_trial14`; MASAC se retiró en `factura_v21` (SPEC-015 D-M3-26, `docs/audits/retiro_masac_literatura_20261203.md`); su código se eliminó del repositorio el 2026-12-03 y queda como trabajo futuro. Se mantienen `train_2023`, `validation_2024`, `test_2025` y el normalizador ajustado exclusivamente con entrenamiento. No se adopta v2/v3 ni se modifica la flota, la tarifa o el control físico como efecto secundario de la remediación.

La fuente única de prioridades es `configs/objective_policies.yaml`, en orden flexibilidad/CO2/costo: E1=(0.60,0.15,0.25), E2=(0.25,0.60,0.15), E3=(0.15,0.25,0.60). Son prioridades compensatorias del proyecto; la suma ponderada no implementa prioridades lexicográficas ni demuestra un óptimo global. El perfil efectivo es `thesis_indicators_v9` (SPEC-016 D-V6-97, que añade al eje CO2 el CO2 directo evitado por los VE sobre el pago normalizado de SPEC-015 D-M3-25), con pago común `team_mean` y penalizaciones EV/BESS fuera del vector de ejes. Cada término y cada eje se normalizan por su magnitud media en la corrida sin control, de modo que sin control cada eje aporta su peso de la matriz. DSO, demanda facturada y desviación de precio con peso cero no se anuncian como objetivos activos.

`configs/scenarios.yaml` conserva `tariff_policies.baseline.mode=flat`. El precio de la simulación se transforma a tarifa media; este experimento no demuestra arbitraje TOU. Deben distinguirse el KPI de costo energético, su referencia de exportación/net billing y la liquidación del mercado comunitario v1. Ninguno equivale automáticamente a una factura comercial ni a ahorro monetario observado.

Los CSV brutos sí contienen variación de precio. La inaplicabilidad de `price_signal_deviation` deriva del precio **efectivo tras aplicar `flat`**, no de afirmar que los CSV sean constantes. Al preparar la campaña se congelan los rangos y hashes de precio, la huella de la política tarifaria y la declaración de aplicabilidad. Los 26 KPI comparables siguen visibles; bajo esa tarifa, 25 pueden ser aplicables y la respuesta inversa al precio se informa como no aplicable, sin cero imputado ni prueba estadística. No se permite excluir un eje confirmatorio ni declarar esta excepción después de ver resultados.

El backcast de 2023 a partir de 2024 de un edificio con factura sintética se conservó hasta `factura_v20` como tratamiento modelado declarado. El 2026-12-03 ese edificio salió del sitio junto con los dos que tenían meses modelados (SPEC-016 D-V6-62). El sitio vigente conserva solo edificios con facturas medidas en todo el periodo.

## Diferencias que deben aparecer en la tesis

| Tema | PT / antecedente | Contrato conservado y consecuencia |
|---|---|---|
| Dimensiones | Observación aproximada de 40, estado de 680 y acciones 2–5 | La medición del adaptador común registrada en la auditoría es estado 1652, observaciones aumentadas 45–357, padding 357 y acción física local 5–44, todas con el sitio anterior a D-V6-62, ya retirado. Con los 14 edificios vigentes, las dimensiones del Dec-POMDP las genera `tools/thesis/dec_pomdp_tuple.py` desde el dataset en `docs/architecture/tupla_dec_pomdp.md`; las de `iquitos_v6_trial14` (\(d_s=516\), \(d_{o_i}\in[29,39]\), \(d_{a_i}\in[4,26]\)) son de un corte anterior. Se debe regenerar desde el dataset, no copiar cifras del PT |
| Crítico centralizado | Una sola entrada global uniforme | HAPPO usa el estado común (MASAC también, hasta `factura_v20`; retirado por SPEC-015 D-M3-26); MATD3 declaraba 6069 con padding a 357 por edificio (medido sobre el sitio anterior a D-V6-62; se regenera con los 14 vigentes); MAAC emplea su arquitectura de atención. No se igualan capacidades por etiqueta |
| Control | HVAC y flota del documento | En `iquitos_v6` cada agente controla el aire acondicionado, los cargadores y el BESS de su edificio; la lavadora deja de ser acción (SPEC-016 D-V6-1). Las acciones activas del schema vigente son `electrical_storage`, `electric_vehicle_storage` y `cooling_device`. En el corte v1 (histórico) el HVAC estaba inactivo y BESS/EV/lavadora activos. Los cargadores pertenecen al edificio, no son agentes extra |
| Flota | 50 cargadores | El inventario v1 documentado tenía 185 cargadores y 1850 vehículos (corte 2026-11-01). La flota vigente se dimensiona por edificio en `iquitos_v6` (SPEC-016 D-V6-6, D-V6-83 a D-V6-89): sus tomas y vehículos por edificio están en `audit/ev_fleet_v6.json` y `provenance.json` de `iquitos_v6_trial27` y en el cuadro de datos de construcción del Cap. 3; `iquitos_v6_trial14` tenía 140 tomas y 131 VE |
| Acciones | MASAC continuo / controles comparables | Los MADRL actúan sobre la misma rejilla de 5 niveles por equipo (SPEC-015 D-M3-7, D-M3-9, D-M3-10): MAAC elige un nivel por equipo con una cabeza multidiscreta; HAPPO y MATD3 mantienen su salida continua, que el entorno redondea. Antes, MASAC y MAAC usaban 89 IDs discretos axis |
| Recompensa | Pesos y mezcla individual/equipo de tablas anteriores | Pesos canónicos actuales y pago común v9 (ejes normalizados por la corrida sin control; el eje CO2 incluye el CO2 directo de los VE); no una mezcla diferente por algoritmo |
| Tarifa | TOU y arbitraje temporal | Tarifa media plana del escenario; no atribuir resultados al arbitraje TOU. La exportación (FV, BESS y V2G) se paga al precio en barra efectivo del pliego vigente, nunca por encima de la compra (SPEC-016 D-V6-121) |
| HPO | Optuna/TPE | Rejilla de 8 configuraciones por backend (SPEC-015 D-M3-24): tasa de aprendizaje del autor y una vecina, `hidden_dimension` 128/256 y `gamma` 0,99/0,999. El cribado entrena cada candidato en E1 con 3 semillas (72 intentos con tres algoritmos; SPEC-018 D-18.3; antes, 24 con la semilla 901). El presupuesto de las etapas está en `docs/architecture/runbook.md`; las 252 y 288 celdas son antecedentes |
| Réplicas | Semilla 0 / corridas anteriores | Doce semillas confirmatorias independientes; resultados anteriores retirados no son réplicas de la campaña nueva |
| Ejecución | Local/Docker/AWS descritos históricamente | CLI nativa única con Colab como cliente. Entrenamiento AWS retirado. Etapas autorizadas vacías hasta decisión explícita |

Las cifras dimensionales proceden de una medición del 2026-11-01 (su registro fechado se retiró el 2026-12-06 por citar los códigos de edificio anteriores a D-V6-118). Son medidas de ese corte, no una nueva campaña ni lectura de todas las activaciones internas. Su regeneración y readback forman parte de I02/I04.

La comparación científica se formula entre **implementaciones con sus respectivos contratos de acción**, conservando y declarando ese confusor. No se atribuye superioridad intrínseca de un algoritmo a una diferencia que pueda explicarse por expresividad de acciones, capacidad del crítico, replay o presupuesto de actualización. Para una comparación causal con acciones equivalentes haría falta un protocolo nuevo y, posiblemente, cambios autorizados en dependencias.

## Tupla y representación computacional

Para cada escenario fijo `e`, se usa la familia:

`M_e = <N, S, {A_i}, P, r_e, {O_i}, Z, rho_0, gamma, H>`.

- `N={1,…,14}` identifica edificios (hasta `factura_v20` regía el sitio anterior a D-V6-62). `S` es el estado latente suficiente del simulador, con estados físicos, tiempo, exógenas, memoria de recompensa y estado aleatorio que corresponda. La concatenación de observaciones no prueba por sí sola Markovianidad.
- `z_t=g(s_t)` es la información del crítico y se documenta por backend; no se confunde con `S` ni se entrega automáticamente al actor durante ejecución descentralizada.
- `O_i` y `Z` describen la información local y su ley de observación, incluyendo normalización, códigos EV y padding. Los códigos EV no son el BACT de otra ruta del proyecto.
- `A_i` es la acción física. Cada backend define un espacio de política `U_i^(b)` y una decodificación `D_i^(b):U_i^(b)→A_i`; el caso discreto representa un subconjunto de combinaciones.
- `P` es la dinámica condicionada a datos/acciones/semilla; no se inventa ruido. `rho_0` declara condiciones de reset, split e inicialización. La política general depende de la historia local `tau_i,t`; una política reactiva es una restricción implementada, no la definición general del Dec-POMDP.
- `r_e` es el pago común efectivo v9. `gamma` pertenece a los hiperparámetros congelados, con candidatos 0.99/0.999. `H` separa estados/filas, decisiones y flujos medidos; la corrección de la frontera anual se verifica en I06 sin fabricar una hora adicional.

## Presupuesto, distribución y aceptación

D05 conserva la grilla configurada; su presupuesto se recalcula del YAML y se mide antes de habilitar etapas. Desde `factura_v21` hay una sola fase `[[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27). Los 119941920 pasos de la auditoría del 2026-11-01 son planificación de ese corte, no trabajo ejecutado ni estimación de duración. Cada algoritmo reserva su pico medido × 1,10 con un piso de 4 GiB de RAM (SPEC-015 D-M3-16 y D-M3-27), y el guardián lo verifica por tratamiento. En el corte del 2026-11-01 la nota se refería a MASAC: no se presumía que una GPU de 80 GB satisficiera una reserva de 82 GiB.

Para D06 se adopta como decisión técnica el checkout fijado con dependencias locales para entrenamiento nativo, y wheel del núcleo para los casos de uso que puedan operar con entradas explícitas. La entrega no dependerá de importar `tools` desde el wheel. ONNX queda como extensión pendiente, sin anunciar exportador ni ganador inexistentes. Configurar patrones LFS no implica que ya existan archivos LFS; no se reescribe historia ni se migra el Word automáticamente.

Se mantienen separadas conformidad de contratos, aprendizaje real, evaluación congelada, aceptación científica y operación física. La ejecución de pruebas sintéticas de integridad no es entrenamiento. La campaña nueva solo podrá cerrarse con cobertura exacta, evidencia nativa, evaluación final, baselines, sensibilidad e inferencia válidos; un resultado sin diferencias o sin ganador es admisible.

## Fundamento y límites

Costea (2026) respalda comparar energía/costo/carbono y baselines por edificio/distrito en CityLearn; su tesis compara variantes PPO y no prescribe nuestros pesos ni estos backends. [Tesis de maestría, Politecnico di Torino](https://webthesis.biblio.polito.it/40396/).

Charbonnier (2023) aporta el contexto de coordinación de flexibilidad mediante MARL; la ficha doctoral no certifica el dataset ni los resultados de Iquitos. [Tesis doctoral, Oxford](https://ora.ox.ac.uk/objects/uuid%3A4acf19ee-76b3-4e71-a424-259cd9e2d6f5).

Oliehoek, Spaan y Vlassis (2008) sustentan distribución inicial, observaciones e historias de políticas Dec-POMDP; no demuestran que el vector del crítico de este código sea un estado suficiente. [Artículo JAIR](https://people.csail.mit.edu/fao/docs/Oliehoek08JAIR.pdf).

La custodia del protocolo/código/datos y los límites de reproducción se apoyan en Pineau et al. (2021). La indexación específica y bibliografía complementaria están delimitadas en el plan integrado; las tesis no se presentan como artículos indexados. [Artículo JMLR](https://www.jmlr.org/papers/v22/20-303.html).
