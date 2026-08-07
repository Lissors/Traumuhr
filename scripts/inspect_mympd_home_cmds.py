#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

for pat in (
    "replaceQueue",
    "execHome",
    "parseHome",
    "featWebradioDB",
    "viewBrowseRadio",
):
    print(pat, js.count(pat))

for name in ("executeHomeIcon", "parseHomeIcons", "homeIconClick", "clickHomeIcon"):
    i = js.find(f"function {name}")
    print(name, i)
    if i >= 0:
        print(js[i : i + 900])
        print("---")

for m in re.finditer(r"case \"(plist|playlist|webradio|stream|song)\"", js):
    start = max(0, m.start() - 40)
    print(js[start : m.start() + 120].replace("\n", " "))
