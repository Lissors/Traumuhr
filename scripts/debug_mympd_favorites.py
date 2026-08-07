#!/usr/bin/env python3
import base64
import json
import os
import sys
import urllib.request

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

SCRIPT = r"""
echo '=== dirs ==='
ls -la /var/lib/mympd/webradios | head
ls /var/lib/mympd/webradios | wc -l
find /var/lib -name 'webradios' -type d 2>/dev/null
echo '=== journal ==='
journalctl -u mympd -n 40 --no-pager | grep -iE 'webradio|favorit|error|warn' || journalctl -u mympd -n 20 --no-pager
echo '=== sample file perms ==='
ls -la /var/lib/mympd/webradios | head -5
stat /var/lib/mympd/webradios | head -8
"""


def api(method, params=None):
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    req = urllib.request.Request(
        f"http://{HOST}:8081/api/default",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15,
        allow_agent=False, look_for_keys=False,
    )
    b64 = base64.b64encode(SCRIPT.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=40,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()

    for expr in ("", "(any contains 'WDR')", "(Name contains 'WDR')", "(Country contains 'Germany')"):
        s = api(
            "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
            {
                "offset": 0,
                "limit": 3,
                "expression": expr,
                "sort": "Name",
                "sortdesc": False,
            },
        )
        print("EXPR", repr(expr), s.get("result") or s.get("error"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
