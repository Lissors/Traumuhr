#!/usr/bin/env python3
"""One-shot: quieter boot (no Plymouth splash) for next reboot only, then restore cmdline."""
from __future__ import annotations
import os

import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = "li"
PASS = "piin"

REMOTE_SH = r"""
set -e
CFG=/boot/firmware/cmdline.txt
test -f "$CFG" || CFG=/boot/cmdline.txt
BAK=/boot/firmware/cmdline.txt.bak-traum-oneshot
test -d /boot/firmware || BAK=/boot/cmdline.txt.bak-traum-oneshot

if [ -f /etc/systemd/system/traum-restore-cmdline.service ]; then
  echo ALREADY_PENDING
  cat "$CFG"
  exit 0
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
line = p.read_text().strip()
parts = [x for x in line.split() if x != "splash" and not x.startswith("loglevel=")]
if "logo.nologo" not in parts:
    parts.append("logo.nologo")
if "loglevel=3" not in parts:
    parts.append("loglevel=3")
if "quiet" not in parts:
    parts.insert(0, "quiet")
p.write_text(" ".join(parts) + "\n")
print("NEW:", p.read_text().strip())
PY

cat > /etc/systemd/system/traum-restore-cmdline.service <<EOF
[Unit]
Description=Traumuhr: restore cmdline after one-shot quiet boot test
After=multi-user.target
ConditionPathExists=$BAK

[Service]
Type=oneshot
ExecStart=/bin/bash -c 'cp -a "$BAK" "$CFG" && rm -f "$BAK" && systemctl disable traum-restore-cmdline.service && rm -f /etc/systemd/system/traum-restore-cmdline.service && systemctl daemon-reload && echo RESTORED > /tmp/traum-cmdline-restored'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable traum-restore-cmdline.service
echo BAK_OK
echo CURRENT_CMDLINE:
cat "$CFG"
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
    with sftp.file("/tmp/traum_oneshot_quiet_boot.sh", "w") as f:
        f.write(REMOTE_SH)
    sftp.chmod("/tmp/traum_oneshot_quiet_boot.sh", 0o755)
    sftp.close()

    _, stdout, stderr = c.exec_command(
        f"echo {PASS} | sudo -S bash /tmp/traum_oneshot_quiet_boot.sh",
        timeout=25,
    )
    # reboot may kill the channel
    try:
        out = stdout.read().decode("utf-8", "replace")
        err = stderr.read().decode("utf-8", "replace")
        print(out)
        if err.strip():
            print(err)
    except Exception as e:
        print("channel closed (likely reboot):", e)
    c.close()

    print("Warte auf Pi…")
    ok = False
    for i in range(40):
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
                "test -f /tmp/traum-cmdline-restored && cat /tmp/traum-cmdline-restored || echo RESTORE_PENDING; "
                "echo CMDLINE_NOW:; cat /boot/firmware/cmdline.txt 2>/dev/null || cat /boot/cmdline.txt; "
                "systemctl is-enabled traum-restore-cmdline.service 2>/dev/null || echo restore_unit_gone",
                timeout=15,
            )
            print(o.read().decode("utf-8", "replace"))
            c2.close()
            ok = True
            break
        except Exception:
            print(f"  … noch offline ({(i+1)*3}s)")
    if not ok:
        print("Pi nach Timeout noch nicht erreichbar — bitte Display beobachten.")
        return 1
    print(
        "Einmal-Test aktiv gewesen: splash war fuer diesen Boot aus. "
        "cmdline sollte wiederhergestellt sein (naechster Boot wieder wie zuvor)."
    )
    print("Bitte am Display sagen: war der pinke Text-Screen weg / besser?")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
