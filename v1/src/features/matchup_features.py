"""
Construye matriz de features por partido (perspectiva: gana el local).
Usa solo información *anterior* al partido (rolling con shift, Elo pre-partido).
"""
from __future__ import annotations

from collections import defaultdict
import numpy as np
import pandas as pd

# Columnas que entran al modelo (orden fijo)
FEATURE_COLUMNS: list[str] = [
    "elo_diff",
    "pace_l5_diff",
    "off_l5_diff",
    "def_l5_diff",
    "net_l10_diff",
    "rest_diff",
    "win_pct_season_diff",
    "fg_pct_l5_diff",
    "tov_l5_diff",
]


def _team_games_enriched(team_games: pd.DataFrame) -> pd.DataFrame:
    tg = team_games.copy()
    tg["game_date"] = pd.to_datetime(tg["game_date"]).dt.normalize()
    tg.sort_values(["team_id", "game_date", "game_id"], inplace=True)

    tg["win"] = np.where(
        tg["is_home"].astype(bool),
        (tg["home_score"] > tg["away_score"]).astype(int),
        (tg["away_score"] > tg["home_score"]).astype(int),
    )

    tg["rest_days"] = tg.groupby("team_id")["game_date"].diff().dt.days
    tg["rest_days"] = tg["rest_days"].fillna(4.0).clip(lower=0, upper=8)

    for m in ("pace", "off_rating", "def_rating", "fg_pct", "three_p_pct"):
        if m in tg.columns:
            tg[f"{m}_l5"] = tg.groupby("team_id")[m].transform(
                lambda x, col=m: x.rolling(5, min_periods=1).mean().shift(1)
            )

    tg["net"] = tg["off_rating"] - tg["def_rating"]
    tg["net_l10"] = tg.groupby("team_id")["net"].transform(
        lambda x: x.rolling(10, min_periods=1).mean().shift(1)
    )

    tg["turnovers_l5"] = tg.groupby("team_id")["turnovers"].transform(
        lambda x: x.rolling(5, min_periods=1).mean().shift(1)
    )

    def _season_win_pct(group: pd.DataFrame) -> pd.Series:
        w = group["win"].shift(1)
        prev_wins = w.fillna(0).cumsum()
        prev_n = pd.Series(np.arange(len(group)), index=group.index)
        pct = prev_wins / prev_n.replace(0, np.nan)
        pct = pct.fillna(0.5)
        return pct

    tg["win_pct_season"] = tg.groupby(["team_id", "season"], group_keys=False).apply(
        _season_win_pct
    )

    return tg


def _elo_pre_per_game(games: pd.DataFrame) -> pd.Series:
    """Serie index game_id con tupla (home_elo_pre, away_elo_pre)."""
    elo: dict[int, float] = defaultdict(lambda: 1500.0)
    out: dict[str, tuple[float, float]] = {}
    g = games.sort_values(["game_date", "game_id"])
    for _, row in g.iterrows():
        gid = str(row["game_id"])
        hid, aid = int(row["home_team_id"]), int(row["away_team_id"])
        rh, ra = elo[hid], elo[aid]
        out[gid] = (rh, ra)
        eh = 1.0 / (1.0 + 10 ** ((ra - rh) / 400.0))
        outcome = 1.0 if int(row["home_score"]) > int(row["away_score"]) else 0.0
        K = 20.0
        elo[hid] = rh + K * (outcome - eh)
        elo[aid] = ra + K * ((1.0 - outcome) - (1.0 - eh))
    return pd.Series(out)


def build_training_matrix(
    games: pd.DataFrame,
    team_games: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series]:
    """
    X con FEATURE_COLUMNS, y = 1 si gana el local.
    """
    tg = _team_games_enriched(team_games)
    elo_s = _elo_pre_per_game(games)

    home_rows = tg[tg["is_home"].astype(bool)].set_index("game_id")
    away_rows = tg[~tg["is_home"].astype(bool)].set_index("game_id")

    need_h = [
        "pace_l5",
        "off_rating_l5",
        "def_rating_l5",
        "net_l10",
        "rest_days",
        "win_pct_season",
        "fg_pct_l5",
        "turnovers_l5",
    ]
    need_a = need_h

    h = home_rows[need_h].rename(columns={c: f"h_{c}" for c in need_h})
    a = away_rows[need_a].rename(columns={c: f"a_{c}" for c in need_a})

    base = games.set_index("game_id")
    df = base.join(h).join(a)
    df["home_elo_pre"] = elo_s.map(lambda t: t[0] if isinstance(t, tuple) else np.nan)
    df["away_elo_pre"] = elo_s.map(lambda t: t[1] if isinstance(t, tuple) else np.nan)

    df["elo_diff"] = df["home_elo_pre"] - df["away_elo_pre"]
    df["pace_l5_diff"] = df["h_pace_l5"] - df["a_pace_l5"]
    df["off_l5_diff"] = df["h_off_rating_l5"] - df["a_off_rating_l5"]
    df["def_l5_diff"] = df["h_def_rating_l5"] - df["a_def_rating_l5"]
    df["net_l10_diff"] = df["h_net_l10"] - df["a_net_l10"]
    df["rest_diff"] = df["h_rest_days"] - df["a_rest_days"]
    df["win_pct_season_diff"] = df["h_win_pct_season"] - df["a_win_pct_season"]
    df["fg_pct_l5_diff"] = df["h_fg_pct_l5"] - df["a_fg_pct_l5"]
    df["tov_l5_diff"] = df["h_turnovers_l5"] - df["a_turnovers_l5"]

    X = df[FEATURE_COLUMNS].copy()
    X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    y = (df["home_score"] > df["away_score"]).astype(int)
    return X, y


