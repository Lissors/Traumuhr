#!/usr/bin/env python3
"""Deploy smoother HDMI audio: 48 kHz mixer + no PipeWire suspend."""
from __future__ import annotations
import os

import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"

WP_CONF = """monitor.alsa.rules = [
  {
    matches = [
      { node.name = "~alsa_output.platform-107c701400.hdmi.*" }
    ]
    actions = {
      update-props = {
        session.suspend-timeout-seconds = 0
        api.alsa.headroom = 1024
      }
    }
  }
]
"""

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 40) -> str:
    print(">>>", cmd[:120])
    _, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out.rstrip())
    if err.strip():
        print(err[:800].rstrip())
    return out


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False)

    sftp = c.open_sftp()
    sftp.put(str(ROOT / "traumuhr" / "audio.py"), f"{REMOTE}/traumuhr/audio.py")
    sftp.close()

    run(c, "mkdir -p ~/.config/wireplumber/wireplumber.conf.d")
    # write wireplumber conf via sftp
    sftp = c.open_sftp()
    with sftp.file(
        "/home/li/.config/wireplumber/wireplumber.conf.d/50-hdmi-nosuspend.conf", "w"
    ) as f:
        f.write(WP_CONF.replace("\r\n", "\n"))
    sftp.close()

    run(
        c,
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "systemctl --user restart wireplumber pipewire pipewire-pulse; "
        "sleep 1.5; "
        "systemctl --user restart traumuhr.service; "
        "sleep 1.5; "
        "wpctl status | sed -n '/Audio/,/Video/p'; "
        "wpctl inspect @DEFAULT_AUDIO_SINK@ | grep -iE 'headroom|period|suspend|node.description|api.alsa.path'; "
        "systemctl --user is-active traumuhr.service",
        timeout=40,
    )
    c.close()
    print("DONE — bitte Sound nochmal testen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
