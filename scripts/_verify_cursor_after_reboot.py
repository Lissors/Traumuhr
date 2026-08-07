#!/usr/bin/env python3
import os
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CMD = r"""
uptime
echo ---
cat /home/li/.config/labwc/environment
echo ---
file /home/li/.icons/traum-invisible/cursors/left_ptr
echo ---
ps -u li -o pid,cmd | grep -E 'labwc|hub/menu|session.py|chromium' | grep -v grep | head -20
echo ---
MP=$(pgrep -n -f 'hub/menu.py' || true)
if [ -n "$MP" ]; then
  tr '\0' '\n' < /proc/$MP/environ | grep XCURSOR || echo no-XCURSOR-in-menu
else
  echo no-menu
fi
"""


def main() -> None:
    time.sleep(20)
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    for i in range(24):
        try:
            c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
                username="li",
                password="piin",
                timeout=8,
                allow_agent=False,
                look_for_keys=False,
            )
            print("up", i)
            break
        except Exception as e:
            print("wait", i, type(e).__name__)
            time.sleep(5)
    else:
        raise SystemExit("pi down")
    _, o, e = c.exec_command(CMD, timeout=30)
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err:
        print(err)
    c.close()


if __name__ == "__main__":
    main()
