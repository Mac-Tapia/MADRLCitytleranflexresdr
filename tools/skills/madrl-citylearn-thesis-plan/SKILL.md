---
name: madrl-citylearn-thesis-plan
description: Estructura UNI del plan de tesis (Guía N.° 01, sección 5.1) y del informe de tesis de este proyecto MADRL CityLearn v3 Iquitos, con la lista de verificación de nivel doctoral. Usar al redactar, revisar o auditar el plan, los capítulos de docs/chapters/, las matrices de consistencia y operacionalización, o al comprobar qué falta para el nivel doctoral.
---

# Plan e informe de tesis UNI — MADRL CityLearn v3 Iquitos

Skill local del proyecto (restaurada el 2026-12-05 desde `agent-skills/madrl-citylearn-thesis-plan`, retirada en ebb210a9 el 2026-11-01, y actualizada al estado vigente). Solo para `D:\MADRLCitytleranflexresdr`.

Antes de editar o de operar con Git: `powershell -ExecutionPolicy Bypass -File scripts/verify_project_context.ps1`; si falla, parar.

## Título oficial (sin siglas)

> Multi-Agente de Aprendizaje por Refuerzo Profundo para la Gestión Coordinada de Flexibilidad Energética, Emisiones de Carbono y Costos Energéticos en Comunidades Inteligentes

## Fuentes canónicas (no duplicar cifras aquí)

| Qué | Dónde |
|---|---|
| PG, PE, OG, OE, H0G/H1G, HE | `docs/chapters/cap1_objetivos.md` y `docs/chapters/cap1.md` |
| Capítulos vigentes del informe | `docs/chapters/cap1.md` … `cap7.md`, `referencias.md`, `indice.md` |
| Regla de hipótesis | `configs/thesis/hypotheses.yaml`, SPEC-018 D-18.17 |
| Dataset, edificios y DER | `specs/016-iquitos-v6/spec.md` (D-V6-76: sin clasificar edificios) y el manifiesto del dataset vigente |
| Campaña y algoritmos | `specs/015-*`, `specs/018-*`, `configs/experiments/iquitos.yaml` |
| Despliegue en el Perú | `specs/019-despliegue-peru/spec.md` |
| Aportes al motor CityLearn | `docs/thesis/aportes.md` |
| Word histórico | `docs/tesis.docx` (factorial 4×3 con MASAC, redacción v4: solo referencia de formato) |

Toda cifra del plan o del informe sale de esas fuentes o de los artefactos de la campaña; si aún no existe, se escribe `por definir con la campaña vigente`. Nada inventado.

## Hechos vigentes que el texto debe respetar

- Exactamente 3 MADRL: HAPPO, MATD3 y MAAC. MASAC solo en historia fechada (SPEC-015 D-M3-26).
- Diseño factorial 3×3 (algoritmo × escenario E1/E2/E3), réplica = semilla; decisiones solo sobre `test_2025`.
- Ningún edificio se clasifica por tipo; cada uno con su `Building_n`, su ID original y su propio horario inferido de sus facturas.
- Encuadre del propietario: multiobjetivo (3 ejes con matrices de pesos E1/E2/E3, frente de Pareto e hipervolumen), multioptimizador (3 familias MADRL y su HPO), multicapa (edificio, distrito, red pública), multimodal (BESS, VE G2V/V2G, climatización, con FV y red).
- Dataset desde datos reales: facturas medidas, pvlib, MicroGrids (LP de FV y BESS), prosumpy (verificación), evcc (referencia de cargadores).
- La tesis define un único algoritmo adecuado; el despliegue físico es trabajo futuro (Cap. 7, SPEC-019).

## Resultados del entrenamiento vinculados a Drive (SPEC-018 D-18.18)

Los resultados de la tesis salen solo del entrenamiento de la campaña configurada en `configs/experiments/iquitos.yaml`, guardado por Colab en Drive. Nunca se entrena ni se simula en el PC.

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe tools\thesis\campaign_results.py all
```

1. `pull`: espejo de solo lectura de `MADRL_campaigns/<alias>/<campaign_id>/outputs` en `outputs/drive_mirror/` (sha256, sin escribir en Drive; seguro mientras Colab entrena).
2. `interpret`: decide las hipótesis sobre `confirm/test_2025` y escribe `outputs/thesis_results/<alias>/<campaign_id>/{thesis_results.json, resultados_cap5.md}`.
3. `chapters`: con resultados completos, escribe el Cap. 5 y el resumen de decisiones y del algoritmo seleccionado en los Cap. 1, 6 y 7, solo entre `<!-- campana:resultados:inicio -->` y `<!-- campana:resultados:fin -->`.

El texto dentro de los marcadores no se edita a mano. La redacción interpretativa (discusión, conclusiones, recomendaciones) se escribe fuera de los bloques, citando sus cifras. Lo que queda fuera de los bloques y describe la corrida retirada el 2026-11-01 se marca como histórico.

## Referencias de esta skill

- `references/plan-guia-01.md`: estructura del plan de tesis (carátula, datos generales, Cap. I–V, referencias, anexos).
- `references/informe-tesis-uni.md`: estructura del informe de tesis UNI y su correspondencia con `docs/chapters/`.
- `references/matrices-y-calidad.md`: matriz de consistencia, operacionalización, KPI y lista de calidad.
- `references/nivel-doctoral.md`: lo que falta para el nivel doctoral, con la evidencia que lo cierra.

## Reglas

- APA vigente; nunca IEEE. Cada cita con su referencia y cada referencia citada.
- `CityLearn v3 propuesto` para la capa del proyecto; MARLlib solo como nombre propio.
- No crear nuevos `.docx` en `docs/`; el texto vigente vive en `docs/chapters/`.
- No cambiar resultados científicos, dependencias externas ni el Word como efecto secundario.
- Respuestas al propietario en español.
