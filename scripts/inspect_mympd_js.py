#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
if raw[:2] == b"\x1f\x8b":
    js = gzip.decompress(raw).decode("utf-8", "replace")
else:
    js = raw.decode("utf-8", "replace")
print("len", len(js), "lines", js.count("\n") + 1)
for s in (
    "JavaScript",
    "views",
    "viewHome",
    "webuiSettings",
    "featLibrary",
    "notfeatLibrary",
    "Initialisiere",
):
    print(f"{s}: count={js.count(s)} idx={js.find(s)}")
i = js.find("JavaScript")
if i >= 0:
    print("JS_CTX", repr(js[max(0, i - 80) : i + 160]))
for pat in [r'\["views"\]', r"\['views'\]", r"\.views\b", r"views:"]:
    print(pat, len(re.findall(pat, js)))
# source map?
html = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/"), timeout=30).read().decode(
    "utf-8", "replace"
)
for m in re.finditer(r'src="[^"]+"', html):
    print(m.group(0))
sw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/sw.js"), timeout=30).read()
if sw[:2] == b"\x1f\x8b":
    sw = gzip.decompress(sw)
print("SW", sw.decode("utf-8", "replace")[:800])
