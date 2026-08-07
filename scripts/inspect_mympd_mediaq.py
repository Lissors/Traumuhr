#!/usr/bin/env python3
import os
import gzip
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/css/combined.css"), timeout=30).read()
css = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
needle = "#navbar-main {flex-direction:column"
i = css.find(needle)
# walk back to find @media
chunk = css[max(0, i - 800) : i + 100]
print(chunk)
print("---")
# also find all @media that mention navbar-main or padding-left:4rem
idx = 0
while True:
    j = css.find("padding-left:4rem", idx)
    if j < 0:
        break
    print("AT", j, css[max(0, j - 300) : j + 80].replace("\n", " ")[:350])
    print("---")
    idx = j + 1
