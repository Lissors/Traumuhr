#!/usr/bin/env python3
import os
import struct
import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
time.sleep(10)
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)
cmd = r"""
ps -u li -o pid,cmd | grep -E 'labwc|menu|session|chromium' | grep -v grep | head -10
python3 - <<'PY'
import struct
from pathlib import Path
b = Path('/home/li/.icons/traum-invisible/cursors/left_ptr').read_bytes()
magic, header, version, ntoc = struct.unpack_from('<4I', b, 0)
print('hdr', magic.to_bytes(4,'little'), header, version, ntoc)
off = 16
for i in range(ntoc):
    typ, subtype, pos = struct.unpack_from('<3I', b, off)
    off += 12
    ch, ct, cs, cv = struct.unpack_from('<4I', b, pos)
    w,h,xh,yh,delay = struct.unpack_from('<5I', b, pos+16)
    pix0 = struct.unpack_from('<I', b, pos+36)[0]
    print(f'  toc{i}: size={subtype} pos={pos} geom={w}x{h} hot={xh},{yh} pix0={hex(pix0)}')
PY
"""
_, o, e = c.exec_command(cmd, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
