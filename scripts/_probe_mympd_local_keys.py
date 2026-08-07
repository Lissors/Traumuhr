#!/usr/bin/env python3
import os
import gzip
import json
import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
raw = urllib.request.urlopen(f"http://{HOST}:8081/js/combined.js", timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for needle in (
    "enableLocalPlayback",
    "mpdStreamPort",
    "streamUri",
    "enableMediaSession",
    "mediaSession",
    "footerVolumeLevel",
    "LocalPlayback",
):
    print(needle, js.count(needle))

# settings save schema
i = js.find("enableLocalPlayback")
print(js[max(0, i - 80) : i + 200])

b = json.dumps(
    {"jsonrpc": "2.0", "id": 1, "method": "MYMPD_API_SETTINGS_GET", "params": {}}
).encode()
req = urllib.request.Request(
    f"http://{HOST}:8081/api/default",
    data=b,
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    ws = json.load(r)["result"].get("webuiSettings") or {}
print("keys", sorted(k for k in ws if any(x in k.lower() for x in ("local", "stream", "media", "volume", "footer"))))
for k in sorted(ws):
    if any(x in k.lower() for x in ("local", "stream", "media", "volume", "footer", "playback")):
        print(k, "=", ws[k])
