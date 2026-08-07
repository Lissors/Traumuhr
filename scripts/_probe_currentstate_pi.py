#!/usr/bin/env python3
import os
import gzip
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8", "replace") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", "replace")
i = js.find("let currentState")
if i < 0:
    i = js.find("currentState =")
print("idx", i)
print(js[i : i + 400])
print("---")
# state play string
for needle in ['state: "play"', "state:'play'", '.state === "play"', ".state==='play'", 'currentState.state']:
    print(needle, js.count(needle))
i = js.find("currentState.state")
print(js[max(0,i-80):i+120])
