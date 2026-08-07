#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

# find appGoto or similar around the error site
col = 444049
line = js.splitlines()[12]
start = max(0, col - 1500)
end = min(len(line), col + 800)
chunk = line[start:end]
print(chunk)
print("\n==== cards init ====")
for m in re.finditer(r"app\.cards\s*=\s*\{", js):
    i = m.start()
    print(js[i : i + 500])
    break
# navbar click handler
for pat in ["navbarIcons", "gotoApp", "appGoto", "options[0]", "options[1]"]:
    print(pat, js.count(pat))
