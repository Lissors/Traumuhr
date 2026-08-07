#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

# all addTagList calls
for m in re.finditer(r"addTagList\('([^']*)',\s*'([^']*)'\)", js):
    print(m.group(1), "<-", repr(m.group(2)))

print("---")
# hardcoded webradio tags?
for m in re.finditer(r".{0,40}(Genre|Country|Language|Bitrate).{0,40}", js):
    s = m.group(0)
    if "Webradio" in s or "Radio" in s or "webradio" in s:
        print(s.replace("\n", " ")[:160])
