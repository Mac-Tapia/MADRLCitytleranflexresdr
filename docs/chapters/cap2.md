# Capítulo 2. Marco teórico

## 2.1 Antecedentes de la investigación

La revisión comprende investigaciones sobre control de comunidades de edificios con aprendizaje por refuerzo, organizadas en los tres ejes de la tesis y en un eje transversal metodológico.

### 2.1.1 Flexibilidad energética con aprendizaje por refuerzo multiagente

El entorno de referencia proviene de la línea CityLearn. Vázquez-Canteli et al. (2019) presentaron CityLearn como entorno de respuesta de la demanda para varios edificios, y Vázquez-Canteli et al. (2020) estandarizaron sus indicadores de pico, rampa y factor de carga. Nweye et al. (2024) consolidaron CityLearn v2, que integra VE, almacenamiento, FV, confort térmico y señales de carbono, y que es la base de la capa experimental de esta tesis. Nweye et al. (2022) identificaron los desafíos del aprendizaje multiagente en edificios interactivos con la red (generalización, escalabilidad, observabilidad parcial y no estacionariedad), que motivan la formulación descentralizada y parcialmente observable. Sobre esa línea, Pinto et al. (2021) coordinaron con aprendizaje profundo la gestión de un grupo de edificios; Pigott et al. (2022) añadieron restricciones de la red de distribución, y Savino et al. (2025) escalaron el control multiagente con atención a distritos residenciales grandes. Nweye et al. (2023a) demostraron aprendizaje multiagente fuera de línea y por transferencia en un distrito de edificios reales; Xie et al. (2023) mostraron que la atención multiagente mejora la coordinación de la respuesta de la demanda, y Hribar et al. (2025) mejoraron la autonomía energética de distritos de energía positiva frente al control por reglas.

### 2.1.2 Reducción de emisiones de CO₂

Liu et al. (2022) aplicaron aprendizaje multiagente a edificios con FV y almacenamiento; Ye et al. (2025) y Ma et al. (2025) propusieron aprendizaje multiagente seguro con restricciones de carbono en redes de distribución y microrredes, y Sarkar et al. (2024) desplazaron cargas hacia periodos de menor intensidad de carbono. En un sistema térmico aislado con un factor de emisión anual, el desplazamiento horario no reduce por sí mismo las emisiones de red: estas dependen de la energía importada, que el control reduce mediante la FV, el almacenamiento y la descarga de las camionetas bidireccionales. A ello se suma la reducción directa por la sustitución de vehículos de combustión por VE.

### 2.1.3 Optimización de costos energéticos

Shojaeighadikolaei et al. (2022) y Fang et al. (2021) estudiaron la gestión distribuida y la respuesta de la demanda con esquemas cooperativos; Gao et al. (2023) aplicaron una variante multiagente del actor-crítico suave a la programación colaborativa de microrredes; Xiong et al. (2024) gestionaron el almacenamiento con tarifas horarias, y Zhang et al. (2023) y Chen, He et al. (2024) coordinaron la carga bidireccional de VE con restricciones de estado de carga y degradación. En Iquitos, la señal de costo es la factura medida de cada edificio, con un cargo por energía y un cargo por potencia sobre la máxima demanda del bloque de punta.

### 2.1.4 Brecha de conocimiento

Ningún antecedente compara HAPPO, MATD3 y MAAC en condiciones idénticas (mismo proceso de decisión, mismo esquema de entrenamiento, misma recompensa multiobjetivo y mismo conjunto de datos) para los tres ejes a la vez, ni en un sistema eléctrico aislado. Además, las implementaciones de referencia de esos algoritmos se desarrollaron en dominios de juegos y partículas, no para el control de recursos eléctricos. La contribución de la tesis es triple: la adecuación de cada algoritmo al problema energético, la capa experimental CityLearn v3 que formaliza ese contrato sobre CityLearn v2 y la comparación unificada en Iquitos.

## 2.2 Bases teóricas

### 2.2.1 Aprendizaje por refuerzo y aprendizaje multiagente

El aprendizaje por refuerzo se formaliza como un proceso de decisión de Markov ⟨S, A, T, R, γ⟩ en el que un agente aprende una política que maximiza el retorno descontado (Sutton & Barto, 2018). El actor-crítico suave maximiza además la entropía de la política (Haarnoja et al., 2018). Cuando varios agentes aprenden a la vez, cada uno percibe un entorno no estacionario, porque las políticas de los demás cambian durante el aprendizaje.

