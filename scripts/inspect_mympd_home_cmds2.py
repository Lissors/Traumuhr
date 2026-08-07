#!/usr/bin/env python3
import os
import gzip
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
i = js.find("function createHomeIcon")
print(js[i : i + 1200])
print("---")
i = js.find("function parseCmd")
print(js[i : i + 800])
