#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host, pi_pass

REMOTE = "/home/li/Traumuhr_Raspberry"
FIX = r"""#!/bin/bash
set -e
systemctl disable --now NetworkManager-wait-online.service 2>/dev/null || true
systemctl mask NetworkManager-wait-online.service 2>/dev/null || true
echo NMWAIT=$(systemctl is-enabled NetworkManager-wait-online.service 2>&1 || true)
"""


def main() -> int:
    print("host", pi_host())
    c = connect()
    sftp = c.open_sftp()
    for rel in ("hub/systemtest.py", "traumuhr/netctl.py"):
        text = (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        with sftp.file(f"{REMOTE}/{rel}", "w") as f:
            f.write(text)
        print("put", rel)
    with sftp.file("/tmp/traum_nmwait.sh", "w") as f:
        f.write(FIX)
    sftp.chmod("/tmp/traum_nmwait.sh", 0o755)
    sftp.close()
    pw = pi_pass()
    _, o, e = c.exec_command(f"echo {pw} | sudo -S bash /tmp/traum_nmwait.sh", timeout=30)
    print(o.read().decode("utf-8", "replace"))
    print(e.read().decode("utf-8", "replace")[-400:])
    _, o2, _ = c.exec_command(
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
        "systemctl --user restart traumuhr.service; sleep 1; "
        "systemctl --user is-active traumuhr.service",
        timeout=25,
    )
    print(o2.read().decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
