# Preparación del nuevo entrenamiento para Google Colab

## Entregables

<div align="justify">

- Único notebook de entrenamiento: `examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb`.
  Piloto, HPO, confirmación y sensibilidad usan este mismo cuaderno; solo cambia
  `RUN_STAGE` en la celda 7.2. No se guardan copias por etapa ("piloto", "oficial").
- Paquete de cambios y dataset: `outputs/colab_delivery/colab_modular_overlay.zip`.
- Generador reproducible del paquete: `python -B tools/colab/build_colab_bundle.py`.
- Pasos, puertas y limitaciones del piloto: [runbook](runbook.md), sección 4. El [plan del módulo 8](../plans/modulo8_campana.md) es el registro histórico de las campañas v15–v20.

El cuaderno modular (`madrl_citylearn_v3_modular_colab.ipynb`) y su generador se
retiraron el 2026-11-28 por decisión del propietario; sus celdas de evaluación,
congelado, análisis y entrega ya están en el tutorial (C9, C8, C10, C11).

El botón **Open in Colab** del tutorial abre la revisión publicada en GitHub. El
tutorial también se puede abrir localmente en VS Code y ejecutar con el kernel de
Colab. Llama a la CLI `uc3m.application.training.cli` y sincroniza los intentos
finalizados.
El ZIP lleva las fuentes, las configuraciones y el dataset congelado, con el hash de cada
archivo. La celda 1.2 hace checkout del commit del paquete, así que ese commit
y los de los submódulos deben estar publicados.
No contiene entornos virtuales, salidas de entrenamiento ni perfiles de navegador.

</div>

## Usar el tutorial

<div align="justify">

1. Abre **Open in Colab** con la cuenta Pro. En un entorno con GPU, ejecuta
   **0.verify** y **1.1** para comprobar la memoria antes de instalar.
2. Sube `colab_modular_overlay.zip` a `/content`, o deja que **1.1b** lo copie desde
   `MyDrive/MADRL_campaigns/` (si hay más de un ZIP, indica `BUNDLE_IN_DRIVE`), y
   continúa con **1.2**, que verifica commit, submódulos y hash de cada archivo.
3. Monta Drive en **1.5**, restaura los intentos en **2.1** y revisa los
   recursos en **7.1** y **7.2**. El entrenamiento está desactivado por defecto.
4. Elige `RUN_STAGE` en **7.2** (por defecto `pilot`; después `hpo_screen`, `hpo`, `confirm` o
   `sensitivity`) y revisa el plan que imprime: presupuesto, recursos medidos y trabajadores de la fase.
   Con `CONTINUE_AFTER_PILOT = ('hpo_screen', 'hpo')` el piloto encadena el cribado y la HPO sin corte,
   como autorizó el propietario el 2026-12-03; `confirm` y `sensitivity` exigen una autorización aparte.
5. Con la decisión escrita del propietario para esa etapa, pon `EXECUTE_STAGE = True`
   y escribe la referencia en `OWNER_DECISION`. Esto pasa `--owner-authorized` a la CLI.
   La ejecución normal de todas las celdas prepara, pero no lanza entrenamiento.
   Al terminar, vuelve a `EXECUTE_STAGE = False` y `OWNER_DECISION = ''`.

La primera reconstrucción usa el commit del paquete. No se cambia de revisión
ni se borra un checkout preexistente incompatible; en ese caso usar un runtime
limpio. Cada corrida registra argumentos nativos, dataset y fuentes por hash.

</div>

## Recursos

<div align="justify">

Episodios de 8760 pasos, tres algoritmos (HAPPO, MATD3 y MAAC, SPEC-015
D-M3-26) y los tratamientos de cada etapa (`configs/experiments/iquitos.yaml`). Hay una
sola fase, `training_phases: [[HAPPO, MATD3, MAAC]]` (SPEC-015 D-M3-27), en una H100.
`uc3m/application/training/phases.py` reparte los intentos con las CPU, la RAM y la VRAM
medidas: cada intento reserva el `runtime_requirements` de su algoritmo en
`configs/algorithms/native.yaml` (RAM/VRAM: HAPPO 4/1 GiB, MATD3 10/1 GiB y MAAC 5/4 GiB),
con un piso de RAM de 4 GiB (`phases.RAM_FLOOR_GIB`), y al terminar un intento entra el
siguiente pendiente que quepa en la memoria libre. Tras el piloto, cada algoritmo reserva
su pico medido × 1,10 (D-M3-21).

Ese reparto no recorta buffers ni capacidad. Si los recursos no alcanzan, la fase queda
con 0 trabajadores y la etapa se detiene incompleta. Los requisitos son estimaciones y no
prueban ausencia de OOM: CUDA, buffers en CPU y fragmentación deben validarse en el runtime
real. La celda 7.2 guarda el pico de RAM y VRAM de la etapa; las reservas vigentes salen
del piloto de `factura_v20` (`docs/audits/mediciones_factura_v20.json`). No mezclar
estadísticas de tratamientos con hiperparámetros efectivos distintos.

El cuaderno indica Colab Pro con RAM alta y una H100. La disponibilidad, tipo de GPU y
tiempo de sesión no están garantizados por Colab:
https://research.google.com/colaboratory/faq.html .

</div>

## Fronteras y estado real

<div align="justify">

Colab/Drive se habilitan por la petición explícita del usuario como destino
opcional; no se reinstalan sus MCP ni se hacen obligatorios para las pruebas
locales. Son servicios externos, no componentes que se declaren software OSI.
Las pruebas locales no necesitan cuenta ni suscripción; el entrenamiento de esta
campaña se ejecuta solo en Colab.

