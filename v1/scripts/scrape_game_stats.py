#!/usr/bin/env python3
"""Desde v1: python scripts/scrape_game_stats.py --limit 10"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.scraping.game_stats_scraper import main

if __name__ == "__main__":
    main()
