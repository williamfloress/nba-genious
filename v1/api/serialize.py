"""Serialización JSON de predicciones (numpy-safe)."""
from __future__ import annotations

from typing import Any

from src.prediction.upcoming_predictions import DayPredictions, UpcomingGamePrediction


def _num(v: Any) -> float | int | None:
    if v is None:
        return None
    if hasattr(v, "item"):
        return float(v.item())
    if isinstance(v, (float, int)):
        return v
    return float(v)


def _json_dict(d: dict[str, float] | None) -> dict[str, float] | None:
    if d is None:
        return None
    return {k: float(_num(v)) for k, v in d.items()}


def game_to_json(g: UpcomingGamePrediction) -> dict[str, Any]:
    return {
        "game_id": g.game_id,
        "game_date": g.game_date,
        "season": g.season,
        "away_abbr": g.away_abbr,
        "home_abbr": g.home_abbr,
        "away_label": g.away_label,
        "home_label": g.home_label,
        "home_team_id": g.home_team_id,
        "away_team_id": g.away_team_id,
        "home_win_probability": None if g.home_win_probability is None else float(g.home_win_probability),
        "away_win_probability": None if g.away_win_probability is None else float(g.away_win_probability),
        "skip_reason": g.skip_reason,
        "features": _json_dict(g.features),
        "home_snapshot": _json_dict(g.home_snapshot),
        "away_snapshot": _json_dict(g.away_snapshot),
    }


def day_to_json(d: DayPredictions) -> dict[str, Any]:
    return {
        "date_str": d.date_str,
        "season": d.season,
        "games": [game_to_json(g) for g in d.games],
        "api_error": d.api_error,
        "api_empty_message": d.api_empty_message,
    }
