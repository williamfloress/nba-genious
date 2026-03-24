"""
Etiquetas en español para snapshots y diferencias (UI).
"""
from __future__ import annotations

# (clave interna, título corto, formato, ayuda opcional)
SNAPSHOT_ROWS: list[tuple[str, str, str, str]] = [
    ("elo", "Elo", "{:.0f}", "Fuerza relativa acumulada en la temporada."),
    ("pace_l5", "Ritmo (últ. 5)", "{:.1f}", "Posesiones por 48 min (promedio reciente)."),
    ("off_l5", "Ataque (L5)", "{:.1f}", "Rating ofensivo (pts/100 posesiones)."),
    ("def_l5", "Defensa (L5)", "{:.1f}", "Rating defensivo (menor suele ser mejor)."),
    ("net_l10", "Net rating (L10)", "{:.1f}", "Ataque − defensa (últimos 10)."),
    ("rest_days", "Descanso", "{:.0f} días", "Días desde el último partido."),
    ("win_pct_season", "% victorias", "{:.0%}", "Récord acumulado en la temporada (hasta hoy)."),
    ("fg_pct_l5", "FG% (L5)", "{:.1%}", "Porcentaje de tiro de campo reciente."),
    ("turnovers_l5", "Pérdidas (L5)", "{:.1f}", "Balones perdidos por partido (reciente)."),
]

# diferencias modelo: local − visitante
DIFF_ROWS: list[tuple[str, str, str, str]] = [
    ("elo_diff", "Elo (local − visitante)", "{:+.1f}", "Positivo → ventaja del local en Elo."),
    ("net_l10_diff", "Net (L10), diferencia", "{:+.1f}", "Positivo → mejor balance reciente del local."),
    ("rest_diff", "Descanso (local − visit.)", "{:+.1f} días", "Positivo → el local lleva más días de descanso."),
    ("pace_l5_diff", "Ritmo / pace (L5)", "{:+.1f}", "Diferencia de ritmo reciente entre ambos."),
    ("off_l5_diff", "Ataque ofensivo (L5)", "{:+.1f}", "Positivo → mejor rating ofensivo del local."),
    ("def_l5_diff", "Defensa (L5)", "{:+.1f}", "Comparar con contexto: en NBA, número más bajo = mejor defensa."),
    ("win_pct_season_diff", "% victorias (temporada)", "{:+.1%}", "Positivo → mejor % de victorias del local."),
    ("fg_pct_l5_diff", "FG% (L5)", "{:+.1%}", "Positivo → mejor tiro de campo reciente del local."),
    ("tov_l5_diff", "Pérdidas (L5)", "{:+.1f}", "Positivo → el local pierde más balones (peor). Modelo ya lo aprendió."),
]
