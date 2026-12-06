# Índice de documentación — MADRLCitytleranflexresdr

Punto de entrada a la documentación del proyecto. Para el contrato canónico
de dataset/entrenamiento/comparación, ver [`workflow_manifest.json`](workflow_manifest.json).

## Fuente única por tema

| Tema | Documento vigente |
|---|---|
| Estado del proyecto y campaña vigente | [`specs/STATUS.md`](../specs/STATUS.md) y [`configs/experiments/iquitos.yaml`](../configs/experiments/iquitos.yaml) |
| Operación de la campaña (dataset, ZIP, Colab H100, etapas) | [`architecture/runbook.md`](architecture/runbook.md) |
| Metodología declarada (contrato v1 frente al PT) | [`decisions/contrato_v1_pt.md`](decisions/contrato_v1_pt.md) |
| Aportes de los forks (A1–A4) | [`thesis/aportes.md`](thesis/aportes.md) |
| Arquitectura y flujo | [`architecture/flujo.md`](architecture/flujo.md), [`architecture/defensa.md`](architecture/defensa.md) |
| Tupla Dec-POMDP (generada) | [`architecture/tupla_dec_pomdp.md`](architecture/tupla_dec_pomdp.md) |
| Decisiones de diseño con su código y prueba | [`specs/016-iquitos-v6/spec.md`](../specs/016-iquitos-v6/spec.md) y [`governance/decision_traceability.yaml`](../governance/decision_traceability.yaml) |

## Tesis y artículo

El texto fuente de la tesis son los [capítulos en Markdown](chapters/indice.md) y su
[matriz de consistencia](chapters/matriz_consistencia.yaml). `tesis.docx` (formato UNI) y
`articulo.docx` (IMRaD) se generan con `tools/thesis/build_thesis_docx.py`, que lee los
resultados de la campaña desde Drive y escribe «Pendiente» donde aún no existen;
`--check` valida la matriz y los capítulos. `thesis_build_stamp.json` guarda la huella de lo que
contienen los dos Word; `--refresh` los reconstruye solo si quedaron desfasados, el constructor del
dataset lo ejecuta al terminar y la prueba de la tesis falla mientras estén desfasados (SPEC-016
D-V6-124). La plantilla de estilos y página es `thesis/plantilla_uni.docx`.

## Carpetas

- `architecture/` — runbook, guías de Colab y uso local, arquitectura, defensa, tupla Dec-POMDP
  generada y figuras; `_refs/` guarda las figuras y artículos de referencia
  (`citylearn_v2_environment.jpg`, `scalable_decpomdp.pdf`).
- `chapters/` — fuente de la tesis (solo capítulos, referencias y matriz).
- `decisions/` — justificaciones de diseño (contrato v1, escenarios, recompensas, simulador,
  almacén de artefactos, paralelismo, organización) y el registro de pedidos de licencia
  (`licencias.md`, SPEC-001).
- `audits/` — evidencia fechada citada por specs y configuraciones: fuentes de cargadores y
  vehículos, normas de climatización, validación 5R1C, facturas, mediciones y evidencia de
  factura_v20, retiro de MASAC, auditorías de capítulos (`capitulos_borrador.md`,
  `capitulos_cap4_7.md`), retiro de históricos y la nota resuelta del hook de publicación
  (`agent_publish.md`).
- `plans/` — planes y diseños fechados (registros históricos): diseño y plan de entrenamiento
  (`entrenamiento_diseno.md`, `entrenamiento.md`, `encargo.md`), diseño y planes de modernización
  (`modernizacion_diseno.md`, `modernizacion.md` y sus subplanes), módulos, campaña v15–v20
  (`modulo8_campana.md`, sustituido por el runbook) y nombres (`renombrar_rutas.md`).
- `thesis/` — `aportes.md`, `resultados_preliminares.xlsx` (facturas medidas), la plantilla UNI y el plan de
  tesis original `PT_TAPIA_ZAMBRANO_v6_Iquitos_2.docx` (el contrato v1 lo concilia en `decisions/contrato_v1_pt.md`).
- `contributions/` — `CHANGES.md` por submódulo modificado; las referencias van en
  `chapters/referencias.md`, la bibliografía única.
- `historia.md` — historia del proyecto (registro); `instalacion.md` — dependencias de Python 3.9 en Windows.

El registro de repositorios de investigación está en `governance/repository_registry.yaml`.
Los resultados históricos fueron retirados y no acreditan el entrenamiento nuevo; los antiguos
enlaces a auditorías de julio ya ausentes se retiraron del índice.
