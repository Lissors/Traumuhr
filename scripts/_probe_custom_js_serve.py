#!/usr/bin/env python3
"""Find how myMPD serves custom.js / custom_css."""
from __future__ import annotations
import os

import gzip
import json
import re
import urllib.request

import paramiko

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


raw = urllib.request.urlopen(f"http://{HOST}:8081/js/combined.js", timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")

for needle in ("custom.js", "custom_js", "customCss", "customJs", "CUSTOM_JS", "custom_css"):
    print(needle, js.count(needle))
    i = js.find(needle)
    if i >= 0:
        print(js[max(0, i - 120) : i + 220])
        print("---")

r = api("MYMPD_API_SETTINGS_GET")["result"]
ws = r.get("webuiSettings") or {}
for k in sorted(ws):
    if "custom" in k.lower() or "css" in k.lower() or "js" in k.lower():
        v = ws[k]
        print("webui", k, type(v).__name__, (str(v)[:80] if not isinstance(v, (dict, list)) else v))

# config files on disk
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    "ls -la /var/lib/mympd/config | head -80; echo '---'; "
    "for f in custom_js custom.js custom_css custom.css enable_custom_js; "
    "do echo FILE $f; xxd -l 32 /var/lib/mympd/config/$f 2>/dev/null || "
    "cat /var/lib/mympd/config/$f 2>/dev/null | head -c 80; echo; done; "
    "echo '---'; curl -s http://127.0.0.1:8081/custom.css | wc -c; "
    "curl -s http://127.0.0.1:8081/custom.js | wc -c; "
    "grep -Rni custom /etc/mympd.conf /etc/mympd* 2>/dev/null | head",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
c.close()
