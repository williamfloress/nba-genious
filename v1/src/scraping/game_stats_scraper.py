"""
Carga `game_stats` por partido usando BoxScoreAdvancedV3 + BoxScoreTraditionalV3 (nba_api).

Ejecutar desde v1:
  python scripts/scrape_game_stats.py --limit 20
  python scripts/scrape_game_stats.py --season 2023-24
  python scripts/scrape_game_stats.py --all --season 2023-24

Variables de entorno (opcional):
  NBA_STATS_REQUEST_DELAY   segundos entre partidos (default 1.25)
  NBA_STATS_TIMEOUT         timeout lectura HTTP en segundos (default 90)
  NBA_STATS_MAX_RETRIES     reintentos por partido ante timeout/reset (default 5)
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time

# Evita que en Windows la salida se quede en buffer y parezca "colgado"
try:
    sys.stdout.reconfigure(line_buffering=True)  # py3.7+
except Exception:  # noqa: BLE001
    pass
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

_V1_ROOT = Path(__file__).resolve().parents[2]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from config.database import engine  # noqa: E402
from src.scraping.db_helpers import load_team_maps  # noqa: E402

# Pausa entre partidos: stats.nba.com suele cortar si vas muy rápido (429 / reset)
REQUEST_DELAY_SEC = float(os.getenv("NBA_STATS_REQUEST_DELAY", "1.25"))
# Timeout lectura (nba_api default=30 es bajo para respuestas grandes)
_READ_TIMEOUT = int(os.getenv("NBA_STATS_TIMEOUT", "90"))
_CONNECT_TIMEOUT = int(os.getenv("NBA_STATS_CONNECT_TIMEOUT", "15"))
_MAX_RETRIES = int(os.getenv("NBA_STATS_MAX_RETRIES", "5"))


def _http_timeout() -> tuple[int, int]:
    """(connect, read) para requests."""
    return (_CONNECT_TIMEOUT, _READ_TIMEOUT)


def fetch_boxscore_team_stats(game_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Advanced (por equipo) + Traditional totales por equipo, con reintentos."""
    from nba_api.stats.endpoints import boxscoreadvancedv3, boxscoretraditionalv3

    last_err: Exception | None = None
    to = _http_timeout()
    for attempt in range(_MAX_RETRIES):
        try:
            adv = boxscoreadvancedv3.BoxScoreAdvancedV3(
                game_id=game_id,
                timeout=to,
            ).get_data_frames()[1]
            trad = boxscoretraditionalv3.BoxScoreTraditionalV3(
                game_id=game_id,
                timeout=to,
            ).get_data_frames()[2]
            return adv.to_dict("records"), trad.to_dict("records")
        except Exception as e:  # noqa: BLE001
            last_err = e
            # Backoff exponencial + jitter (evitar thundering herd)
            wait = min(2**attempt + random.uniform(0.5, 2.0), 90.0)
            if attempt < _MAX_RETRIES - 1:
                print(
                    f"    [reintento {attempt + 2}/{_MAX_RETRIES} en {wait:.0f}s] {game_id}: {e!r}",
                    flush=True,
                )
                time.sleep(wait)
    assert last_err is not None
    raise last_err


def merge_stats_row(adv: dict[str, Any], trad: dict[str, Any]) -> dict[str, Any]:
    return {
        "pace": float(adv["pace"]) if adv.get("pace") is not None else None,
        "off_rating": float(adv["offensiveRating"]) if adv.get("offensiveRating") is not None else None,
        "def_rating": float(adv["defensiveRating"]) if adv.get("defensiveRating") is not None else None,
        "fg_pct": float(trad["fieldGoalsPercentage"])
        if trad.get("fieldGoalsPercentage") is not None
        else None,
        "three_p_pct": float(trad["threePointersPercentage"])
        if trad.get("threePointersPercentage") is not None
        else None,
        "turnovers": int(trad["turnovers"]) if trad.get("turnovers") is not None else None,
        "rebounds": int(trad["reboundsTotal"]) if trad.get("reboundsTotal") is not None else None,
    }


def ensure_game_stats_unique_constraint() -> None:
    ddl = text(
        """
        ALTER TABLE game_stats
        ADD UNIQUE KEY uq_game_team (game_id, team_id)
        """
    )
    try:
        with engine.begin() as conn:
            conn.execute(ddl)
    except ProgrammingError as e:
        err = str(e.orig) if hasattr(e, "orig") else str(e)
        if "1061" in err or "Duplicate key name" in err:
            return
        raise


def upsert_game_stats_rows(rows: list[dict[str, Any]]) -> None:
    """Una transacción para todas las filas del partido."""
    sql = text(
        """
        INSERT INTO game_stats (
            game_id, team_id, is_home, pace, off_rating, def_rating,
            fg_pct, three_p_pct, turnovers, rebounds
        )
        VALUES (
            :game_id, :team_id, :is_home, :pace, :off_rating, :def_rating,
            :fg_pct, :three_p_pct, :turnovers, :rebounds
        )
        ON DUPLICATE KEY UPDATE
            is_home = VALUES(is_home),
            pace = VALUES(pace),
            off_rating = VALUES(off_rating),
            def_rating = VALUES(def_rating),
            fg_pct = VALUES(fg_pct),
            three_p_pct = VALUES(three_p_pct),
            turnovers = VALUES(turnovers),
            rebounds = VALUES(rebounds)
        """
    )
    with engine.begin() as conn:
        for row in rows:
            conn.execute(sql, row)


