#!/usr/bin/env python3
import os
import sys
import time
import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
time.sleep(8)
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
cmd = r"""
ps -u li -o pid,cmd | grep -E 'labwc|menu|session|chromium' | grep -v grep
echo ---
# read labwc environment file that compositor uses
cat /home/li/.config/labwc/environment
echo ---
# try loading cursor via python3-xlib or just strings on binary
python3 - <<'PY'
from pathlib import Path
p = Path('/home/li/.icons/traum-invisible/cursors/left_ptr')
b = p.read_bytes()
print('magic', b[:4], 'len', len(b))
# width/height at offset 28+16 = 44
import struct
w,h,xh,yh,delay = struct.unpack_from('<5I', b, 44)
print('geom', w,h,xh,yh,delay)
# first pixel ARGB
pix = struct.unpack_from('<I', b, 44+20)[0]
print('first_pixel', hex(pix))
PY
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
