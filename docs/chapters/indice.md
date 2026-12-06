# Índice de la tesis por capítulos

**Título:** el de `cap1_objetivos.md` (fuente literal del problema, los objetivos y las hipótesis).
**Caso de estudio:** comunidad de edificios reales de Iquitos con facturas medidas, abastecida por un sistema eléctrico aislado; distribuidora Electro Oriente S.A. Los edificios se identifican solo como `Building_0` … `Building_13`, con el nombre real de la columna `Nombre_Edificio` de `raw/buildingcsv/building.csv` del conjunto de datos configurado.
**Algoritmos:** HAPPO, MATD3 y MAAC, en un diseño factorial de 3 algoritmos × 3 escenarios (E1 flexibilidad, E2 CO₂, E3 costo). Campaña y conjunto de datos: los de `configs/experiments/iquitos.yaml`.

El Word se genera; no se edita. `python tools/thesis/build_thesis_docx.py` escribe `docs/tesis.docx` (formato UNI, plantilla `docs/thesis/plantilla_uni.docx`) y `docs/articulo.docx` (IMRaD) desde estos capítulos, la matriz de consistencia, las configuraciones y los resultados de la campaña en Drive; `--results-root` acepta el espejo local o una carpeta de Drive montada, y `--check` falla si un marcador no se resuelve, la matriz está incompleta, el orden difiere entre capítulos, una figura está fuera de su sección o un capítulo contiene una cifra escrita a mano o contenido retirado.

## Archivos

| Orden | Archivo | Título en el Word | Contenido |
|---|---|---|---|
| 0 | `preliminares.md` | Portada, Dedicatoria, Agradecimientos, Resumen, Abstract, índices | Resumen y Abstract con los resultados por marcador |
| 1 | `cap1.md` | Capítulo 1. Planteamiento del problema | Realidad problemática, PG/PE, OG/OE, hipótesis, matriz de consistencia, justificación, alcances |
| 2 | `cap2.md` | Capítulo 2. Marco teórico | Antecedentes, Dec-POMDP, CTDE, algoritmos, CityLearn v3, control por edificio, recompensa |
| 3 | `cap3.md` | Capítulo 3. Metodología | Diseño factorial, operacionalización, muestra por etapa, conjunto de datos, plan de análisis |
| 4 | `cap4.md` | Capítulo 4. Desarrollo e implementación | Arquitectura, recursos controlables, adecuación de los algoritmos, indicadores, entrenamiento |
| 5 | `cap5.md` | Capítulo 5. Resultados | Secciones 5.1 a 5.10 en el orden del plan de análisis, todas por marcador |
| 6 | `cap6.md` | Capítulo 6. Conclusiones | Una conclusión por objetivo, en el orden de la matriz |
| 7 | `cap7.md` | Capítulo 7. Recomendaciones | Una recomendación por conclusión y trabajo futuro |
| R | `referencias.md` | Referencias bibliográficas | APA 7, orden alfabético, sangría francesa en el Word |
| A | (generado) | Anexo A. Trazabilidad | Desde `governance/decision_traceability.yaml` |

Fuentes del esqueleto: `matriz_consistencia.yaml` (problemas, objetivos, hipótesis, ejes, análisis, resultados, conclusiones, recomendaciones y figuras) y `cap1_objetivos.md` (texto literal que también comprueba `configs/thesis/hypotheses.yaml`).

Las auditorías de capítulos anteriores están en `docs/audits/capitulos_borrador.md` y `docs/audits/capitulos_cap4_7.md`; no forman parte del Word.
