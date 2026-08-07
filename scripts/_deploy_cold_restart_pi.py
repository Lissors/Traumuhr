#!/usr/bin/env python3
"""Deploy: hard cold-restart (SysRq / reboot -ff) statt graceful reboot."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host, pi_pass

REMOTE = "/home/li/Traumuhr_Raspberry"


def main() -> int:
    print("host", pi_host())
    pw = pi_pass()
    c = connect(timeout=20)
    sftp = c.open_sftp()
    for rel in ("traumuhr/netctl.py", "hub/wifi_web.py", "hub/webpages/wlan.html"):
        text = (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(f"{REMOTE}/{rel}", "w") as f:
            f.write(text)
        print("put", rel)
    helper = (ROOT / "scripts/traumuhr-cold-restart.sh").read_text(encoding="utf-8").replace(
        "\r\n", "\n"
    )
    with sftp.file("/tmp/traumuhr-cold-restart.sh", "w") as f:
        f.write(helper)
    sudoers = (
        "li ALL=(ALL) NOPASSWD: /usr/bin/nmcli, /usr/bin/timedatectl, "
        "/usr/local/sbin/traumuhr-portal-nat, /usr/local/sbin/traumuhr-cold-restart, "
        "/usr/local/sbin/traumuhr-ntp-sync, "
        "/usr/sbin/reboot, /sbin/reboot, "
        "/usr/sbin/shutdown, /sbin/shutdown, /usr/sbin/poweroff, /sbin/poweroff\n"
    )
    with sftp.file("/tmp/traumuhr-sudoers", "w") as f:
        f.write(sudoers)
    sftp.close()

    # Install helper + sudoers; wifi service neu laden (kein Reboot hier)
    install = (
        f"echo {pw} | sudo -S bash -c '"
        "install -m 755 /tmp/traumuhr-cold-restart.sh /usr/local/sbin/traumuhr-cold-restart && "
        "install -m 440 /tmp/traumuhr-sudoers /etc/sudoers.d/traumuhr && "
        "visudo -cf /etc/sudoers.d/traumuhr"
        "'"
    )
    _, o, e = c.exec_command(install, timeout=30)
    print(o.read().decode("utf-8", "replace"))
    err = e.read().decode("utf-8", "replace")
    # sudo password prompt noise ok
    for ln in err.splitlines():
        if "password" in ln.lower() or "passwort" in ln.lower():
            continue
        if ln.strip():
            print("ERR", ln)

    cmd = (
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traum-hub-wifi.service; "
        "sleep 0.8; "
        "systemctl --user is-active traum-hub-wifi.service; "
        "test -x /usr/local/sbin/traumuhr-cold-restart && echo HELPER=ok; "
        "sudo -n /usr/bin/true 2>/dev/null; "
        "sudo -n test -x /usr/local/sbin/traumuhr-cold-restart && echo SUDO_HELPER=ok; "
        f"grep -n 'cold-restart\\|reboot.*-ff\\|schedule_restart' {REMOTE}/traumuhr/netctl.py | head -20"
    )
    _, o2, e2 = c.exec_command(cmd, timeout=30)
    print(o2.read().decode("utf-8", "replace"))
    err2 = e2.read().decode("utf-8", "replace")
    for ln in err2.splitlines():
        if ln.strip():
            print("ERR2", ln)
    c.close()
    print("OK — Speichern = hard cold restart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
