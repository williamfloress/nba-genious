"""
Predicciones moneyline próximos días (reutilizable por CLI y Streamlit).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from src.features.data_loader import (
    load_internal_to_abbr,
    load_nba_id_map,
    load_team_games,
    load_team_metadata,
)
from src.features.matchup_features import FEATURE_COLUMNS, compute_upcoming_matchup_context
from src.prediction.scoreboard import ScheduledMatchup, fetch_scoreboard_matchups
from src.prediction.season import nba_season_end_year


def _label_for_team(
    team_id: int,
    id_to_abbr: dict[int, str],
    meta: dict[int, dict[str, str]] | None,
) -> str:
    abbr = id_to_abbr.get(team_id, "?")
    if not meta or team_id not in meta:
        return abbr
    name = meta[team_id].get("team_name") or ""
    if name:
        return f"{name} ({abbr})"
    return abbr


@dataclass(frozen=True)
class UpcomingGamePrediction:
    """Un partido con predicción o motivo de omisión."""

    game_id: str
    game_date: str  # YYYY-MM-DD
    season: int
    away_abbr: str
    home_abbr: str
    away_label: str
    home_label: str
    home_win_probability: float | None
    skip_reason: str | None = None
    home_team_id: int | None = None
    away_team_id: int | None = None
    # Estado previo al partido (para UI); None si skip
    features: dict[str, float] | None = None
    home_snapshot: dict[str, float] | None = None
    away_snapshot: dict[str, float] | None = None

    @property
    def away_win_probability(self) -> float | None:
        if self.home_win_probability is None:
            return None
        return 1.0 - self.home_win_probability


@dataclass(frozen=True)
class DayPredictions:
    date_str: str
    season: int
    games: list[UpcomingGamePrediction]
    api_error: str | None = None
    api_empty_message: str | None = None


def compute_upcoming_predictions(
    *,
    days: int,
    model_path: Path,
    timeout: int = 60,
    bundle: object | None = None,
) -> tuple[list[DayPredictions], str | None]:
    """
    Devuelve (lista por día, error_global o None).

    `bundle` opcional: dict ya cargado con joblib (evita doble carga en Streamlit).
    """
    import joblib

    if not model_path.is_file():
        return [], f"No existe el modelo en {model_path}. Entrena con: python scripts/train_moneyline.py"

    if bundle is None:
        bundle = joblib.load(model_path)
    model = bundle["model"]
    cols: list[str] = bundle.get("feature_columns", FEATURE_COLUMNS)

    games, team_games = load_team_games()
    if games.empty:
        return [], "No hay partidos completados en la base de datos (entrena tras poblar games + game_stats)."

    nba_to_internal = load_nba_id_map()
    id_to_abbr = load_internal_to_abbr()

    try:
        meta = load_team_metadata()
    except Exception:  # noqa: BLE001
        meta = {}

    out_days: list[DayPredictions] = []
    start = date.today()

    for k in range(max(1, days)):
        d = start + timedelta(days=k)
        ds = d.strftime("%Y-%m-%d")
        season = nba_season_end_year(d)
        try:
            matchups = fetch_scoreboard_matchups(ds, timeout=timeout)
        except Exception as e:  # noqa: BLE001
            out_days.append(
                DayPredictions(
                    date_str=ds,
                    season=season,
                    games=[],
                    api_error=str(e),
                )
            )
            continue

        if not matchups:
            out_days.append(
                DayPredictions(
                    date_str=ds,
                    season=season,
                    games=[],
                    api_empty_message="No hay partidos programados para esta fecha (o la API devolvió vacío).",
                )
            )
            continue

        gdt = pd.Timestamp(d).normalize()
        day_games: list[UpcomingGamePrediction] = []

        for m in matchups:
            row = _predict_one_matchup(
                m=m,
                season=season,
                gdt=gdt,
                games=games,
                team_games=team_games,
                nba_to_internal=nba_to_internal,
                id_to_abbr=id_to_abbr,
                meta=meta,
                model=model,
                cols=cols,
            )
            day_games.append(row)

        out_days.append(DayPredictions(date_str=ds, season=season, games=day_games))

    return out_days, None


def _predict_one_matchup(
    *,
    m: ScheduledMatchup,
    season: int,
    gdt: pd.Timestamp,
    games: pd.DataFrame,
    team_games: pd.DataFrame,
    nba_to_internal: dict[int, int],
    id_to_abbr: dict[int, str],
    meta: dict[int, dict[str, str]] | None,
    model: object,
    cols: list[str],
) -> UpcomingGamePrediction:
    hi = nba_to_internal.get(m.home_nba_team_id)
    ai = nba_to_internal.get(m.away_nba_team_id)
    if hi is None or ai is None:
        return UpcomingGamePrediction(
            game_id=m.game_id,
            game_date=m.game_date,
            season=season,
            away_abbr="?",
            home_abbr="?",
            away_label="Equipo NBA no mapeado en la base",
            home_label="Equipo NBA no mapeado en la base",
            home_win_probability=None,
            skip_reason="Falta el equipo en la tabla `teams` (ejecuta scrape de equipos o revisa nba_team_id).",
            home_team_id=None,
            away_team_id=None,
            features=None,
            home_snapshot=None,
            away_snapshot=None,
        )

    ha = id_to_abbr.get(hi, "?")
    aa = id_to_abbr.get(ai, "?")
    away_label = _label_for_team(ai, id_to_abbr, meta)
    home_label = _label_for_team(hi, id_to_abbr, meta)

    feats, home_snap, away_snap = compute_upcoming_matchup_context(
        hi, ai, season, gdt, games, team_games
    )
    row = pd.DataFrame([feats])[cols]
    proba = float(model.predict_proba(row)[0][1])

    return UpcomingGamePrediction(
        game_id=m.game_id,
        game_date=m.game_date,
        season=season,
        away_abbr=aa,
        home_abbr=ha,
        away_label=away_label,
        home_label=home_label,
        home_win_probability=proba,
        skip_reason=None,
        home_team_id=hi,
        away_team_id=ai,
        features=dict(feats),
        home_snapshot=dict(home_snap),
        away_snapshot=dict(away_snap),
    )
