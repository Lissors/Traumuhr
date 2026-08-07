#!/usr/bin/env python3
"""Verify sound test→stop reliability on Pi (assumes code already deployed)."""
from __future__ import annotations
import os

import sys
import time

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS = "piin"
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False)


def sh(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


def wait_busy(expect: bool, timeout: float = 5.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = sh("curl -sS http://127.0.0.1:8080/api/audioStatus").strip()
        if (st == "true") is expect:
            return True
        time.sleep(0.25)
    return False


# ensure clean
sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'")
time.sleep(1.0)
assert sh("curl -sS http://127.0.0.1:8080/api/audioStatus").strip() == "false"

print("1) chime start→busy→stop→idle")
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'") == "OK"
assert wait_busy(True), "chime never busy"
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'") == "OK"
assert wait_busy(False), "chime still busy after stop"
print("   OK")

print("2) alarm start→busy→stop→idle")
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'") == "OK"
assert wait_busy(True), "alarm never busy"
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'") == "OK"
assert wait_busy(False), "alarm still busy after stop"
print("   OK")

print("3) tick start→busy→stop→idle")
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'") == "OK"
assert wait_busy(True), "tick never busy"
assert sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'") == "OK"
assert wait_busy(False), "tick still busy after stop"
print("   OK")

print("4) rapid start then stop (queue)")
print(sh("curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'; "
         "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.5)
st = sh("curl -sS http://127.0.0.1:8080/api/audioStatus").strip()
print("   status", st)
assert st == "false", "ghost busy after rapid stop"
print("   OK")

print("5) sounds.html markers")
html = sh("curl -sS http://127.0.0.1:8080/sounds")
assert "testStopAll" in html
assert html.count("testStopAll") >= 3
print("   OK count", html.count("testStopAll"))

print("ALL_OK")
c.close()
