"""
Persistencia de predicciones y consulta vs resultados en `games`.
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text

from config.database import engine
from src.prediction.upcoming_predictions import DayPredictions

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS prediction_records (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    game_id VARCHAR(50) NOT NULL,
    game_date DATE NOT NULL,
    season INT NOT NULL,
    home_team_id INT NOT NULL,
    away_team_id INT NOT NULL,
    predicted_home_win_prob DOUBLE NOT NULL,
    predicted_at DATETIME NOT NULL,
    model_path VARCHAR(512) NOT NULL,
    UNIQUE KEY uq_game_model (game_id, model_path(255)),
    KEY idx_game_date (game_date),
    KEY idx_predicted_at (predicted_at),
    KEY idx_season (season)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def ensure_prediction_table() -> None:
    with engine.connect() as conn:
        conn.execute(text(_CREATE_SQL))
        conn.commit()


def history_enabled() -> bool:
    return os.getenv("PREDICTION_HISTORY", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def upsert_from_days(days_data: list[DayPredictions], model_path: Path) -> int:
    """
    Inserta/actualiza una fila por partido predicho (mismo game_id + model_path → última predicción).
    Devuelve número de filas afectadas.
    """
    if not history_enabled():
        return 0

    ensure_prediction_table()
    mp = str(model_path.resolve())
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sql = text(
        """
        INSERT INTO prediction_records (
            game_id, game_date, season, home_team_id, away_team_id,
            predicted_home_win_prob, predicted_at, model_path
        ) VALUES (
            :game_id, :game_date, :season, :home_team_id, :away_team_id,
            :prob, :predicted_at, :model_path
        )
        ON DUPLICATE KEY UPDATE
            predicted_home_win_prob = VALUES(predicted_home_win_prob),
            predicted_at = VALUES(predicted_at),
            game_date = VALUES(game_date),
            season = VALUES(season),
            home_team_id = VALUES(home_team_id),
            away_team_id = VALUES(away_team_id)
        """
    )
    n = 0
    with engine.begin() as conn:
        for block in days_data:
            for g in block.games:
                if g.skip_reason or g.home_win_probability is None:
                    continue
                if g.home_team_id is None or g.away_team_id is None:
                    continue
                conn.execute(
                    sql,
                    {
                        "game_id": g.game_id,
                        "game_date": g.game_date,
                        "season": g.season,
                        "home_team_id": int(g.home_team_id),
                        "away_team_id": int(g.away_team_id),
                        "prob": float(g.home_win_probability),
                        "predicted_at": now,
                        "model_path": mp,
                    },
                )
                n += 1
    return n


def fetch_history_rows(*, limit: int = 200, days_back: int = 120) -> list[dict[str, Any]]:
    ensure_prediction_table()
    q = text(
        """
        SELECT
            pr.id,
            pr.game_id,
            pr.game_date,
            pr.season,
            pr.home_team_id,
            pr.away_team_id,
            pr.predicted_home_win_prob,
            pr.predicted_at,
            pr.model_path,
            g.home_score,
            g.away_score,
            ht.abbreviation AS home_abbr,
            at.abbreviation AS away_abbr
        FROM prediction_records pr
        LEFT JOIN games g ON g.game_id = pr.game_id
        LEFT JOIN teams ht ON ht.id = pr.home_team_id
        LEFT JOIN teams at ON at.id = pr.away_team_id
        WHERE pr.game_date >= DATE_SUB(CURDATE(), INTERVAL :days_back DAY)
        ORDER BY
            IF(pr.game_date > CURDATE(), 1, 0),
            IF(pr.game_date > CURDATE(), pr.game_date, '1970-01-01') ASC,
            CASE
                WHEN pr.game_date = DATE_SUB(CURDATE(), INTERVAL 1 DAY) THEN 0
                WHEN pr.game_date = CURDATE() THEN 1
                WHEN pr.game_date < DATE_SUB(CURDATE(), INTERVAL 1 DAY) THEN 2
                ELSE 3
            END,
            IF(
                pr.game_date < DATE_SUB(CURDATE(), INTERVAL 1 DAY),
                pr.game_date,
                '1970-01-01'
            ) DESC,
            pr.game_id DESC
        LIMIT :lim
        """
    )
    with engine.connect() as conn:
        rows = conn.execute(q, {"lim": limit, "days_back": days_back}).mappings().all()
    return [dict(r) for r in rows]


def compute_summary(enriched: list[dict[str, Any]]) -> dict[str, Any]:
    resolved = [r for r in enriched if r.get("resolved")]
    n = len(enriched)
    nr = len(resolved)
    if nr == 0:
        return {
            "n_records": n,
            "n_resolved": 0,
            "n_pending": n,
            "accuracy": None,
            "brier_mean": None,
            "log_loss_mean": None,
        }
    correct = sum(1 for r in resolved if r["correct"])
    briers = [r["brier_contribution"] for r in resolved if r["brier_contribution"] is not None]
    lls = [r["log_loss_contribution"] for r in resolved if r["log_loss_contribution"] is not None]
    return {
        "n_records": n,
        "n_resolved": nr,
        "n_pending": n - nr,
        "accuracy": correct / nr,
        "brier_mean": sum(briers) / len(briers) if briers else None,
        "log_loss_mean": sum(lls) / len(lls) if lls else None,
    }


def enrich_row(r: dict[str, Any]) -> dict[str, Any]:
    """Añade campos derivados para la API."""
    hs, as_ = r.get("home_score"), r.get("away_score")
    prob = float(r["predicted_home_win_prob"])
    resolved = hs is not None and as_ is not None
    out = dict(r)
    out["predicted_home_win"] = prob >= 0.5
    out["resolved"] = resolved
    if resolved:
        home_won = int(hs) > int(as_)  # empate: no cuenta como victoria local
        out["actual_home_win"] = home_won
        out["correct"] = (prob >= 0.5) == home_won
        y = 1.0 if home_won else 0.0
        out["brier_contribution"] = (y - prob) ** 2
        eps = 1e-6
        p = min(max(prob, eps), 1.0 - eps)
        out["log_loss_contribution"] = -(y * math.log(p) + (1.0 - y) * math.log(1.0 - p))
    else:
        out["actual_home_win"] = None
        out["correct"] = None
        out["brier_contribution"] = None
        out["log_loss_contribution"] = None
    return out
