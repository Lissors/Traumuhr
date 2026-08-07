#!/usr/bin/env python3
import os
import gzip
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=30).read()
js = gzip.decompress(raw).decode("utf-8", "replace") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", "replace")
for needle in (
    ".Image",
    "webradioImage",
    "result.webradio",
    "Webradio",
    "setCurrentCover(obj",
    "streamCover",
    "coveruri",
):
    print("COUNT", needle, js.count(needle))

# context around setCurrentCover(obj.result.uri)
i = js.find("setCurrentCover(obj.result.uri)")
print("=== around setCurrentCover call ===")
print(js[max(0, i - 400) : i + 200])

# search Image assignment for webradio
idx = 0
n = 0
while n < 15:
    i = js.find("Image", idx)
    if i < 0:
        break
    ctx = js[max(0, i - 40) : i + 60]
    if "webradio" in ctx.lower() or "radio" in ctx.lower() or "cover" in ctx.lower():
        print("---", ctx.replace("\n", " "))
        n += 1
    idx = i + 5
