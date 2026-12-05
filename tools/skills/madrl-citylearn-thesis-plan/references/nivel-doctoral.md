# Nivel doctoral — qué falta y con qué evidencia se cierra

El grado es de maestría (UNI). El propietario pide que la tesis tenga además todo lo que exige un doctorado. Los requisitos formales de la UNI (por ejemplo, un artículo publicado o aceptado) deben confirmarse en el reglamento vigente antes de afirmarlos:

- Reglamento de Estudios de Posgrado UNI (RR 0922-2017): https://fc.uni.edu.pe/wp-content/uploads/2021/06/reglamento-posgrado2021.pdf
- Formato de Presentación de Tesis UNI (RR 1439-2023): https://fc.uni.edu.pe/wp-content/uploads/2025/01/RR-1439-2023-Presentacion-de-Tesis-1_compressed.pdf
- Guía de entrega al Repositorio UNI (FIEECS): https://fieecs.uni.edu.pe/wp-content/uploads/2025/07/guia-entrega-trabajos.docx

## Criterios y evidencia

| Criterio doctoral | Evidencia que lo cierra | Estado (2026-12-05) |
|---|---|---|
| Aporte original declarado frente a la literatura | Sección de contribuciones (Cap. 6.5) con la brecha citada y la auditoría de literatura (`tools/skills/madrl-scientific-literature-audit`) | Redactado sobre la corrida retirada; rehacer |
| Diseño factorial con análisis completo | Matriz 3×3 en los 3 ejes, ART ANOVA por eje con Holm, interacción algoritmo × escenario, correlaciones entre ejes | Pendiente (FACT-3x3) |
| Hipótesis confirmatorias con regla fijada antes | `configs/thesis/hypotheses.yaml`, SPEC-018 D-18.17; decisión solo en `test_2025` | Regla fijada; resultados pendientes |
| Datos reales y trazables | Facturas medidas, pvlib, MicroGrids, prosumpy, evcc declarados en la auditoría del dataset; hash del dataset | Reconstrucción trial16 en curso |
| Validez externa | Segundo sitio peruano de prueba que pasa las puertas (SPEC-019 D-19.3) | Pendiente |
| Reproducibilidad | Código, dataset con hash, semillas, ZIP de campaña y `model_selection.json` | Cadena lista; campaña pendiente |
| Transferencia | Guía de puesta en funcionamiento con capa de seguridad y RBC de respaldo (SPEC-019 D-19.4) | Pendiente |
| Publicación con revisión por pares | Al menos un artículo enviado: método del dataset desde facturas o resultados del factorial | Pendiente |
| Discusión con trabajos relacionados | Cap. 5 compara con la literatura, no solo con la línea base | Pendiente con resultados vigentes |
| Limitaciones y amenazas a la validez | Cap. 6.6: simulación (TRL 4), supuestos V2G, factor de emisión constante | Rehacer con resultados vigentes |

Un criterio se marca cerrado solo con la evidencia de la columna central sobre la revisión vigente, nunca por la existencia del texto.
