#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

# how search tags for radio favorites are built
for needle in (
    "BrowseRadioFavoritesSearchTags",
    "addTagList",
    "webradio",
    "tagListSearch",
):
    print(needle, js.count(needle))

i = js.find("BrowseRadioFavoritesSearchTags")
print("---", js[max(0, i - 100) : i + 400])

# HTML fragment
html = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/"), timeout=30).read().decode(
    "utf-8", "replace"
)
i = html.find("BrowseRadioFavorites")
print("HTML hits", html.count("BrowseRadioFavorites"))
# extract a chunk
for m in re.finditer(r"id=\"BrowseRadioFavorites[^\"]*\"", html):
    print(m.group(0))
