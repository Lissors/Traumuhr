#!/usr/bin/env python3
import os
import gzip
import json
import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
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
print("webui count", len(ws))
for k in sorted(ws):
    print(k, "=", ws[k])

raw = urllib.request.urlopen(f"http://{HOST}:8081/js/combined.js", timeout=60).read()
js = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
print("mediaSession settings:")
for m in re.finditer(r".{0,40}mediaSession.{0,80}", js):
    s = m.group(0)
    if "enable" in s.lower() or "Settings" in s:
        print(s)
        break
i = js.find("MYMPD_API_SETTINGS_SET")
print("SETTINGS_SET", js[i : i + 400] if i >= 0 else "missing")
i = js.find("MYMPD_API_PARTITION_SAVE")
print("PARTITION_SAVE", js[i : i + 500] if i >= 0 else "missing")
