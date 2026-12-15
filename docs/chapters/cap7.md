# Capítulo 7. Recomendaciones

Cada recomendación se deriva de una conclusión del capítulo 6, en el mismo orden.

## 7.1 Recomendación sobre la flexibilidad energética

<!-- tesis:recomendacion id=RE1 -->

## 7.2 Recomendación sobre las emisiones de CO₂

<!-- tesis:recomendacion id=RE2 -->

## 7.3 Recomendación sobre los costos energéticos

<!-- tesis:recomendacion id=RE3 -->

## 7.4 Recomendación general

<!-- tesis:recomendacion id=RG -->

## 7.5 Recomendación sobre la interacción algoritmo × escenario

<!-- tesis:recomendacion id=RF -->

## 7.6 Trabajo futuro

- Replicar el método en un segundo sitio del Perú con la plantilla de sitio del proyecto, con un número de edificios que dependa del sitio.
- Incorporar un límite de potencia del punto de conexión con la red pública cuando exista un dato con fuente.
- Evaluar un algoritmo de factorización de valor con un mezclador no monótono. Un algoritmo de esa familia se evaluó en una etapa preliminar del proyecto y se retiró del diseño.
- Sustituir los supuestos de diseño declarados (penetración de motos y mototaxis eléctricas, valoración de la exportación) por datos medidos o normas vigentes cuando estén disponibles.

## 7.7 Recomendación para la puesta en funcionamiento

Se recomienda poner en funcionamiento la política que eligió la selección en validación según la guía `docs/architecture/despliegue_peru.md`: inferencia descentralizada con un actor por edificio, capa de seguridad que vuelve al controlador por reglas ante un dato faltante, una observación fuera del rango de entrenamiento o una violación de confort o de servicio de VE, y coordinación con la distribuidora y el operador del sistema en cada punto de conexión. El comisionamiento avanza en tres etapas (sombra, operación con supervisión y operación) con monitoreo de los KPI de los tres ejes contra la referencia sin control. Para una concesión con muchos edificios, la recomendación es un equipo MADRL por punto de conexión, con su tamaño máximo y su costo de cómputo derivados del costo por agente medido en el piloto H100, no de un número fijo. En Iquitos los 14 edificios forman un solo punto de conexión con Electro Oriente S.A.A., en un sistema aislado, con el límite de importación del distrito con que se entrena; con el costo por agente medido en el piloto H100, ese equipo de 14 agentes cabe en una sola H100. Quedan como trabajo futuro el protocolo de comunicación con los operadores y la habilitación de la concesionaria ante el regulador.

<!-- campana:resultados:inicio -->
<!-- campana:resultados:fin -->
