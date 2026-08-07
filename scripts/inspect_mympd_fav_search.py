#!/usr/bin/env python3
import os
import gzip
import json
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

i = js.find("MYMPD_API_WEBRADIO_FAVORITE_SEARCH")
print("SCHEMA", js[i : i + 1200])
print("---")
i = js.find("sendAPI(\"MYMPD_API_WEBRADIO_FAVORITE_SEARCH\"")
print("CALL", js[i : i + 600])
print("---")
# filter UI elements
for needle in (
    "BrowseRadioFavoritesFilter",
    "RadioFavoritesFilter",
    "filterGenre",
    "FavoritesFilter",
    "webradioFavorites",
):
    print(needle, js.find(needle), js.count(needle))

# HTML bits in index
html = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/"), timeout=30).read().decode(
    "utf-8", "errors"
)
for needle in ("RadioFavorites", "Genre", "Country", "filter", "Webradio"):
    if needle.lower() in html.lower():
        pass
# find select elements related to radio
import re

for m in re.finditer(r"id=\"[^\"]*Radio[^\"]*\"", html):
    print("ID", m.group(0))
for m in re.finditer(r"id=\"[^\"]*Favorite[^\"]*\"", html):
    print("ID", m.group(0))
