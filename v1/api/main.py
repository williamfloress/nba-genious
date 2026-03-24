"""
API REST para el dashboard Next.js.

Ejecutar desde la carpeta v1 (con venv activado):
  uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

Variables:
  NBA_MODEL_PATH   ruta al .pkl (opcional)
  CORS_ORIGINS     orígenes separados por coma (opcional)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

_V1 = Path(__file__).resolve().parents[1]
if str(_V1) not in sys.path:
    sys.path.insert(0, str(_V1))

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from api.serialize import day_to_json
from src.prediction.history_store import (
    compute_summary,
    enrich_row,
    fetch_history_rows,
    upsert_from_days,
)
from src.prediction.scoreboard_sync import sync_games_scores_for_pending_predictions
from src.prediction.upcoming_predictions import compute_upcoming_predictions

DEFAULT_MODEL = _V1 / "models" / "moneyline_home.pkl"

_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")

app = FastAPI(
    title="NBA Genius API",
    description="Predicciones moneyline y datos de contexto para el frontend.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/predictions/upcoming")
def predictions_upcoming(
    days: int = Query(3, ge=1, le=14, description="Días desde hoy (inclusive)"),
    timeout: int = Query(60, ge=5, le=180, description="Timeout NBA API (s)"),
    persist: bool = Query(
        True,
        description="Guardar/actualizar filas en prediction_records (historial de aciertos)",
    ),
) -> dict:
    """
    Lista por día con partidos del scoreboard + probabilidades y snapshots.
    """
    raw = os.getenv("NBA_MODEL_PATH", "").strip()
    model_path = Path(raw) if raw else DEFAULT_MODEL

    days_data, err = compute_upcoming_predictions(
        days=days,
        model_path=model_path,
        timeout=timeout,
    )

    if err:
        return {"error": err, "model_path": str(model_path.resolve()), "days": []}

    scores_synced: int | None = None
    scores_sync_error: str | None = None
    try:
        scores_synced, scores_sync_error = sync_games_scores_for_pending_predictions(
            days_back=14,
            timeout=min(timeout, 90),
            max_dates=8,
        )
    except Exception as e:  # noqa: BLE001
        scores_sync_error = str(e)

    history_saved: int | None = None
    history_error: str | None = None
    if persist:
        try:
            history_saved = upsert_from_days(days_data, model_path)
        except Exception as e:  # noqa: BLE001
            history_error = str(e)

    return {
        "error": None,
        "model_path": str(model_path.resolve()),
        "days": [day_to_json(d) for d in days_data],
        "history_saved": history_saved,
        "history_error": history_error,
        "scores_synced": scores_synced,
        "scores_sync_error": scores_sync_error,
    }


@app.get("/api/predictions/history")
def predictions_history(
    limit: int = Query(200, ge=1, le=500),
    days_back: int = Query(120, ge=7, le=365),
    sync_scores: bool = Query(
        True,
        description="Actualizar tabla games con marcadores finales (NBA Scoreboard) antes de listar",
    ),
    timeout: int = Query(60, ge=10, le=180, description="Timeout peticiones NBA al sincronizar"),
) -> dict:
    """
    Predicciones guardadas comparadas con el marcador en `games` (si ya existe).
    """
    scores_synced: int | None = None
    scores_sync_error: str | None = None
    if sync_scores:
        try:
            scores_synced, scores_sync_error = sync_games_scores_for_pending_predictions(
                days_back=days_back,
                timeout=timeout,
                max_dates=min(28, max(12, days_back // 5)),
            )
        except Exception as e:  # noqa: BLE001
            scores_sync_error = str(e)

    try:
        rows = fetch_history_rows(limit=limit, days_back=days_back)
    except Exception as e:  # noqa: BLE001
        return {
            "error": str(e),
            "summary": None,
            "games": [],
            "scores_synced": scores_synced,
            "scores_sync_error": scores_sync_error,
        }

    enriched: list[dict[str, Any]] = []
    for r in rows:
        er = enrich_row(dict(r))
        pa = er.get("predicted_at")
        if hasattr(pa, "isoformat"):
            er["predicted_at"] = pa.isoformat()
        gd = er.get("game_date")
        if gd is not None and hasattr(gd, "isoformat"):
            er["game_date"] = gd.isoformat()[:10]
        elif gd is not None:
            er["game_date"] = str(gd)[:10]
        enriched.append(er)

    return {
        "error": None,
        "summary": compute_summary(enriched),
        "games": enriched,
        "scores_synced": scores_synced,
        "scores_sync_error": scores_sync_error,
    }
