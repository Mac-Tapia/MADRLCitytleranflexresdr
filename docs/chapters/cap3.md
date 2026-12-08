# Capítulo 3. Metodología

Este capítulo describe el enfoque que sustenta la respuesta al objetivo general y a los objetivos específicos OE.1 (flexibilidad energética), OE.2 (emisiones de CO₂) y OE.3 (costos energéticos). El estudio compara tres algoritmos de aprendizaje por refuerzo profundo multiagente en una comunidad simulada de edificios reales de Iquitos mediante un diseño cuasiexperimental de simulación computacional.

## 3.1 Tipo, nivel y diseño de investigación

- **Enfoque:** cuantitativo (Hernández-Sampieri & Mendoza, 2018).
- **Tipo:** aplicada (Arias, 2020; Tamayo y Tamayo, 2004).
- **Nivel:** explicativo-comparativo, con un componente descriptivo de los indicadores.
- **Diseño:** cuasiexperimental factorial de algoritmo por escenario. Se manipula de manera deliberada la variable independiente (algoritmo y vector de pesos de la recompensa) bajo un protocolo fijo; no hay asignación aleatoria de unidades naturales ni sujetos humanos, por lo que no corresponde a un experimento puro (Campbell & Stanley, 1963; Shadish et al., 2002). Cada celda se replica con semillas independientes.
- **Método:** modelamiento computacional descentralizado y parcialmente observable con entrenamiento centralizado y simulación en CityLearn (Oliehoek & Amato, 2016; Lowe et al., 2017; Nweye et al., 2024), con contraste no paramétrico entre algoritmos.

<!-- tesis:diseno -->

Los escenarios se definen por el vector de pesos \((w_F, w_C, w_{\$})\) de la recompensa en el orden flexibilidad, CO₂ y costo: E1 = (0,60; 0,15; 0,25), E2 = (0,25; 0,60; 0,15) y E3 = (0,15; 0,25; 0,60). Cada fila suma uno, el peso dominante supera la suma de los otros dos y cada objetivo recibe una vez cada nivel, de modo que la intensidad de preferencia es comparable entre escenarios. La escalarización es una suma ponderada jerarquizada y compensatoria, no una optimización lexicográfica (Huy et al., 2023; Tostado-Véliz et al., 2022); los objetivos secundarios pueden compensar parcialmente el deterioro del dominante, y la necesidad de evaluar por separado los compromisos técnicos, ambientales y económicos se recoge en estudios afines (Jiménez Perdomo & González Escobar, 2024; Mayanti et al., 2021).

## 3.2 Variables y operacionalización

- **Variable independiente:** el tratamiento, definido por el algoritmo (HAPPO, MATD3 o MAAC) y el escenario de ponderación (E1, E2 o E3).
- **Variable dependiente:** el desempeño en la coordinación energética multiobjetivo, medido por la ganancia orientada de cada indicador frente a la referencia, agrupada en tres ejes.
- **Variables de control:** el conjunto de datos, el normalizador de observaciones ajustado solo con el año de entrenamiento, el horizonte anual, la función de recompensa, la rejilla de hiperparámetros y el presupuesto de episodios de cada etapa.

La ganancia de un indicador con sentido «menor es mejor» es \(g=(b-c)/|b|\), con \(c\) el valor bajo control y \(b\) el de la referencia; con sentido «mayor es mejor» el signo se invierte. Con referencia nula la ganancia no se define. La ganancia de la factura se calcula sobre su parte controlable (energía más demanda), sin el cargo fijo.

<!-- tesis:operacionalizacion -->

## 3.3 Unidad de análisis, población y muestra

- **Unidad de análisis:** la comunidad simulada de edificios de Iquitos, con un agente por edificio.
- **Población:** comunidades de edificios con recursos distribuidos controlables en sistemas eléctricos aislados.
- **Muestreo:** no probabilístico e intencional, justificado por la disponibilidad de facturas medidas de los edificios en todo el periodo y por la pertinencia de los tres algoritmos (Hernández-Sampieri & Mendoza, 2018).
- **Unidad de replicación:** la semilla, es decir, un entrenamiento independiente. Los episodios, las horas, los edificios y los indicadores no son réplicas (Hurlbert, 1984).

