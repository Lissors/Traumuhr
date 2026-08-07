#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for pat in [
    r"\bvar app\b",
    r"\blet app\b",
    r"\bconst app\b",
    r"\bwindow\.app\b",
    r"\bapp\s*=\s*\{",
    r"globalThis\.app",
]:
    print(pat, len(re.findall(pat, js)))
    m = re.search(pat, js)
    if m:
        i = m.start()
        print(js[max(0, i - 80) : i + 120])
        print("---")

# How is app created near appInit?
i = js.find("function appInit")
print("appInit", js[i : i + 400] if i >= 0 else "missing")
i = js.find("app.current")
print("app.current count", js.count("app.current"))
