#!/usr/bin/env python3
"""Install USB→MPD music automount on Pi and mount current stick."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REPO = Path(__file__).resolve().parents[1]
REMOTE = "/home/li/Traumuhr_Raspberry"


def sh(c, cmd, timeout=120):
    print(">>>", cmd[:100], flush=True)
    _, o, _ = c.exec_command(cmd, timeout=timeout, get_pty=True)
    out = o.read().decode("utf-8", "replace")
    print(out[-3000:] if len(out) > 3000 else out, flush=True)
    return out


def sudo(c, cmd, timeout=120):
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
        HOST, username=USER, password=PASS, timeout=20,
        allow_agent=False, look_for_keys=False,
    )
    sftp = c.open_sftp()
    for rel, remote in (
        ("scripts/traumuhr-usb-music.sh", "/tmp/traumuhr-usb-music.sh"),
        ("scripts/udev-traumuhr-usb-music.rules", "/tmp/udev-traumuhr-usb-music.rules"),
        ("scripts/traumuhr-usb-music.service", "/tmp/traumuhr-usb-music.service"),
        ("multimedia/mpd.conf", f"{REMOTE}/multimedia/mpd.conf"),
        ("multimedia/README.md", f"{REMOTE}/multimedia/README.md"),
    ):
        local = REPO / rel.replace("/", os.sep)
        data = local.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        with sftp.file(remote, "wb") as f:
            f.write(data)
        print("put", remote, flush=True)
    sftp.close()

    sudo(
        c,
        "DEBIAN_FRONTEND=noninteractive apt-get install -y exfatprogs exfat-fuse 2>/dev/null || true",
        timeout=300,
    )
    sudo(
        c,
        r"""
set -e
install -m 755 /tmp/traumuhr-usb-music.sh /usr/local/sbin/traumuhr-usb-music.sh
install -m 644 /tmp/udev-traumuhr-usb-music.rules /etc/udev/rules.d/99-traumuhr-usb-music.rules
install -m 644 /tmp/traumuhr-usb-music.service /etc/systemd/system/traumuhr-usb-music.service
mkdir -p /mnt/traumuhr-usb
mkdir -p /home/li/Traumuhr_Raspberry/assets/music
# passwordless für Hub-Multimedia-Session
if [ -f /etc/sudoers.d/traumuhr ]; then
  grep -q traumuhr-usb-music /etc/sudoers.d/traumuhr || \
    sed -i 's|traumuhr-portal-nat|traumuhr-portal-nat, /usr/local/sbin/traumuhr-usb-music.sh|' /etc/sudoers.d/traumuhr
  visudo -cf /etc/sudoers.d/traumuhr || true
fi
udevadm control --reload-rules
udevadm trigger --subsystem-match=block || true
systemctl daemon-reload
systemctl enable traumuhr-usb-music.service
/usr/local/sbin/traumuhr-usb-music.sh auto
sleep 1
findmnt /mnt/traumuhr-usb || echo 'NOT_MOUNTED'
ls -la /home/li/Traumuhr_Raspberry/assets/music/ || true
ls /mnt/traumuhr-usb | head -20 || true
""",
        timeout=60,
    )
    sh(
        c,
        """
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
systemctl --user restart traumuhr-mpd 2>/dev/null || true
sleep 1
mpc update
sleep 2
mpc listall | head -30
echo "--- count ---"
mpc listall | wc -l
""",
        timeout=40,
    )
    c.close()
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