La muestra de entrenamientos por etapa es la siguiente:

<!-- tesis:etapas -->

## 3.4 Datos: conjunto de datos de Iquitos

El conjunto de datos se construye desde datos primarios del sitio y no adopta conjuntos preexistentes de CityLearn, por las condiciones de Iquitos: red aislada, generación térmica, clima ecuatorial sin calefacción y facturas medidas de cada edificio.

<!-- tesis:campana -->

- **Edificios.** Solo se incluyen los edificios con facturas medidas en todo el periodo. Cada edificio se identifica con el código del conjunto de datos, de Building_0 en adelante, junto con su nombre real, y conserva su propio horario de operación; ningún edificio se clasifica por tipo de uso.
- **Horizonte.** Tres años horarios (2023 a 2025), divididos en entrenamiento (2023), validación (2024) y prueba (2025).
- **Cargas.** Los perfiles horarios se obtienen de la factura mensual medida de cada edificio y conservan su energía mensual.
- **Climatización.** La potencia nominal del aire acondicionado es la capacidad térmica del inventario dividida por un COP de diseño de 3,28, el mínimo de ASHRAE 90.1 para equipos comerciales enfriados por aire.
- **Fotovoltaica.** Los módulos ocupan el área útil del techo de cada edificio y su perfil horario se calcula con pvlib (Holmgren et al., 2018) y el clima del sitio (National Aeronautics and Space Administration, 2024). La inversión es de 0,7025 USD/Wp con IGV, el presupuesto de la Central Solar Planta Fotovoltaica Milagros de Iquitos (16 861 120,18 USD para 24 MWdc; Informe N.° 004-2024-MINEM/DGE-DCE, anexo de la Resolución Directoral N.° 0001-2024-MINEM/DGE). Es una cota inferior para FV en techo, cubierta por la sensibilidad de ±30 %; la central Rubí costó 0,92 USD/Wp (OSINERGMIN, 2019).
- **Almacenamiento.** El BESS de cada edificio es el óptimo de un programa lineal de dimensionamiento de microrredes (Balderrama & Quoilin, s. f.) con el módulo de catálogo PowerPlus LiFe2433P y costos de NREL (National Renewable Energy Laboratory [NREL], 2024); su comportamiento en la simulación sigue las curvas de la ficha técnica.
- **Vehículos eléctricos.** La flota por clase sale de las plazas de estacionamiento del inventario, una ocupación de punta de 0,85 (Shoup, 2005; Portland Bureau of Transportation, 2018), la composición del parque de Iquitos (CONAM, 2006; Municipalidad Provincial de Maynas, 2011) y una penetración del 5 % para camionetas (MINAM, 2019) y del 1 % para motos y mototaxis, este último un supuesto de diseño extrapolado de Robinson et al. (2022). Motos y mototaxis solo cargan; las camionetas son bidireccionales y pueden descargar hacia el edificio y exportar a la red. Las llegadas son diarias y el umbral de inicio de carga sigue a Franke y Krems (2013).
- **Emisiones.** El factor de emisión de la red es el del sistema aislado, calculado con el combustible consumido y la energía producida por sus centrales (MINEM, s. f.-a, s. f.-b) y los factores del IPCC (2006); para 2025 se usa el último año publicado. El diésel comercial del Perú es Diésel B5, con 5 % de biodiésel (Decreto Supremo N.° 021-2007-EM y sus modificatorias), y el CO₂ de esa fracción biogénica no se suma al total del sector energía (IPCC, 2006); por eso solo cuenta el 95 % fósil del diésel. El Residual N.° 6, que es el 97 % a 99 % del combustible de las centrales de Iquitos, no lleva biodiésel. El mismo criterio rige el CO₂ directo de la camioneta diésel, de modo que el CO₂ directo e indirecto del eje ambiental usan un solo combustible de referencia. Las emisiones directas evitadas por cada clase de VE usan el consumo de su vehículo de combustión equivalente (Unidad de Planeación Minero Energética [UPME], 2026; Rodríguez-Perez & Estrada-Ramírez, 2024; Toyota, 2025) y los factores de combustible del inventario nacional (Ministerio de Transportes y Comunicaciones [MTC] y Ministerio del Ambiente [MINAM], 2023).
- **Tarifa.** El costo es la factura medida de cada edificio: precio de energía, cargo por potencia en el bloque de punta y tipo de cambio mensual. La exportación se paga al precio en barra efectivo de Electro Oriente en media tensión de la hoja mensual de Osinergmin vigente en cada hora. En un sistema aislado, el precio en barra es el costo medio eficiente de generación y transmisión (Ley N.° 28832, art. 30), que el Mecanismo de Compensación para Sistemas Aislados reduce al precio efectivo (Informe N.° 216-2026-GRT de OSINERGMIN, sec. 6). En ninguna hora el crédito supera el precio de energía que el edificio paga al comprar: algunas hojas de 2023 ponen el precio efectivo por encima de ese cargo, y pagar más por el kWh vendido que por el comprado premiaría revender energía de la red. Ese único precio paga el excedente fotovoltaico, la descarga del BESS y la descarga V2G de las camionetas, porque la simulación liquida el neto del edificio; el mismo precio acredita la exportación en el dimensionamiento de FV y BESS y en los términos de costo de la recompensa, cuyo peso por prioridad (E1, E2, E3) no cambia.
- **Compuertas.** El conjunto de datos solo se usa si supera las compuertas de validación (balances de energía, metas mensuales de las facturas y ausencia de valores no finitos) registradas en su certificado de aceptación.

