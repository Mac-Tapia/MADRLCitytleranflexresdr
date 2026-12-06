# Capítulo 1. Planteamiento del problema

## 1.1 Descripción de la realidad problemática

Las comunidades inteligentes integran recursos energéticos distribuidos (DER): generación fotovoltaica (FV) en cubierta, sistemas de almacenamiento en baterías (BESS), puntos de carga de vehículos eléctricos (VE) y climatización controlable. Coordinar esos recursos bajo observabilidad parcial es un problema de decisión secuencial que afecta a la vez la flexibilidad de la demanda agregada, las emisiones de carbono y el costo de la energía (Nweye et al., 2022; Vázquez-Canteli & Nagy, 2019b).

El caso de estudio es el Sistema Eléctrico Aislado de Iquitos (Loreto, Perú). A diferencia de las redes interconectadas, Iquitos no está conectado al Sistema Eléctrico Interconectado Nacional y se abastece con centrales térmicas que queman petróleo residual y diésel; su factor de emisión es, por tanto, el de sus propias centrales, que se calcula con el combustible consumido y la energía producida que publica el Ministerio de Energía y Minas (MINEM, s. f.-a, s. f.-b) y los factores por defecto del IPCC (Intergovernmental Panel on Climate Change [IPCC], 2006). La distribuidora local es Electro Oriente S.A., cuya facturación combina un cargo por energía y un cargo por potencia asociado a la máxima demanda en el bloque de punta.

El problema se presenta en tres dimensiones:

- **Flexibilidad energética.** Sin una gestión coordinada de los DER, la demanda agregada de los edificios presenta picos coincidentes, rampas pronunciadas y un factor de carga bajo, lo que obliga al sistema aislado a mantener generación térmica de reserva.
- **Emisiones de CO₂.** En un sistema térmico aislado, cada kilovatio-hora importado de la red se traduce en emisiones; la FV, el BESS y la descarga de las camionetas bidireccionales pueden reducir esa importación, y la sustitución de vehículos de combustión por VE reduce además las emisiones de escape.
- **Costos energéticos.** El cargo por potencia en el bloque de punta crea incentivos para la flexibilidad, pero las respuestas no coordinadas de cada edificio pueden producir resultados colectivos subóptimos.

## 1.2 Formulación del problema

La literatura evalúa, en general, algoritmos individuales sobre dimensiones aisladas y en entornos distintos. No se dispone de un marco comparativo que evalúe HAPPO (Kuba et al., 2022), MATD3 (Fujimoto et al., 2018) y MAAC (Iqbal & Sha, 2019) con una misma formulación descentralizada y parcialmente observable, un mismo esquema de entrenamiento centralizado con ejecución descentralizada, una misma función de recompensa y un mismo conjunto de datos, aplicados a la vez a la flexibilidad, el CO₂ y el costo, y menos aún en un sistema eléctrico aislado.

### 1.2.1 Problema general

<!-- tesis:literal id=PG -->

### 1.2.2 Problemas específicos

<!-- tesis:literal id=PE.1 -->

<!-- tesis:literal id=PE.2 -->

<!-- tesis:literal id=PE.3 -->

## 1.3 Objetivos

### 1.3.1 Objetivo general

<!-- tesis:literal id=OG -->

### 1.3.2 Objetivos específicos

<!-- tesis:literal id=OE.1 -->

<!-- tesis:literal id=OE.2 -->

<!-- tesis:literal id=OE.3 -->

## 1.4 Hipótesis

### 1.4.1 Hipótesis general

<!-- tesis:literal id=H0G -->

<!-- tesis:literal id=H1G -->

### 1.4.2 Hipótesis específicas

<!-- tesis:literal id=HE10 -->

<!-- tesis:literal id=HE11 -->

<!-- tesis:literal id=HE20 -->

<!-- tesis:literal id=HE21 -->

<!-- tesis:literal id=HE30 -->

<!-- tesis:literal id=HE31 -->

## 1.5 Matriz de consistencia

Cada problema específico se corresponde con un objetivo, un par de hipótesis, un escenario de ponderación de la recompensa y un eje de indicadores; el problema general se contrasta por pruebas cerradas sobre las tres hipótesis específicas. La matriz siguiente se genera desde la fuente única de la tesis y fija el orden de los capítulos 3, 5, 6 y 7.

<!-- tesis:matriz_consistencia -->

## 1.6 Justificación

- **Técnica.** La tesis ofrece una evaluación comparativa unificada de HAPPO, MATD3 y MAAC bajo un mismo proceso de decisión descentralizado y parcialmente observable, con el mismo conjunto de datos y la misma función de recompensa.
- **Ambiental.** Identificar el algoritmo que reduce las emisiones en un sistema térmico aislado contribuye a su descarbonización.
- **Económica.** Los resultados orientan la reducción de la factura eléctrica de los edificios (energía y cargo por potencia en el bloque de punta).
- **Metodológica.** El estudio combina un diseño factorial con semillas independientes como réplicas, pruebas no paramétricas con control de la multiplicidad y una capa experimental reproducible sobre CityLearn v2 (Nweye et al., 2024).
- **Social.** Una comunidad flexible y de menor costo beneficia a los usuarios institucionales y apoya la transición energética de la Amazonía peruana.

## 1.7 Alcances y limitaciones

### 1.7.1 Alcances

- **Temático:** comparación de HAPPO, MATD3 y MAAC en indicadores de flexibilidad, CO₂ y costo, frente a una referencia sin control y un control basado en reglas.
- **Espacial:** edificios reales de Iquitos con facturas medidas en todo el periodo, simulados en CityLearn v2 con la capa experimental CityLearn v3.
- **Temporal:** tres años horarios, 2023 a 2025, divididos en entrenamiento (2023), validación (2024) y prueba (2025).
- **Metodológico:** estudio cuantitativo, aplicado y cuasiexperimental factorial, basado en simulación (capítulo 3).

### 1.7.2 Limitaciones

- No se modela la red eléctrica física; los resultados no constituyen validación de un despliegue real.
- CityLearn v3 es una extensión experimental de la tesis, no una versión oficial de CityLearn.
- Los perfiles horarios de cada edificio se obtienen de su facturación mensual medida; conservan la energía de cada mes, pero la forma horaria es modelada.
- La FV ocupa el techo útil de cada edificio y algunos edificios superan el tope de potencia del proyecto de Reglamento de Generación Distribuida, que no está vigente (MINEM, 2024); la exportación de energía, incluida la de las camionetas bidireccionales, se valora al precio en barra efectivo del sistema aislado de Iquitos, como supuesto de diseño sin base legal vigente.
- El diseño se limita a tres algoritmos; otras familias, como la factorización de valor, quedan fuera del alcance.
- Se excluyen el despliegue en campo, los sujetos humanos, el despacho económico de la generación y el análisis de estabilidad de la red.

## 1.8 Estructura de la tesis

El capítulo 2 presenta el marco teórico; el capítulo 3, la metodología; el capítulo 4, el desarrollo e implementación de la propuesta; el capítulo 5, los resultados en el orden del plan de análisis; el capítulo 6, las conclusiones por objetivo, y el capítulo 7, las recomendaciones. Los anexos incluyen la trazabilidad de las decisiones de diseño.

<!-- campana:resultados:inicio -->
<!-- campana:resultados:fin -->
