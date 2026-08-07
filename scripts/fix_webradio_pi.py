#!/usr/bin/env python3
"""Fix webradio: working Radio.m3u playlist + mympd_uri + clear bad queue URIs."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from textwrap import dedent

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
  {"ligature": "radio", "title": "Radio", "options": ["Browse", "Playlists"]},
  {"ligature": "search", "title": "Search", "options": ["Search"]}
]
"""


def sh(c, cmd, timeout=90):
    _, o, _ = c.exec_command(cmd, timeout=timeout, get_pty=True)
    out = o.read().decode("utf-8", "replace")
    print(out[-4000:] if len(out) > 4000 else out, flush=True)
    return out


def sudo(c, cmd, timeout=90):
    b64 = base64.b64encode(cmd.encode()).decode()
    return sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=timeout,
    )


def main() -> int:
    conf = REPO / "multimedia" / "mpd.conf"
    text = conf.read_text(encoding="utf-8")
    if 'plugin          "curl"' not in text and 'plugin "curl"' not in text:
        text = text.rstrip() + "\n\n" + dedent(
            """
            input {
                plugin          "curl"
            }
            """
        )
        conf.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15,
        allow_agent=False, look_for_keys=False,
    )
    sftp = c.open_sftp()
    for rel in (
        "multimedia/mpd.conf",
        "multimedia/playlists/Radio.m3u",
        "multimedia/README.md",
    ):
        local = REPO / rel
        data = local.read_bytes().replace(b"\r\n", b"\n")
        with sftp.file(f"{REMOTE}/{rel}", "wb") as f:
            f.write(data)
        print("put", rel, flush=True)
    with sftp.file("/home/li/navbar_icons.json", "w") as f:
        f.write(NAV)
    sftp.close()

    sudo(
        c,
        r"""
set -e
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  [ -d "$d" ] || continue
  printf '%s' 'http://127.0.0.1:8081' > "$d/mympd_uri"
done
for d in /var/lib/mympd/state /var/lib/private/mympd/state; do
  [ -d "$d" ] || continue
  cp /home/li/navbar_icons.json "$d/navbar_icons"
  chown nobody:nogroup "$d/navbar_icons" 2>/dev/null || true
done
rm -f /var/lib/mympd/webradios/*.m3u /var/lib/private/mympd/webradios/*.m3u 2>/dev/null || true
systemctl restart mympd
sleep 1
systemctl is-active mympd
""",
    )

    sh(
        c,
        f"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
systemctl --user restart traumuhr-mpd
sleep 1
# Playlist laden (funktioniert mit curl)
mpc --quiet update
mpc lsplaylists
mpc --quiet clear
mpc load Radio
mpc playlist
echo '--- play first station ---'
mpc --quiet play 1
sleep 4
mpc status | head -8
mpc --quiet stop
# Musik-Shuffle wieder
bash {REMOTE}/multimedia/shuffle_all.sh >/dev/null
echo queue=$(mpc playlist | wc -l)
""",
        timeout=60,
    )
    c.close()
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
