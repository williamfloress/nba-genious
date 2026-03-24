"""Convención de temporada alineada con `games.season` (año de fin, p. ej. 2025 = 2024-25)."""
from __future__ import annotations

import datetime as dt

import pandas as pd


def nba_season_display_label(season_end_year: int) -> str:
    """
    Texto amigable para UI: games.season=2026 → '2025-26'.
    """
    start = season_end_year - 1
    end_short = str(season_end_year)[-2:]
    return f"{start}-{end_short}"


def nba_season_end_year(game_date: dt.date | pd.Timestamp | str) -> int:
    """
    Temporada NBA que contiene la fecha: valor `season` usado en la tabla `games`.
    Oct–dic del año Y pertenecen a la temporada que termina en Y+1.
    """
    d = pd.Timestamp(game_date).normalize()
    return d.year + 1 if d.month >= 10 else d.year
