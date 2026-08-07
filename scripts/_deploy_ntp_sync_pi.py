#!/usr/bin/env python3
"""Deploy: NTP-Kick nach WLAN (timesyncd-Restart mit sudo Helper)."""
from __future__ import annotations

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
    text = (ROOT / "hub/systemtest.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    with sftp.file(f"{REMOTE}/hub/systemtest.py", "w") as f:
        f.write(text)
    print("put hub/systemtest.py")
    helper = (ROOT / "scripts/traumuhr-ntp-sync.sh").read_text(encoding="utf-8").replace(
        "\r\n", "\n"
    )
    with sftp.file("/tmp/traumuhr-ntp-sync.sh", "w") as f:
        f.write(helper)
    # bestehende sudoers-Einträge behalten + NTP-Helper
    sudoers = (
        "li ALL=(ALL) NOPASSWD: /usr/bin/nmcli, /usr/bin/timedatectl, "
        "/usr/local/sbin/traumuhr-portal-nat, /usr/local/sbin/traumuhr-cold-restart, "
        "/usr/local/sbin/traumuhr-ntp-sync, "
        "/usr/sbin/reboot, /sbin/reboot, "
        "/usr/sbin/shutdown, /sbin/shutdown, /usr/sbin/poweroff, /sbin/poweroff\n"
    )
    with sftp.file("/tmp/traumuhr-sudoers", "w") as f:
        f.write(sudoers)
    # timesyncd: kürzerer Retry nach Netzwechsel
    conf = (
        "[Time]\n"
        "ConnectionRetrySec=5\n"
    )
    with sftp.file("/tmp/traumuhr-timesyncd.conf", "w") as f:
        f.write(conf)
    sftp.close()

    install = (
        f"echo {pw} | sudo -S bash -c '"
        "install -m 755 /tmp/traumuhr-ntp-sync.sh /usr/local/sbin/traumuhr-ntp-sync && "
        "install -m 440 /tmp/traumuhr-sudoers /etc/sudoers.d/traumuhr && "
        "visudo -cf /etc/sudoers.d/traumuhr && "
        "install -m 644 /tmp/traumuhr-timesyncd.conf "
        "/etc/systemd/timesyncd.conf.d/traumuhr.conf 2>/dev/null || "
        "(mkdir -p /etc/systemd/timesyncd.conf.d && "
        "install -m 644 /tmp/traumuhr-timesyncd.conf "
        "/etc/systemd/timesyncd.conf.d/traumuhr.conf) && "
        "systemctl restart systemd-timesyncd.service"
        "'"
    )
    _, o, e = c.exec_command(install, timeout=40)
    print(o.read().decode("utf-8", "replace"))
    for ln in e.read().decode("utf-8", "replace").splitlines():
        if "password" in ln.lower() or "passwort" in ln.lower():
            continue
        if ln.strip():
            print("ERR", ln)

    verify = (
        "sudo -n /usr/local/sbin/traumuhr-ntp-sync; echo helper_rc=$?; "
        "timedatectl show -p NTPSynchronized --value; "
        "test -f /etc/systemd/timesyncd.conf.d/traumuhr.conf && echo RETRY_CONF=ok; "
        f"grep -n 'traumuhr-ntp-sync\\|ConnectionRetry\\|Warte auf Internetzeit' "
        f"{REMOTE}/hub/systemtest.py | head -15"
    )
    _, o2, e2 = c.exec_command(verify, timeout=30)
    print(o2.read().decode("utf-8", "replace"))
    for ln in e2.read().decode("utf-8", "replace").splitlines():
        if ln.strip():
            print("ERR2", ln)
    c.close()
    print("OK — NTP-Kick nach WLAN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
