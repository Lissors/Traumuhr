#!/usr/bin/env python3
import os
import gzip
import re
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()

# find template with SearchTags for radio
for m in re.finditer(r"BrowseRadioFavoritesSearchTags", js):
    i = m.start()
    print(js[max(0, i - 500) : i + 800])
    print("====")

# webradioFields or similar
for pat in ["webradioFields", "fieldsWebradio", "tagWebradio", "['Name','Genre'"]:
    print(pat, js.find(pat))

i = js.find("Name','Genre','Country'")
print("NCG", i, js[i - 100 : i + 150] if i >= 0 else "")
i = js.find('"Name","Genre","Country"')
print("NCG2", i, js[i - 100 : i + 150] if i >= 0 else "")