### 2.2.2 Proceso de decisión de Markov descentralizado y parcialmente observable

El Dec-POMDP modela la decisión cooperativa bajo observabilidad parcial (Oliehoek & Amato, 2016). Se escribe como la tupla

$$
\mathcal{M}=\langle\mathcal{I},\mathcal{S},\{\mathcal{A}_i\}_{i\in\mathcal{I}},\mathcal{T},R,\{\mathcal{O}_i\}_{i\in\mathcal{I}},\Omega,\gamma,H,b_0\rangle
$$

con el objetivo cooperativo

$$
J(\boldsymbol\pi)=\mathbb{E}\Big[\sum_{t=0}^{H-1}\gamma^{t}R(s_t,\mathbf{a}_t)\Big],\qquad \boldsymbol\pi=(\pi_1,\ldots,\pi_N),\;\pi_i(a_i\mid o_i),
$$

donde \(\mathcal{I}=\{1,\ldots,N\}\) son los agentes, \(\mathcal{S}\) el estado, \(\mathcal{A}_i\) las acciones locales, \(\mathcal{T}\) la transición, \(R\) la recompensa común, \(\mathcal{O}_i\) las observaciones locales, \(\Omega\) la función de observación, \(\gamma\) el descuento, \(H\) el horizonte y \(b_0\) la distribución inicial.

En la tesis hay un agente por edificio. La observación local reúne el calendario, el clima, el estado térmico y eléctrico del edificio, el estado de carga del BESS, la agregación por clase de los VE conectados y en espera, el estado de la factura del mes y la potencia del punto de conexión del distrito con la red pública. La acción local combina el BESS, el equipo de aire acondicionado y una acción por toma de VE, cada una en una rejilla de cinco niveles. La transición es la física horaria de CityLearn v2 y de la capa v3; el horizonte es un año horario, cuyo fin es un límite de tiempo y no un estado absorbente (Pardo et al., 2018). Las dimensiones de observación y acción de cada agente dependen del número de clases de VE y de tomas del edificio, y se leen del entorno construido:

<!-- tesis:decpomdp -->

La formulación descentralizada responde a tres hechos: cada edificio observa solo su estado; la calidad de la política conjunta depende del pico, la rampa, las emisiones y el costo del distrito, y los edificios son heterogéneos en tamaño, horario, cargas y flota.

### 2.2.3 Entrenamiento centralizado con ejecución descentralizada

En el esquema de entrenamiento centralizado con ejecución descentralizada (CTDE), un crítico con información conjunta guía el aprendizaje, mientras cada actor \(\pi_i(a_i\mid o_i)\) decide solo con su observación local (Lowe et al., 2017). Tras el entrenamiento, el crítico se descarta y los edificios no se comunican. En HAPPO y MATD3 el crítico recibe el estado del distrito, formado por las observaciones de todos los agentes y por tres acumuladores diarios que hacen markoviana la recompensa de flexibilidad; en MAAC, cada crítico atiende a las observaciones y acciones de los demás agentes mediante atención (Iqbal & Sha, 2019).

### 2.2.4 Algoritmos de aprendizaje por refuerzo profundo multiagente

- **HAPPO** (Kuba et al., 2022; Zhong et al., 2024) actualiza las políticas de los agentes de forma secuencial con una región de confianza recortada del tipo PPO (Schulman et al., 2017). La mejora monótona está demostrada para la actualización exacta; la implementación, con ventajas estimadas y crítico aproximado, no la garantiza. Representa la familia en política.
- **MATD3** extiende TD3 (Fujimoto et al., 2018) al caso multiagente, con dos críticos, actualización retardada del actor y suavizado del objetivo. Representa la familia fuera de política determinista.
- **MAAC** (Iqbal & Sha, 2019) usa un crítico con atención de varias cabezas que selecciona a qué agentes atender y maximiza la entropía de la política (Haarnoja et al., 2018). Con acciones discretas por rama (Tavakoli et al., 2018), la entropía se pondera por rama (Christodoulou, 2019). Representa la familia fuera de política estocástica.

Los tres algoritmos cubren así las tres familias principales del aprendizaje multiagente cooperativo con acciones continuas o discretizadas. Un cuarto algoritmo de la familia de actor-crítico con entropía máxima se evaluó en una etapa preliminar del proyecto (2026) y se retiró del diseño; queda como trabajo futuro.

