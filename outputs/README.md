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
```

- Campaña configurada: `configs/experiments/iquitos.yaml` (`storage_alias` = `iquitos_factura_v22`; dataset `iquitos_v6_trial15`, 14 edificios; preparada el 2026-12-05 sobre `54050783`, SPEC-018). Sustituye a `factura_v21` (`iquitos_v6_trial14`, `50d28535`), retirada sin lanzarse el 2026-12-04; su ZIP está en `MADRL_campaigns/_retired/`. En trial15 los edificios se llaman Building_0 … Building_13 y su `original_id` va en `audit/building_id_map.json` (D-V6-74).
  La v20 (`iquitos_factura_v20`, `iquitos_v6_trial13`, 17 edificios) queda como corte anterior.
- Único cuaderno de entrenamiento: `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`.
  Piloto y etapas oficiales usan el mismo cuaderno; no se guardan copias por etapa aquí.
- El ZIP lo genera `python -B tools/colab/build_colab_bundle.py`. No se regenera durante
  una campaña preparada: cambiar las fuentes cambia su identidad.
- `python tools/colab/publish_bundle_to_drive.py` copia el ZIP a Google Drive para escritorio
  (`Mi unidad/MADRL_campaigns/`), verifica su SHA-256 y espera la confirmación de subida; la celda 1.1b lo toma de ahí.
- En Colab, los intentos terminados se copian a Drive (`MyDrive/MADRL_campaigns/`).

No van aquí:

- Temporales de pruebas (`pytest --basetemp`): usar `%TEMP%` o `.tmp/`.
- Auditorías de dataset: `data/dataset_audit/`.
- Caché CSV: `data/cache/` (no versionar).
