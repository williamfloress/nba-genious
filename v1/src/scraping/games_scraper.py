"""
Carga la tabla `games` desde stats.nba.com vía nba_api (LeagueGameLog).

Ejecutar desde v1: python scripts/scrape_games.py --season 2023-24
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

_V1_ROOT = Path(__file__).resolve().parents[2]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from config.database import engine  # noqa: E402
from src.scraping.db_helpers import load_team_maps  # noqa: E402


def season_str_to_end_year(season: str) -> int:
    """'2023-24' -> 2024 (año calendario de fin de temporada regular)."""
    start = int(season.split("-")[0])
    return start + 1


def parse_home_away_abbr(matchup: str) -> tuple[str, str]:
    """
    Devuelve (home_abbr, away_abbr) en tricódigo NBA.
    Ej.: 'GSW vs. UTA' -> ('GSW', 'UTA'); 'UTA @ GSW' -> ('GSW', 'UTA').
    """
    m = matchup.strip()
    if " vs. " in m:
        a, b = m.split(" vs. ", 1)
        return a.strip(), b.strip()
    if " @ " in m:
        away, home = m.split(" @ ", 1)
        return home.strip(), away.strip()
    raise ValueError(f"MATCHUP no reconocido: {matchup!r}")


def fetch_season_games_df(season: str, season_type: str = "Regular Season") -> pd.DataFrame:
    from nba_api.stats.endpoints import leaguegamelog

    return leaguegamelog.LeagueGameLog(
        counter=0,
        direction="DESC",
        league_id="00",
        player_or_team_abbreviation="T",
        season=season,
        season_type_all_star=season_type,
        sorter="DATE",
    ).get_data_frames()[0]


def build_game_rows(
    df: pd.DataFrame,
    abbr_to_internal: dict[str, int],
    season_end_year: int,
) -> list[dict]:
    rows: list[dict] = []
    for game_id, g in df.groupby("GAME_ID", sort=False):
        gid = str(game_id)
        matchup = str(g["MATCHUP"].iloc[0])
        home_abbr, away_abbr = parse_home_away_abbr(matchup)
        home_abbr, away_abbr = home_abbr.upper(), away_abbr.upper()

        if home_abbr not in abbr_to_internal or away_abbr not in abbr_to_internal:
            continue

        pts = {str(r["TEAM_ABBREVIATION"]).upper(): int(r["PTS"]) for _, r in g.iterrows()}
        home_score = pts.get(home_abbr)
        away_score = pts.get(away_abbr)
        if home_score is None or away_score is None:
            continue

        game_date = pd.to_datetime(g["GAME_DATE"].iloc[0]).date()

        rows.append(
            {
                "game_id": gid,
                "game_date": game_date,
                "home_team_id": abbr_to_internal[home_abbr],
                "away_team_id": abbr_to_internal[away_abbr],
                "home_score": home_score,
                "away_score": away_score,
                "season": season_end_year,
            }
        )
    return rows


def upsert_games(rows: list[dict]) -> int:
    sql = text(
        """
        INSERT INTO games (game_id, game_date, home_team_id, away_team_id, home_score, away_score, season)
        VALUES (:game_id, :game_date, :home_team_id, :away_team_id, :home_score, :away_score, :season)
        ON DUPLICATE KEY UPDATE
            game_date = VALUES(game_date),
            home_team_id = VALUES(home_team_id),
            away_team_id = VALUES(away_team_id),
            home_score = VALUES(home_score),
            away_score = VALUES(away_score),
            season = VALUES(season)
        """
    )
    n = 0
    with engine.begin() as conn:
        for r in rows:
            conn.execute(sql, r)
            n += 1
    return n


def run_season(season: str, season_type: str = "Regular Season") -> int:
    _, abbr_to_internal = load_team_maps()
    if len(abbr_to_internal) < 30:
        raise RuntimeError("Faltan equipos en `teams`. Ejecuta antes scripts/scrape_teams.py")

    df = fetch_season_games_df(season, season_type)
    year = season_str_to_end_year(season)
    rows = build_game_rows(df, abbr_to_internal, year)
    return upsert_games(rows)


def main() -> None:
    p = argparse.ArgumentParser(description="Cargar partidos (games) desde la API NBA.")
    p.add_argument("--season", default="2023-24", help="Ej. 2023-24, 2024-25")
    p.add_argument(
        "--season-type",
        default="Regular Season",
        choices=["Regular Season", "Playoffs"],
        help="Tipo de temporada",
    )
    args = p.parse_args()

    n = run_season(args.season, args.season_type)
    print(f"Partidos insertados/actualizados: {n} (temporada {args.season})")


if __name__ == "__main__":
    main()
