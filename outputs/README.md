# outputs/

Salidas locales de la campaña nueva. Nada de aquí es evidencia de entrenamiento
hasta que la CLI lo registre como intento verificado. Los resultados de campañas
anteriores se retiraron el 2026-11-01 (ver `specs/STATUS.md`).

```
outputs/
  README.md
  campaigns/<alias>/              # manifiestos de la campaña (CLI --stage prepare) e intentos
    campaign.json
    campaign_manifest.json
    stages/{pilot,hpo_screen,hpo,confirm,sensitivity}.json
    stages/pilot_learning_gate.json   # compuerta de aprendizaje del piloto (SPEC-015 D-M3-24)
  colab_delivery/<alias>/         # paquete para Colab (no versionado, .gitignore)
    <alias>_<commit8>_colab_modular_overlay.zip   # tools/colab/build_colab_bundle.py
  drive_mirror/<alias>/<campaign_id>/   # espejo de solo lectura de Drive (SPEC-018 D-18.17; no versionado)
  thesis_results/<alias>/<campaign_id>/ # thesis_results.json y resultados_cap5.md (D-18.17; no versionado)
```

- Campaña configurada: `configs/experiments/iquitos.yaml` (`storage_alias` = `iquitos_factura_v22`; dataset `iquitos_v6_trial15`, 14 edificios; preparada el 2026-12-05 sobre `e13ac711`, SPEC-018). Sustituye a `factura_v21` (`iquitos_v6_trial14`, `50d28535`), retirada sin lanzarse el 2026-12-04; su ZIP ya no existe en Drive (se borró el 2026-12-05 fuera de este repositorio) y se reconstruye desde `50d28535` si hace falta. En trial15 los edificios se llaman Building_0 … Building_13 y su `original_id` va en `audit/building_id_map.json` (D-V6-74).
  La v20 (`iquitos_factura_v20`, `iquitos_v6_trial13`, sitio anterior a D-V6-62) queda como corte anterior.
- Único cuaderno de entrenamiento: `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`.
  Piloto y etapas oficiales usan el mismo cuaderno; no se guardan copias por etapa aquí.
- El ZIP lo genera `python -B tools/colab/build_colab_bundle.py`. No se regenera durante
  una campaña preparada: cambiar las fuentes cambia su identidad.
- `python tools/colab/publish_bundle_to_drive.py` copia el ZIP a Google Drive para escritorio
  (`Mi unidad/MADRL_campaigns/`), verifica su SHA-256 y espera la confirmación de subida; la celda 1.1b lo toma de ahí.
- En Colab, los intentos terminados se copian a Drive (`MyDrive/MADRL_campaigns/`).
- En el PC, `tools/thesis/campaign_results.py all` trae esas salidas a `drive_mirror/` sin escribir en Drive y escribe la interpretación de la tesis en `thesis_results/` (runbook §5b). No ejecutar `pipeline analyze` dentro del espejo.

No van aquí:

- Temporales de pruebas (`pytest --basetemp`): usar `%TEMP%` o `.tmp/`.
- Auditorías de dataset: `data/dataset_audit/`.
- Caché CSV: `data/cache/` (no versionar).
