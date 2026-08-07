#!/usr/bin/env python3
"""Probe current song / cover state and favorite images for radio."""
from __future__ import annotations
import os

import json
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
def api(m, p=None):
    b = json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p or {}}).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=b,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


# settings related to cover/bg
r = api("MYMPD_API_SETTINGS_GET")["result"]
ws = r.get("webuiSettings") or {}
for k in sorted(ws):
    if any(x in k.lower() for x in ("bg", "cover", "image", "album", "radio")):
        print("webui", k, "=", ws[k])

# current playback
for method in (
    "MYMPD_API_PLAYER_CURRENT_SONG",
    "MYMPD_API_PLAYER_STATE",
):
    try:
        s = api(method)
        print("=" * 40, method)
        print(json.dumps(s.get("result") or s.get("error"), indent=2, ensure_ascii=False)[:2000])
    except Exception as e:
        print(method, e)

# sample favorites with/without image
s = api(
    "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
    {
        "offset": 0,
        "limit": 5,
        "expression": "(Country contains 'Germany')",
        "sort": "Name",
        "sortdesc": False,
    },
)
print("=" * 40, "favorites sample")
for row in (s.get("result") or {}).get("data") or []:
    print(
        row.get("Name"),
        "| image=",
        (row.get("Image") or row.get("image") or "")[:80],
        "| keys=",
        sorted(row.keys())[:20],
    )
