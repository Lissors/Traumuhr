#!/usr/bin/env python3
"""Check navbar, playlists, favorites for radio browse."""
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
    r = api("MYMPD_API_SETTINGS_GET")["result"]
    print("navbar:", json.dumps(r.get("navbarIcons"), ensure_ascii=False, indent=2))
    for method in (
        "MYMPD_API_WEBRADIO_FAVORITE_LIST",
        "MYMPD_API_DATABASE_LIST",
    ):
        try:
            x = api(method, {"offset": 0, "limit": 5, "searchstr": "", "sort": "Name", "sortdesc": False})
            print(method, str(x)[:500])
        except Exception as e:
            print(method, e)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    script = r"""
export MPD_HOST=127.0.0.1
echo '=== playlists Land/Genre ==='
mpc lsplaylists 2>/dev/null | grep -E 'Land_|Genre_' | sort
echo count=$(mpc lsplaylists 2>/dev/null | grep -cE 'Land_|Genre_' || true)
echo '=== fav files ==='
ls /var/lib/mympd/webradios 2>/dev/null | wc -l
ls /var/lib/mympd/webradios 2>/dev/null | head -5
# sample favorite json
f=$(ls /var/lib/mympd/webradios/*.m3u 2>/dev/null | head -1)
[ -n "$f" ] && head -20 "$f"
f2=$(ls /var/lib/mympd/webradios/*.json 2>/dev/null | head -1)
[ -n "$f2" ] && head -40 "$f2"
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(f"bash -lc 'echo {b64} | base64 -d | bash'", timeout=40, get_pty=True)
    print(o.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
