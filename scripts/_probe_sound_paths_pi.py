#!/usr/bin/env python3
"""Check tick/alarm file paths and Pi handler wiring."""
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password="piin", timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


print(
    sh(
        r"""
python3 - <<'PY'
import sys
sys.path.insert(0, '/home/li/Traumuhr_Raspberry')
from pathlib import Path
from traumuhr import alarm_cfg, config
from traumuhr import tick as tick_mod
from traumuhr import chime as chime_mod
print('VID_DIR', config.VID_DIR)
print('CMD', alarm_cfg.CMD_PATH)
print('STATUS', alarm_cfg.STATUS_PATH)
t0,t1 = tick_mod.paths()
print('tick', t0, t0.is_file(), t0.stat().st_size if t0.is_file() else None)
print('tock', t1, t1.is_file(), t1.stat().st_size if t1.is_file() else None)
ap = chime_mod.test_alarm_path()
print('alarm', ap, ap.stat().st_size if ap and ap.is_file() else None)
cps = chime_mod.test_chime_paths()
print('chime count', len(cps))
for p in cps[:5]:
    print(' ', p.name, p.stat().st_size if p.is_file() else 'missing')
# md5 compare tick vs alarm
import hashlib
def md5(p):
    if not p or not Path(p).is_file(): return None
    h=hashlib.md5()
    h.update(Path(p).read_bytes())
    return h.hexdigest()
print('md5 tick', md5(t0))
print('md5 tock', md5(t1))
print('md5 alarm', md5(ap))
PY
"""
    )
)

print("=== onclick wiring ===")
print(
    sh(
        "python3 - <<'PY'\n"
        "import re\n"
        "p='/var/www/traumuhr/sounds.html'\n"
        "t=open(p,encoding='utf-8').read()\n"
        "for m in re.finditer(r'id=\"(btnTest\\w+)\".*?onclick=\"(\\w+)\\(\\)\"', t):\n"
        " print(m.group(1), '->', m.group(2))\n"
        "for name in ('toggleTestTick','toggleTestAlarm','toggleTestChime'):\n"
        " i=t.find('function '+name)\n"
        " print('---', name, 'at', i)\n"
        " print(t[i:i+450].replace(chr(10),' | '))\n"
        "PY"
    )
)

print("=== chime.tick cmd branch fingerprints ===")
print(
    sh(
        "python3 - <<'PY'\n"
        "import re\n"
        "t=open('/home/li/Traumuhr_Raspberry/traumuhr/chime.py',encoding='utf-8').read()\n"
        "for cmd in ['testChimeStart','testAlarmStart','testTickStart','testStopAll']:\n"
        " m=re.search(rf'cmd == \"{cmd}\":\\n(?:.*\\n){{1,6}}', t)\n"
        " print(cmd, '->', (m.group(0).replace(chr(10),' || ') if m else 'MISSING'))\n"
        "PY"
    )
)
c.close()
print("DONE")
