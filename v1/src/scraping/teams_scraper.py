"""
Scraper de equipos desde https://www.nba.com/teams

Requiere: playwright instalado y navegador (playwright install chromium).
Ejecutar desde la carpeta v1: python scripts/scrape_teams.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

# Raíz v1 (contiene config/)
_V1_ROOT = Path(__file__).resolve().parents[2]
if str(_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_ROOT))

from config.database import engine  # noqa: E402
from src.scraping.nba_constants import (  # noqa: E402
    TEAM_ID_TO_TRICODE,
    TEAM_ID_TO_NAME,
    TRICODE_TO_CONFERENCE,
    teams_rows_from_static,
)

TEAMS_URL = "https://www.nba.com/teams"

# Espera tras carga para que React termine de pintar enlaces
DELAY_AFTER_LOAD_MS = 1500


def _extract_teams_js() -> str:
    """Script ejecutado en el contexto del navegador."""
    return r"""
    () => {
      const results = [];
      const seen = new Set();
      document.querySelectorAll('a[href*="stats/team/"]').forEach((a) => {
        const href = (a.getAttribute('href') || '').split('?')[0];
        const m = href.match(/\/stats\/team\/(\d+)\/?$/);
        if (!m) return;
        const id = m[1];
        if (seen.has(id)) return;
        seen.add(id);

        let card = a.closest('[class*="team"]')
          || a.closest('li')
          || a.closest('article')
          || a.parentElement?.parentElement;
        if (!card) card = a.parentElement;

        let teamName = '';
        for (let i = 0; i < 12 && card; i++) {
          const cand = [...card.querySelectorAll('a[href^="https://www.nba.com/"]')].find((l) => {
            const u = (l.getAttribute('href') || '').split('?')[0];
            return /^https:\/\/www\.nba\.com\/[a-z0-9-]+\/?$/i.test(u)
              && !u.includes('/stats')
              && !u.includes('/team/')
              && !u.includes('/games')
              && !u.includes('/watch');
          });
          if (cand) {
            teamName = (cand.textContent || '').trim();
          }
          if (teamName && teamName.length > 2) break;
          card = card.parentElement;
        }

        results.push({ nba_team_id: id, team_name: teamName });
      });
      return results;
    }
    """


def scrape_teams(
    *,
    headless: bool = True,
    timeout_ms: int = 35_000,
    allow_static_fallback: bool = True,
    max_attempts: int = 2,
) -> list[dict[str, Any]]:
    """Abre nba.com/teams y devuelve lista de dicts con nba_team_id y team_name.

    Si ``NBA_TEAMS_STATIC_ONLY=1`` en el entorno, no usa red (lista de 30 equipos en código).
    """
    if os.getenv("NBA_TEAMS_STATIC_ONLY", "").strip() in ("1", "true", "yes"):
        print("NBA_TEAMS_STATIC_ONLY=1 -> usando lista estatica (sin Playwright).")
        return teams_rows_from_static()

    from playwright.sync_api import sync_playwright

    last_err: Exception | None = None
    raw: list = []

    for attempt in range(1, max_attempts + 1):
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=headless,
                    args=[
                        "--disable-http2",
                        "--disable-blink-features=AutomationControlled",
                    ],
                )
                context = browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    ),
                    locale="en-US",
                )
                page = context.new_page()
                page.set_default_timeout(timeout_ms)
                page.goto(TEAMS_URL, wait_until="domcontentloaded", timeout=timeout_ms)
                page.wait_for_selector('a[href*="stats/team/"]', timeout=timeout_ms)
                page.wait_for_timeout(DELAY_AFTER_LOAD_MS)

                raw = page.evaluate(_extract_teams_js())
                browser.close()
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt >= max_attempts:
                break

    out: list[dict[str, Any]] = []
    for row in raw:
        tid = int(row["nba_team_id"])
        name = (row.get("team_name") or "").strip()
        if not name:
            name = TEAM_ID_TO_NAME.get(tid, f"Team {tid}")
        abbr = TEAM_ID_TO_TRICODE.get(tid, "")
        conf = TRICODE_TO_CONFERENCE.get(abbr, "East")
        out.append(
            {
                "nba_team_id": tid,
                "team_name": name,
                "abbreviation": abbr,
                "conference": conf,
            }
        )

    if len(out) < 30:
        if allow_static_fallback:
            print(
                "ADVERTENCIA: scrape en vivo incompleto o fallido "
                f"({len(out)} equipos; último error: {last_err!r}). "
                "Usando lista estática de 30 equipos."
            )
            return teams_rows_from_static()
        err = last_err if last_err else Exception("sin detalle")
        raise RuntimeError(
            f"Se esperaban 30 equipos; se obtuvieron {len(out)}. "
            f"Último error: {last_err!r}"
        ) from err
    return out


def ensure_nba_team_id_column() -> None:
    """Si la tabla `teams` existe sin `nba_team_id` (DBs creadas antes), añade la columna."""
    ddl = text(
        """
        ALTER TABLE teams
        ADD COLUMN nba_team_id BIGINT NULL UNIQUE
        COMMENT 'NBA API / stats URL team id'
        AFTER id
        """
    )
    try:
        with engine.begin() as conn:
            conn.execute(ddl)
        print("Columna teams.nba_team_id anadida (migracion automatica).")
    except ProgrammingError as e:
        err = str(e.orig) if hasattr(e, "orig") else str(e)
        if "1060" in err or "Duplicate column name" in err:
            return
        raise


def upsert_teams(rows: list[dict[str, Any]]) -> int:
    """Inserta o actualiza filas en teams. Requiere columna nba_team_id."""
    ensure_nba_team_id_column()
    sql = text(
        """
        INSERT INTO teams (nba_team_id, team_name, abbreviation, conference)
        VALUES (:nba_team_id, :team_name, :abbreviation, :conference)
        ON DUPLICATE KEY UPDATE
            team_name = VALUES(team_name),
            abbreviation = VALUES(abbreviation),
            conference = VALUES(conference)
        """
    )
    n = 0
    with engine.begin() as conn:
        for r in rows:
            conn.execute(sql, r)
            n += 1
    return n


def main() -> None:
    print(f"Cargando {TEAMS_URL} ...")
    rows = scrape_teams()
    print(f"Equipos scrapeados: {len(rows)}")
    for r in sorted(rows, key=lambda x: x["abbreviation"]):
        print(f"  {r['abbreviation']:>3} | {r['conference']:^4} | {r['team_name']} ({r['nba_team_id']})")

    n = upsert_teams(rows)
    print(f"Filas guardadas en DB (upsert): {n}")


if __name__ == "__main__":
    main()
