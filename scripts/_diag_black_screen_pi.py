#!/usr/bin/env python3
from __future__ import annotations

import sys

ROOT = __file__.replace("\\", "/")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[0]))

from pi_ssh import connect  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CMDS = [
    "uptime; date",
    "export XDG_RUNTIME_DIR=/run/user/1000; export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
    "systemctl --user is-active traumuhr.service; systemctl --user --no-pager status traumuhr.service | head -35",
    "ps -eo pid,etime,cmd | grep -E 'intro.py|systemtest.py|menu.py|labwc|swaybg|kanshi|python3 -m traumuhr' | grep -v grep || echo NO_UI",
    "tail -80 /tmp/traum_hub.log",
    "cat /tmp/kanshi.log 2>/dev/null | tail -20 || true",
    "export XDG_RUNTIME_DIR=/run/user/1000; wlr-randr 2>/dev/null | head -25 || true",
    "export XDG_RUNTIME_DIR=/run/user/1000; wlopm --json 2>/dev/null || wlopm 2>/dev/null || true",
    "journalctl --user -u traumuhr.service -n 40 --no-pager 2>/dev/null || true",
]


def main() -> int:
    c = connect()
    for cmd in CMDS:
        print("====")
        print(cmd[:100])
        _, o, e = c.exec_command(cmd, timeout=40)
        print(o.read().decode("utf-8", "replace").rstrip())
        err = e.read().decode("utf-8", "replace").rstrip()
        if err:
            print("ERR", err[:800])
        print()
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
