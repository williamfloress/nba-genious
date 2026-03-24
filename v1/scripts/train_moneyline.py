"""
Entrena RandomForest moneyline (gana local) y guarda modelo en v1/models/moneyline_home.pkl.

Uso (desde carpeta v1): python scripts/train_moneyline.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_V1_ROOT = Path(__file__).resolve().parents[1]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from src.features.data_loader import load_team_games
from src.features.matchup_features import FEATURE_COLUMNS, build_training_matrix


def main() -> None:
    p = argparse.ArgumentParser(description="Entrenar modelo moneyline local")
    p.add_argument(
        "--out",
        type=Path,
        default=_V1_ROOT / "models" / "moneyline_home.pkl",
        help="Ruta del modelo joblib",
    )
    p.add_argument("--min-rows", type=int, default=80, help="Mínimo de partidos para entrenar")
    args = p.parse_args()

    games, team_games = load_team_games()
    if len(games) < args.min_rows:
        print(f"No hay suficientes partidos en DB ({len(games)} < {args.min_rows}).")
        sys.exit(1)

    X, y = build_training_matrix(games, team_games)
    if len(X) < args.min_rows:
        print(f"Filas tras features insuficientes ({len(X)}).")
        sys.exit(1)

    try:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )
    except ValueError:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )
    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=14,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
        class_weight="balanced_subsample",
    )
    model.fit(X_train, y_train)
    acc = model.score(X_test, y_test)
    print(f"Accuracy (holdout 20%): {acc:.3f}")
    print("Importancia (top 5):")
    for name, imp in sorted(
        zip(FEATURE_COLUMNS, model.feature_importances_),
        key=lambda t: -t[1],
    )[:5]:
        print(f"  {name}: {imp:.3f}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "feature_columns": FEATURE_COLUMNS}, args.out)
    print(f"Modelo guardado en {args.out}")


if __name__ == "__main__":
    main()
