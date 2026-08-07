#!/usr/bin/env python3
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
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


r = api("MYMPD_API_SETTINGS_GET")["result"]
ws = r.get("webuiSettings") or {}
feat = r.get("features") or {}
print("enableLocalPlayback", ws.get("enableLocalPlayback"))
print("mpdStreamPort", ws.get("mpdStreamPort"))
print("streamUri", ws.get("streamUri"))
print("footerVolumeLevel", ws.get("footerVolumeLevel"))
print("mediaSession", ws.get("mediaSession"))
for k, v in sorted(feat.items()):
    if any(x in k.lower() for x in ("local", "stream", "volume", "media", "play")):
        print("feat", k, v)

# outputs
try:
    o = api("MYMPD_API_PLAYER_OUTPUT_LIST")
    print("outputs", json.dumps(o.get("result") or o.get("error"), ensure_ascii=False)[:1500])
except Exception as e:
    print("outputs err", e)
