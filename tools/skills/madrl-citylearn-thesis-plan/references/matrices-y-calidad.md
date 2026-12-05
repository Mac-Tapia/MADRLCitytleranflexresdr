# Matrices y control de calidad

## Matriz de consistencia

Cadena vertical: problema general → PE.1–PE.3 → OG → OE.1–OE.3 → hipótesis → variables → dimensiones → indicadores → metodología → técnicas → instrumentos → resultados esperados. Los textos de PG, PE, OG, OE e hipótesis se copian de `docs/chapters/cap1_objetivos.md`, sin reescribirlos.

| Campo | Contenido vigente |
|---|---|
| Variable independiente | Algoritmo MADRL cooperativo (HAPPO, MATD3, MAAC) en CityLearn v3 propuesto, Dec-POMDP con CTDE |
| Factor de diseño | Escenario E1/E2/E3 (matrices de pesos sobre los 3 ejes) |
| Variable dependiente | Desempeño coordinado en flexibilidad energética, emisiones de CO₂ y costos |
| Metodología | Cuantitativa, aplicada, explicativa; experimental de simulación, factorial 3×3 |
| Técnicas | Simulación, KPI, Friedman con Holm y cierre de pruebas, ART ANOVA, Pareto e hipervolumen |
| Instrumentos | CityLearn v3 propuesto, backends HARL/MAAC/MATD3, Optuna, Python/PyTorch, dataset de Iquitos |
| Resultado esperado | Un único algoritmo adecuado, elegido en validación y confirmado en `test_2025` |

## Matriz de operacionalización

- **VI — capa MADRL:** formulación (Dec-POMDP: observaciones locales, acciones, recompensa), entrenamiento (CTDE, familia, HPO), cooperación (crítico de distrito, recompensa común).
- **VD — dimensión OE.1 flexibilidad:** pico, factor de carga, rampa, autoconsumo, importación, desplazamiento dentro y fuera del horario de cada edificio.
- **VD — dimensión OE.2 CO₂:** emisiones totales y evitadas frente a la referencia.
- **VD — dimensión OE.3 costos:** factura, cargo por demanda en punta, crédito de exportación.
- **Variables de control:** clima, facturas, horario propio de cada edificio, tarifa, factor de emisión, capacidades de FV, BESS y cargadores.

Los 26 KPI y su eje están en el código de evaluación; no reducirlos.

## Lista de calidad

1. Estructura de la Guía N.° 01 (plan) o del informe UNI (tesis).
2. Título exacto, sin siglas.
3. APA en todo el documento; ninguna cita sin referencia ni referencia sin cita.
4. Coherencia vertical: cada PE responde a una dimensión del diagnóstico; cada OE a su PE; el OG integra los tres.
5. Coherencia horizontal: cada dimensión de la VD con sus KPI, alineados con técnicas e instrumentos.
6. Solo HAPPO, MATD3 y MAAC; factorial 3×3; ningún edificio clasificado por tipo.
7. Ninguna cifra inventada; las pendientes dicen `por definir con la campaña vigente`.
8. Antecedentes reales, propuesta y resultados claramente separados.
9. Cronograma, presupuesto y financiamiento coherentes con las etapas de la campaña.
10. Sin restos de herramientas de redacción (prompts, notas internas) en los capítulos.
