# tools/thesis/ — redacción y generación documental de la tesis

> **HISTÓRICO (2026-12-03):** el canal Word que describe este README (`docs/tesis.docx`, `docs/informe.docx`, informe de 50 episodios) es la redacción v4, con 17 edificios. La tesis vigente está en `docs/chapters/` (factura_v21: HAPPO, MATD3 y MAAC; `iquitos_v6_trial14`, 14 edificios; `configs/experiments/iquitos.yaml`). Los comandos se conservan para reproducir esa redacción.

Carpeta única para scripts `.py` de **redacción de tesis final** (DOCX, capítulos,

referencias APA, parches Word, figuras/tablas embebidas, PDF de defensa).

## Word canónicos (exactamente 2)

Definidos en `thesis_word_canons.py` y `docs/CANON_WORD_Y_VALIDEZ_50EP_DRIVE_2026-07-29.md`:

1. `docs/tesis.docx` — fuente de verdad

2. `docs/informe.docx` — informe 50 ep (TOC)

`ABRIR_ESTE_WORD_*` fue eliminado (2026-07-29); no recrear un tercer Word en `docs/`.

Reglas duras: editar **solo** estos 2 archivos; backups temporales van a `outputs/_word_backups/` (nunca a `docs/`).

## Pipeline unificado (recomendado)

```powershell

# Dry-run sync Cap.5 (no escribe)

.\.venv39-citylearn-v3\Scripts\python.exe -B tools\thesis\run_thesis_word_pipeline.py --sync-only --dry-run-sync

# Pipeline HISTÓRICO v4: PG/OE/H + sync Cap.5 (NO regenera Tesis)

.\.venv39-citylearn-v3\Scripts\python.exe -B tools\thesis\run_thesis_word_pipeline.py


```

## CLIs principales

El regenerador de la Tesis, los parches Cap. 3–4 y el verificador del canal v4 se retiraron el 2026-12-03
(SPEC-015 D-M3-26).

```powershell


.\.venv39-citylearn-v3\Scripts\python.exe -B tools\thesis\update_pg_pe_oe_h_exact_docx.py


.\.venv39-citylearn-v3\Scripts\python.exe -B tools\thesis\patch_assets.py


.\.venv39-citylearn-v3\Scripts\python.exe -B tools\thesis\sync_cap5_to_canon_words.py


```

## Módulos de soporte (no son CLI principales)

| Módulo | Rol |

|--------|-----|

| `thesis_word_canons.py` | Rutas de los 2 Word |


| `thesis_references_apa.py` | Carga referencias APA |

| `thesis_antecedents_data.py` | Antecedentes Cap. 2 |

| `thesis_doctoral_sections.py` | Cap. 5–6, resumen, verificación |

| `thesis_cap5_structured.py` | Estructura Cap. 5 |

| `madrl_algorithm_analysis.py` | Perfiles de aprendizaje usados en Cap. 5 |

| `generate_borrador_tesis_docx.py` | Builder Cap. 1–4 |


## Side artifacts (anexo / defensa; no son los 2 canons)

- `build_multiobjective_thesis_docx.py` / `build_multiobjective_thesis_pdf.py` → anexo en `outputs/.../multiobjetivo/`

El generador del PDF de defensa del canal v4 se retiró el 2026-12-03 (SPEC-015 D-M3-26).

Scripts one-shot obsoletos (parches a Word eliminados como `FINAL_COMPLETA`, `ABRIR_*`,

`build_defensa_pdf.py` con reportlab) fueron **eliminados**. Usar solo el pipeline de esta carpeta.

Retiros y su commit de recuperación: `data/audits/repository_hygiene_manifest.json`.


