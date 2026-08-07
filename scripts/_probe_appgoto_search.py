#!/usr/bin/env python3
"""Fetch myMPD JS snippets for Favorites search / appGoto."""
from __future__ import annotations
import os

import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
js = urllib.request.urlopen(f"http://{HOST}:8081/js/combined.js", timeout=60).read().decode(
    "utf-8", "replace"
)

patterns = [
    r"function appGoto\([^)]*\)\{.{0,800}",
    r"MYMPD_API_WEBRADIO_FAVORITE_SEARCH.{0,400}",
    r"clickRadioFavorites.{0,200}",
    r"BrowseRadioFavorites.{0,500}",
    r"function parseSearch.{0,400}",
    r"app\.current\.search.{0,200}",
]

for p in patterns:
    m = re.search(p, js, re.DOTALL)
    print("=" * 60)
    print(p[:60])
    if m:
        print(m.group(0)[:900])
    else:
        print("NOT FOUND")
