# Capítulo 4. Desarrollo e implementación de la propuesta

## 4.1 Arquitectura general del sistema

La propuesta se organiza en cuatro capas. La capa de datos construye el conjunto de datos del sitio desde las facturas medidas, el clima, el inventario de equipos y las fuentes de emisiones y tarifas, y lo certifica con compuertas de validación. La capa de simulación es CityLearn v2, que conserva la física y los indicadores. La capa experimental CityLearn v3 añade el entorno descentralizado y parcialmente observable, la cola de VE por clase, la factura con cargo por potencia, la batería de catálogo, la recompensa multiobjetivo y los indicadores de los tres ejes. La capa de entrenamiento y evaluación ejecuta las etapas de la campaña, congela las configuraciones, evalúa las políticas con las referencias y produce el análisis estadístico que lee el capítulo 5.

<!-- tesis:campana -->

## 4.2 Recursos controlables

La acción de cada edificio combina tres familias de equipos, cada una redondeada a una rejilla de cinco niveles de su rango:

- **BESS.** Niveles −1, −0,25, 0, 0,25 y 1 de su potencia nominal, que dan resolución cerca de cero y la potencia plena para la punta. La batería sigue la curva de la ficha técnica del módulo de catálogo, incluida su autodescarga.
- **Aire acondicionado.** Fracción de la potencia eléctrica nominal del equipo sobre un modelo térmico ISO 13790 de cinco resistencias y una capacitancia; un termostato detiene el equipo en el borde inferior de la banda de confort. No hay calefacción.
- **Tomas de VE.** Una acción por toma; la parte negativa (descarga) solo actúa en las tomas de camioneta. Una camioneta libera su toma bidireccional cuando alcanza el estado de carga requerido y el agente no la descarga, y la toma pasa al siguiente vehículo en espera. Los límites son físicos: potencia del cargador, estado de carga mínimo más la energía del siguiente viaje y eficiencias. Los kilovatios-hora de viaje no servidos se miden y se penalizan.

Las cargas no desplazables son exógenas.

## 4.3 Adecuación de los algoritmos al problema eléctrico

Las implementaciones de referencia de HARL (HAPPO), off-policy (MATD3) y MAAC se conectan al entorno mediante envoltorios propios. Cada envoltorio expone las observaciones locales, el estado del crítico y las acciones heterogéneas de los edificios (con relleno hasta la dimensión máxima y recorte antes del paso físico) y sustituye la recompensa de los entornos de referencia por la recompensa común de la tesis. Toda desviación respecto del código de los autores se declara y se prueba.

- **HAPPO.** Acciones continuas en [−1, 1], llevadas a los límites de cada canal y redondeadas a la rejilla. Cada episodio anual se parte en fragmentos con *bootstrap* del crítico entre fragmentos, y la actualización usa varias épocas y minilotes por iteración. El fin del año se trata como límite de tiempo.
- **MATD3.** Una política por edificio, dos críticos, actor y objetivos retardados cada dos actualizaciones del crítico, ruido del objetivo recortado, ruido de exploración de medio nivel de la rejilla y episodios aleatorios de calentamiento fuera del presupuesto de entrenamiento. La transición final del año se guarda con su observación real y sin marca de terminal.
- **MAAC.** Cabeza multidiscreta que muestrea un nivel por equipo, crítico con atención sobre todos los agentes, recompensa estandarizada en la memoria de experiencias y entropía ponderada por rama.

La rejilla de búsqueda y los valores fijos de cada algoritmo se leen de su configuración:

<!-- tesis:algoritmos -->

## 4.4 Indicadores de desempeño

Los indicadores comparables, con ganancia definida frente a la referencia, se derivan del catálogo de indicadores por el código del proyecto y se agrupan en los tres ejes:

<!-- tesis:kpis -->

## 4.5 Etapas de la campaña

Cada intento empieza desde cero y entrena en el año 2023 con episodios anuales. El piloto mide los recursos y aplica una compuerta de aprendizaje; el cribado entrena todas las configuraciones de la rejilla con baja fidelidad; el ajuste promueve las mejores configuraciones de cada algoritmo, evaluadas en validación; la confirmación entrena la configuración congelada con las semillas confirmatorias, y la sensibilidad varía el peso dominante. Las etapas y sus semillas se presentan en el capítulo 3. Un corte de la sesión de cómputo reanuda el intento desde su último episodio completo, con pesos, optimizadores, generadores aleatorios y memoria de experiencias verificados por suma de verificación.

## 4.6 Evaluación congelada

La política se evalúa de forma determinista, sin actualizaciones, sobre el año completo. La referencia sin control y el control por reglas corren en el mismo episodio, con las mismas entradas exógenas, servicios de VE y almacenamiento inicial. La selección se hace solo en validación (2024); la prueba (2025) se evalúa al final y solo después de fijar la selección. Las evaluaciones de confirmación guardan la traza por paso de cada candidato, que alimenta los resultados por edificio.

## 4.7 Entrenamiento

La evidencia de aprendizaje de cada intento (recompensa por episodio) se registra y se resume por algoritmo y escenario:

<!-- tesis:figura id=training_curves -->

Un intento se acepta si el optimizador aplica actualizaciones con gradientes finitos, los parámetros cambian, la trayectoria alcanza los pasos declarados, existe un punto de control recargable y los términos de restricción no dominan a los ejes ponderados.

## 4.8 Reproducibilidad y validación técnica

La configuración de la campaña, la de los algoritmos, la de los escenarios y el catálogo de indicadores son entradas con suma de verificación. El conjunto de datos se identifica por su certificado de aceptación. Una suite automatizada de pruebas verifica la rejilla de acciones, la física del BESS y de los VE, la ausencia de valores no finitos, la reanudación exacta y la regla de decisión de las hipótesis. La validación del software no sustituye las etapas de la campaña ni el análisis estadístico del capítulo 5.

## 4.9 Correspondencia entre objetivos y escenarios

OE.1 se operacionaliza con el escenario E1 y el eje de flexibilidad; OE.2, con E2 y el eje de CO₂; OE.3, con E3 y el eje de costo; el OG integra los tres. La correspondencia completa con las hipótesis, las pruebas y las secciones de resultados está en la matriz de consistencia del capítulo 1.
