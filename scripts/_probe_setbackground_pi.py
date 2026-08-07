#!/usr/bin/env python3
import os
import gzip
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=30).read()
js = gzip.decompress(raw).decode("utf-8", "replace") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", "replace")
for needle in (
    "function setBackgroundImage",
    "function clearBackgroundImage",
    "function getAlbumArt",
    "albumart?",
    "webradio.Image",
    "currentSong.uri",
):
    print("=" * 50, needle, js.count(needle))
    start = 0
    for _ in range(2):
        i = js.find(needle, start)
        if i < 0:
            break
        print(js[max(0, i - 60) : i + 420])
        print("---")
        start = i + len(needle)
