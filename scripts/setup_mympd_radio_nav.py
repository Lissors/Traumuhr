#!/usr/bin/env python3
"""Queue all+shuffle now; add Radio to myMPD navbar."""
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
  {"ligature": "radio", "title": "Radio", "options": ["Browse", "Radio", "Webradiodb"]},
  {"ligature": "search", "title": "Search", "options": ["Search"]}
]
"""


def main() -> int:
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
    for rel in (
        "multimedia/shuffle_all.sh",
        "multimedia/session.py",
        "multimedia/README.md",
    ):
        local = REPO / rel
        if not local.is_file():
            continue
        data = local.read_bytes().replace(b"\r\n", b"\n")
        remote = f"{REMOTE}/{rel}"
        with sftp.file(remote, "wb") as f:
            f.write(data)
        if rel.endswith(".sh"):
            sftp.chmod(remote, 0o755)
        print("put", remote, flush=True)
    with sftp.file("/tmp/navbar_icons.json", "w") as f:
        f.write(NAV)
    sftp.close()

    cmd = r"""
set -e
install -m 644 /tmp/navbar_icons.json /tmp/navbar_icons.json
for d in /var/lib/mympd/state /var/lib/private/mympd/state; do
  if [ -d "$d" ]; then
    cp /tmp/navbar_icons.json "$d/navbar_icons"
    chown nobody:nogroup "$d/navbar_icons" 2>/dev/null || true
    echo wrote $d/navbar_icons
  fi
done
# features on
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  if [ -d "$d" ]; then
    printf 'true' > "$d/webradiodb"
    printf 'true' > "$d/radiobrowser"
  fi
done
systemctl restart mympd
sleep 1
systemctl is-active mympd
"""
    b64 = base64.b64encode(cmd.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)

    _, o2, _ = c.exec_command(
        f"""
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
bash {REMOTE}/multimedia/shuffle_all.sh
mpc status
echo queue=$(mpc playlist | wc -l)
""",
        timeout=120,
        get_pty=True,
    )
    print(o2.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
