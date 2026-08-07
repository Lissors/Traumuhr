#!/usr/bin/env python3
"""Install Samba share Musik → /mnt/traumuhr-usb (Windows: \\\\IP\\Musik)."""
from __future__ import annotations
import os

import base64
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
conf = (ROOT / "scripts" / "smb-traumuhr-musik.conf").read_text(encoding="utf-8")
assert "[Musik]" in conf
assert "/mnt/traumuhr-usb" in conf

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)
sftp = c.open_sftp()
with sftp.file("/tmp/smb-traumuhr-musik.conf", "w") as f:
    f.write(conf.replace("\r\n", "\n"))
sftp.close()

# SMB-Passwort = SSH-Passwort (piin), nur lokal im Skript
remote = r"""
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq samba samba-common-bin

mkdir -p /mnt/traumuhr-usb
mkdir -p /etc/samba/smb.conf.d
install -m 644 /tmp/smb-traumuhr-musik.conf /etc/samba/smb.conf.d/traumuhr-musik.conf

# include einmalig in smb.conf
if ! grep -q 'smb.conf.d/traumuhr-musik.conf' /etc/samba/smb.conf; then
  printf '\n# Traumuhr Musik-Freigabe\ninclude = /etc/samba/smb.conf.d/traumuhr-musik.conf\n' >> /etc/samba/smb.conf
fi

# Samba-User li (Passwort wie SSH)
(echo 'piin'; echo 'piin') | smbpasswd -s -a li
smbpasswd -e li

# Firewall falls aktiv
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -qi active; then
  ufw allow Samba || true
fi

testparm -s >/tmp/testparm.out 2>&1 || { cat /tmp/testparm.out; exit 1; }
systemctl enable smbd nmbd 2>/dev/null || systemctl enable smb nmb 2>/dev/null || true
systemctl restart smbd nmbd 2>/dev/null || systemctl restart smb nmb 2>/dev/null || systemctl restart smbd
sleep 1

echo shares=$(smbclient -L //127.0.0.1 -U 'li%piin' -g 2>/dev/null | grep -i Musik || true)
echo ls=$(smbclient //127.0.0.1/Musik -U 'li%piin' -c 'ls' 2>/dev/null | head -8 || true)
echo mount=$(findmnt -n /mnt/traumuhr-usb || echo NOT_MOUNTED)
echo DONE
"""
b64 = base64.b64encode(remote.encode()).decode()
chan = c.get_transport().open_session()
chan.get_pty()
chan.settimeout(180)
chan.exec_command(f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'")
out = b""
while True:
    chunk = chan.recv(4096)
    if not chunk:
        break
    out += chunk
print(out.decode("utf-8", "replace"), flush=True)
c.close()
