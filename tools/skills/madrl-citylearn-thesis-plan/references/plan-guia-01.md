# Plan de tesis — Guía N.° 01 Metodológica, sección 5.1

Plan de Tesis de Maestría de Especialización o Profesionalizante. Estructura recuperada de la skill retirada (`guide-01-plan-structure.md`, `methodological-design.md`, `administration-and-quality.md`, ebb210a9^) y del plan `docs/thesis/PLAN_TESIS_MADRL_CITYLEARN_V3_IQUITOS.md` (aefd2ecd^). Usar exactamente estos encabezados.

## Carátula

Universidad Nacional de Ingeniería, logo, unidad o escuela de posgrado, título del plan, propósito (grado al que se opta), autor, asesor, lugar y fecha. El generador antiguo `tools/generate_plan_tesis_completo_v4.py` (3a14c204^) ponía otra universidad: no reutilizarlo.

## Datos generales

1. Título propuesto.
2. Nombre del graduando.
3. Nombre del asesor.
4. Área involucrada.
5. Lugar o institución donde se desarrolla el proyecto.
6. Duración estimada en meses, con fecha de inicio y de fin.

## Capítulo I. Planteamiento del problema

- **1.1 Diagnóstico.** Comunidad inteligente con FV, BESS, carga de VE y climatización en el Sistema Eléctrico Aislado de Iquitos; tres dimensiones: flexibilidad energética (carga controlada y no controlada según el horario de cada edificio), emisiones de CO₂ y costos (factura con cargo por demanda en punta). Limitación del estado del arte: falta una comparación factorial de familias MADRL en el mismo Dec-POMDP con CTDE.
- **1.2 Identificación y descripción del problema de estudio.**
  - 1.2.1 Antecedentes bibliográficos (matriz de la literatura, por eje y eje transversal MADRL).
  - 1.2.2 Formulación del problema: 1.2.2.1 general; 1.2.2.2 específicos (texto en `docs/chapters/cap1_objetivos.md`).
  - 1.2.3 Justificación y alcances: 1.2.3.1 justificación (científica, técnica, económica, ambiental, social, metodológica); 1.2.3.2 alcances (temático, espacial, temporal; despliegue físico fuera de alcance).

## Capítulo II. Objetivos

- 2.1 Objetivo general.
- 2.2 Objetivos específicos (OE.1 flexibilidad, OE.2 CO₂, OE.3 costos).
- 2.3 Hipótesis (H0G/H1G y HE por eje, con la regla de `configs/thesis/hypotheses.yaml`).

## Capítulo III. Marco teórico

- 3.1 Bases teóricas por eje (flexibilidad, CO₂, costos) y eje transversal (DRL, MADRL, Dec-POMDP, CTDE, HAPPO, MATD3, MAAC, HPO, CityLearn).
- 3.2 Definición de términos.

## Capítulo IV. Diseño metodológico

- 4.1 Tipo y nivel de investigación: cuantitativa, aplicada, explicativa; diseño experimental de simulación computacional, factorial 3×3 con semillas como réplicas.
- 4.2 Unidad de análisis: el distrito de edificios de Iquitos simulado en CityLearn v3 propuesto.
- 4.3 Población de estudio.
- 4.4 Tamaño de muestra (semillas por celda del factorial, justificar con potencia o con la regla vigente).
- 4.5 Selección de muestra.
- 4.6 Técnicas de recolección de datos (facturas medidas, clima, pvlib, inventario de edificios).
- 4.7 Técnicas e instrumentos de análisis (KPI, Friedman, Holm, cierre de pruebas, ART ANOVA del factorial, Pareto e hipervolumen).
- 4.8 Etapas de intervención (piloto, cribado, HPO, confirmación, sensibilidad).
- 4.9 Construcción del dataset (de las facturas a CityLearn; pvlib, MicroGrids, prosumpy, evcc; puertas).
- 4.10 Arquitectura CityLearn v3 propuesto y formulación Dec-POMDP.
- 4.11 Escenarios E1/E2/E3, recompensa multiobjetivo y pesos.
- 4.12 Control por edificio y coordinación CTDE de distrito.

## Capítulo V. Administración del plan de tesis

- 5.1 Cronograma mensual por fases: preparatoria; diseño técnico y dataset; campaña (piloto, cribado, HPO, confirmación); análisis y cierre (redacción, artículos, sustentación).
- 5.2 Presupuesto: equipo, software (código abierto a costo cero), cómputo en la nube (Colab H100), bibliografía, publicación, asesoría, contingencia.
- 5.3 Financiamiento: fuente, autofinanciamiento, apoyo institucional, recursos de cómputo.

## Referencias bibliográficas y anexos

Lista APA única (`docs/chapters/referencias.md`). Anexos: matriz de consistencia, matriz de operacionalización, matriz bibliográfica, matriz de KPI por eje y algoritmo, arquitectura, función de recompensa, cadenas de búsqueda, glosario. Ver `matrices-y-calidad.md`.
