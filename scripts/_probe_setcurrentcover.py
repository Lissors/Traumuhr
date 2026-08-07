#!/usr/bin/env python3
import os
import gzip
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for needle in (
    "setCurrentCover(",
    "clearCurrentCover(",
    "webradio.Image",
    "currentSong.webradio",
    "obj.result.webradio",
):
    print("=" * 40, needle, js.count(needle))
    start = 0
    for _ in range(3):
        i = js.find(needle, start)
        if i < 0:
            break
        print(js[max(0, i - 120) : i + 280])
        print("---")
        start = i + len(needle)
