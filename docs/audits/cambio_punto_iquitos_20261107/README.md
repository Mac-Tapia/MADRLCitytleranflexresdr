# Viabilidad del reparto por punto de cambio en Iquitos (2026-11-07)

**Spec:** [SPEC-016](../../../specs/016-iquitos-v6/spec.md), FR-016.1 original · **Decisión resultante:** D-V6-14
**Reproducción:** `.venv39-citylearn-v3/Scripts/python.exe docs/audits/cambio_punto_iquitos_20261107/reproductions.py`

## Pregunta

¿Puede la regresión con punto de cambio de ASHRAE Guideline 14 (modelo de 3 parámetros para refrigeración, `E/día = b0 + b1·max(0, T − Tb)`) separar la refrigeración de la carga base con las facturas mensuales de los edificios del sitio anterior a D-V6-62?

## Datos

- **Energía:** punta + fuera de punta de `CityLearn/data/buildingcsv/B_*.csv` (D-V6-15), 2023-2025. Quedan 33 meses por edificio con energía mayor que 0 (25 en un edificio retirado después, D-V6-62).
- **Temperatura:** media mensual de T2M de NASA POWER en `data/campaigns/iquitos_v5/raw/weather/`, en hora local (UTC−5).

## Resultado

La temperatura media mensual va de 24,98 a 26,92 °C: un rango de 1,94 °C en 36 meses. La refrigeración funciona todo el año, así que ningún mes queda por debajo de la temperatura de balance. La regresión solo estima la sensibilidad marginal por encima de `Tb`, no la energía total de refrigeración.

| Edificio | Pendiente (kWh/día·°C) | t | CV(RMSE) | Refrigeración estimada |
|---|---|---|---|---|
| Building_0 | −87 | −1,83 | 45,2 % | −13 % |
| Building_1 | −3 273 | −5,44 | 27,9 % | −17 % |
| Building_2 | +266 | +2,12 | 6,8 % | 3 % |
| Building_3 | +306 | +2,82 | 6,5 % | 3 % |
| Building_4 | +1 027 | +2,00 | 29,5 % | 3 % |
| Building_5 | −115 | −2,45 | 19,2 % | −5 % |
| Building_6 | −5 | −0,32 | 14,0 % | −1 % |
| Building_7 | +667 | +3,36 | 12,1 % | 7 % |
| Building_8 | +580 | +2,48 | 7,7 % | 4 % |
| Building_9 | +44 | +3,48 | 13,6 % | 9 % |
| Building_10 | +26 | +3,34 | 12,6 % | 8 % |
| Building_11 | −1 073 | −2,55 | 24,5 % | −3 % |
| Building_12 | +171 | +1,38 | 16,0 % | 5 % |
| Building_13 | +191 | +4,44 | 8,3 % | 7 % |

*Las filas de los tres edificios retirados del sitio (SPEC-016 D-V6-62) se borraron el 2026-12-06 por orden del propietario; las demás cifras y los conteos de la lectura, medidos sobre el sitio anterior a D-V6-62, se conservan.*

- **Pendiente negativa en 6 edificios** (Building_0, Building_1, Building_5, Building_6, Building_11 y uno retirado después, D-V6-62): físicamente imposible para un modelo de refrigeración.
- **Estimación no significativa en 8 edificios** (|t| < 2).
- **Conclusión:** con un clima casi constante, la regresión no puede identificar la parte de la factura que corresponde a la refrigeración. FR-016.1 en su redacción original queda sustituido por D-V6-14.

## Otros hallazgos de los datos

- **`totalEnergiaActiva` no coincide con punta + fuera de punta** en Building_0 (36 de 37 meses), Building_6 (34), Building_12 (36), Building_13 (36) y un edificio retirado después (34; D-V6-62). Se usa la suma de punta y fuera de punta (D-V6-15), como ya documenta la destilación.
- **`Building_2.csv` tiene 1 012 863 filas**, de las que solo 37 tienen datos; el resto son filas vacías de la exportación. Los lectores deben descartar las filas vacías.

## Límites

- Prueba de viabilidad, no modelo final.
- La rejilla de `Tb` cubre solo el rango observado.
- No se probaron los modelos de 4 o 5 parámetros: con un rango de 2 °C tampoco pueden identificar la temperatura de balance.
