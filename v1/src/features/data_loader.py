"""Carga games + game_stats desde MySQL."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

_V1_ROOT = Path(__file__).resolve().parents[2]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from config.database import engine  # noqa: E402


def load_team_games() -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Devuelve:
    - games: una fila por partido (resultados).
    - team_games: una fila por equipo-partido con stats del box score.
    """
    q_games = text(
        """
        SELECT game_id, game_date, season, home_team_id, away_team_id, home_score, away_score
        FROM games
        WHERE home_score IS NOT NULL AND away_score IS NOT NULL
        ORDER BY game_date, game_id
        """
    )
    q_tg = text(
        """
        SELECT g.game_id, g.game_date, g.season, g.home_team_id, g.away_team_id,
               g.home_score, g.away_score,
               gs.team_id, gs.is_home,
               gs.pace, gs.off_rating, gs.def_rating,
               gs.fg_pct, gs.three_p_pct, gs.turnovers, gs.rebounds
        FROM games g
        INNER JOIN game_stats gs ON g.game_id = gs.game_id
        WHERE g.home_score IS NOT NULL AND g.away_score IS NOT NULL
        ORDER BY g.game_date, g.game_id
        """
    )
    with engine.connect() as conn:
        games = pd.read_sql(q_games, conn, parse_dates=["game_date"])
        team_games = pd.read_sql(q_tg, conn, parse_dates=["game_date"])

    for df in (games, team_games):
        df["game_date"] = pd.to_datetime(df["game_date"]).dt.normalize()

    return games, team_games


def load_nba_id_map() -> dict[int, int]:
    """nba_team_id -> teams.id interno."""
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, nba_team_id FROM teams WHERE nba_team_id IS NOT NULL")
        ).fetchall()
    return {int(nba): int(i) for i, nba in rows}


def load_internal_to_abbr() -> dict[int, str]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, abbreviation FROM teams")).fetchall()
    return {int(i): str(a) for i, a in rows if a}


def load_team_metadata() -> dict[int, dict[str, str]]:
    """
    id interno -> {abbreviation, team_name} para etiquetas en UI.
    """
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, abbreviation, team_name FROM teams")
        ).fetchall()
    out: dict[int, dict[str, str]] = {}
    for i, abbr, name in rows:
        tid = int(i)
        out[tid] = {
            "abbreviation": str(abbr) if abbr else "",
            "team_name": str(name).strip() if name else "",
        }
    return out
