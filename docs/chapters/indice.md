# Índice — Informe de Tesis por Capítulos (MADRL · CityLearn v3 · Iquitos)

**Tesis:** *Multi-Agente de Aprendizaje por Refuerzo Profundo para la Gestión Coordinada de Flexibilidad Energética, Emisiones de Carbono y Costos Energéticos en Comunidades Inteligentes.*
**Autor:** Mac Tapia (mac.tapia.c@uni.pe) · **Universidad:** UNI (Maestría profesionalizante)
**Caso de estudio:** Sistema Eléctrico Aislado de Iquitos (SEAI) — 14 edificios reales con facturas medidas en la campaña vigente `factura_v22` (SPEC-018, preparada el 2026-12-05, sin entrenamiento), sobre `iquitos_v6_trial15` (verificado, 15/15 puertas, hash `c427cd73…`; edificios renumerados Building_0 … Building_13 con su ID original, SPEC-016 D-V6-74; 17 hasta `factura_v20`, D-V6-62), Electro Oriente S.A., Loreto, Perú. `factura_v21` (`iquitos_v6_trial14`) quedó retirada el 2026-12-04 sin haberse lanzado.
**Algoritmos:** HAPPO, MATD3, MAAC en `factura_v22`, con las correcciones de SPEC-015 D-M3-29 a D-M3-47; MASAC se evaluó hasta `factura_v20` y se retiró (SPEC-015 D-M3-26) · **Ejes:** OE.1 flexibilidad, OE.2 CO₂, OE.3 costos.

> Cada archivo es autocontenido. Cap. 2 = sustento teórico v3 (+ UC3M 7→3); Cap. 4 = implementación/flujo; Cap. 5 = evidencia ejecutada; Cap. 6 = conclusiones; Cap. 7 = recomendaciones. **Caps. 4–7 reestructurados al outline maestro** (desarrollo → resultados → conclusiones 6.1–6.6 → recomendaciones 7.1–7.7). Word canónico: `docs/tesis.docx` (generadores en `scripts/`).

---

## Archivos

| # | Archivo | Contenido | Estado |
|---|---|---|---|
| 0 | `indice.md` | Este índice | Completo |
| 1 | `cap1.md` | Problema; OG/OE.1–OE.3; H0G/H1G y HE10–HE31; justificación; alcances | Completo |
| 2 | `cap2.md` | Estado del arte; Dec-POMDP/CTDE con dims reales SEAI (Tabla 2.A, 14 edificios; distrito/edificio); 3 MADRL de la tesis; **§2.2.5 capa v3; §§2.2.6–2.2.9 UC3M matemático** | Completo; Tabla 2.A medida en `iquitos_v6_trial15` (2026-12-05) con el índice de trial15 y el ID original (D-V6-74) |
| 3 | `cap3.md` | Diseño 3×3 con 12 semillas de confirmación; dataset Iquitos; §3.4.6 árbol CityLearn retenido; etapas de `factura_v22`; instrumentos | Completo; tablas del dataset §3.4.1–3.4.2 históricas; cifras de trial15 pendientes |
| 4 | `cap4.md` | Flujo 1–13; reward 3 ejes; multi-semilla (`n_seeds=12`); Shapiro→no paramétrico | Completo (outline maestro) |
| 5 | `cap5.md` | §5.0–5.7; Fig. 5.1–5.14; Tablas 5.1–5.12; catálogo `outputs/`→acápites; KPIs/performance por MADRL | Estructura completa; resultados de la corrida retirada, pendiente de `factura_v22` |
| 6 | `cap6.md` | §6.1–6.6: conclusión OG/HG; OE.1–OE.3; contribuciones; limitaciones | Estructura completa; conclusiones de la corrida retirada, pendiente de `factura_v22` |
| 7 | `cap7.md` | §7.1–7.7: estadísticas; algorítmicas; energéticas; validación externa/preoperacional; trabajo futuro (incluye MASAC, D-M3-26); recomendación final | Estructura completa; recomendaciones de la corrida retirada, pendiente de `factura_v22` |
| R | `referencias.md` | Lista APA unificada | Consolidado |

