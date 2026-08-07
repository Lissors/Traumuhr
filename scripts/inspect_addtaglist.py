#!/usr/bin/env python3
import os
import gzip
import urllib.request

raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
i = js.find("function addTagList")
print(js[i : i + 1200])
print("---")
i = js.find("tagListWebradio")
print("tagListWebradio", i)
i = js.find("webradioTags")
print(js[i : i + 400] if i >= 0 else "no webradioTags")
# settings features tags for webradio
for n in ("Name", "Genre", "Country", "Language", "Bitrate", "Codec"):
    pass
i = js.find("settings.tagListWebradio")
print("settings.tagListWebradio refs", js.count("tagListWebradio"))
i = js.find("'Genre', 'Country'")
print(js[i - 80 : i + 120] if i >= 0 else "")
i = js.find("tagListBrowseRadio")
print("tagListBrowseRadio", js.count("tagListBrowseRadio"), js[js.find("tagListBrowseRadio") : js.find("tagListBrowseRadio") + 200])
