#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, _ = c.exec_command(
    r"""
wc -c /var/lib/mympd/config/custom_css /var/lib/mympd/config/custom.css
grep -n cursor /var/lib/mympd/config/custom_css | head
echo '--- served ---'
curl -s http://127.0.0.1:8081/custom.css | grep -n cursor | head
systemctl is-active mympd
grep -E 'disable-translate|TranslateUI|lang=de' /home/li/Traumuhr_Raspberry/multimedia/session.py | head
grep hideTimeout /home/li/.config/labwc/rc.xml || true
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
c.close()
