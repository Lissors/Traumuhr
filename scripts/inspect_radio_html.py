#!/usr/bin/env python3
import os
import re
import urllib.request

html = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/"), timeout=30).read().decode(
    "utf-8", "replace"
)
print("RadioFavorites count", html.count("RadioFavorites"))
ids = sorted(set(re.findall(r'id="([^"]*Radio[^"]*)"', html)))
for i in ids:
    print(i)

# dump a section around BrowseRadioFavorites
i = html.find("BrowseRadioFavorites")
if i < 0:
    # maybe minified without that exact string in body - check card
    i = html.find("cardBrowse")
print("chunk at", i)
if i >= 0:
    print(html[i : i + 2500])
