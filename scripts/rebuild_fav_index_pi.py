#!/usr/bin/env python3
"""Rebuild myMPD webradio favorites index from m3u files."""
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

SCRIPT = r"""
set -e
# drop cached index so mympd re-reads m3u
rm -f /var/lib/mympd/tags/webradio_favorites.mpack
# also misc cache?
rm -f /var/cache/mympd/misc/*webradio* 2>/dev/null || true
systemctl restart mympd
sleep 3
ls -la /var/lib/mympd/tags/webradio_favorites.mpack 2>/dev/null || echo 'no mpack yet'
journalctl -u mympd -n 30 --no-pager | grep -iE 'webradio|favorit|mpack|error' || true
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
    with urllib.request.urlopen(req, timeout=60) as r:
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
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()

    r = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 5,
            "expression": "",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    res = r.get("result") or {}
    print("total", res.get("totalEntities"), "err", r.get("error"))
    for row in (res.get("data") or [])[:5]:
        print(row.get("Name"), row.get("Country"), row.get("Genres"))

    r2 = api(
        "MYMPD_API_WEBRADIO_FAVORITE_SEARCH",
        {
            "offset": 0,
            "limit": 5,
            "expression": "(Country contains 'Germany')",
            "sort": "Name",
            "sortdesc": False,
        },
    )
    print("Germany", (r2.get("result") or {}).get("totalEntities"), r2.get("error"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
