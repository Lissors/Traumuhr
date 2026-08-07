#!/usr/bin/env python3
from __future__ import annotations
import os

import gzip
import json
import re
import urllib.request

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
html = urllib.request.urlopen(f"http://{HOST}/", timeout=30).read()
# portal may redirect - try 8081
html = urllib.request.urlopen(f"http://{HOST}:8081/", timeout=30).read().decode(
    "utf-8", "replace"
)
print("html len", len(html))
for m in re.finditer(r"custom\.(js|css)[^\"']*", html):
    print("html ref", m.group(0))
print("custom.js in html", "custom.js" in html)
print("custom.css in html", "custom.css" in html)

# find in uncompressed assets - maybe index embeds differently
raw = urllib.request.urlopen(f"http://{HOST}:8081/js/combined.js", timeout=60).read()
js = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")
# search case insensitive
for pat in [
    r"custom\.js",
    r"custom_js",
    r"CustomJs",
    r"customJs",
    r"/custom",
    r"featScript",
    r"scripts_external",
]:
    ms = list(re.finditer(pat, js, re.I))
    print(pat, "count", len(ms))
    if ms:
        i = ms[0].start()
        print(js[max(0, i - 150) : i + 250])
        print("---")

# settings features
b = json.dumps(
    {"jsonrpc": "2.0", "id": 1, "method": "MYMPD_API_SETTINGS_GET", "params": {}}
).encode()
req = urllib.request.Request(
    f"http://{HOST}:8081/api/default",
    data=b,
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    res = json.load(r)["result"]
feat = res.get("features") or {}
for k, v in sorted(feat.items()):
    if "script" in k.lower() or "custom" in k.lower() or "js" in k.lower():
        print("feat", k, v)

# read scripts_external and scriptacl
import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    "echo scripts_external=$(cat /var/lib/mympd/config/scripts_external); "
    "echo scriptacl=$(cat /var/lib/mympd/config/scriptacl); "
    "mympd -v 2>&1 | head -5; "
    "strings $(which mympd) 2>/dev/null | grep -i custom | head -40; "
    "dpkg -L mympd 2>/dev/null | head -5; "
    "ls /usr/share/doc/mympd 2>/dev/null | head",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
c.close()
