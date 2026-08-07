#!/usr/bin/env python3
import os
"""Find which uhr.html is actually served for /uhr."""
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
_, o, _ = c.exec_command(
    r"""
set +e
echo '=== local file ==='
F=/home/li/Traumuhr_Raspberry/traumuhr/webpages/uhr.html
ls -la "$F"
grep -nE 'Hauptmenü|Live|Aktuelles Bild|btnBack|btn-back' "$F"
echo
echo '=== all uhr.html on disk ==='
find /home/li /var/www /usr/share /etc/nginx -name 'uhr.html' 2>/dev/null
echo
echo '=== nginx uhr / traumuhr ==='
grep -rnE 'uhr|8080|traumuhr' /etc/nginx 2>/dev/null | head -40
echo
echo '=== who listens ==='
ss -lntp | grep -E ':80|:443|:8080|:8085' || true
echo
echo '=== curl /uhr snippets ==='
for u in 'http://127.0.0.1/uhr' 'https://127.0.0.1/uhr' 'http://127.0.0.1:8080/uhr' 'http://127.0.0.1:8085/uhr'; do
  echo "-- $u"
  curl -sk -m 4 "$u" 2>/dev/null | grep -nE 'Hauptmenü|Live|Aktuelles Bild|btnBack|btn-back' | head -10
done
echo
echo '=== traumuhr process cwd ==='
pgrep -af 'traumuhr|web.py' | head -15
echo
echo '=== systemd traumuhr Exec ==='
systemctl cat traumuhr.service 2>/dev/null | head -40
sudo -u li XDG_RUNTIME_DIR=/run/user/1000 systemctl --user cat traumuhr.service 2>/dev/null | head -40
"""
)
print(o.read().decode("utf-8", "replace"))
c.close()
