#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
cmd = r"""
echo '=== menu.py head ==='
head -20 /home/li/Traumuhr_Raspberry/hub/menu.py
echo '=== labwc env ==='
LP=$(pgrep -n -x labwc || true)
echo labwc_pid=$LP
if [ -n "$LP" ]; then tr '\0' '\n' < /proc/$LP/environ | grep -E 'XCURSOR|XDG' || echo no-xcursor-labwc; fi
echo '=== menu env ==='
MP=$(pgrep -n -f '/hub/menu.py' || true)
echo menu_pid=$MP
if [ -n "$MP" ]; then tr '\0' '\n' < /proc/$MP/environ | grep -E 'XCURSOR|WAYLAND' || echo no-xcursor-menu; fi
echo '=== theme ==='
ls -la /usr/share/icons/traum-invisible/cursors/left_ptr /home/li/.icons/traum-invisible/cursors/left_ptr
echo '=== etc env ==='
cat /etc/xdg/labwc/environment 2>/dev/null || echo none
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
