# SPEC-005 — Evaluación científica

**Estado:** `partial/pending_experiment`  
**Ámbito:** `D:\MADRLCitytleranflexresdr` · **Exclusión:** `D:\madrl_lima`  
**Diseño:** [aprobado](../../docs/plans/modernizacion_diseno.md) · **Estado conciliado:** [STATUS](../STATUS.md)  
**Revisión:** 2026-12-03 (criterio 2 conciliado con SPEC-015 D-M3-24 en D-M3-28; FR-005.4 y criterio 1 alineados con `factura_v21`, SPEC-015 D-M3-26; antes 2026-10-31)

## Propósito

Aceptar modelos solo por KPI independientes, Pareto y estadística multisemilla, nunca por recompensa acumulada ni por un `return_code=0`.

## Requisitos funcionales

- **FR-005.1** — KPI separados: costo, CO2, pico, rampas, factor de carga, autoconsumo PV, cumplimiento EV/BESS.
- **FR-005.2** — Hipervolumen, cobertura y dispersión del frente de Pareto.
- **FR-005.3** — Sensibilidad de pesos con tarifa, dataset, horizonte y semillas constantes.
- **FR-005.4** — Campaña multisemilla con baselines en `configs/experiments/iquitos.yaml`: en `factura_v21`, 3 MADRL (HAPPO, MATD3 y MAAC) × 3 escenarios (SPEC-015 D-M3-26). La redacción original (2026-10-31) pedía una campaña 4×3 en `configs/experiments/madrl_4x3_multiseed.yaml`, archivo que no existe en el árbol.
- **FR-005.5** — Intervalos y pruebas estadísticas; `descriptive_leader` separado de `inferential_decision`.
- **FR-005.6** — Regla de selección explícita y evaluación independiente sin fuga.

## Criterios de aceptación

1. Cada combinación algoritmo × escenario de la campaña configurada (9 en `factura_v21`; 12 en la redacción original con 4 algoritmos) con tratamientos válidos, semillas declaradas y manifiestos verificables.
2. Informe estadístico reproducible; ningún líder descriptivo presentado como superior si p ≥ α. Conciliación con SPEC-015 D-M3-24 (D-M3-28, 2026-12-03): la campaña siempre nombra un `winner` para despliegue, pero `superiority_claim` solo es verdadero con base inferencial (Friedman-Holm y Wilcoxon-Holm confirmatorios en los tres ejes). Un ganador descriptivo lleva `winner_basis = descriptive_hypervolume` y la frase «seleccionado para despliegue, sin superioridad estadística»; así se nombra un ganador sin presentarlo como superior.

Un `return_code=0`, un smoke o la convergencia numérica no cierran este SPEC.

## Dependencias

- Requiere: SPEC-002, SPEC-003, SPEC-004, SPEC-011
- Bloquea: SPEC-006, SPEC-009
