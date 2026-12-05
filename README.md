# CityLearn v3 MADRL para comunidades inteligentes

Proyecto de coordinación de flexibilidad energética, emisiones de CO2 y costo energético en 14 edificios de Iquitos mediante HAPPO, MATD3 y MAAC. MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26, [auditoría bibliográfica](docs/audits/retiro_masac_literatura_20261203.md)) y queda como trabajo futuro.

CityLearn aporta el simulador base y el fork incorpora la capa experimental v3; no son dos instalaciones separadas. El núcleo propio mantiene un monolito modular con dominio, casos de uso, puertos, adaptadores y una CLI nativa. Colab es cliente de esa CLI.

## Estado vigente

La implementación y sus verificaciones actuales se registran en [el informe de ejecución integrada](docs/audits/ejecucion_remediacion_20261101/informe.md). El plan y los dictámenes originales preservan sus cortes documentales anteriores.

Corte documental: 2026-12-04. La campaña en preparación es `factura_v22` ([SPEC-018](specs/018-campana-factura-v22/spec.md)). `factura_v21` se retiró sin lanzarse tras las auditorías del 2026-12-04, que confirmaron fallos de algoritmo, física y robustez. La publicación va en dos pasos (D-18.13): primero el código corregido y después, con `iquitos_v6_trial15` verificado, la preparación de `factura_v22`. La implementación está en remediación. **No se acredita una campaña nueva científicamente completa, un modelo ganador ni operación física.** Los resultados históricos retirados no son evidencia de la campaña nueva.

El propietario decidió conservar el contrato **v1** y documentar sus diferencias con el PT. La fuente metodológica vigente es el [registro de contrato v1](docs/decisions/contrato_v1_pt.md), junto con la configuración ejecutable. Las medidas del adaptador, los controles activos y las variantes de acciones por backend deben declararse: no hay equivalencia automática de capacidad entre los métodos.

- [Plan integrado y criterios de cierre](docs/plans/remediacion_integrada.md).
- [Auditoría de arquitectura y correspondencia con PT](docs/audits/architecture_thesis_20261101/informe.md).
- [Integración de los dos informes del Revisor A](docs/audits/integracion_auditorias_20261101/README.md).
- [Estado de las especificaciones](specs/STATUS.md): distinguir antecedentes de evidencia nueva, y contratos de aceptación nativa/científica.

La lectura mecánica del árbol no equivale a revisión semántica de cada archivo. Las pruebas focales y sus JUnit se conservan por tarea; no sustituyen una suite integral estable, el ensayo real de Colab ni las etapas experimentales pendientes.

## Contrato experimental

La campaña se declara en [iquitos.yaml](configs/experiments/iquitos.yaml). El dataset configurado es `data/campaigns/iquitos_v6_trial14` (14 edificios y 14 agentes; B01, B06 y B11 salen del sitio por tener datos modelados, SPEC-016 D-V6-62) hasta que `iquitos_v6_trial15` quede verificado. Novedades de trial15 (SPEC-016):

- **FV:** llena el techo útil de cada edificio, con el perfil horario de pvlib (D-V6-73). El excedente se almacena en el BESS o se exporta, pagado a la tarifa de exportación del componente de generación (D-V6-69).
- **Referencia sin control:** incluye la carga de VE sin gestión (D-V6-70).
- **Cola de VE:** deja al menos una hora fuera entre sesiones (D-V6-72).
- **Nombres:** los edificios se llaman `Building_0` … `Building_13` en el orden del inventario, con su `original_id` (B02 … B17) y el mapa `audit/building_id_map.json` (D-V6-74).

La campaña usa splits `train_2023`, `validation_2024`, `test_2025` y normalizador ajustado en entrenamiento. Las prioridades E1/E2/E3 proceden exclusivamente de [objective_policies.yaml](configs/objective_policies.yaml); son compensatorias. La tarifa de [scenarios.yaml](configs/scenarios.yaml) es media plana, por lo que no se anuncian resultados de arbitraje TOU.

La formulación distingue estado latente, observación local, información del crítico, distribución inicial, acciones físicas y decodificación específica de backend. El pago común `team_mean` corresponde al perfil `thesis_indicators_v8`: cada término y cada eje se normalizan por su magnitud media en la corrida sin control, de modo que sin control cada eje aporta su peso de la matriz (SPEC-015 D-M3-25). Desde el 2026-12-04 la rampa es lineal, `carbon_delta` y `cost_delta` pesan 0, y el crítico centralizado recibe los acumuladores diarios (SPEC-016 D-V6-64). La representación discreta de MAAC restringe combinaciones frente a los actores continuos. Las diferencias con el PT y los límites de interpretación quedan explícitos en el contrato.

HPO selecciona en validación. La unidad de réplica estadística es la semilla de entrenamiento independiente; horas, edificios, episodios y KPI no añaden réplicas. La campaña termina con un solo ganador (SPEC-015 D-M3-24): el `winner` inferencial si las pruebas lo detectan; si no, el de mayor hipervolumen medio en validación, con `winner_basis` declarado. Un estudio completo puede no detectar diferencias.

