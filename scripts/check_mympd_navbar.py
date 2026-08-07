#!/usr/bin/env python3
"""Dump navbar_icons and compare with valid myMPD destinations."""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def main() -> int:
    # API navbar
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "MYMPD_API_SETTINGS_GET",
            "params": {},
        }
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.load(r)["result"]
    nav = result.get("navbarIcons")
    print("navbarIcons type", type(nav).__name__)
    print(json.dumps(nav, indent=2, ensure_ascii=False)[:4000])

    # state file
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
    script = r"""
cat /var/lib/mympd/state/navbar_icons
echo
# defaults from package if any
find /usr -name 'navbar*' 2>/dev/null | head
ls /var/lib/mympd/state/ | head -50
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, e = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=30,
        get_pty=True,
    )
    print("=== FILE ===")
    print(o.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
