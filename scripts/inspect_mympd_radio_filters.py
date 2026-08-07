#!/usr/bin/env python3
"""Inspect myMPD Radio Favorites filter UI + API."""
from __future__ import annotations
import os

import gzip
import json
import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
BASE = f"http://{HOST}:8081"


def api(method, params=None):
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"{BASE}/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


raw = urllib.request.urlopen(f"{BASE}/js/combined.js", timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

for pat in [
    "BrowseRadioFavorites",
    "filterRadio",
    "Genre",
    "Country",
    "WEBRADIO_FAVORITE",
    "selectFilter",
    "RadioFavorites",
]:
    print(pat, js.count(pat))

apis = sorted(set(re.findall(r"MYMPD_API_WEBRADIO[A-Z_]+", js)))
print("APIS", apis)

for needle in (
    "function parseRadioFavorites",
    "BrowseRadioFavorites",
    "WEBRADIO_FAVORITE_LIST",
):
    i = js.find(needle)
    print("\n==", needle, i)
    if i >= 0:
        print(js[i : i + 700])

# settings view fields
r = api("MYMPD_API_SETTINGS_GET")["result"]
print("\nviewBrowseRadioFavorites", r.get("viewBrowseRadioFavorites"))
print("viewBrowseRadioWebradiodb", r.get("viewBrowseRadioWebradiodb"))
print("navbar", [x for x in r.get("navbarIcons") or [] if "adio" in x.get("title", "")])
