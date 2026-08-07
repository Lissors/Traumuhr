#!/usr/bin/env python3
"""Permanent quiet black boot (no Plymouth / no console text). Night wlopm untouched."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = "li"
PASS = "piin"

REMOTE = r"""
set -euo pipefail

CFG=/boot/firmware/cmdline.txt
test -f "$CFG" || CFG=/boot/cmdline.txt
BAK="${CFG}.bak-before-quiet-boot"
STOCK="${CFG}.stock-traumuhr"

# one-time stock backup
if [ ! -f "$STOCK" ]; then
  cp -a "$CFG" "$STOCK"
  echo STOCK_SAVED
fi
cp -a "$CFG" "$BAK"

python3 - <<'PY'
from pathlib import Path

for cand in ("/boot/firmware/cmdline.txt", "/boot/cmdline.txt"):
    p = Path(cand)
    if p.is_file():
        break
else:
    raise SystemExit("no cmdline")

drop_exact = {
    "splash",
    "quiet",
    "logo.nologo",
    "vt.global_cursor_default=0",
    "systemd.show_status=false",
    "systemd.show_status=auto",
    "plymouth.enable=0",
    "console=tty1",
}
parts = []
for x in p.read_text().strip().split():
    if x in drop_exact or x.startswith("loglevel="):
        continue
    parts.append(x)
for add in (
    "quiet",
    "loglevel=0",
    "logo.nologo",
    "vt.global_cursor_default=0",
    "systemd.show_status=false",
    "plymouth.enable=0",
):
    if add not in parts:
        parts.append(add)
text = " ".join(parts) + "\n"
p.write_text(text)
print("CMDLINE:", text.strip())
PY

# ensure disable_splash stays in config.txt
python3 - <<'PY'
from pathlib import Path
for cand in ("/boot/firmware/config.txt", "/boot/config.txt"):
    p = Path(cand)
    if p.is_file():
        break
else:
    raise SystemExit(0)
t = p.read_text(encoding="utf-8", errors="replace")
lines = t.splitlines()
changed = False
if not any(l.strip().startswith("disable_splash=") for l in lines):
    lines.append("disable_splash=1")
    changed = True
if not any(l.strip().startswith("boot_delay=") for l in lines):
    lines.append("boot_delay=0")
    changed = True
if changed:
    if not t.endswith("\n"):
        lines.append("")
    p.write_text("\n".join(lines) + ("\n" if lines and lines[-1] != "" else ""), encoding="utf-8")
    print("CONFIG_UPDATED")
else:
    print("CONFIG_OK")
print("SPLASH:", [l for l in p.read_text().splitlines() if "splash" in l or "boot_delay" in l])
PY

# Plymouth dauerhaft maskieren (Nacht-wlopm unberührt)
systemctl mask plymouth-start.service plymouth-quit.service plymouth-quit-wait.service \
  plymouth-read-write.service plymouth-reboot.service plymouth-halt.service \
  plymouth-poweroff.service plymouth-kexec.service 2>/dev/null || true

# Reste vom One-Shot-Test entfernen
rm -f /boot/firmware/traum-black-boot-test.flag /boot/traum-black-boot-test.flag \
  /boot/firmware/cmdline.txt.bak-traum-black /boot/cmdline.txt.bak-traum-black \
  /boot/firmware/cmdline.txt.bak-traum-oneshot /boot/cmdline.txt.bak-traum-oneshot \
  /tmp/traum-black-boot-restored /tmp/traum-cmdline-restored 2>/dev/null || true
systemctl disable traum-restore-black-boot.service traum-restore-cmdline.service 2>/dev/null || true
rm -f /etc/systemd/system/traum-restore-black-boot.service \
  /etc/systemd/system/traum-restore-cmdline.service 2>/dev/null || true
systemctl daemon-reload

echo PLYMOUTH_START=$(systemctl is-enabled plymouth-start.service 2>&1 || true)
echo DONE
"""


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()
    with sftp.file("/tmp/traum_setup_quiet_boot.sh", "w") as f:
        f.write(REMOTE)
    sftp.chmod("/tmp/traum_setup_quiet_boot.sh", 0o755)
    sftp.close()

    _, o, e = c.exec_command(
        f"echo {PASS} | sudo -S bash /tmp/traum_setup_quiet_boot.sh",
        timeout=60,
    )
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    if err.strip():
        print(err)
    code = o.channel.recv_exit_status()
    if code != 0:
        print("setup failed", code)
        c.close()
        return 1

    print("Reboot…")
    try:
        c.exec_command(f"echo {PASS} | sudo -S reboot", timeout=10)
    except Exception:
        pass
    c.close()

    for i in range(45):
        time.sleep(3)
        try:
            c2 = paramiko.SSHClient()
            c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c2.connect(
                HOST,
                username=USER,
                password=PASS,
                timeout=8,
                allow_agent=False,
                look_for_keys=False,
            )
            _, o2, _ = c2.exec_command(
                "echo UP; "
                "grep -E 'splash|plymouth|loglevel|show_status|logo.nologo' "
                "/boot/firmware/cmdline.txt 2>/dev/null || "
                "grep -E 'splash|plymouth|loglevel|show_status|logo.nologo' /boot/cmdline.txt; "
                "systemctl is-enabled plymouth-start.service 2>&1 || true; "
                "ps -eo cmd | grep -E 'menu.py|labwc' | grep -v grep | head -5",
                timeout=20,
            )
            print(o2.read().decode("utf-8", "replace"))
            c2.close()
            print("Quiet boot permanent. Nacht-wlopm unverändert.")
            return 0
        except Exception:
            print(f"  … offline ({(i + 1) * 3}s)")
    print("Pi noch offline — Config ist gesetzt, bitte Display prüfen.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
