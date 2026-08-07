#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for pat in [
    r".{0,60}webuiSettings\.views.{0,60}",
    r".{0,60}\.views\b.{0,60}",
    r".{0,80}settings\.webuiSettings.{0,80}",
]:
    print("PAT", pat)
    for m in re.finditer(pat, js):
        print(m.group(0).replace("\n", " ")[:200])
        print("---")