---

## Resumen de cada capítulo

- **Capítulo 1 — Introducción.** PG/PE; OG y OE.1–OE.3; H0G/H1G y HE10–HE31; justificación; alcances.
- **Capítulo 2 — Marco teórico.** Estado del arte; Dec-POMDP/CTDE; HAPPO/MATD3/MAAC con **adecuaciones al dominio eléctrico** (OE.1 flex / OE.2 CO₂ / OE.3 costos; wrappers Cap. 4); capa CityLearn v3 propuesto (§2.2.5); axiomatización UC3M (§§2.2.6–2.2.9); distinción 7 ejes (sustento) vs 3 ejes ejecutados.
- **Capítulo 3 — Metodología.** Cuasiexperimento factorial 3×3 (algoritmo × escenario) con 12 semillas de confirmación; dataset Iquitos (`iquitos_v6_trial15`, verificado: FV por techo, D-V6-73; edificios renumerados, D-V6-74); árbol CityLearn retenido (§3.4.6); etapas piloto, cribado, HPO, confirmación y sensibilidad; instrumentos KPI y batería estadística.
- **Capítulo 4 — Desarrollo.** Flujo 1–13; arquitectura v3; reward por OE; diseño multi-semilla implementado; protocolo Shapiro → no paramétrico. Reestructurado al outline maestro.
- **Capítulo 5 — Resultados.** Evidencia Capa A; OE.1–OE.3; OG/H0G/H1G; contrastación consolidada. Reestructurado al outline maestro.
- **Capítulo 6 — Conclusiones.** §6.1 conclusión general (OG/HG); §6.2–6.4 OE.1–OE.3; §6.5 contribuciones; §6.6 limitaciones. Sin plan H1–H7 como estructura principal. Reestructurado al outline maestro.
- **Capítulo 7 — Recomendaciones.** §7.1 estadísticas; §7.2 algorítmicas; §7.3 energéticas; §7.4 validación externa; §7.5 validación preoperacional; §7.6 trabajo futuro; §7.7 recomendación algorítmica final de la corrida retirada (compromiso descriptivo MATD3/MAAC; sin ganador estadístico único); `factura_v22` nombrará un solo ganador (D-M3-24).
- **Referencias APA.** Lista consolidada; generadores Word sin placeholders `[PV]`.

---

## Estado global

| Capítulo | ¿Completo? | Remanentes reales |
|---|---|---|
| 1 | Sí | Unidad de posgrado institucional |
| 2 | Sí | — |
| 3 | Sí | — |
| 4 | Sí | Tablas de diseño de la corrida retirada marcadas como históricas |
| 5 | No | Resultados de `factura_v22` (pendiente de entrenamiento) |
| 6 | No | Conclusiones sobre `factura_v22`; alineación Word/PDF institucional |
| 7 | No | Recomendaciones sobre `factura_v22`; alineación Word/PDF institucional |
| Ref. | Sí | Cotejo manual DOI opcional (sin inventar) |

> **Resultados Cap. 5 (históricos, retirados el 2026-11-01).** Corrida `madrl_v3_20260627_164047`; KPI recalc `outputs/_drive_madrl/kpi_recalc_20260728/`. Drive: https://drive.google.com/drive/folders/1ihH6RqL2KpevfCQEUXj7PP1aS2QYssAX

## Integración CityLearn (2026-07-29)

Barrios upstream, challenges 2020–2023 y launchers `*_iquitos_training.ps1` se **retienen** e integran en Caps. 2–4 como reproducibilidad/contexto (no como resultados Cap. 5). Informe: `../INTEGRACION_CITYLEARN_THESIS_2026-07-29.md` (referencia histórica no disponible).
