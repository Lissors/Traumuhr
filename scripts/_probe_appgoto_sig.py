#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for needle in (
    "function appGoto(",
    "appGoto=function",
    "function createSearchExpression",
    "function initSearchExpression",
    "function parseSearchExpression",
    "SearchStr",
    "BrowseRadioFavoritesSearchStr",
):
    i = js.find(needle)
    print("=" * 40, needle, i)
    if i >= 0:
        print(js[i : i + 700])

# find all BrowseRadioFavorites* ids referenced
ids = sorted(set(re.findall(r"BrowseRadioFavorites[A-Za-z0-9_]+", js)))
print("IDS", ids[:80])
