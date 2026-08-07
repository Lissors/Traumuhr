#!/usr/bin/env python3
"""Deploy kind-isolation fix for sound tests; verify alarm→tick does not keep alarm."""
from __future__ import annotations
import os

import json
import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
files = {
    "/tmp/chime.py": ROOT / "traumuhr" / "chime.py",
    "/tmp/tick.py": ROOT / "traumuhr" / "tick.py",
    "/tmp/sounds.html": ROOT / "traumuhr" / "webpages" / "sounds.html",
}

assert "stop_chime()" in (ROOT / "traumuhr" / "chime.py").read_text(encoding="utf-8")
assert "test start" in (ROOT / "traumuhr" / "tick.py").read_text(encoding="utf-8")
assert "Immer erst alles stoppen" in (
    ROOT / "traumuhr" / "webpages" / "sounds.html"
).read_text(encoding="utf-8")


def sh(c: paramiko.SSHClient, cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read() + e.read()).decode("utf-8", "replace").strip()


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username="li", password=PASS, timeout=20, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
for remote, local in files.items():
    with sftp.file(remote, "w") as f:
        f.write(local.read_text(encoding="utf-8").replace("\r\n", "\n"))
sftp.close()
print("put ok")

print(
    sh(
        c,
        f"echo {PASS!r} | sudo -S -p '' bash -lc '"
        "install -m 644 -o li -g li /tmp/chime.py /home/li/Traumuhr_Raspberry/traumuhr/chime.py; "
        "install -m 644 -o li -g li /tmp/tick.py /home/li/Traumuhr_Raspberry/traumuhr/tick.py; "
        "install -m 644 -o li -g li /tmp/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html; "
        "install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html; echo installed'",
    )
)

env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)
# Display muss chime/tick neu laden
print(
    sh(
        c,
        "pkill -f '[-]m traumuhr($| )' || true; "
        "sleep 0.6; "
        "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
        "echo display_relaunch",
    )
)
time.sleep(3.0)
print("display:", sh(c, "pgrep -af '[-]m traumuhr' || echo no_display"))
print("web:", sh(c, env + "systemctl --user is-active traum-web.service"))
print(
    sh(
        c,
        "grep -c 'stop_chime()' /home/li/Traumuhr_Raspberry/traumuhr/chime.py; "
        "grep -c 'Tick: test start' /home/li/Traumuhr_Raspberry/traumuhr/tick.py; "
        "grep -c 'Immer erst alles stoppen' /var/www/traumuhr/sounds.html; "
        "python3 -c \"import ast; "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/chime.py').read()); "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/tick.py').read()); "
        "print('syntax_ok')\"",
    )
)


def status() -> dict:
    raw = sh(
        c,
        "curl -sS -H 'Accept: application/json' http://127.0.0.1:8080/api/audioStatus",
    )
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}


def wait_mode(want: str | None, timeout: float = 5.0) -> dict:
    t0 = time.time()
    last: dict = {}
    while time.time() - t0 < timeout:
        last = status()
        if last.get("test_mode") == want and (want is None or last.get("busy")):
            return last
        if want is None and not last.get("busy") and last.get("test_mode") in (None,):
            return last
        time.sleep(0.4)
    return last


print("=== stop leftover ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)

# Reproduce old bug path: alarm then tick WITHOUT UI stop
print("=== alarm then tick (no explicit stop between) ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'"))
st = wait_mode("alarm")
print("during alarm:", st)
assert st.get("test_mode") == "alarm" and st.get("busy"), st
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
st = wait_mode("tick")
print("after tick start:", st)
assert st.get("test_mode") == "tick" and st.get("busy"), st
# Music channel must not still be "busy" from alarm — tick busy is via test_active.
# audioInfo busy reflects music channel.
ainfo = sh(c, "curl -sS http://127.0.0.1:8080/api/audioInfo")
print("audioInfo:", ainfo)
ainfo_j = json.loads(ainfo)
assert not ainfo_j.get("busy"), ("alarm music still busy after tick start", ainfo_j)
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.0)

for kind, cmd in (
    ("tick", "testTickStart"),
    ("chime", "testChimeStart"),
    ("alarm", "testAlarmStart"),
):
    print(f"=== verify {kind} ===")
    print(sh(c, f"curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd={cmd}'"))
    st = wait_mode(kind)
    print(st)
    assert st.get("test_mode") == kind and st.get("busy"), st
    print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
    st2 = wait_mode(None, timeout=4.0)
    print("after stop:", st2)
    assert not st2.get("busy"), st2
    time.sleep(0.5)

print("ALL_OK")
c.close()
