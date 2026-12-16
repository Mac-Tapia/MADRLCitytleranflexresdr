# Estado vigente para corregir la auditoría integral (2026-12-03)

Fuente de verdad: `configs/experiments/iquitos.yaml`, `configs/algorithms/native.yaml`, `specs/015-modulo3-algoritmos/spec.md` (D-M3-14, D-M3-17, D-M3-24..27) y `specs/016-iquitos-v6/spec.md` (D-V6-62). Si este resumen contradice esos archivos, mandan los archivos; informa la contradicción.

- **Campaña:** `factura_v21`, con `campaign_id` `fresh_iquitos_20261203_factura_v21` y alias de almacenamiento `iquitos_factura_v21`. La v20 se detuvo porque MASAC no aprendía.
- **Algoritmos:** HAPPO, MATD3 y MAAC.
  - MASAC se retira de la campaña (D-M3-26; literatura en `docs/audits/retiro_masac_literatura_20261203.md`) y queda como recomendación de trabajo futuro.
  - Su backend, su fila en `native.yaml` y sus pruebas se conservan para reproducir las campañas anteriores.
- **Fases:** una sola, `[[HAPPO, MATD3, MAAC]]` (D-M3-27), en una H100.
  - Reservas de RAM/VRAM: HAPPO 4/1 GiB, MATD3 10/1 GiB y MAAC 5/4 GiB. Piso de RAM: 4 GiB.
  - Al terminar un intento entra el siguiente pendiente que quepa en la memoria libre.
- **Dataset:** `data/campaigns/iquitos_v6_trial14`, con 14 edificios: 2, 3, 4, 5, 7, 8, 9, 10, 12, 13, 14, 15, 16 y 17.
  - B01, B06 y B11 salen del sitio (D-V6-62). Hasta trial13 eran 17 edificios.
  - El hash del dataset va a cambiar al reconstruirlo. No lo escribas a mano: si un texto necesita el hash, deja el que está y el integrador lo propaga.
- **Etapas:** pilot → hpo_screen → hpo → freeze → confirm → sensitivity.

| Etapa | Tratamientos | Episodios totales |
|---|---|---|
| pilot | 3 | 9 |
| hpo_screen | 24 | 168 |
| hpo | 81 (de una rejilla planificada de 216 = 24 candidatos × 3 escenarios × 3 semillas; el cribado entrena los 24 = 3 algoritmos × 8 configuraciones una vez en E1 y la semilla 901, y se promueven los 3 mejores por algoritmo: 9 × 9 = 81) | 1620 |
| confirm | 108 (3 algoritmos × 3 escenarios × 12 semillas, 20 episodios cada uno) | 2160 |
| sensitivity | 54 | 1080 |

  - Antes eran 4 algoritmos, 32 intentos, 288 candidatos y 108 tratamientos de HPO: eso es la v20.
- **Autorización:**
  - El propietario autorizó de forma permanente, en el chat del 3 de diciembre de 2026, pilot, hpo_screen y hpo, encadenados sin corte (`CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo')`).
  - Confirm y sensitivity exigen una autorización explícita aparte.
- **Reanudación:** un corte reanuda desde el último episodio (reanudación exacta, D-M3-14). Ya no rige "cada intento empieza en el episodio 0".
- **Recompensa:** `thesis_indicators_v8`, juego de interés idéntico `team_mean` (D-M3-25).
  - Cada eje y cada término se normaliza por su magnitud en la corrida sin control, incluida la facturación de punta y el carbono de importación.
  - Medido sobre trial14 train_2023 (8760 pasos): sin control, la magnitud media de cada eje ponderado coincide exactamente con su peso en E1, E2 y E3. La saturación del término daily_peak es del 11 %.
- **Matriz de escenarios:**
  - E1 = 0,60 flexibilidad / 0,25 costo / 0,15 CO2.
  - E2 = 0,25 flexibilidad / 0,60 CO2 / 0,15 costo.
  - E3 = 0,15 flexibilidad / 0,60 costo / 0,25 CO2.
- **Estadística:**
  - Post hoc de Wilcoxon pareado: 3 pares × 3 ejes = 9.
  - Contrastes de una muestra: 3 algoritmos × 3 ejes = 9.
  - El protocolo se restringe con `FrozenProtocol.for_algorithms(<algoritmos de la campaña>)`.
- **Objetivos e hipótesis:** reformulados con los 3 MADRL. La referencia es `docs/chapters/cap1_objetivos.md`.
- **Criterio histórico:** un archivo antiguo no se borra ni se mueve. Lleva al inicio un aviso fechado del tipo «HISTÓRICO (fecha): describe X; el estado vigente está en Y», y no cambia de contenido. Solo se corrige el texto que se presenta como vigente.
