# Portada

::: {custom-style="caratula"}
UNIVERSIDAD NACIONAL DE INGENIERÍA

UNIDAD DE POSGRADO DE LA FACULTAD DE INGENIERÍA INDUSTRIAL Y DE SISTEMAS

TESIS

<!-- tesis:titulo -->

PARA OPTAR EL GRADO ACADÉMICO DE MAESTRO CON MENCIÓN EN: INTELIGENCIA ARTIFICIAL

ELABORADA POR:

BACH. TAPIA CCOYSO, MAC

BACH. ZAMBRANO JOVE, SERGIO MAURICIO

ASESOR:

DR. ZELA MORAYA, WESTER EDISON

LIMA – PERÚ

2026
:::

# Dedicatoria

A mi familia, por el apoyo incondicional durante este camino de formación académica; a los docentes y colegas de la Universidad Nacional de Ingeniería, por impulsar la investigación aplicada en sistemas eléctricos inteligentes; y a la comunidad académica de Iquitos, cuyo contexto energético motivó el presente estudio.

# Agradecimientos

Se agradece a la Unidad de Posgrado de la Facultad de Ingeniería Industrial y de Sistemas de la Universidad Nacional de Ingeniería, al asesor de la tesis y a las instituciones de Iquitos cuyas facturas eléctricas medidas, emitidas por la distribuidora Electro Oriente S.A., permitieron construir el caso de estudio. Se reconoce también a los autores de CityLearn, HARL, off-policy, MAAC y Micro-Grids, cuyo software abierto es la base de la implementación.

# Resumen

La coordinación de recursos energéticos distribuidos en comunidades de edificios exige decidir, hora a hora y con información local, cuándo cargar o descargar baterías, cuánto cargar los vehículos eléctricos y cómo operar la climatización, de modo que se compongan tres objetivos en tensión: la flexibilidad de la demanda agregada, las emisiones de CO₂ y el costo de la energía. La tesis compara tres algoritmos de aprendizaje por refuerzo profundo multiagente, HAPPO, MATD3 y MAAC, en una comunidad inteligente heterogénea de edificios reales de Iquitos, abastecida por un sistema eléctrico aislado de generación térmica. El problema se formula como un proceso de decisión de Markov descentralizado y parcialmente observable, con entrenamiento centralizado y ejecución descentralizada, sobre una capa experimental propia (CityLearn v3) construida encima del simulador CityLearn v2. El conjunto de datos se construye desde las facturas eléctricas medidas de cada edificio, el clima local, el factor de emisión medido del sistema aislado, baterías dimensionadas por optimización lineal y una capa de vehículos eléctricos en la que motos y mototaxis solo cargan y las camionetas son bidireccionales. El diseño es cuasiexperimental factorial de <!-- tesis:dato clave=n_algoritmos --> algoritmos por <!-- tesis:dato clave=n_escenarios --> escenarios de ponderación (flexibilidad, CO₂ y costo), con <!-- tesis:dato clave=semillas_confirmacion --> semillas independientes por celda en la etapa confirmatoria y <!-- tesis:dato clave=n_kpis --> indicadores de desempeño agrupados por eje. Las hipótesis se contrastan con pruebas no paramétricas pareadas por semilla (Friedman con valor p por permutación y Wilcoxon frente a la referencia sin control, con corrección de Holm) y el algoritmo de mejor desempeño global se selecciona por hipervolumen.

<!-- tesis:resumen_resultados -->

**Palabras clave:** aprendizaje por refuerzo multiagente, Dec-POMDP, CityLearn, flexibilidad energética, sistema eléctrico aislado.

# Abstract

Coordinating distributed energy resources in building communities requires deciding, hour by hour and with local information only, when to charge or discharge batteries, how much to charge electric vehicles and how to operate air conditioning, so that three conflicting objectives are traded off: the flexibility of the aggregate demand, CO₂ emissions and energy cost. This thesis compares three multi-agent deep reinforcement learning algorithms, HAPPO, MATD3 and MAAC, in a heterogeneous smart community of real buildings in Iquitos, Peru, supplied by an isolated thermal power system. The problem is formulated as a decentralized partially observable Markov decision process with centralized training and decentralized execution, on an experimental layer (CityLearn v3) built on top of the CityLearn v2 simulator. The dataset is built from the measured electricity bills of each building, local weather, the measured emission factor of the isolated system, batteries sized by linear optimization and an electric vehicle layer in which motorcycles and mototaxis only charge and pickups are bidirectional. The design is a quasi-experimental <!-- tesis:dato clave=n_algoritmos -->-by-<!-- tesis:dato clave=n_escenarios --> factorial (algorithm by weighting scenario: flexibility, CO₂ and cost), with <!-- tesis:dato clave=semillas_confirmacion --> independent seeds per cell in the confirmatory stage and <!-- tesis:dato clave=n_kpis --> performance indicators grouped by axis. Hypotheses are tested with non-parametric tests paired by seed (Friedman with permutation p-values and Wilcoxon against the no-control reference, with Holm correction) and the best overall algorithm is selected by hypervolume.

<!-- tesis:abstract_resultados -->

**Keywords:** multi-agent reinforcement learning, Dec-POMDP, CityLearn, energy flexibility, isolated power system.

# Índice de tablas

<!-- tesis:indice tipo=tablas -->

# Índice de figuras

<!-- tesis:indice tipo=figuras -->
