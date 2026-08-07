#!/usr/bin/env python3
"""Fix myMPD localPlayback settings file + diagnose/fix raspotify."""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.request

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def api(method: str, params: dict | None = None) -> dict:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


REMOTE = r"""
set -e
echo '=== raspotify status ==='
systemctl status raspotify --no-pager -l 2>&1 | head -60
echo '=== journal ==='
journalctl -u raspotify -n 50 --no-pager 2>&1
echo '=== conf key lines ==='
grep -nE '^(LIBRESPOT_|TMPDIR|#LIBRESPOT_DISABLE_DISCOVERY|#LIBRESPOT_BACKEND|#LIBRESPOT_ZEROCONF)' /etc/raspotify/conf | head -40

# Soften pulse drop-in if pulse socket missing — fall back to alsa default
if [ ! -S /run/user/1000/pulse/native ]; then
  echo 'no pulse socket — use alsa default'
  cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
# fallback: no pulse override
EOF
  sed -i 's/^LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=alsa/' /etc/raspotify/conf
fi

# Ensure discovery not disabled; quiet off
sed -i 's/^LIBRESPOT_DISABLE_DISCOVERY=/#LIBRESPOT_DISABLE_DISCOVERY=/' /etc/raspotify/conf || true
sed -i 's/^LIBRESPOT_QUIET=/#LIBRESPOT_QUIET=/' /etc/raspotify/conf || true

# Prefer pulse if socket exists, else alsa
if [ -S /run/user/1000/pulse/native ]; then
  sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' /etc/raspotify/conf
  cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF
  chmod 755 /run/user/1000 /run/user/1000/pulse 2>/dev/null || true
  chmod 777 /run/user/1000/pulse/native 2>/dev/null || true
else
  sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=alsa/' /etc/raspotify/conf
fi

sed -i 's/^#\?LIBRESPOT_ZEROCONF_BACKEND=.*/LIBRESPOT_ZEROCONF_BACKEND=avahi/' /etc/raspotify/conf
sed -i 's/^#\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' /etc/raspotify/conf
sed -i 's/^#\?LIBRESPOT_DEVICE_TYPE=.*/LIBRESPOT_DEVICE_TYPE=speaker/' /etc/raspotify/conf

systemctl daemon-reload
systemctl restart raspotify
sleep 3
systemctl is-active raspotify || true
journalctl -u raspotify -n 30 --no-pager 2>&1
echo '=== browse ==='
timeout 5 avahi-browse -r _spotify-connect._tcp -t 2>&1 | head -40 || true
ss -luntp | grep -i librespot || ss -luntp | grep -E '5353|4070' || true

# webui_settings: enable local playback + media session
WS=/var/lib/mympd/state/default/webui_settings
if [ ! -f "$WS" ]; then WS=/var/lib/mympd/state/webui_settings; fi
echo "webui file $WS"
python3 - <<'PY'
import json, pathlib
candidates = [
    pathlib.Path("/var/lib/mympd/state/default/webui_settings"),
    pathlib.Path("/var/lib/mympd/state/webui_settings"),
]
path = next((p for p in candidates if p.exists()), candidates[0])
path.parent.mkdir(parents=True, exist_ok=True)
data = {}
if path.exists() and path.stat().st_size:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {}
if not isinstance(data, dict):
    data = {}
data["enableLocalPlayback"] = True
data["mediaSession"] = True
data["footerVolumeLevel"] = True
# keep known keys
path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print("wrote", path, "keys", sorted(data))
PY
chown li:li "$WS" 2>/dev/null || true
systemctl restart mympd
sleep 2
systemctl is-active mympd
curl -sI http://127.0.0.1:8000/ | tr '\n' ' '; echo
# fetch a few bytes of stream
timeout 3 curl -s http://127.0.0.1:8000/ | wc -c || true
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
b64 = base64.b64encode(REMOTE.encode()).decode()
_, o, _ = c.exec_command(
    f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
    timeout=120,
    get_pty=True,
)
print(o.read().decode("utf-8", "replace"), flush=True)
c.close()

v = api("MYMPD_API_SETTINGS_GET")["result"]
ws = v.get("webuiSettings") or {}
part = v.get("partition") or {}
print(
    "API enableLocalPlayback",
    ws.get("enableLocalPlayback"),
    "mediaSession",
    ws.get("mediaSession"),
    "footerVolume",
    ws.get("footerVolumeLevel"),
    "streamPort",
    part.get("mpdStreamPort"),
)
