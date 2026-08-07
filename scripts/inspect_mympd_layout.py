#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/css/combined.css"), timeout=30).read()
css = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

for needle in [
    "#navbar-main",
    "navbar-main",
    "#mainMenu",
    ".nav-footer",
    "#footer",
    "body.not-mobile",
    "body.mobile",
    "#content",
    ".container-main",
    "margin-left",
    "padding-left",
]:
    idxs = [m.start() for m in re.finditer(re.escape(needle), css)]
    print(needle, len(idxs))
    for i in idxs[:3]:
        print(" ", re.sub(r"\s+", " ", css[max(0, i - 40) : i + 200])[:220])
