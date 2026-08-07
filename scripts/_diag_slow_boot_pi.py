#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pi_ssh import connect

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CMDS = [
    "uptime; who -b 2>/dev/null; systemd-analyze 2>/dev/null || true",
    "systemd-analyze blame 2>/dev/null | head -30",
    "systemd-analyze critical-chain 2>/dev/null | head -45",
    "journalctl -b -o short-precise --no-pager | head -8",
    "journalctl -b --no-pager | grep -iE 'Timed out|timeout|Job .*fail|NetworkManager-wait|nm-online|dev-.*device' | head -40",
    "journalctl -b --no-pager | grep -iE 'Reached target|labwc|traumuhr|kanshi|Started User' | tail -40",
    "grep -E '====|exec_|systemtest|intro|Netz:' /tmp/traum_hub.log | tail -40",
    "systemctl show NetworkManager-wait-online.service -p ActiveState -p Result -p ExecMainStatus -p TimeoutStartUSec 2>/dev/null || true",
    "systemctl is-enabled NetworkManager-wait-online.service 2>/dev/null || true",
]


def main() -> int:
    c = connect(timeout=20)
    for cmd in CMDS:
        print("====")
        print(cmd[:100])
        _, o, e = c.exec_command(cmd, timeout=60)
        print(o.read().decode("utf-8", "replace").rstrip())
        err = e.read().decode("utf-8", "replace").rstrip()
        if err:
            print("ERR", err[:600])
        print()
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
