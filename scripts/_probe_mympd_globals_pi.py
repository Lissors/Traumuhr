#!/usr/bin/env python3
import os
import gzip
import re
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = urllib.request.urlopen(("http://" + (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip() + ":8081/js/combined.js"), timeout=60).read()
js = gzip.decompress(raw).decode("utf-8", "replace") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", "replace")

# find globals related to current song
for pat in [
    r"currentSong\s*=",
    r"let currentSong",
    r"var currentSong",
    r"window\.currentSong",
    r"lastCurrentSong",
    r"parseCurrentSong",
    r"settings\.partition\.state",
    r"domCache\.body",
]:
    print(pat, len(re.findall(pat, js)))

print("\n=== parseCurrentSong full-ish ===")
i = js.find("function parseCurrentSong")
print(js[i : i + 2500])

print("\n=== getCurrentSong / setSong ===")
for needle in ["function getCurrentSong", "currentSongUri", "lastSongUri", "obj.result.uri"]:
    print("---", needle, js.count(needle))

# wrapper points - after setCurrentCover call
i = js.find("setCurrentCover(obj.result.uri)")
print("\n=== 800 chars before setCurrentCover call ===")
print(js[max(0, i - 800) : i + 100])