En desarrollo rige exclusivamente D:/MADRLCitytleranflexresdr. En Colab se
autoriza exclusivamente /content/MADRLCitytleranflexresdr con el mismo origin;
la entrada Linux no intenta ejecutar PowerShell. No se usa otro proyecto.

Probado localmente: construcción de argumentos de 3 algoritmos × 3 escenarios, presupuesto
de recursos, identidad, compilación de todas las celdas, preservación de fuentes y smokes
nativos de los backends de HAPPO, MATD3 y MAAC. El piloto de `factura_v20` corrió en una H100 de Colab
(`docs/audits/mediciones_factura_v20.json`); no se ha comprobado en Colab el bloqueo sobre
Drive. La reanudación tras un cierre real de la sesión se comprobó en Colab con `factura_v31`
(SPEC-018 D-18.35 y D-18.36). «Reanudación» significa continuar el
intento cortado desde su último episodio completo con un punto de control verificado
(reanudación exacta, SPEC-015 D-M3-14); sin punto de control válido empieza en el episodio 0,
y los intentos verificados se reutilizan. La celda 2.1 comprueba campaña, dataset y fuentes antes de
lanzar. Restaura de Drive ocho intentos a la vez y lee cada copia una sola vez, verificándola
byte a byte contra la huella del manifiesto (D-18.37). Por eso la 7.0, la 7.1 y la 7.2 se ponen
en cola detrás de la 2.1, para que la sesión no quede inactiva al terminar la restauración. La
celda 1.5b aparta, sin borrarla, la copia de los manifiestos que trae el clon de Git cuando Drive
ya guarda la campaña verificada. Ninguna celda del cuaderno prueba el bloqueo de Drive: la prueba es una celda
temporal descrita en la sección 5.4 del plan del módulo 8.

En la 7.2 las tres cadenas comparten la H100. Cada cadena mantiene al menos tres intentos
corriendo; por encima de ese mínimo entra primero la que tiene más trabajo pendiente, medido
con los segundos por episodio de sus intentos terminados. En `factura_v31` esa cadena es
MATD3, a unos 2 pasos/s por intento frente a 3-4 de HAPPO y 10-13 de MAAC. El disco guarda
12 GiB de reserva además de lo que aún escribirán los intentos en curso, y una línea
`[espera]` dice por qué no entra el siguiente intento (SPEC-018 D-18.39). Solo cambia el
orden de entrada: el código que entrena y sus puntos de reanudación no se tocan.

El sitio de esos tres intentos se guarda desde el arranque, aunque la cadena pida turno más
tarde porque aún revisa sus intentos terminados o pasa de una etapa a otra (SPEC-018 D-18.42).
Una cadena que ya tiene tres intentos corriendo no ocupa ese sitio, y la línea `[espera] ...
cede el turno: se guarda sitio para ...` lo dice. El 26 de diciembre de 2026 MAAC quedó horas
en cola porque HAPPO y MATD3 habían reservado antes casi toda la RAM.

Cada restauración vuelve a comprobar los intentos terminados contra su plan. En `confirm` y
`sensitivity` las opciones fijas del algoritmo se aceptan en cualquier orden, siempre con los
mismos valores (SPEC-018 D-18.40). El intento se lanza con el orden de
`configs/algorithms/native.yaml` y el manifiesto guarda esas opciones en orden alfabético; el
23 de diciembre de 2026 esa diferencia hizo rechazar los 11 intentos terminados de `confirm` de
MAAC en E1. El resto de la lista se sigue comparando en su posición exacta.

Un intento terminado se restaura sin los archivos que solo Drive necesita guardar (SPEC-018
D-18.41): su traza comprimida, sus modelos por episodio, `checkpoint_latest.pt` y `native_cache`.
Conserva su evidencia, sus resultados y el modelo que nombra `learning_evidence.json`, que es lo
que usan la confianza y la evaluación congelada. En Drive no se borra nada. La restauración verifica
byte a byte lo que copia y comprueba por nombre y tamaño lo que se queda en Drive, sin descargarlo
(D-18.44); si algo no coincide, vuelve a leer todos los bytes. Un
intento de la HPO de MAAC pasa de unos 2,1 GiB a 0,26 GiB en el disco de Colab.

La restauración lee 6 archivos a la vez dentro de cada intento y escribe su avance cada minuto en
líneas `[restauración]`: intentos hechos y total, lo leído de Drive y el tiempo que falta al ritmo
medido (SPEC-018 D-18.43). El 29 de diciembre de 2026 pasó más de 3 horas sin imprimir nada. La
copia hacia Drive durante el entrenamiento no cambia. De los unos 219 GiB que leía, unos 172 eran
archivos que no copia; desde D-18.44 ya no los descarga.

La evaluación congelada corre un proceso por CPU con un solo hilo cada uno
(`stage_environment` en `tools/colab/colab_session.py`). El 1 de enero de 2027, sin ese límite,
47 procesos llevaron 48 CPU a una carga de 690 y los de MAAC en `test_2025` avanzaban unas 630
horas simuladas por hora. El entrenamiento ya usaba un hilo y no cambia. Una sesión nueva ejecuta
las celdas de siempre hasta la 7.2 y, en cola detrás, las secciones 8, 9 y 10: conserva las
evaluaciones terminadas, hace solo las que faltan y, con la campaña cerrada, elige la prueba
final, corre la puerta de software y publica la entrega sin editar nada. Si el informe estadístico
derivado se rechaza en otro servidor por el redondeo, el cierre lo avisa y sigue.

La preparación no demuestra paridad de optimizador/RNG/replay, validez de una
campaña multisemilla ni un mejor modelo final. El manifiesto mantiene esos
pendientes explícitos y no los cierra con un smoke.

</div>
