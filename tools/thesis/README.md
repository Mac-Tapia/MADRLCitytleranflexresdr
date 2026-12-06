# tools/thesis/ — redacción y generación documental de la tesis

> **HISTÓRICO (2026-12-03; actualizado el 2026-12-06):** el canal Word que describe este README (tesis e informe de 50 episodios en Word) es la redacción v4, hecha sobre el dataset del paquete ya borrado (SPEC-016 D-V6-117). La tesis vigente está en `docs/chapters/`: campaña `factura_v24` (HAPPO, MATD3 y MAAC) sobre `data/campaigns/iquitos_v6_trial27`, con los 14 edificios del sitio (`Building_0..13`; `configs/experiments/iquitos.yaml`). Por orden del propietario del 2026-12-06 se borraron los generadores de ese canal que nadie importaba; la lista y el commit de recuperación están en `data/audits/repository_hygiene_manifest.json` (entrada del 2026-12-06, FR-012.4) y en `data/audits/evaluation_tools_inventory.json` (`retired_on_2026_12_06`). `thesis_doctoral_sections.py` y sus módulos de soporte siguen porque `scripts/thesis_doctoral_sections.py` los importa.

Carpeta única para scripts `.py` de **redacción de tesis final** (DOCX, capítulos,

referencias APA, parches Word, figuras/tablas embebidas, PDF de defensa).

## Word del diseño v4 (retirados)

Los dos Word del diseño v4 (tesis e informe de 50 episodios) y el Word de auditoría se borraron el 2026-12-06 por
decisión del propietario; quedan en el historial de Git. El mismo día se retiraron con `git rm` los parches a Word,
su pipeline y el módulo de rutas de los Word: los sustituye `build_thesis_docx.py` (lista en
`data/audits/repository_hygiene_manifest.json`, entrada del 2026-12-06).

## Generación vigente

`build_thesis_docx.py` construye `docs/tesis.docx` (y el artículo `docs/articulo.docx`) con pandoc desde
`docs/chapters/`; ningún script edita ya el Word a mano. El regenerador de la Tesis, los parches Cap. 3–4 y el
verificador del canal v4 se retiraron el 2026-12-03 (SPEC-015 D-M3-26).

Actualización automática (SPEC-016 D-V6-124, 2026-12-06): cada construcción completa escribe
`docs/thesis_build_stamp.json` con el sha256 del markdown resuelto de la tesis y del artículo y de los dos `.docx`.
`build_thesis_docx.py --refresh` reconstruye ambos solo si la huella ya no coincide; el constructor del dataset lo
ejecuta al terminar, y `tests/thesis/test_build_thesis_docx.py` falla mientras los Word estén desfasados respecto de
los capítulos, la configuración, el dataset o los resultados.

## Módulos de soporte (no son CLI principales)

| Módulo | Rol |

|--------|-----|

| `thesis_references_apa.py` | Carga referencias APA |

| `thesis_antecedents_data.py` | Antecedentes Cap. 2 |

| `thesis_doctoral_sections.py` | Cap. 5–6, resumen, verificación |

| `thesis_cap5_structured.py` | Estructura Cap. 5 |

| `madrl_algorithm_analysis.py` | Perfiles de aprendizaje usados en Cap. 5 |



## Side artifacts (anexo / defensa; no son los 2 canons)

El generador del PDF de defensa del canal v4 se retiró el 2026-12-03 (SPEC-015 D-M3-26).

Scripts one-shot obsoletos (parches a Word eliminados como `FINAL_COMPLETA`, `ABRIR_*`,

`build_defensa_pdf.py` con reportlab) fueron **eliminados**. Usar solo `build_thesis_docx.py`.

Retiros y su commit de recuperación: `data/audits/repository_hygiene_manifest.json`.


