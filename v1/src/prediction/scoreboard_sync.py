"""
Sincroniza marcadores finales en `games` desde ScoreboardV3 (NBA Stats).

El scraper por temporada (`LeagueGameLog`) no se ejecuta solo; sin filas en `games`
el historial de aciertos queda en «Pendiente». Esta capa rellena/actualiza
resultados para fechas concretas vía la misma API que ya usa el scoreboard diario.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import text

from config.database import engine
from src.features.data_loader import load_nba_id_map
from src.prediction.season import nba_season_end_year
from src.scraping.games_scraper import upsert_games


def _pick_col(df_columns: Any, *candidates: str) -> str | None:
    cols = list(df_columns)
    for c in candidates:
        if c in cols:
            return c
    return None


def _is_final_game_header(row: Any, cols: dict[str, str | None]) -> bool:
    tc = cols.get("text")
    t = str(row.get(tc, "") if tc else "").lower()
    if "final" in t:
        return True
    sc = cols.get("status")
    st = row.get(sc) if sc else None
    try:
        return int(st) == 3
    except (TypeError, ValueError):
        return False


def fetch_finished_game_rows_for_date(
    game_date: str,
    *,
    timeout: int,
    nba_to_internal: dict[int, int],
) -> list[dict[str, Any]]:
    """
    Devuelve filas listas para `upsert_games` con partidos ya finalizados en esa fecha NBA.
    """
    from nba_api.stats.endpoints import ScoreboardV3

    sb = ScoreboardV3(game_date=game_date, timeout=timeout)
    ls = sb.line_score.get_data_frame()
    gh = sb.game_header.get_data_frame()
    if ls is None or ls.empty:
        return []

    gid_col = _pick_col(ls.columns, "gameId", "GAME_ID")
    tid_col = _pick_col(ls.columns, "teamId", "TEAM_ID")
    pts_col = _pick_col(ls.columns, "score", "PTS", "Score")
    if not gid_col or not tid_col or not pts_col:
        return []

    final_gids: set[str] = set()
    header_ok = False
    if gh is not None and not gh.empty:
        ghc = {
            "id": _pick_col(gh.columns, "gameId", "GAME_ID"),
            "status": _pick_col(gh.columns, "gameStatus", "GAME_STATUS"),
            "text": _pick_col(gh.columns, "gameStatusText", "GAME_STATUS_TEXT"),
        }
        if ghc["id"]:
            header_ok = True
            for _, row in gh.iterrows():
                if _is_final_game_header(row, ghc):  # type: ignore[arg-type]
                    final_gids.add(str(row[ghc["id"]]))

    gd = datetime.strptime(game_date, "%Y-%m-%d").date()
    season = nba_season_end_year(gd)
    today = date.today()

    rows: list[dict[str, Any]] = []
    for gid, grp in ls.groupby(gid_col, sort=False):
        gids = str(gid)
        if header_ok:
            if final_gids:
                if gids not in final_gids:
                    continue
            elif gd >= today:
                # Hay cabecera pero no detectamos finales: no inventar marcadores hoy/en vivo
                continue
        elif gd >= today:
            # Sin cabecera: solo fechas ya pasadas (histórico)
            continue
        grp = grp.reset_index(drop=True)
        if len(grp) < 2:
            continue
        try:
            home_nba = int(grp.loc[0, tid_col])
            away_nba = int(grp.loc[1, tid_col])
            hs = grp.loc[0, pts_col]
            aw = grp.loc[1, pts_col]
        except (TypeError, ValueError, KeyError):
            continue
        if hs is None or aw is None or hs == "" or aw == "":
            continue
        try:
            home_score = int(hs)
            away_score = int(aw)
        except (TypeError, ValueError):
            continue

        hi = nba_to_internal.get(home_nba)
        ai = nba_to_internal.get(away_nba)
        if hi is None or ai is None:
            continue

        rows.append(
            {
                "game_id": gids,
                "game_date": gd,
                "home_team_id": hi,
                "away_team_id": ai,
                "home_score": home_score,
                "away_score": away_score,
                "season": season,
            }
        )
    return rows


def _distinct_dates_pending_scores(*, days_back: int, max_dates: int) -> list[date]:
    """Fechas (game_date) con predicciones guardadas y sin marcador resuelto en `games`."""
    q = text(
        """
        SELECT DISTINCT pr.game_date
        FROM prediction_records pr
        LEFT JOIN games g ON g.game_id = pr.game_id
        WHERE pr.game_date >= DATE_SUB(CURDATE(), INTERVAL :days_back DAY)
          AND (
            g.game_id IS NULL
            OR g.home_score IS NULL
            OR g.away_score IS NULL
          )
        ORDER BY pr.game_date DESC
        LIMIT :max_dates
        """
    )
    with engine.connect() as conn:
        raw = conn.execute(q, {"days_back": days_back, "max_dates": max_dates}).all()
    out: list[date] = []
    for (d,) in raw:
        if hasattr(d, "year"):
            out.append(d)
        else:
            out.append(datetime.strptime(str(d)[:10], "%Y-%m-%d").date())
    return out


def sync_games_scores_for_pending_predictions(
    *,
    days_back: int,
    timeout: int,
    max_dates: int = 24,
) -> tuple[int, str | None]:
    """
    Para fechas recientes con predicciones sin resultado, pide el scoreboard NBA
    y hace upsert en `games`. Devuelve (número de filas upsert, mensaje de error o None).
    """
    dates = _distinct_dates_pending_scores(days_back=days_back, max_dates=max_dates)
    if not dates:
        return 0, None

    try:
        nba_to_internal = load_nba_id_map()
    except Exception as e:  # noqa: BLE001
        return 0, str(e)

    total = 0
    for d in dates:
        ds = d.strftime("%Y-%m-%d")
        try:
            rows = fetch_finished_game_rows_for_date(
                ds, timeout=timeout, nba_to_internal=nba_to_internal
            )
        except Exception as e:  # noqa: BLE001
            return total, f"{ds}: {e}"
        if rows:
            total += upsert_games(rows)

    return total, None
