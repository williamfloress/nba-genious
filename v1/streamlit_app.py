"""
Interfaz web para predicciones moneyline (usuario no técnico).

Desde la carpeta v1 (con venv activado):
  python -m streamlit run streamlit_app.py

No uses "npm run dev"; es una app Streamlit aparte del resto del proyecto.
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

_V1 = Path(__file__).resolve().parent
if str(_V1) not in sys.path:
    sys.path.insert(0, str(_V1))

import joblib
import streamlit as st

from src.prediction.matchup_display import DIFF_ROWS, SNAPSHOT_ROWS
from src.prediction.season import nba_season_display_label
from src.prediction.upcoming_predictions import UpcomingGamePrediction, compute_upcoming_predictions

DEFAULT_MODEL = _V1 / "models" / "moneyline_home.pkl"

# Colores alineados: izquierda/visitante = azul, derecha/local = verde
_AWAY = "#1565c0"
_HOME = "#2e7d32"
_AWAY_BG = "rgba(21, 101, 192, 0.14)"
_HOME_BG = "rgba(46, 125, 50, 0.14)"

_CARD_CSS = f"""
html, body, [class*="css"] {{
  font-family: "Segoe UI", "Inter", system-ui, -apple-system, sans-serif !important;
}}
.nba-away-head {{
    border-left: 5px solid {_AWAY};
    background: linear-gradient(90deg, {_AWAY_BG} 0%, transparent 100%);
    padding: 0.85rem 1rem;
    border-radius: 0 12px 12px 0;
    margin-bottom: 0.35rem;
}}
.nba-home-head {{
    border-left: 5px solid {_HOME};
    background: linear-gradient(90deg, {_HOME_BG} 0%, transparent 100%);
    padding: 0.85rem 1rem;
    border-radius: 0 12px 12px 0;
    margin-bottom: 0.35rem;
}}
.nba-prob-big {{
    font-size: 2.1rem;
    font-weight: 700;
    line-height: 1.15;
    letter-spacing: -0.02em;
}}
.nba-sub {{
    font-size: 0.85rem;
    opacity: 0.85;
    margin-top: 0.35rem;
}}
/* Barra apilada: mismo orden visual que las tarjetas (visitante | local) */
.nba-split-bar {{
    display: flex;
    width: 100%;
    margin-top: 0.5rem;
    height: 44px;
    border-radius: 22px;
    overflow: hidden;
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.1);
}}
.nba-split-seg {{
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    font-weight: 700;
    font-size: 0.95rem;
    min-width: 0;
    transition: width 0.2s ease;
}}
.nba-split-away {{ background: linear-gradient(180deg, #1e88e5 0%, {_AWAY} 100%); }}
.nba-split-home {{ background: linear-gradient(180deg, #66bb6a 0%, {_HOME} 100%); }}
.nba-split-legend {{
    display: flex;
    justify-content: space-between;
    margin-top: 0.5rem;
    font-size: 0.8rem;
    opacity: 0.88;
}}
.nba-split-legend span {{
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
}}
.nba-dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
.nba-section-title {{
    font-size: 1.05rem;
    font-weight: 700;
    margin: 1.25rem 0 0.35rem;
    letter-spacing: -0.02em;
}}
.nba-section-hint {{
    font-size: 0.88rem;
    opacity: 0.82;
    margin-bottom: 0.85rem;
    line-height: 1.45;
}}
/* Comparativa visitante | métrica | local */
.nba-compare-head {{
    display: grid;
    grid-template-columns: 1fr 1.4fr 1fr;
    gap: 0.5rem;
    padding: 0.5rem 0.4rem;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.75;
    border-bottom: 1px solid rgba(255,255,255,0.1);
}}
.nba-compare-row {{
    display: grid;
    grid-template-columns: 1fr 1.4fr 1fr;
    gap: 0.5rem;
    align-items: center;
    padding: 0.55rem 0.4rem;
    border-radius: 10px;
    margin-bottom: 0.35rem;
    font-size: 0.92rem;
}}
.nba-compare-row:nth-child(even) {{
    background: rgba(255,255,255,0.03);
}}
.nba-cv-away {{
    text-align: right;
    font-weight: 600;
    color: #90caf9;
}}
.nba-cv-home {{
    text-align: left;
    font-weight: 600;
    color: #a5d6a7;
}}
.nba-cv-name {{
    text-align: center;
    font-size: 0.82rem;
    opacity: 0.92;
    line-height: 1.35;
}}
.nba-diff-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    font-size: 0.9rem;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid rgba(255,255,255,0.08);
}}
.nba-diff-table th {{
    text-align: left;
    padding: 0.65rem 0.85rem;
    background: rgba(255,255,255,0.06);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    opacity: 0.75;
}}
.nba-diff-table td {{
    padding: 0.6rem 0.85rem;
    border-top: 1px solid rgba(255,255,255,0.06);
    vertical-align: top;
}}
.nba-diff-table tr:nth-child(even) td {{
    background: rgba(255,255,255,0.02);
}}
.nba-diff-val {{
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}}
.nba-diff-hint {{
    font-size: 0.78rem;
    opacity: 0.75;
    line-height: 1.4;
    margin-top: 0.15rem;
}}
"""


def _inject_app_css() -> None:
    """Inyecta CSS global. Las reglas deben ir dentro de <style> o se muestran como texto plano."""
    st.markdown(f"<style>\n{_CARD_CSS}\n</style>", unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(
        page_title="NBA Genius — Próximos partidos",
        page_icon="🏀",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    # Debe ir dentro de <style>; si no, el CSS se muestra como texto en la página.
    _inject_app_css()

    st.title("Próximos partidos")
    st.caption(
        "Estimación de probabilidad de victoria según el modelo (forma reciente, Elo, descanso, etc.). "
        "**Local** = juega en su cancha. No es consejo financiero ni de apuestas."
    )

    with st.sidebar:
        st.header("Opciones")
        days = st.slider("Días a mostrar (desde hoy)", 1, 7, 3)
        timeout = st.slider("Timeout API NBA (segundos)", 15, 120, 60)
        model_path = st.text_input(
            "Ruta al modelo (.pkl)",
            value=str(DEFAULT_MODEL),
        )
        st.button("Actualizar predicciones", type="primary", use_container_width=True, key="refresh")

    path = Path(model_path)
    if not path.is_file():
        st.warning(
            f"No se encontró el modelo en `{path}`. "
            "Entrena primero: `python scripts/train_moneyline.py`"
        )
        st.stop()

    @st.cache_resource
    def load_bundle(p: str):
        return joblib.load(Path(p))

    bundle = load_bundle(str(path.resolve()))

    with st.spinner("Cargando calendario y calculando probabilidades…"):
        days_data, err = compute_upcoming_predictions(
            days=days,
            model_path=path,
            timeout=timeout,
            bundle=bundle,
        )

    if err:
        st.error(err)
        st.stop()

    for block in days_data:
        st.subheader(f"📅 {_format_date_nice(block.date_str)}")
        st.caption(
            f"Temporada **{nba_season_display_label(block.season)}** · NBA"
        )

        if block.api_error:
            st.error(f"No se pudo cargar el calendario: {block.api_error}")
            continue
        if block.api_empty_message and not block.games:
            st.info(block.api_empty_message)
            continue

        for g in block.games:
            _render_game_card(g)

    st.divider()
    st.markdown(
        "**Nota:** Todo refleja el estado **antes** del partido. "
        "El resultado real puede variar."
    )


def _format_date_nice(ymd: str) -> str:
    """2026-03-23 → 23 de marzo de 2026 (locale simple)."""
    try:
        from datetime import datetime

        d = datetime.strptime(ymd, "%Y-%m-%d")
        meses = (
            "enero",
            "febrero",
            "marzo",
            "abril",
            "mayo",
            "junio",
            "julio",
            "agosto",
            "septiembre",
            "octubre",
            "noviembre",
            "diciembre",
        )
        return f"{d.day} de {meses[d.month - 1]} de {d.year}"
    except Exception:  # noqa: BLE001
        return ymd


def _render_split_bar(pa: float, ph: float, away_abbr: str, home_abbr: str) -> None:
    """Barra apilada: izquierda = visitante (azul), derecha = local (verde)."""
    pwa = max(pa * 100, 0.0)
    pwh = max(ph * 100, 0.0)
    # Texto dentro del segmento solo si hay espacio mínimo
    show_a = pwa >= 12
    show_h = pwh >= 12
    inner_a = f"{pa:.0%}" if show_a else ""
    inner_h = f"{ph:.0%}" if show_h else ""
    st.markdown(
        f"""
<div class="nba-split-bar" title="Izquierda: visitante · Derecha: local">
  <div class="nba-split-seg nba-split-away" style="width:{pwa:.4f}%">{inner_a}</div>
  <div class="nba-split-seg nba-split-home" style="width:{pwh:.4f}%">{inner_h}</div>
</div>
<div class="nba-split-legend">
  <span><span class="nba-dot" style="background:{_AWAY}"></span> {html.escape(away_abbr)} · {pa:.0%}</span>
  <span>{html.escape(home_abbr)} · {ph:.0%} <span class="nba-dot" style="background:{_HOME}"></span></span>
</div>
""",
        unsafe_allow_html=True,
    )
    if not show_a or not show_h:
        st.caption(
            f"**{pa:.0%}** visitante ({html.escape(away_abbr)}) · **{ph:.0%}** local ({html.escape(home_abbr)})"
        )


def _render_game_card(g: UpcomingGamePrediction) -> None:
    if g.skip_reason:
        st.warning(g.skip_reason)
        with st.expander("Detalles técnicos"):
            st.code(f"game_id: {g.game_id}")
        st.divider()
        return

    assert g.home_win_probability is not None
    ph = g.home_win_probability
    pa = 1.0 - ph

    c_away, c_mid, c_home = st.columns([1, 0.12, 1])

    with c_away:
        st.markdown(
            f'<div class="nba-away-head">'
            f'<div style="font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;opacity:0.9;">Visitante</div>'
            f'<div style="font-size:1.1rem;font-weight:600;margin-top:0.25rem;">{html.escape(g.away_label)}</div>'
            f'<div class="nba-prob-big">{pa:.0%}</div>'
            f'<div class="nba-sub">de ganar este partido</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

    with c_mid:
        st.markdown(
            "<div style='text-align:center;padding-top:2rem;opacity:0.5;font-weight:700;font-size:0.95rem;'>VS</div>",
            unsafe_allow_html=True,
        )

    with c_home:
        st.markdown(
            f'<div class="nba-home-head">'
            f'<div style="font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;opacity:0.9;">Local (en casa)</div>'
            f'<div style="font-size:1.1rem;font-weight:600;margin-top:0.25rem;">{html.escape(g.home_label)}</div>'
            f'<div class="nba-prob-big">{ph:.0%}</div>'
            f'<div class="nba-sub">de ganar este partido</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

    st.caption("**Probabilidades** · Izquierda = visitante (azul) · Derecha = local (verde)")
    _render_split_bar(pa, ph, g.away_abbr, g.home_abbr)

    st.markdown(
        '<p class="nba-section-title">📊 Comparativa de forma</p>'
        '<p class="nba-section-hint">Mismos números para cada equipo: '
        "a la izquierda el visitante, a la derecha el local. "
        "<strong>Defensa</strong>: cuanto más bajo el número, mejor defensa (pts/100 posesiones).</p>",
        unsafe_allow_html=True,
    )

    if g.home_snapshot and g.away_snapshot:
        _render_comparison_grid(g.away_snapshot, g.home_snapshot, g.away_abbr, g.home_abbr)

    if g.features:
        st.markdown(
            '<p class="nba-section-title">⚖️ Ventaja del modelo</p>'
            '<p class="nba-section-hint">Diferencia <strong>local − visitante</strong> en cada métrica. '
            "Positivo suele favorecer al equipo de casa en esa señal.</p>",
            unsafe_allow_html=True,
        )
        _render_diff_html(g.features)

    with st.expander("Detalles técnicos"):
        st.code(
            f"game_id: {g.game_id}\n"
            f"temporada (fin): {g.season}\n"
            f"Prob. local: {ph:.4f} · visitante: {pa:.4f}"
        )

    st.divider()


def _render_comparison_grid(
    away_snap: dict[str, float],
    home_snap: dict[str, float],
    away_abbr: str,
    home_abbr: str,
) -> None:
    rows_html = [
        '<div class="nba-compare-head">',
        f'<div style="text-align:right;color:#90caf9;">{html.escape(away_abbr)}</div>',
        '<div style="text-align:center;">Indicador</div>',
        f'<div style="text-align:left;color:#a5d6a7;">{html.escape(home_abbr)}</div>',
        "</div>",
    ]
    for key, title, fmt, _help in SNAPSHOT_ROWS:
        if key not in away_snap or key not in home_snap:
            continue
        va, vh = away_snap[key], home_snap[key]
        try:
            sa, sh = fmt.format(va), fmt.format(vh)
        except (ValueError, TypeError):
            sa, sh = str(va), str(vh)
        rows_html.append('<div class="nba-compare-row">')
        rows_html.append(f'<div class="nba-cv-away">{html.escape(sa)}</div>')
        rows_html.append(f'<div class="nba-cv-name">{html.escape(title)}</div>')
        rows_html.append(f'<div class="nba-cv-home">{html.escape(sh)}</div>')
        rows_html.append("</div>")
    st.markdown("".join(rows_html), unsafe_allow_html=True)


def _render_diff_html(features: dict[str, float]) -> None:
    parts: list[str] = [
        "<table class='nba-diff-table'><thead><tr>",
        "<th>Métrica</th><th>Ventaja (local − visitante)</th><th>Qué significa</th>",
        "</tr></thead><tbody>",
    ]
    for key, title, fmt, help_txt in DIFF_ROWS:
        if key not in features:
            continue
        val = features[key]
        try:
            s = fmt.format(val)
        except (ValueError, TypeError):
            s = str(val)
        parts.append("<tr>")
        parts.append(f"<td>{html.escape(title)}</td>")
        parts.append(f"<td><span class='nba-diff-val'>{html.escape(s)}</span></td>")
        parts.append(f"<td><span class='nba-diff-hint'>{html.escape(help_txt)}</span></td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    st.markdown("".join(parts), unsafe_allow_html=True)


if __name__ == "__main__":
    main()