def final_elo_state(games: pd.DataFrame) -> dict[int, float]:
    """Elo por team_id tras procesar todos los partidos (para próximos)."""
    elo: dict[int, float] = defaultdict(lambda: 1500.0)
    g = games.sort_values(["game_date", "game_id"])
    for _, row in g.iterrows():
        hid, aid = int(row["home_team_id"]), int(row["away_team_id"])
        rh, ra = elo[hid], elo[aid]
        eh = 1.0 / (1.0 + 10 ** ((ra - rh) / 400.0))
        outcome = 1.0 if int(row["home_score"]) > int(row["away_score"]) else 0.0
        K = 20.0
        elo[hid] = rh + K * (outcome - eh)
        elo[aid] = ra + K * ((1.0 - outcome) - (1.0 - eh))
    return dict(elo)


def team_snapshot_as_of(
    team_id: int,
    season: int,
    game_date: pd.Timestamp,
    tg_enriched: pd.DataFrame,
    elo_state: dict[int, float],
) -> dict[str, float]:
    """
    Estado del equipo justo antes de `game_date` (misma temporada).
    """
    mask = (
        (tg_enriched["team_id"] == team_id)
        & (tg_enriched["season"] == season)
        & (tg_enriched["game_date"] < game_date)
    )
    hist = tg_enriched.loc[mask].sort_values(["game_date", "game_id"])
    last = hist.iloc[-1] if len(hist) else None

    pace_l5 = float(last["pace_l5"]) if last is not None and pd.notna(last.get("pace_l5")) else 100.0
    off_l5 = float(last["off_rating_l5"]) if last is not None and pd.notna(last.get("off_rating_l5")) else 110.0
    def_l5 = float(last["def_rating_l5"]) if last is not None and pd.notna(last.get("def_rating_l5")) else 110.0
    net_l10 = float(last["net_l10"]) if last is not None and pd.notna(last.get("net_l10")) else 0.0
    fg_l5 = float(last["fg_pct_l5"]) if last is not None and pd.notna(last.get("fg_pct_l5")) else 0.45
    tov_l5 = float(last["turnovers_l5"]) if last is not None and pd.notna(last.get("turnovers_l5")) else 14.0
    wpc = float(last["win_pct_season"]) if last is not None and pd.notna(last.get("win_pct_season")) else 0.5

    if last is not None:
        delta = (game_date - last["game_date"]).days
        rest = 4.0 if pd.isna(delta) else float(np.clip(delta, 0, 8))
    else:
        rest = 4.0

    el = float(elo_state.get(team_id, 1500.0))
    return {
        "pace_l5": pace_l5,
        "off_l5": off_l5,
        "def_l5": def_l5,
        "net_l10": net_l10,
        "rest_days": rest,
        "win_pct_season": wpc,
        "fg_pct_l5": fg_l5,
        "turnovers_l5": tov_l5,
        "elo": el,
    }


def compute_upcoming_matchup_context(
    home_team_id: int,
    away_team_id: int,
    season: int,
    game_date: pd.Timestamp,
    games: pd.DataFrame,
    team_games: pd.DataFrame,
) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    """
    Devuelve (features para el modelo, snapshot local, snapshot visitante).
    Snapshots = estado previo al partido (misma temporada).
    """
    tg = _team_games_enriched(team_games)
    elo_st = final_elo_state(games)

    hs = team_snapshot_as_of(home_team_id, season, game_date, tg, elo_st)
    aws = team_snapshot_as_of(away_team_id, season, game_date, tg, elo_st)

    feats = {
        "elo_diff": hs["elo"] - aws["elo"],
        "pace_l5_diff": hs["pace_l5"] - aws["pace_l5"],
        "off_l5_diff": hs["off_l5"] - aws["off_l5"],
        "def_l5_diff": hs["def_l5"] - aws["def_l5"],
        "net_l10_diff": hs["net_l10"] - aws["net_l10"],
        "rest_diff": hs["rest_days"] - aws["rest_days"],
        "win_pct_season_diff": hs["win_pct_season"] - aws["win_pct_season"],
        "fg_pct_l5_diff": hs["fg_pct_l5"] - aws["fg_pct_l5"],
        "tov_l5_diff": hs["turnovers_l5"] - aws["turnovers_l5"],
    }
    return feats, hs, aws


def build_upcoming_row(
    home_team_id: int,
    away_team_id: int,
    season: int,
    game_date: pd.Timestamp,
    games: pd.DataFrame,
    team_games: pd.DataFrame,
) -> dict[str, float]:
    """Una fila de features (mismas columnas que entrenamiento) para un partido futuro."""
    feats, _, _ = compute_upcoming_matchup_context(
        home_team_id, away_team_id, season, game_date, games, team_games
    )
    return feats