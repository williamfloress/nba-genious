# NBA Genius

Proyecto local para **estimar la probabilidad de victoria del equipo local** (moneyline) en partidos NBA usando un modelo de aprendizaje automático entrenado con datos históricos (MySQL). Incluye una API REST, un panel web y, de forma opcional, una interfaz Streamlit.

## Qué hace

- **Predicción por partido:** a partir del calendario oficial (NBA Stats), construye las características del enfrentamiento (forma reciente, Elo, descanso, etc.) y devuelve la probabilidad de que gane el local.
- **Panel web (Next.js):** lista próximos partidos por días, muestra probabilidades y detalle por partido (comparativa de forma, señales del modelo).
- **Historial de aciertos:** guarda predicciones en base de datos y las compara con el marcador final cuando existe en la tabla `games`; puede sincronizar marcadores recientes vía scoreboard NBA sin depender solo del scraper masivo por temporada.
- **API FastAPI:** expone predicciones y historial para el frontend u otros clientes.
- **Streamlit (opcional):** prototipo rápido sobre el mismo núcleo Python.

## Requisitos previos

- Python 3.10+ (entorno virtual recomendado en `v1/venv`).
- Node.js 20+ (para `frontend/`).
- MySQL con la base y tablas del proyecto (equipos, partidos, estadísticas según el esquema en `v1/src/db/`). Sin datos cargados el modelo no puede entrenarse ni producir predicciones fiables.

## Estructura del repositorio

| Carpeta | Rol |
|--------|-----|
| `v1/` | Python: features, entrenamiento, scrapers, API (`api/main.py`), Streamlit. |
| `frontend/` | Next.js: dashboard y `/historial`. |

El archivo `requirements.txt` en la **raíz** instala las dependencias de `v1/`.

## Puesta en marcha (Windows / PowerShell)

### 1. Dependencias Python

Desde la raíz del repo:

```powershell
cd C:\ruta\nba-genius
.\v1\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si aún no tienes el venv:

```powershell
cd v1
python -m venv venv
.\venv\Scripts\Activate.ps1
cd ..
pip install -r requirements.txt
```

### 2. API (FastAPI)

Con el venv activado:

```powershell
cd v1
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

Por defecto se usa el modelo en `v1/models/moneyline_home.pkl` si existe. Para otra ruta:

`set NBA_MODEL_PATH=C:\ruta\moneyline_home.pkl` (sesión actual de PowerShell).

### 3. Frontend (Next.js)

En otra terminal:

```powershell
cd frontend
copy .env.local.example .env.local
npm install
npm run dev
```

Abre [http://localhost:3000](http://localhost:3000). La variable `NEXT_PUBLIC_API_URL` apunta a la API (por defecto `http://127.0.0.1:8000`).

- Historial de predicciones: [http://localhost:3000/historial](http://localhost:3000/historial)

### 4. Streamlit (opcional)

```powershell
cd v1
python -m streamlit run streamlit_app.py
```

Usa `python -m streamlit` para asegurar el intérprete del venv.

## Variables de entorno útiles (API / backend)

| Variable | Efecto |
|----------|--------|
| `NBA_MODEL_PATH` | Ruta al fichero `.pkl` del modelo. |
| `PREDICTION_HISTORY=0` | No guarda filas en el historial al consultar predicciones próximas. |

Detalle adicional del frontend: `frontend/README.md`.

## Nota sobre rutas

Si `pip` no encuentra `requirements.txt`, confirma con `Get-Location` que estás en la raíz `nba-genius` (o usa `pip install -r v1\requirements.txt` si ejecutas desde otra carpeta).
