#!/usr/bin/env python3
"""Deploy sound-test status/stop reliability fix to Pi."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
files = {
    "/tmp/alarm_cfg.py": ROOT / "traumuhr" / "alarm_cfg.py",
    "/tmp/chime.py": ROOT / "traumuhr" / "chime.py",
    "/tmp/tick.py": ROOT / "traumuhr" / "tick.py",
    "/tmp/web.py": ROOT / "traumuhr" / "web.py",
    "/tmp/sounds.html": ROOT / "traumuhr" / "webpages" / "sounds.html",
}

checks = {
    "/tmp/alarm_cfg.py": "publish_test_status",
    "/tmp/chime.py": "testStopAll",
    "/tmp/tick.py": "_channel.stop",
    "/tmp/web.py": "read_test_status",
    "/tmp/sounds.html": "testStopAll",
}
for remote, needle in checks.items():
    t = files[remote].read_text(encoding="utf-8")
    assert needle in t, (remote, needle)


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
        "install -m 644 -o li -g li /tmp/alarm_cfg.py /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
        "install -m 644 -o li -g li /tmp/chime.py /home/li/Traumuhr_Raspberry/traumuhr/chime.py; "
        "install -m 644 -o li -g li /tmp/tick.py /home/li/Traumuhr_Raspberry/traumuhr/tick.py; "
        "install -m 644 -o li -g li /tmp/web.py /home/li/Traumuhr_Raspberry/traumuhr/web.py; "
        "install -m 644 -o li -g li /tmp/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html; "
        "install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html; echo installed'",
    )
)

env = (
    "export XDG_RUNTIME_DIR=/run/user/1000; "
    "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus; "
)
# systemctl restart allein kann alten run_web hängen lassen — hart neu starten
print(
    sh(
        c,
        env
        + "systemctl --user stop traum-web.service; "
        "sleep 0.4; pkill -9 -f '/traumuhr/run_web.py' || true; sleep 0.4; "
        "systemctl --user start traum-web.service; echo web_restarted",
        t=30,
    )
)
time.sleep(2.0)
print("web:", sh(c, env + "systemctl --user is-active traum-web.service"))
print("web_pid:", sh(c, "pgrep -af '/traumuhr/run_web.py' || true"))

# Restart display so chime/tick/alarm_cfg changes load
print(
    sh(
        c,
        "pkill -f '[-]m traumuhr($| )' || true; "
        "sleep 0.5; "
        "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
        "echo display_relaunch",
    )
)
time.sleep(2.5)
print("display:", sh(c, "pgrep -af '[-]m traumuhr' || echo no_display"))

# Verify markers
print(
    sh(
        c,
        "grep -c testStopAll /var/www/traumuhr/sounds.html; "
        "grep -c publish_test_status /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
        "grep -c take_cmds /home/li/Traumuhr_Raspberry/traumuhr/chime.py; "
        "python3 -c \"import ast; "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py').read()); "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/chime.py').read()); "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/tick.py').read()); "
        "ast.parse(open('/home/li/Traumuhr_Raspberry/traumuhr/web.py').read()); "
        "print('syntax_ok')\"",
    )
)

# Functional: start → status true → stop → status false
print("=== chime start/status/stop ===")
print("start:", sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testChimeStart'"))
saw = False
for i in range(8):
    time.sleep(0.5)
    st = sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")
    print(f"  t+{(i+1)*0.5:.1f}s status={st!r}")
    if st.strip() == "true":
        saw = True
        break
print("saw_busy:", saw)
print("stop:", sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)
after = sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")
print("after_stop:", repr(after))

print("=== queue: start+stop same tick ===")
print(
    sh(
        c,
        "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testAlarmStart'; "
        "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'; "
        "echo queued",
    )
)
time.sleep(1.5)
print("status:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))

print("=== tick start/stop ===")
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testTickStart'"))
time.sleep(1.5)
print("tick_busy:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))
print(sh(c, "curl -sS 'http://127.0.0.1:8080/api/alarmCmd?cmd=testStopAll'"))
time.sleep(1.2)
print("tick_after:", repr(sh(c, "curl -sS http://127.0.0.1:8080/api/audioStatus")))

print("DONE")
c.close()
