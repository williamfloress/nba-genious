"""
Predice probabilidad de victoria del local para próximos días (calendario NBA API + features DB).

Uso (desde v1):
  python scripts/train_moneyline.py   # primero, si no hay modelo
  python scripts/predict_upcoming.py --days 3
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_V1_ROOT = Path(__file__).resolve().parents[1]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from src.prediction.upcoming_predictions import compute_upcoming_predictions


def main() -> None:
    ap = argparse.ArgumentParser(description="Predicción moneyline próximos días")
    ap.add_argument("--days", type=int, default=3, help="Días a partir de hoy (inclusive)")
    ap.add_argument(
        "--model",
        type=Path,
        default=_V1_ROOT / "models" / "moneyline_home.pkl",
        help="Modelo joblib",
    )
    ap.add_argument("--timeout", type=int, default=60, help="Timeout NBA API (s)")
    args = ap.parse_args()

    days_data, err = compute_upcoming_predictions(
        days=args.days,
        model_path=args.model,
        timeout=args.timeout,
    )
    if err:
        print(err)
        sys.exit(1)

    for block in days_data:
        print(f"\n=== {block.date_str} (season={block.season}) ===")
        if block.api_error:
            print(f"  API: {block.api_error}")
            continue
        if block.api_empty_message and not block.games:
            print(f"  {block.api_empty_message}")
            continue
        for g in block.games:
            if g.skip_reason:
                print(
                    f"  {g.away_abbr} @ {g.home_abbr}  [{g.game_id}]  OMITIDO: {g.skip_reason}"
                )
                continue
            assert g.home_win_probability is not None
            ph = g.home_win_probability
            print(
                f"  {g.away_abbr} @ {g.home_abbr}  P(local gana)={ph:.1%}  [{g.game_id}]"
            )


if __name__ == "__main__":
    main()
