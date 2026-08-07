#!/usr/bin/env python3
import os
import gzip
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

i = js.find("function setBackgroundImage")
print(js[i : i + 1200])
print("---")
i = js.find("setCurrentCover(obj.result.uri)")
print(js[max(0, i - 400) : i + 200])
