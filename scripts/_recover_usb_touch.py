#!/usr/bin/env python3
"""USB-Touch wiederbeleben nach fehlgeschlagenem Backlight-Test.

iPistBit 7″: Touch oft als USB HID 0484:5750 (intern manchmal MPI7003 genannt).
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

pass_file = Path("/tmp/.sudopass")
password = pass_file.read_text(encoding="utf-8").strip() if pass_file.is_file() else ""
if pass_file.is_file():
    pass_file.unlink()


def sudo(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["sudo", "-S", *cmd],
        input=(password + "\n") if password else None,
        text=True,
        capture_output=True,
        check=False,
    )


print("=== before ===")
subprocess.run(["lsusb"], check=False)

# Alle USB-Controller rescan / authorize
for p in Path("/sys/bus/usb/devices").glob("usb*"):
    auth = p / "authorized"
    if auth.is_file():
        print("reauth", p)
        sudo(["sh", "-c", f"echo 0 > {auth}; sleep 0.3; echo 1 > {auth}"])

time.sleep(1.5)
print("=== udevadm trigger ===")
sudo(["udevadm", "trigger"])
sudo(["udevadm", "settle"])
time.sleep(1)

print("=== after reauth ===")
subprocess.run(["lsusb"], check=False)
subprocess.run(["bash", "-c", "ls -la /dev/hidraw* 2>&1 | head"], check=False)

if b"0484:5750" not in subprocess.check_output(["lsusb"]):
    print("Still missing — USB bind cycle on root hubs")
    for hub in ("usb1", "usb2", "usb3", "usb4"):
        base = Path(f"/sys/bus/usb/devices/{hub}")
        if not base.is_dir():
            continue
        print("cycle", hub)
        sudo(["sh", "-c", f"echo 0 > {base}/authorized; sleep 0.5; echo 1 > {base}/authorized"])
    time.sleep(2)
    subprocess.run(["lsusb"], check=False)
    subprocess.run(["bash", "-c", "ls -la /dev/hidraw* 2>&1 | head"], check=False)

ok = b"0484:5750" in subprocess.check_output(["lsusb"])
print("MPI7003_OK" if ok else "MPI7003_MISSING_NEED_REBOOT")
sys.exit(0 if ok else 1)