def process_game(
    game_id: str,
    home_nba_id: int,
    nba_to_internal: dict[int, int],
) -> int:
    adv_rows, trad_rows = fetch_boxscore_team_stats(game_id)
    by_adv = {int(r["teamId"]): r for r in adv_rows}
    by_trad = {int(r["teamId"]): r for r in trad_rows}

    rows_out: list[dict[str, Any]] = []
    for nba_tid, adv in by_adv.items():
        trad = by_trad.get(nba_tid)
        if trad is None:
            continue
        internal_id = nba_to_internal.get(int(nba_tid))
        if internal_id is None:
            continue
        merged = merge_stats_row(adv, trad)
        is_home = int(nba_tid) == int(home_nba_id)
        rows_out.append(
            {
                "game_id": game_id,
                "team_id": internal_id,
                "is_home": is_home,
                **merged,
            }
        )

    if rows_out:
        upsert_game_stats_rows(rows_out)
    return len(rows_out)


def season_to_db_year(season: str) -> int:
    """'2023-24' -> columna games.season = 2024."""
    return int(season.split("-")[0]) + 1


def get_games_to_process(
    season: str | None,
    limit: int | None,
    only_missing: bool,
) -> list[tuple[str, int]]:
    """
    Lista de (game_id, home_nba_team_id).
    home_nba_team_id para marcar is_home en stats.
    """
    nba_to_int, _ = load_team_maps()
    int_to_nba = {v: k for k, v in nba_to_int.items()}

    parts: list[str] = [
        "SELECT g.game_id, g.home_team_id, g.away_team_id",
        "FROM games g",
        "WHERE 1=1",
    ]
    params: dict[str, Any] = {}

    if season:
        parts.append("AND g.season = :season")
        params["season"] = season_to_db_year(season)

    if only_missing:
        parts.append(
            "AND (SELECT COUNT(*) FROM game_stats gs WHERE gs.game_id = g.game_id) < 2"
        )

    parts.append("ORDER BY g.game_date")

    q = "\n".join(parts)

    with engine.connect() as conn:
        raw = conn.execute(text(q), params).fetchall()

    out: list[tuple[str, int]] = []
    for gid, hid, _aid in raw:
        hn = int_to_nba.get(int(hid))
        if hn is None:
            continue
        out.append((str(gid), int(hn)))

    if limit is not None:
        out = out[:limit]
    return out


def run(
    season: str | None,
    limit: int | None,
    only_missing: bool,
    *,
    verbose_each: bool = True,
) -> None:
    print("Comprobando tabla y cargando equipos...", flush=True)
    ensure_game_stats_unique_constraint()
    nba_to_int, _ = load_team_maps()
    games = get_games_to_process(season, limit, only_missing)
    print(f"Partidos a procesar: {len(games)}", flush=True)
    print(
        f"(timeout lectura {_READ_TIMEOUT}s, delay ~{REQUEST_DELAY_SEC}s, hasta {_MAX_RETRIES} reintentos/partido)",
        flush=True,
    )
    print("El primer partido puede tardar 1-2 min si la API va lenta.\n", flush=True)

    ok = 0
    err = 0
    for i, (gid, home_nba) in enumerate(games):
        if verbose_each or i == 0:
            print(f"  [{i + 1}/{len(games)}] {gid} ...", flush=True)
        try:
            n = process_game(gid, home_nba, nba_to_int)
            ok += n
            if verbose_each:
                print(f"       OK ({n} filas)", flush=True)
            elif (i + 1) % 50 == 0:
                print(f"  ... {i + 1}/{len(games)} partidos", flush=True)
        except Exception as e:  # noqa: BLE001
            err += 1
            print(f"  [error] {gid}: {e}", flush=True)
            # Tras errores de red, dar un respiro extra al servidor
            time.sleep(min(30.0, 5.0 + random.uniform(0, 3)))
        # Jitter para no parecer bot rígido
        time.sleep(REQUEST_DELAY_SEC + random.uniform(0, 0.35))

    print(f"Filas game_stats escritas (aprox.): {ok}, partidos con error: {err}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Cargar estadísticas por partido (game_stats).")
    ap.add_argument("--season", default=None, help="Ej. 2023-24 (filtra games.season)")
    ap.add_argument("--limit", type=int, default=None, help="Máximo número de partidos")
    ap.add_argument(
        "--all",
        action="store_true",
        help="Incluir partidos que ya tienen stats (reescribe)",
    )
    ap.add_argument(
        "--quiet",
        action="store_true",
        help="Menos líneas (solo cada 50 partidos + errores); por defecto muestra cada partido",
    )
    args = ap.parse_args()

    only_missing = not args.all
    run(args.season, args.limit, only_missing, verbose_each=not args.quiet)


if __name__ == "__main__":
    main()
