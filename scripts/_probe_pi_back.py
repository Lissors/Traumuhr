#!/usr/bin/env python3
import os
import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password="piin",
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
_, o, e = c.exec_command(
    """
set +e
echo '=== hub ==='
pgrep -af 'hub_launcher|traum-ueb' | head -8
echo '=== :8083/goto ==='
curl -s -m 3 -X POST http://127.0.0.1:8083/goto -H 'Content-Type: application/json' -d '{"app":"menu"}'
echo
echo '=== :80/hub-boot/goto ==='
curl -s -m 3 -X POST http://127.0.0.1/hub-boot/goto -H 'Content-Type: application/json' -d '{"app":"menu"}'
echo
echo '=== :443/hub-boot/goto ==='
curl -sk -m 3 -X POST https://127.0.0.1/hub-boot/goto -H 'Content-Type: application/json' -d '{"app":"menu"}'
echo
echo '=== :8081/hub-boot ==='
curl -s -m 3 -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8081/hub-boot/goto -H 'Content-Type: application/json' -d '{"app":"menu"}'
echo
echo '=== nginx hub-boot ==='
grep -rn 'hub-boot' /etc/nginx 2>/dev/null | head -20
echo '=== unit ==='
systemctl --user -M li@ status traum-hub-launcher.service --no-pager 2>/dev/null | head -20 || \
  sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user status traum-hub-launcher.service --no-pager 2>/dev/null | head -20
"""
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace")[:1000])
c.close()
