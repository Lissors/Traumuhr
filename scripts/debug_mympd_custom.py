#!/usr/bin/env python3
import base64
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

SCRIPT = r"""
echo '=== files ==='
ls -la /var/lib/mympd/config/ 2>/dev/null || true
ls -la /var/lib/private/mympd/config/ 2>/dev/null || true
find /var/lib -name 'custom.css' 2>/dev/null
find /etc -name 'custom.css' 2>/dev/null
echo '=== head file ==='
head -5 /var/lib/mympd/config/custom.css 2>/dev/null || true
wc -c /var/lib/mympd/config/custom.css 2>/dev/null || true
echo '=== mympd unit ==='
systemctl cat mympd | head -60
echo '=== process cwd / user ==='
ps aux | grep '[m]ympd'
echo '=== curl -v ==='
curl -sv http://127.0.0.1:8081/custom.css 2>&1 | tail -30
# docs say config/custom.css — maybe needs mympdworkdir
grep -r custom /etc/mympd* 2>/dev/null | head
ls /var/lib/mympd/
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
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
