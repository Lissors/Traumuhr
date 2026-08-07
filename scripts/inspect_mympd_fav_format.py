#!/usr/bin/env python3
import os
import gzip
import json
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

i = js.find("initSearchExpression")
print(js[i : i + 900])
print("---")
i = js.find("BrowseRadioFavoritesSearch")
print("Search str", i, js.count("BrowseRadioFavoritesSearch"))
for needle in (
    "BrowseRadioFavoritesSearchStr",
    "BrowseRadioFavoritesSearchTag",
    "SearchTag",
    "expressionFromUi",
):
    print(needle, js.count(needle))

# favorite save full schema
i = js.find("MYMPD_API_WEBRADIO_FAVORITE_SAVE")
print(js[i : i + 1800])

# click action
i = js.find("clickRadioFavorites")
print("CLICK", js[i : i + 200])
