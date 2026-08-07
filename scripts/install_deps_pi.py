#!/usr/bin/env python3
import os
import sys

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")


def main() -> int:
    if not PASS:
        print("Set TRAUMUHR_PI_PASS", file=sys.stderr)
        return 2
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    apt = (
        f"echo {PASS!s} | sudo -S DEBIAN_FRONTEND=noninteractive "
        "apt-get install -y python3-pygame python3-numpy python3-opencv"
    )
    print(">>> apt install")
    _i, o, e = c.exec_command(apt, timeout=400)
    sys.stdout.write(o.read().decode("utf-8", "replace")[-3000:])
    sys.stdout.write(e.read().decode("utf-8", "replace")[-1500:])
    print("exit", o.channel.recv_exit_status())
    _i, o, e = c.exec_command(
        'python3 -c "import pygame, cv2, numpy as np; '
        'print(pygame.version.ver, cv2.__version__, np.__version__)"'
    )
    sys.stdout.write(o.read().decode("utf-8", "replace"))
    sys.stdout.write(e.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
