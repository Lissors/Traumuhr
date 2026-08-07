#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
cmd = r"""
ls -la /home/li/.config/labwc/
echo '---USER_AUTOSTART---'
cat /home/li/.config/labwc/autostart 2>/dev/null || echo no-user-autostart
echo '---ETC_AUTOSTART---'
cat /etc/xdg/labwc/autostart 2>/dev/null | head -50 || true
echo '---ETC_ENV---'
cat /etc/xdg/labwc/environment 2>/dev/null || true
echo '---USER_ENV---'
cat /home/li/.config/labwc/environment 2>/dev/null || true
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
