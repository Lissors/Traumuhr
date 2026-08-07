#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")
lines = js.splitlines()
print("lines", len(lines), "line13_len", len(lines[12]) if len(lines) >= 13 else None)
if len(lines) >= 13:
    col = 444049
    line = lines[12]
    print("AROUND", repr(line[max(0, col - 100) : col + 100]))

for m in re.finditer(r".{0,80}\.views\b.{0,80}", js):
    print("---")
    print(m.group(0).replace("\n", " "))
