# Índice de documentación — MADRLCitytleranflexresdr

Punto de entrada a la documentación del proyecto. Para el contrato canónico
de dataset/entrenamiento/comparación, ver [`workflow_manifest.json`](workflow_manifest.json).

## Documentos y plan vigente

El texto fuente de la tesis son los [capítulos en Markdown](chapters/indice.md) y su
[matriz de consistencia](chapters/matriz_consistencia.yaml). `tesis.docx` (formato UNI) y
`articulo.docx` (IMRaD) se generan con `tools/thesis/build_thesis_docx.py`, que lee los
resultados de la campaña desde Drive y escribe «Pendiente» donde aún no existen;
`--check` valida la matriz y los capítulos. La plantilla de estilos y página es
`thesis/plantilla_uni.docx`, tomada del formato UNI del informe anterior. El informe y el
informe de auditoría en Word se borraron el 2026-12-06 y quedan en el historial de Git.
Los resultados históricos fueron retirados y no acreditan el entrenamiento nuevo.
- [Plan de entrenamiento](plans/entrenamiento.md) y [encargo al agente](plans/encargo.md).
- [Diseño de entrenamiento](design/entrenamiento.md).
- [Plan de nombres](plans/renombrar_rutas.md) y [verificación](audits/nombres.md).
- [Retiro de históricos](audits/historicos.md).
- [Capítulos](chapters/indice.md) y [resultados redactados](chapters/cap5.md).

Los antiguos enlaces a auditorías de julio ya ausentes se retiraron del índice;
no se recrearon informes ni resultados para simular su disponibilidad.

## Manuales operativos

- `plans/modulo8_campana.md` — guía vigente de la campaña en Colab.
- `instalacion.md` — dependencias Python 3.9 / Windows / AWS.

## architecture/
Diagramas y documentos de arquitectura (CityLearn v3 + MADRL). Documento principal de defensa: `defensa.md`. Ver listado en carpeta.

## audits/
Auditorías de dataset, DER/EV y entrenamiento. Ver listado en carpeta.

## decisions/
Justificaciones de diseño experimental y reorganización. Ver listado en carpeta.

## thesis/
- `aportes.md`
- `resultados_preliminares.xlsx`
- `plantilla_uni.docx` — documento de referencia (estilos y página UNI) del constructor de la tesis.

## contributions/
Cambios a submódulos con `CHANGES.md` y `bibliografia.bib` por componente.
