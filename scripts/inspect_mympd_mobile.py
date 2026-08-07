#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
for name in ("setMobileView", "not-mobile", "innerWidth", "matchMedia", "576", "768"):
    print(name, js.count(name))
i = js.find("function setMobileView")
print(js[i : i + 600] if i >= 0 else "no setMobileView")
i = js.find("setMobileView =")
print("---", js[i : i + 400] if i >= 0 else "")
# media query around navbar-main column
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/css/combined.css"), timeout=30).read()
css = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
# find context for flex-direction column navbar
i = css.find("#navbar-main {flex-direction:column")
print("CSS CTX", css[max(0, i - 200) : i + 250] if i >= 0 else "none")