Todos los datos de construcción, con su valor, su origen y su fuente o el motivo del supuesto, se recogen en el cuadro siguiente.

<!-- tesis:parametros_dataset -->

<!-- tesis:edificios -->

<!-- tesis:figura id=dataset_der -->

## 3.5 Técnicas e instrumentos

### 3.5.1 Técnicas de recolección

Cada entrenamiento registra su configuración, su evidencia de aprendizaje por episodio, su certificado de finalización y sus puntos de control. Las evaluaciones congeladas de las etapas de confirmación y sensibilidad guardan además la traza por paso de cada candidato (los tres algoritmos, el control por reglas y la referencia sin control), con su suma de verificación.

### 3.5.2 Técnicas de análisis

Las pruebas son no paramétricas por diseño (α = 0,05) y se aplican siempre, sin depender de una prueba de normalidad: con 12 semillas la prueba de Shapiro-Wilk tiene poca potencia y no puede justificar la elección, por lo que se informa solo como dato informativo. La unidad de replicación es la semilla, alineada por su identificador entre algoritmos. Los pasos del análisis siguen el orden del capítulo 5:

<!-- tesis:plan_analisis -->

- **Estadística descriptiva.** Por algoritmo, escenario e indicador: n, media, desviación estándar, mediana, rango intercuartílico, mínimo, máximo, media intercuartílica (Agarwal et al., 2021) e intervalo de confianza al 95 % de la media (intervalo t e intervalo bootstrap BCa con 10 000 remuestreos; Efron, 1987).
- **Supuestos.** Shapiro-Wilk, Anderson-Darling y D'Agostino-Pearson, solo informativos.
- **Contraste de cada hipótesis específica.** La hipótesis alterna se respalda si se cumplen a la vez dos criterios: (C1) al menos un algoritmo mejora frente a la referencia sin control, con la prueba de Wilcoxon pareada de rangos con signo (p ajustado por Holm menor que α y biserial de rangos positiva; Kerby, 2014), y (C2) la prueba ómnibus de Friedman entre los tres algoritmos, con valor p por permutación dentro de cada semilla (20 000 permutaciones) y corrección de Holm sobre las tres pruebas ómnibus, es significativa (Demšar, 2006; Holm, 1979). Las comparaciones por pares usan Wilcoxon pareado con Holm; la W de Kendall y el δ de Cliff son descriptivos.
- **Hipótesis general.** Por pruebas cerradas: la hipótesis nula general es la intersección de las tres nulas específicas y se rechaza si se respalda al menos una alterna específica (Marcus et al., 1976).
- **Análisis factorial.** Interacción algoritmo por escenario con el ANOVA de rangos alineados (Wobbrock et al., 2011).
- **Selección multicriterio.** Entre los candidatos que pasan la compuerta de servicio, el de mayor hipervolumen del punto de medias de ganancia por eje en validación, con intervalo bootstrap BCa. Los algoritmos cuyo hipervolumen cae dentro del intervalo al 95 % del mejor se consideran empatados en desempeño y se desempatan con TOPSIS (Hwang & Yoon, 1981) de pesos iguales sobre cuatro criterios en los que menos es mejor: episodios hasta converger, dispersión entre semillas, horas de cómputo e incumplimiento del servicio. El TOPSIS sobre los tres ejes es solo descriptivo. Si las pruebas no detectan un ganador inferencial, el seleccionado se presenta sin superioridad estadística.
- **Intervalos.** Con n = 12 ningún intervalo alcanza el 95 % nominal en datos asimétricos; en simulación (`tools/eval/power_coverage_n12.py`, 1 000 réplicas), con datos normales la cobertura es 0,92 (percentil), 0,91 (BCa) y 0,95 (t), y con datos lognormales, 0,84, 0,86 y 0,86. Los intervalos se leen como descriptivos.
- **Potencia.** Para la prueba de Wilcoxon pareada bilateral exacta con diferencias normales de efecto estandarizado dz (100 000 réplicas, `tools/eval/power_coverage_n12.py`): con dz = 0,8 la potencia es 0,67 a α = 0,05 y 0,28 al umbral de Holm α/9 de una familia de nueve comparaciones; con dz = 1,2, 0,95 y 0,68; con dz = 0,5, 0,31 y 0,08. Un resultado no significativo no demuestra igualdad: solo se detectan con regularidad efectos grandes (Colas et al., 2018; Patterson et al., 2024; Gorsane et al., 2022).
- **Ajuste de hiperparámetros.** Por reducción sucesiva (Jamieson & Talwalkar, 2016; Li et al., 2018) con η = 3: un peldaño de baja fidelidad en E1 con las semillas de desarrollo y la etapa completa con las mejores configuraciones de cada algoritmo, evaluadas en validación, de acuerdo con la sensibilidad del aprendizaje por refuerzo a la semilla y a los hiperparámetros (Eimer et al., 2023).

### 3.5.3 Instrumentos

Python 3.9, PyTorch, CityLearn v2 con la capa CityLearn v3, las implementaciones de referencia HARL, off-policy y MAAC adaptadas al problema, y el analizador estadístico del proyecto. La rejilla de hiperparámetros de cada algoritmo se presenta en el capítulo 4.

## 3.6 Procedimiento experimental

1. Construcción y validación del conjunto de datos con sus compuertas.
2. Entrenamiento por etapas: piloto de 6 episodios por algoritmo con una compuerta de aprendizaje que decide por la tendencia de la recompensa frente al ruido entre semillas (la evaluación determinista frente a la referencia sin control se registra, término a término, pero no decide), cribado de hiperparámetros, ajuste completo, congelado de la configuración, una regla de parada que solo deja pasar a la confirmación si alguna configuración congelada supera a la referencia sin control en validación, confirmación y sensibilidad del peso dominante.
3. Evaluación congelada determinista en validación (2024) y prueba (2025), con la referencia sin control y el control por reglas en el mismo episodio y con las mismas entradas exógenas.
4. Análisis estadístico sobre la prueba de 2025 tras la selección en validación, en el orden del plan de análisis.
5. Selección de un único algoritmo de mejor desempeño global.
