#!/usr/bin/env python3
"""Deploy scaffold to Pi (credentials via env TRAUMUHR_PI_HOST/USER/PASS)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
# Keine Default-IP — Host/User/Pass nur aus Umgebung (Hostname ok, z. B. Traumuhr.local)
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"

FILES = [
    "requirements.txt",
    "README.md",
    "traumuhr/__init__.py",
    "traumuhr/__main__.py",
    "traumuhr/config.py",
    "traumuhr/app.py",
    "traumuhr/dial.py",
    "traumuhr/pendulum.py",
    "traumuhr/video.py",
    "traumuhr/gfx.py",
    "traumuhr/light.py",
    "traumuhr/state.py",
    "traumuhr/settings_ui.py",
    "traumuhr/themes.py",
    "traumuhr/thumbs.py",
    "traumuhr/ntfy.py",
    "traumuhr/brightness.py",
    "traumuhr/audio.py",
    "traumuhr/alarm_cfg.py",
    "traumuhr/chime.py",
    "traumuhr/tick.py",
    "traumuhr/sound_events.py",
    "traumuhr/web.py",
    "traumuhr/netctl.py",
    "traumuhr/fileserver.py",
    "traumuhr/passpartout.py",
    "traumuhr/i18n.py",
    "traumuhr/webpages/index.html",
    "traumuhr/webpages/uhr.html",
    "traumuhr/webpages/live.html",
    "traumuhr/webpages/video.html",
    "traumuhr/webpages/sd.html",
    "traumuhr/webpages/sounds.html",
    "hub/webpages/wlan.html",
    "assets/vid/.gitkeep",
]


def run(client: paramiko.SSHClient, cmd: str, timeout: int = 120) -> int:
    print(">>>", cmd[:140])
    _i, o, e = client.exec_command(cmd, timeout=timeout)
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err:
        sys.stdout.write(err)
    return o.channel.recv_exit_status()


def main() -> int:
    if not PASS:
        print("Set TRAUMUHR_PI_PASS", file=sys.stderr)
        return 2
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    run(
        client,
        f"mkdir -p {REMOTE}/traumuhr/webpages {REMOTE}/assets/vid",
    )
    sftp = client.open_sftp()
    for rel in FILES:
        local = ROOT / rel
        if not local.is_file():
            print("skip missing", rel)
            continue
        rpath = f"{REMOTE}/{rel}"
        # ensure remote parent exists
        remote_parent = str(Path(rpath).parent).replace("\\", "/")
        run(client, f"mkdir -p {remote_parent}", timeout=30)
        print("put", rel)
        sftp.put(str(local), rpath)
    sftp.close()

    # Phone/nginx serves static HTML from /var/www/traumuhr (not :8080).
    run(
        client,
        f"echo {PASS} | sudo -S bash -lc "
        f"'mkdir -p /var/www/traumuhr && "
        f"cp -a {REMOTE}/traumuhr/webpages/. /var/www/traumuhr/ && "
        f"chown -R www-data:www-data /var/www/traumuhr'",
        timeout=30,
    )

    # portal helper: :80→8080 + AP DNS sinkhole
    sftp = client.open_sftp()
    local_helper = ROOT / "scripts" / "traumuhr-portal-nat.sh"
    sftp.put(str(local_helper), "/tmp/traumuhr-portal-nat.sh")
    with sftp.file("/tmp/traumuhr-sudoers", "w") as f:
        f.write(
            "li ALL=(ALL) NOPASSWD: /usr/bin/nmcli, /usr/bin/timedatectl, "
            "/usr/local/sbin/traumuhr-portal-nat, /usr/local/sbin/traumuhr-cold-restart, "
            "/usr/local/sbin/traumuhr-ntp-sync, "
            "/usr/sbin/reboot, /sbin/reboot, "
            "/usr/sbin/shutdown, /sbin/shutdown, /usr/sbin/poweroff, /sbin/poweroff\n"
        )
    sftp.close()
    run(
        client,
        f"echo {PASS} | sudo -S bash -c "
        "'install -m 755 /tmp/traumuhr-portal-nat.sh /usr/local/sbin/traumuhr-portal-nat && "
        "install -m 440 /tmp/traumuhr-sudoers /etc/sudoers.d/traumuhr && "
        "visudo -cf /etc/sudoers.d/traumuhr && "
        "/usr/local/sbin/traumuhr-portal-nat 8080 192.168.4.1'",
        timeout=30,
    )

    run(
        client,
        "sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "
        "python3-pygame python3-numpy python3-opencv",
        timeout=400,
    )
    run(
        client,
        f"cd {REMOTE} && python3 -c "
        "'from traumuhr import config, netctl; print(config.SCREEN_W, netctl.AP_IP)'",
    )
    client.close()
    print("DEPLOY_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
