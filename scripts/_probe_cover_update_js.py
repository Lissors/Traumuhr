#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for needle in (
    "albumartbg",
    "setBackground",
    "setCover",
    "clearCurrentCover",
    "clearBackgroundImage",
    "coverimage",
    "webradio",
    "isStream",
):
    print("=" * 40, needle, js.count(needle))
    i = js.find(f"function {needle}")
    if i < 0:
        i = js.find(needle)
    if i >= 0:
        print(js[i : i + 500])
