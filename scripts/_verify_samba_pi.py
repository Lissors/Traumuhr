#!/usr/bin/env python3
import os
import base64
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
remote = r"""
echo piin | sudo -S -p '' bash -lc '
grep -n Musik /etc/samba/smb.conf /etc/samba/smb.conf.d/* 2>/dev/null
echo ===
testparm -s 2>/dev/null | grep -A20 "\[Musik\]" || echo NO_MUSIK_IN_TESTPARM
echo ===
systemctl is-active smbd nmbd
ss -lptn | grep -E ":139|:445" || true
echo ===
smbclient -L //127.0.0.1 -U li%piin -N 2>&1 | head -30
echo ===
smbclient //127.0.0.1/Musik -U li%piin -c "ls" 2>&1 | head -20
'
"""
_, o, e = c.exec_command(remote, timeout=30)
print(o.read().decode("utf-8", "replace"))
print(e.read().decode("utf-8", "replace"))
c.close()