## 2.3 CityLearn v2 y la capa experimental CityLearn v3

CityLearn v2 (Nweye et al., 2024) simula, hora a hora, edificios con cargas, FV, almacenamiento eléctrico y térmico, bomba de calor, VE y confort, y calcula indicadores de desempeño frente a una referencia. La capa CityLearn v3 de la tesis no es una versión oficial: es una extensión que conserva la física y los indicadores de CityLearn v2 y añade el contrato experimental del estudio, es decir, el entorno descentralizado y parcialmente observable con su estado para el crítico, la cola de VE por clase con descarga bidireccional y exportación, la factura con cargo por potencia, la curva de la batería del catálogo, la recompensa multiobjetivo con sus escenarios y los indicadores adicionales de los tres ejes.

## 2.4 Control por edificio

La figura siguiente resume el control de cada edificio: el entorno físico de CityLearn v2 (edificio, recursos distribuidos, red y comunidad), la interfaz actor-crítico del entrenamiento centralizado y la ejecución descentralizada.

<!-- tesis:figura id=control -->

## 2.5 Recompensa multiobjetivo

La recompensa de cada edificio combina tres componentes acotados, uno por eje, más restricciones de servicio:

$$
r_i(t)=w_F\,F(t)+w_C\,\omega^{C}_i\,C_i(t)+w_{\$}\,\omega^{\$}_i\,K_i(t)+0{,}25\,\mathrm{EV}_i(t)-0{,}10\,B_i(t)-0{,}25\,\Theta_i(t)
$$

- **Flexibilidad** \(F(t)\), común a todos los edificios: el incremento del pico diario de la potencia del distrito, la rampa horaria y el incremento del complemento del factor de carga diario, con pesos de un tercio.
- **CO₂** \(C_i(t)\): la mitad corresponde a las emisiones de red (energía neta e importada por el factor de emisión del sistema aislado) y la otra mitad a las emisiones de escape evitadas por los VE en los kilómetros que su batería sirve, frente al vehículo de combustión de su clase.
- **Costo** \(K_i(t)\): el costo neto de la energía, con la importación al precio de compra y la exportación al precio en barra efectivo del sistema aislado, y el aumento del cargo por potencia del mes en el bloque de punta.
- **Restricciones**: el déficit de servicio de los VE, el uso del BESS y la temperatura interior por encima de la consigna en horas ocupadas.

Cada término se normaliza por su magnitud media en una corrida sin control del mismo año, de modo que, sin control, cada eje ponderado aporta en media su peso. El aumento del cargo por potencia y las emisiones de escape evitadas se producen en pasos aislados (el paso que eleva el pico del mes y el paso en que se cuenta un viaje servido), así que la recompensa no los entrega de golpe: los acumula como un saldo pendiente del edificio, entrega en cada paso como máximo diez veces su referencia y entrega el resto en el último paso del episodio, sin cambiar el total; el saldo pendiente forma parte de la observación de cada agente, para que la recompensa siga dependiendo solo de lo observado. La recompensa común es la media de las recompensas de los edificios. Los pesos \((w_F, w_C, w_{\$})\) definen los escenarios: E1 prioriza la flexibilidad, E2 el CO₂ y E3 el costo, con una jerarquía compensatoria de pesos 0,60, 0,25 y 0,15 que rota entre ejes (capítulo 3). La escalarización lineal con vectores de preferencia es habitual en la gestión energética con aprendizaje por refuerzo (Lu et al., 2022), y cada vector de preferencia define una política entrenada por separado.

## 2.6 Definición de términos básicos

- **Comunidad inteligente heterogénea:** conjunto de edificios con recursos distribuidos controlables y perfiles de uso distintos, que comparten un punto de conexión con la red pública.
- **Flexibilidad energética:** capacidad de la comunidad para modificar su demanda agregada, medida por indicadores de pico, rampa, factor de carga y uso de la FV propia.
- **Factor de emisión del sistema aislado:** cociente entre el CO₂ del combustible quemado por las centrales del sistema y la energía que producen en el año.
- **Referencia sin control:** corrida del mismo año en la que el almacenamiento no se despacha y los VE cargan sin gestión, con las mismas entradas exógenas.
- **Control basado en reglas (RBC):** controlador de referencia que fija las acciones según la hora del día.
- **Semilla:** inicialización aleatoria de un entrenamiento independiente; es la unidad de replicación del diseño.
