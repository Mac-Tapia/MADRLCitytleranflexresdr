# Manual de Instalacion de Dependencias — CityLearn v3 MADRL

**Proyecto:** `MADRLCitytleranflexresdr`
**Ultima actualizacion:** 2026-12-06
**Entornos cubiertos:** Windows local (RTX 4060); el entrenamiento se ejecuta en Colab H100 (`docs/architecture/runbook.md`). El entrenamiento en AWS se retiró.

Este manual documenta que dependencias instalar, en que orden y en que archivos del repositorio estan definidas, para poder entrenar sin errores de compatibilidad los 3 MADRL que compiten en la campaña vigente `factura_v24` (HAPPO, MATD3, MAAC; estado en `specs/STATUS.md`). MASAC se evaluó hasta `factura_v20`, se retiró (SPEC-015 D-M3-26) y queda como trabajo futuro; su backend ya no forma parte del repositorio.

Desde 2026-06-16 todas las dependencias del proyecto estan consolidadas en un
unico archivo en la raiz: **`requirements.txt`**. Windows y Colab instalan a
partir de ese mismo archivo (antes habia listas duplicadas en el script de
Windows).

## 1. Requisitos de sistema

| Requisito | Version/detalle | Para que |
| --------- | ---------------- | -------- |
| Python | 3.9 (exacto, no 3.10+) | Compatibilidad MARLlib/Ray 1.8.0 |
| Git | con soporte de submodules | Clonar repo principal + 8 submodulos (`.gitmodules`) |
| `uv` (astral) | ultima | Crea el venv 3.9 reproducible |
| PowerShell 7 (`pwsh.exe`) | local Windows | Lanzar entrenamiento |
| Driver NVIDIA | >=560.94 | Soporte CUDA 12.6 |
| CUDA Toolkit | 12.6 (via wheel de torch, sin instalacion aparte) | Entrenamiento GPU |
| Google Chrome | version reciente | Solo para `tools/figures/generate_architecture_pdfs.py` |

## 2. Mapa de archivos de dependencias

```text
requirements.txt                                           FUENTE UNICA: todas las dependencias (incluye -e ./CityLearn y -e .)
pyproject.toml                                              paquete uc3m (raiz del proyecto, leido por -e .)
CityLearn/requirements.txt                                  CityLearn v2 base (leido por -e ./CityLearn)
CityLearn/setup.py                                           instala CityLearn editable
CityLearn/scripts/setup_citylearn_v3_training_env.ps1        script Windows: crea el venv y corre `pip install -r requirements.txt`
external/HARL/setup.py                                       backend HAPPO (usado via sys.path, no se pip-instala)
external/MAAC/                                               backend MAAC (usado via sys.path; sin requirements propio)
external/MARLlib/requirements.txt                            MARLlib, capa de referencia (citylearn/v3/marllib_env.py); no es backend de la campana
external/off-policy/requirements.txt                         OBSOLETO — no usar (ver nota)
```

**Nota sobre `external/off-policy/requirements.txt`:** es el requirements original del repositorio upstream (torch 1.5.1+cu101, TensorFlow 2.0.0, dependencias estilo Python 2). Es obsoleto y no se instala. El backend MATD3 reutiliza el codigo de `external/off-policy` ejecutandose sobre el mismo venv principal (torch 2.8.0+cu126, numpy 1.23.5), no sobre ese requirements.txt.

**Nota sobre `external/HARL` y `external/MARLlib`:** sus paquetes (`harl`, `marllib`) NO se instalan con `pip install -e`. El codigo se usa directamente agregando esas carpetas a `sys.path` en tiempo de ejecucion (ver `CityLearn/scripts/check_citylearn_v3_training_ready.py`). Lo que SI se instala via `requirements.txt` son las dependencias reales que ese codigo necesita para importarse: `ray[rllib]==1.8.0`, `gym==0.20.0`, `icecream`, `supersuit`, `pettingzoo`, etc.

## 3. Instalacion — comando unico (Windows)

Con el venv Python 3.9 ya creado y activado, **todo el proyecto se instala con un solo comando** desde la raiz:

```powershell
pip install -r requirements.txt
```

Ese comando instala, en una sola resolucion de dependencias: CityLearn editable (`-e ./CityLearn`), el paquete `uc3m` editable (`-e .`), y todas las versiones fijas de compatibilidad RL (numpy, gym, gymnasium, protobuf, ray[rllib], etc.). No requiere pasos de `--force-reinstall` separados porque todas las restricciones de version se resuelven juntas.

El unico paso que queda fuera de ese archivo es PyTorch con soporte CUDA, porque necesita un indice de wheels especifico (no se puede mezclar con el indice por defecto de PyPI sin arriesgar version incorrecta):

