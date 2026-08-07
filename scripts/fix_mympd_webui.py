#!/usr/bin/env python3
"""Repair myMPD so the UI leaves 'Initialisiere' / JS .views errors.

Root causes seen on Traumuhr:
- webui_settings was literally {}
- DynamicUser could not read /home/li/... music → featLibrary false
- navbar_icons must be valid JSON; Radio entry needs
  options: ["Browse","Radio","Favorites"] (3 segments)
"""
from __future__ import annotations

import base64
import json
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

# Compact JSON (no newlines) — safer for older myMPD validators
NAV = [
    {"ligature": "home", "title": "Home", "options": ["Home"]},
    {"ligature": "play_arrow", "title": "Playback", "options": ["Playback"]},
    {"ligature": "queue_music", "title": "Queue", "options": ["Queue"]},
    {"ligature": "library_music", "title": "Browse", "options": ["Browse"]},
    {
        "ligature": "radio",
        "title": "Radio",
        "options": ["Browse", "Radio", "Favorites"],
    },
    {"ligature": "search", "title": "Search", "options": ["Search"]},
]


def main() -> int:
    nav_json = json.dumps(NAV, ensure_ascii=False, separators=(",", ":"))
    json.loads(nav_json)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    with sftp.file("/home/li/navbar_icons_ok.json", "w") as f:
        f.write(nav_json + "\n")
    sftp.close()

    script = r"""
set -e
MUSIC=/home/li/Traumuhr_Raspberry/assets/music
PL=/home/li/Traumuhr_Raspberry/multimedia/playlists

# myMPD as user li (can read home music + write state)
mkdir -p /etc/systemd/system/mympd.service.d
cat > /etc/systemd/system/mympd.service.d/user.conf << 'EOF'
[Service]
DynamicUser=no
User=li
Group=li
ProtectHome=no
ReadWritePaths=/var/lib/mympd /var/cache/mympd
EOF

systemctl stop mympd
sleep 1

# State ownership
chown -R li:li /var/lib/mympd /var/cache/mympd

# Navbar (compact JSON)
cp /home/li/navbar_icons_ok.json /var/lib/mympd/state/navbar_icons
chown li:li /var/lib/mympd/state/navbar_icons
chmod 644 /var/lib/mympd/state/navbar_icons
python3 -c "import json; json.load(open('/var/lib/mympd/state/navbar_icons')); print('navbar_ok')"

# Music / playlist dirs for myMPD library feature
printf '%s' "$MUSIC" > /var/lib/mympd/state/music_directory
printf '%s' "$PL" > /var/lib/mympd/state/playlist_directory
chown li:li /var/lib/mympd/state/music_directory /var/lib/mympd/state/playlist_directory

# If webui_settings is empty object, leave a minimal valid set
python3 << 'PY'
import json
from pathlib import Path
p = Path('/var/lib/mympd/state/webui_settings')
raw = p.read_text(encoding='utf-8').strip() if p.exists() else ''
try:
    data = json.loads(raw) if raw else {}
except Exception:
    data = {}
if not isinstance(data, dict) or not data:
    data = {
        "theme": "dark",
        "enableHome": True,
        "enableScripting": True,
        "enableTrigger": True,
        "enableTimer": True,
        "enableMounts": False,
        "enableLocalPlayback": False,
        "enablePartitions": False,
        "enableLyrics": False,
        "maxElementsPerPage": 100,
        "gridSize": 175,
        "bgCover": True,
        "bgCssFilter": "opacity(40%)",
        "locale": "de-DE",
        "startupView": "Home",
    }
# ensure startupView is a valid card (not a bad Browse/Webradiodb path)
sv = data.get("startupView") or "Home"
if isinstance(sv, str) and sv.count("/") >= 1:
    # only allow known-good paths
    ok = {
        "Home", "Playback", "Search", "Queue", "Queue/Current",
        "Browse", "Browse/Database", "Browse/Filesystem",
        "Browse/Playlist", "Browse/Radio/Favorites", "Browse/Radio/Webradiodb",
    }
    if sv not in ok:
        data["startupView"] = "Home"
p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("webui_settings keys", sorted(data.keys()))
PY
chown li:li /var/lib/mympd/state/webui_settings

# Tiny custom.js bump helps some browsers refetch SW-cached assets after repair
mkdir -p /var/lib/mympd/config
echo "/* traumuhr-repair $(date -Iseconds) */" > /var/lib/mympd/config/custom.js
chown li:li /var/lib/mympd/config/custom.js

systemctl daemon-reload
systemctl start mympd
sleep 2
systemctl is-active mympd

journalctl -u mympd -n 25 --no-pager | grep -E 'WARN|ERROR|Listening|music directory|Library|ready' || true

curl -s http://127.0.0.1:8081/api/default -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"MYMPD_API_SETTINGS_GET","params":{}}' \
  | python3 -c '
import sys,json
r=json.load(sys.stdin).get("result") or {}
print("featLibrary", (r.get("features") or {}).get("featLibrary"))
print("music", r.get("musicDirectory"))
print("navbar", r.get("navbarIcons"))
print("startup", (r.get("webuiSettings") or {}).get("startupView"))
'
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=120,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print(
        "DONE — Auf dem Gerät: myMPD → Wartung → „Browser Cache löschen und neu laden“\n"
        f"oder Hard-Reload: http://{HOST}:8081/",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
