"""Próximos partidos por fecha vía NBA Stats (ScoreboardV3)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScheduledMatchup:
    game_id: str
    game_date: str  # YYYY-MM-DD
    home_nba_team_id: int
    away_nba_team_id: int


def fetch_scoreboard_matchups(game_date: str, *, timeout: int = 60) -> list[ScheduledMatchup]:
    """
    Partidos del día. Orden LineScore nba_api: fila 0 = local, fila 1 = visitante.
    """
    from nba_api.stats.endpoints import ScoreboardV3

    sb = ScoreboardV3(game_date=game_date, timeout=timeout)
    ls = sb.line_score.get_data_frame()
    if ls is None or ls.empty:
        return []

    # API devuelve camelCase
    gid_col = "gameId" if "gameId" in ls.columns else "GAME_ID"
    tid_col = "teamId" if "teamId" in ls.columns else "TEAM_ID"

    out: list[ScheduledMatchup] = []
    for gid, grp in ls.groupby(gid_col, sort=False):
        grp = grp.reset_index(drop=True)
        if len(grp) < 2:
            continue
        try:
            home = int(grp.loc[0, tid_col])
            away = int(grp.loc[1, tid_col])
        except (TypeError, ValueError):
            continue
        out.append(
            ScheduledMatchup(
                game_id=str(gid),
                game_date=game_date,
                home_nba_team_id=home,
                away_nba_team_id=away,
            )
        )
    return out
