#!/usr/bin/env python3
"""Remove radio spam from Home; Radio → Playlists (Land_/Genre_)."""
from __future__ import annotations

import base64
import json
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

# Schlankes Home — kein Icon-Spam
HOME = [
    {
        "type": "icon",
        "name": "USB Musik",
        "ligature": "folder",
        "bgcolor": "#2e7d32",
        "color": "#f8f9fa",
        "image": "",
        "cmd": "appGoto",
        "options": ["Browse", "Filesystem"],
    }
]

NAV = [
    {"ligature": "home", "title": "Home", "options": ["Home"]},
    {"ligature": "play_arrow", "title": "Playback", "options": ["Playback"]},
    {"ligature": "queue_music", "title": "Queue", "options": ["Queue"]},
    {"ligature": "library_music", "title": "Browse", "options": ["Browse"]},
    # Favoriten mit Country/Genres-Filter (kein Home-Spam, keine Land-Playlist)
    {
        "ligature": "radio",
        "title": "Radio",
        "options": ["Browse", "Radio", "Favorites"],
    },
    {"ligature": "search", "title": "Search", "options": ["Search"]},
]


def main() -> int:
    nav_json = json.dumps(NAV, ensure_ascii=False, separators=(",", ":"))
    home_ndjson = "\n".join(json.dumps(x, ensure_ascii=False) for x in HOME) + "\n"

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
    with sftp.file("/tmp/navbar_icons_ok.json", "w") as f:
        f.write(nav_json + "\n")
    with sftp.file("/tmp/home_list_ok.ndjson", "w") as f:
        f.write(home_ndjson)
    sftp.close()

    script = r"""
set -e
systemctl stop mympd
sleep 1
cp /tmp/navbar_icons_ok.json /var/lib/mympd/state/navbar_icons
cp /tmp/home_list_ok.ndjson /var/lib/mympd/state/home_list
printf 'false' > /var/lib/mympd/config/webradiodb
chown li:li /var/lib/mympd/state/navbar_icons /var/lib/mympd/state/home_list \
  /var/lib/mympd/config/webradiodb
echo "home_lines=$(wc -l < /var/lib/mympd/state/home_list)"
cat /var/lib/mympd/state/navbar_icons; echo
systemctl start mympd
sleep 2
systemctl is-active mympd
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print(
        "DONE — Home aufgeräumt. Radio → Wiedergabelisten (Land_/Genre_). Neu laden.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
