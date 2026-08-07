#!/usr/bin/env python3
"""Install radio sync (country/genre) on Pi and run once."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REPO = Path(__file__).resolve().parents[1]
REMOTE = "/home/li/Traumuhr_Raspberry"

NAV = """[
  {"ligature": "home", "title": "Home", "options": ["Home"]},
  {"ligature": "play_arrow", "title": "Playback", "options": ["Playback"]},
  {"ligature": "queue_music", "title": "Queue", "options": ["Queue"]},
  {"ligature": "library_music", "title": "Browse", "options": ["Browse"]},
  {"ligature": "radio", "title": "Radio", "options": ["Browse", "Radio", "Favorites"]},
  {"ligature": "search", "title": "Search", "options": ["Search"]}
]
"""


def sh(c, cmd, timeout=300):
    print(">>>", cmd[:100], flush=True)
    _, o, _ = c.exec_command(cmd, timeout=timeout, get_pty=True)
    out = o.read().decode("utf-8", "replace")
    print(out[-4000:] if len(out) > 4000 else out, flush=True)
    return out


def sudo(c, cmd, timeout=300):
    b64 = base64.b64encode(cmd.encode()).decode()
    return sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=timeout,
    )


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=20,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    for rel in (
        "multimedia/sync_radios.py",
        "multimedia/README.md",
    ):
        data = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
        with sftp.file(f"{REMOTE}/{rel}", "wb") as f:
            f.write(data)
        print("put", rel, flush=True)
    with sftp.file(f"{REMOTE}/hub/navbar_radio.json", "w") as f:
        f.write(NAV)
    sftp.close()

    # sync as root into mympd webradios + user playlists
    sudo(
        c,
        f"""
set -e
mkdir -p /var/lib/mympd/webradios /var/lib/private/mympd/webradios
export MYMPD_WEBRADIOS=/var/lib/mympd/webradios
export MPD_PLAYLISTS={REMOTE}/multimedia/playlists
/usr/bin/python3 {REMOTE}/multimedia/sync_radios.py
# mirror for DynamicUser private path
rm -rf /var/lib/private/mympd/webradios
mkdir -p /var/lib/private/mympd/webradios
cp -a /var/lib/mympd/webradios/. /var/lib/private/mympd/webradios/
chown -R nobody:nogroup /var/lib/mympd/webradios /var/lib/private/mympd/webradios
# navbar → Favoriten
for d in /var/lib/mympd/state /var/lib/private/mympd/state; do
  [ -d "$d" ] || continue
  cp {REMOTE}/hub/navbar_radio.json "$d/navbar_icons"
  chown nobody:nogroup "$d/navbar_icons" 2>/dev/null || true
done
printf '%s' 'http://127.0.0.1:8081' > /var/lib/mympd/config/mympd_uri
printf '%s' 'http://127.0.0.1:8081' > /var/lib/private/mympd/config/mympd_uri 2>/dev/null || true
systemctl restart mympd
sleep 1
echo favs=$(ls /var/lib/mympd/webradios/*.m3u 2>/dev/null | wc -l)
ls {REMOTE}/multimedia/playlists/Land_*.m3u 2>/dev/null | wc -l
ls {REMOTE}/multimedia/playlists/Genre_*.m3u 2>/dev/null | wc -l
systemctl is-active mympd
""",
        timeout=300,
    )

    # weekly timer
    sudo(
        c,
        f"""
cat > /etc/systemd/system/traumuhr-radio-sync.service << 'EOF'
[Unit]
Description=Traumuhr radio favorites sync (country/genre)
After=network-online.target

[Service]
Type=oneshot
Environment=MYMPD_WEBRADIOS=/var/lib/mympd/webradios
Environment=MPD_PLAYLISTS={REMOTE}/multimedia/playlists
ExecStart=/usr/bin/python3 {REMOTE}/multimedia/sync_radios.py
ExecStartPost=/bin/bash -c 'cp -a /var/lib/mympd/webradios/. /var/lib/private/mympd/webradios/ 2>/dev/null; chown -R nobody:nogroup /var/lib/mympd/webradios /var/lib/private/mympd/webradios; systemctl reload-or-restart mympd'
EOF
cat > /etc/systemd/system/traumuhr-radio-sync.timer << 'EOF'
[Unit]
Description=Weekly Traumuhr radio sync

[Timer]
OnCalendar=Sun *-*-* 05:30:00
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now traumuhr-radio-sync.timer
""",
    )

    sh(
        c,
        f"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
mpc update
mpc lsplaylists | grep -E 'Land_|Genre_' | head -30
# play one DE station from playlist
mpc --quiet clear
mpc load Land_Germany 2>/dev/null || mpc load Land_Germany.m3u 2>/dev/null || true
mpc playlist | head -8
mpc --quiet play 1
sleep 4
mpc status | head -6
mpc --quiet stop
bash {REMOTE}/multimedia/shuffle_all.sh >/dev/null 2>&1 || true
""",
        timeout=90,
    )
    c.close()
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
