#!/usr/bin/env python3
import os
import gzip
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=30).read()
js = gzip.decompress(raw).decode("utf-8", "replace") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", "replace")
i = js.find("function setBackgroundImage")
print(js[i : i + 1200])
print("====")
# where setCurrentCover is called from player
for needle in ["setCurrentCover(", "webradio", "obj.result.uri", "currentSong ="]:
    print("COUNT", needle, js.count(needle))
idx = 0
n = 0
while n < 8:
    i = js.find("setCurrentCover(", idx)
    if i < 0:
        break
    print("---", js[max(0, i - 100) : i + 80])
    idx = i + 16
    n += 1
