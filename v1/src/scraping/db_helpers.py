"""Utilidades de acceso a la base para scrapers."""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

_V1_ROOT = Path(__file__).resolve().parents[2]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from config.database import engine  # noqa: E402


def load_team_maps() -> tuple[dict[int, int], dict[str, int]]:
    """
    Devuelve:
    - nba_team_id (API) -> teams.id (PK interna)
    - abbreviation (tricódigo) -> teams.id
    """
    nba_to_internal: dict[int, int] = {}
    abbr_to_internal: dict[str, int] = {}
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, nba_team_id, abbreviation FROM teams WHERE nba_team_id IS NOT NULL")
        ).fetchall()
    for internal_id, nba_id, abbr in rows:
        nba_to_internal[int(nba_id)] = int(internal_id)
        if abbr:
            abbr_to_internal[str(abbr).strip().upper()] = int(internal_id)
    return nba_to_internal, abbr_to_internal


def load_internal_to_nba() -> dict[int, int]:
    """teams.id -> nba_team_id."""
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, nba_team_id FROM teams WHERE nba_team_id IS NOT NULL")
        ).fetchall()
    return {int(i): int(n) for i, n in rows}
