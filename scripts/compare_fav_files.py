#!/usr/bin/env python3
import base64
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

SCRIPT = r"""
echo '=== newest files ==='
ls -lt /var/lib/mympd/webradios | head -8
echo '=== API-created (wdr) ==='
grep -l 'Traumuhr Test' /var/lib/mympd/webradios/* 2>/dev/null | head
f=$(grep -l 'Traumuhr Test' /var/lib/mympd/webradios/* 2>/dev/null | head -1)
echo "FILE=$f"
[ -n "$f" ] && cat "$f" | od -c | head -5
[ -n "$f" ] && cat "$f"
echo '=== our sync file ==='
cat /var/lib/mympd/webradios/https___0n-70s.radionetz.de_0n-70s.mp3.m3u
echo '=== file count by ext ==='
ls /var/lib/mympd/webradios | sed 's/.*\.//' | sort | uniq -c
# mympd might use .json now for index?
find /var/lib/mympd -name '*webradio*' 2>/dev/null
ls /var/cache/mympd 2>/dev/null | head
"""


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    b64 = base64.b64encode(SCRIPT.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=40,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
