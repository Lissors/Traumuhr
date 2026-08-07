#!/usr/bin/env python3
"""Quick verify: portal/hub/media HTTP; 443 closed."""
from __future__ import annotations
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
script = r"""
set -e
echo -n 'root='; curl -sS -o /dev/null -w '%{http_code}' http://<pi-host>/; echo
echo -n 'hub='; curl -sS -o /dev/null -w '%{http_code}' http://<pi-host>/hub-boot/status; echo
echo -n 'media='; curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' http://<pi-host>/media/; echo
echo -n '8081='; curl -sS -o /dev/null -w '%{http_code}' http://<pi-host>:8081/; echo
echo -n '443_listen='; ss -lntp | grep -c ':443 ' || true; echo
echo -n 'https_try='; curl -sk --connect-timeout 2 -o /dev/null -w '%{http_code}' https://<pi-host>/ || echo closed; echo
grep -E 'listen 443|ssl_certificate' /etc/nginx/sites-enabled/traumuhr-gateway && echo BAD_SSL || echo gateway_ok_http_only
"""
_, o, e = c.exec_command(script, timeout=30)
print(o.read().decode("utf-8", "replace") + e.read().decode("utf-8", "replace"), end="")
c.close()
