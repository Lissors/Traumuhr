#!/usr/bin/env python3
"""One-shot black/quiet boot test (no Plymouth, no status text), then restore."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST, USER, PASS = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), os.environ.get("TRAUMUHR_PI_USER", "li"), os.environ.get("TRAUMUHR_PI_PASS", "")

REMOTE_SH = r"""
set -euo pipefail

CFG=/boot/firmware/cmdline.txt
test -f "$CFG" || CFG=/boot/cmdline.txt
BAK=/boot/firmware/cmdline.txt.bak-traum-black
FLAG=/boot/firmware/traum-black-boot-test.flag
test -d /boot/firmware || {
  BAK=/boot/cmdline.txt.bak-traum-black
  FLAG=/boot/traum-black-boot-test.flag
}

if [ -f "$FLAG" ] || [ -f /etc/systemd/system/traum-restore-black-boot.service ]; then
  echo ALREADY_PENDING
  cat "$CFG"
  exit 0
fi

cp -a "$CFG" "$BAK"
touch "$FLAG"

# Quiet black boot: no splash/Plymouth text, hide systemd status on console
python3 - <<'PY'
from pathlib import Path
for cand in ("/boot/firmware/cmdline.txt", "/boot/cmdline.txt"):
    p = Path(cand)
    if p.is_file():
        break
else:
    raise SystemExit("no cmdline")

drop = {
    "splash",
    "quiet",
    "logo.nologo",
    "vt.global_cursor_default=0",
    "systemd.show_status=false",
    "plymouth.enable=0",
}
parts = []
for x in p.read_text().strip().split():
    if x in drop or x.startswith("loglevel="):
        continue
    parts.append(x)
# keep serial console, drop tty1 so less on the panel
parts = [x for x in parts if x != "console=tty1"]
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
p.write_text(" ".join(parts) + "\n")
print("NEW:", p.read_text().strip())
PY

# Mask plymouth units for this boot path; restore service undoes it
systemctl mask plymouth-start.service plymouth-quit.service plymouth-quit-wait.service \
  plymouth-read-write.service plymouth-reboot.service plymouth-halt.service \
  plymouth-poweroff.service plymouth-kexec.service 2>/dev/null || true

cat > /etc/systemd/system/traum-restore-black-boot.service <<EOF
[Unit]
Description=Traumuhr: restore cmdline/Plymouth after one-shot black boot test
After=multi-user.target
ConditionPathExists=$FLAG

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'set -e; \
  cp -a "$BAK" "$CFG"; \
  rm -f "$BAK" "$FLAG"; \
  systemctl unmask plymouth-start.service plymouth-quit.service plymouth-quit-wait.service \
    plymouth-read-write.service plymouth-reboot.service plymouth-halt.service \
    plymouth-poweroff.service plymouth-kexec.service 2>/dev/null || true; \
  systemctl disable traum-restore-black-boot.service; \
  rm -f /etc/systemd/system/traum-restore-black-boot.service; \
  systemctl daemon-reload; \
  echo RESTORED > /tmp/traum-black-boot-restored'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable traum-restore-black-boot.service
echo BAK_OK
echo CURRENT_CMDLINE:
cat "$CFG"
echo MASKED_PLYMOUTH
systemctl is-enabled plymouth-start.service 2>&1 || true
echo REBOOTING
sync
reboot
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
    with sftp.file("/tmp/traum_black_boot_oneshot.sh", "w") as f:
        f.write(REMOTE_SH)
    sftp.chmod("/tmp/traum_black_boot_oneshot.sh", 0o755)
    sftp.close()

    _, stdout, stderr = c.exec_command(
        f"echo {PASS} | sudo -S bash /tmp/traum_black_boot_oneshot.sh",
        timeout=25,
    )
    try:
        print(stdout.read().decode("utf-8", "replace"))
        err = stderr.read().decode("utf-8", "replace")
        if err.strip():
            print(err)
    except Exception as e:
        print("channel closed (likely reboot):", e)
    c.close()

    print("Warte auf Pi… bitte Display beobachten (sollte eher schwarz sein).")
    ok = False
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
            _, o, _ = c2.exec_command(
                "echo UP; "
                "test -f /tmp/traum-black-boot-restored && cat /tmp/traum-black-boot-restored || echo RESTORE_PENDING; "
                "echo CMDLINE:; cat /boot/firmware/cmdline.txt 2>/dev/null || cat /boot/cmdline.txt; "
                "systemctl is-enabled plymouth-start.service 2>&1 || true; "
                "ps -eo cmd | grep -E 'menu.py|labwc' | grep -v grep | head -5",
                timeout=20,
            )
            print(o.read().decode("utf-8", "replace"))
            c2.close()
            ok = True
            break
        except Exception:
            print(f"  … offline ({(i + 1) * 3}s)")
    if not ok:
        print("Pi nach Timeout noch offline.")
        return 1
    print("Einmal-Test vorbei; cmdline/Plymouth sollten wiederhergestellt sein.")
    print("Feedback: war der Boot schwarz/ruhig, oder wieder Text/Welcome?")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
