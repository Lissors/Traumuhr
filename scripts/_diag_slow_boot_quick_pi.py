#!/usr/bin/env python3
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pi_ssh import connect
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
c = connect(timeout=12)
_, o, _ = c.exec_command(
    "uptime; systemd-analyze 2>/dev/null; echo ---; systemd-analyze blame 2>/dev/null | head -15; "
    "echo ---; systemctl is-enabled nmbd.service 2>&1; "
    "nmcli -t -f DEVICE,STATE,CONNECTION device | head -10",
    timeout=30,
)
print(o.read().decode("utf-8", "replace"))
c.close()
