#!/usr/bin/env python3
from __future__ import annotations
import os

import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

cmds = r"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
echo '=== services ==='
systemctl --user is-active traum-now raspotify traum-volume-sync 2>/dev/null
echo '=== now.json ==='
cat /home/li/Traumuhr_Raspberry/multimedia/now/now.json; echo
echo '=== http ==='
curl -s -D- http://127.0.0.1:8099/now.json -o /tmp/n.json | head -15
cat /tmp/n.json; echo
curl -s -o /dev/null -w 'coverjs=%{http_code} size=%{size_download}\n' http://127.0.0.1:8099/traum-cover.js?v=3
echo '=== custom.js loader ==='
curl -s http://127.0.0.1:8081/custom.js | grep -E 'traum-cover|8099' || echo 'NO LOADER'
echo '=== onevent ==='
head -40 /var/lib/raspotify/onevent.sh
echo '=== librespot cmdline ==='
tr '\0' ' ' < /proc/$(pgrep -n librespot)/cmdline; echo
echo '=== recent onevent-ish journal ==='
journalctl --user -u raspotify -n 80 --no-pager 2>/dev/null | grep -iE 'track_changed|COVER|onevent|session_connected|Running /var' | tail -25 || true
echo '=== mpd ==='
mpc status | head -5
mpc current
echo '=== chromium ==='
pgrep -af chromium | head -5 || true
echo '=== cover.jpg ==='
ls -la /home/li/Traumuhr_Raspberry/multimedia/now/ || true
"""
_, o, e = c.exec_command(cmds, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))

print("\n--- watching now.json 40s (bitte Spotify verbinden) ---\n", flush=True)
_, o, _ = c.exec_command("date -u +%Y-%m-%dT%H:%M:%SZ", timeout=5)
start = o.read().decode().strip()
deadline = time.time() + 40
last = ""
while time.time() < deadline:
    _, o, _ = c.exec_command(
        "cat /home/li/Traumuhr_Raspberry/multimedia/now/now.json 2>/dev/null; echo; "
        "ls -la /home/li/Traumuhr_Raspberry/multimedia/now/cover.jpg 2>/dev/null | awk '{print $5,$6,$7,$8,$9}'; "
        "mpc status 2>/dev/null | head -2",
        timeout=10,
    )
    text = o.read().decode("utf-8", "replace")
    if text != last:
        print(text, flush=True)
        last = text
    time.sleep(2)

# also check if onevent runs at all with a test write
print("--- simulate active now.json ---", flush=True)
sim = r"""
python3 - <<'PY'
import json, time
from pathlib import Path
p = Path('/home/li/Traumuhr_Raspberry/multimedia/now/now.json')
p.write_text(json.dumps({
  'active': True,
  'title': 'TEST-COVER',
  'artist': 'Debug',
  'album': '',
  'cover': '',
  'cover_local': 'http://127.0.0.1:8099/cover.jpg?t=%d' % int(time.time()),
  'ts': time.time(),
}), encoding='utf-8')
print(p.read_text())
PY
"""
_, o, _ = c.exec_command(sim, timeout=10)
print(o.read().decode())
c.close()