## Árbol por responsabilidad

| Ruta | Responsabilidad |
|---|---|
| `uc3m/domain/` | Identidades, objetivos y contratos puros |
| `uc3m/application/` | Campaña, integridad, evaluación, análisis, evidencia y entrega |
| `uc3m/adapters/` | Integración CityLearn, backends nativos y políticas congeladas |
| `configs/` | Dataset, escenarios, algoritmos, presupuesto y KPI |
| `tests/` | Contratos, integración, perfil fresh y comprobaciones nativas |
| `tools/` | Herramientas de dataset, auditoría, tesis y clientes Colab |
| `scripts/` | Guardas y puntos de entrada de mantenimiento/calidad |
| `governance/` | Layout, nombres, licencias y políticas de artefactos |
| `docs/` y `specs/` | Diseño, decisiones, trazabilidad y evidencia documental |
| `CityLearn/` y `external/` | Dependencias protegidas; cambios requieren encargo explícito |

Los inventarios completos y sus fronteras están en la auditoría. Carpetas vacías, igualdad de bytes o ausencia de una referencia textual no autorizan eliminar datos, scripts manuales, evidencia o dependencias.

## Flujo de trabajo

Desde la raíz verificada y con el entorno canónico existente:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify_project_context.ps1
.\.venv39-citylearn-v3\Scripts\python.exe -B -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage prepare
```

Preparar produce un DAG y manifiestos; no entrena. Una campaña preparada nunca se sobrescribe. Cambiar fuentes, datos o protocolo exige identidad y verificación coherentes. `resource_authorization.authorized_stages` permanece vacío hasta autorización expresa de etapas y recursos; el presupuesto preparado no es trabajo ejecutado.

El cliente es el único cuaderno de entrenamiento, [el tutorial Colab](examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb); piloto, cribado (`hpo_screen`), HPO, confirmación y sensibilidad cambian solo `RUN_STAGE` en su celda 7.2. `tools/colab/build_colab_bundle.py` genera el ZIP que aplica la celda 1.2. El [runbook](docs/architecture/runbook.md) detalla las etapas; su aceptación de desconexión/restauración real sigue separada de las pruebas locales.

Después del entrenamiento autorizado, `python -m uc3m.application.pipeline` ofrece `status`, `freeze`, `evaluate`, `analyze` y `deliver` con manifiesto explícito. Evaluación fallida o rechazo devuelve salida no cero. La entrega recibe `--gate-report` y `--analysis-manifest`; conserva análisis y hashes, y declara el alcance de sus archivos. Un paquete de metadatos no equivale a exportación ONNX ni a control de planta.

## Validación

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -B tools/skills/validate_skills.py
.\.venv39-citylearn-v3\Scripts\python.exe -B -m pytest tests/contract/test_spec_kit_consistency.py -q -p no:cacheprovider
powershell -ExecutionPolicy Bypass -File scripts/quality/run_fresh_training_gates.ps1 -CampaignManifest outputs/campaigns/iquitos_factura_v21/campaign_manifest.json
```

La última orden ejecuta el perfil fresh completo, incluidos microaprendizajes nativos; usarla sobre un corte estable y con sus dependencias reales. El reporte vincula campaña, especificación, commit, código, pruebas y JUnit. Una omisión, alteración o evidencia incompleta impide promover. La aceptación científica exige además cobertura y análisis verificables de la campaña; los contratos sintéticos son pruebas del verificador.

El entrenamiento nativo requiere checkout fijado y dependencias locales declaradas. Los namespaces genéricos de los backends se resuelven en su contexto de importación; no deben instalarse paquetes homónimos de PyPI. La instalación del wheel del núcleo y la aceptación nativa se verifican por separado. Python 3.9 conserva la compatibilidad heredada; su fin de soporte y la migración pendiente se documentan en el plan, sin actualización silenciosa del entorno.

## Tesis, historia y fuentes

- [PT_TAPIA_ZAMBRANO original](PT_TAPIA_ZAMBRANO_v6_Iquitos_2.docx).
- [Documento de tesis conservado](docs/tesis.docx).
- [Diseño del entrenamiento](docs/design/entrenamiento.md).
- [Observaciones del jurado](data/audits/jury_observations_manifest.json).
- [Política de componentes y licencias](governance/open_source_policy.yaml).

La metodología se fundamenta en la [tesis de maestría de Costea](https://webthesis.biblio.polito.it/40396/), la [tesis doctoral de Charbonnier](https://ora.ox.ac.uk/objects/uuid%3A4acf19ee-76b3-4e71-a424-259cd9e2d6f5) y los criterios de [reproducibilidad de Pineau et al.](https://www.jmlr.org/papers/v22/20-303.html). Estas fuentes no certifican este repositorio, los coeficientes exactos o un supuesto ganador; la matriz bibliográfica y sus límites están en el plan integrado.