```powershell
pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu126
```

Este segundo comando debe ejecutarse **despues** del primero: `-e ./CityLearn` instala una build CPU generica de torch como dependencia transitiva, y este paso la reemplaza por la build CUDA.

## 4. Secuencia de instalacion — Windows local

### 4.1 Opcion rapida (script wrapper, recomendada)

```powershell
# 1. Clonar con submodulos
git clone --recurse-submodules https://github.com/Mac-Tapia/MADRLCitytleranflexresdr.git
cd MADRLCitytleranflexresdr

# 2. Crear venv 3.9 + instalar TODO desde requirements.txt
pwsh.exe -File CityLearn\scripts\setup_citylearn_v3_training_env.ps1

# 3. Instalar PyTorch CUDA explicitamente (el paso 2 deja build CPU)
.\.venv39-citylearn-v3\Scripts\python.exe -m pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu126

# 4. Verificar
.\.venv39-citylearn-v3\Scripts\python.exe -m pip check
.\.venv39-citylearn-v3\Scripts\python.exe -B CityLearn\scripts\check_citylearn_v3_training_ready.py --strict
```

### 4.2 Opcion manual paso a paso (mismos comandos que ejecuta el script anterior)

Util para depurar un fallo puntual de instalacion sin tener que reejecutar todo el wrapper.

```powershell
# Paso 0 — clonar con submodulos y entrar al proyecto
git clone --recurse-submodules https://github.com/Mac-Tapia/MADRLCitytleranflexresdr.git
cd MADRLCitytleranflexresdr

# Paso 1 — verificar que uv esta instalado (si no, instalarlo)
Get-Command uv -ErrorAction SilentlyContinue
# Si no aparece nada, instalar uv:
#   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Paso 2 — instalar Python 3.9 via uv y crear el venv del proyecto
uv python install 3.9
uv venv --python 3.9 .venv39-citylearn-v3

# Paso 3 — definir la ruta al interprete del venv (se usa en todos los pasos siguientes)
$Python = ".\.venv39-citylearn-v3\Scripts\python.exe"

# Paso 4 — actualizar pip/setuptools/wheel a las versiones validadas
& $Python -m ensurepip --upgrade
& $Python -m pip install --force-reinstall "pip==21.3.1" "setuptools==65.5.0" "wheel==0.38.0"

# Paso 5 — instalar TODAS las dependencias en un solo comando (requirements.txt
# incluye -e ./CityLearn, -e . y las versiones fijas de compatibilidad RL)
& $Python -m pip install -r requirements.txt

# Paso 6 — instalar PyTorch con soporte CUDA (el paso 5 deja build CPU)
& $Python -m pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu126

# Paso 7 — verificar consistencia de paquetes instalados
& $Python -m pip check

# Paso 8 — smoke test especifico del proyecto (falla si algo critico no esta listo).
# --schema-path es obligatorio: no hay dataset por defecto (SPEC-016 D-V6-117). El esquema es el del
# dataset de configs/experiments/iquitos.yaml (iquitos_v6_trial29; su estado y hash en specs/STATUS.md).
& $Python -B CityLearn\scripts\check_citylearn_v3_training_ready.py --strict `
    --schema-path "data\campaigns\iquitos_v6_trial29\splits\train_2023\schema.json" `
    --scenario E1
```

## 5. Librerias clave y por que la version esta fija

| Libreria | Version fija | Por que no se puede subir |
| -------- | ------------- | -------------------------- |
| `numpy` | `1.23.5` | MARLlib 1.0.3 / Ray 1.8.0 rompen con NumPy >=2.0 |
| `ray[rllib]` | `1.8.0` | MARLlib (capa de referencia) depende de la API antigua de RLlib |
| `gym` | `0.20.0` | Compatibilidad con Ray 1.8.0 |
| `gymnasium` | `0.28.1` | Wrapper que usa CityLearn v2/v3 |
| `protobuf` | `3.20.3` | Conflicto con Ray 1.8.0 si se sube |
| `torch` | `2.8.0+cu126` | Version validada con RTX 4060 (CUDA 12.6) |
| `scikit-learn` | `<=1.2.2` | Compatibilidad de API con doe_xstock/CityLearn |

## 6. Verificacion final

Antes de lanzar una corrida larga, confirmar:

```powershell
.\.venv39-citylearn-v3\Scripts\python.exe -m pip check
.\.venv39-citylearn-v3\Scripts\python.exe -B CityLearn\scripts\check_citylearn_v3_training_ready.py --strict --schema-path data\campaigns\iquitos_v6_trial29\splits\train_2023\schema.json --scenario E1
```

Documentacion relacionada: `docs/architecture/runbook.md`.
