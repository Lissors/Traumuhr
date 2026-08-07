#!/usr/bin/env python3
import os
import sys
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
_, o, e = c.exec_command(
    r"""
echo '=== autostart ==='
cat /home/li/.config/labwc/autostart 2>/dev/null || echo no
echo '=== running ==='
ps -u li -o pid,cmd | grep -E 'menu|session|labwc' | grep -v grep
echo '=== menu environ sample ==='
MP=$(ps -u li -o pid=,cmd= | grep -F 'hub/menu.py' | grep -v grep | awk '{print $1}' | head -1)
echo pid=$MP
if [ -n "$MP" ]; then tr '\0' '\n' < /proc/$MP/environ | grep -E 'DISPLAY|WAYLAND|XDG|GDK|TK' ; fi
""",
    timeout=20,
)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
