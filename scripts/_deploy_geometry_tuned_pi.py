#!/usr/bin/env python3
"""Deploy hardcoded tuned geometry; remove display_tune runtime; relaunch."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"
REMOTE = "/home/li/Traumuhr_Raspberry"
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
FILES = [
    "traumuhr/config.py",
    "traumuhr/app.py",
    "traumuhr/web.py",
    "traumuhr/passpartout.py",
    "traumuhr/pendulum.py",
    "traumuhr/video.py",
]

cfg = (ROOT / "traumuhr/config.py").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "DIAL_X, DIAL_Y = -4, 0" in cfg
assert "PEND_X, PEND_Y = -4, DIAL_SIZE" in cfg
assert "PASSEPARTOUT_TOP_D = 588" in cfg
assert "(296, 300)" in cfg
assert "(296, 812)" in cfg
app = (ROOT / "traumuhr/app.py").read_text(encoding="utf-8")
assert "display_tune" not in app
assert "/api/displayTune" not in (ROOT / "traumuhr/web.py").read_text(encoding="utf-8")
assert not (ROOT / "traumuhr/display_tune.py").is_file()
assert not (ROOT / "tools/display_tune_pc.py").is_file()
print("local_ok")

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(
    HOST,
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


with c.open_sftp() as sftp:
    for rel in FILES:
        text = (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        remote_tmp = f"/tmp/{Path(rel).name}"
        with sftp.file(remote_tmp, "w") as f:
            f.write(text)
        print("uploaded", rel)

install_parts = [
    f"install -m 644 -o li -g li /tmp/{Path(rel).name} {REMOTE}/{rel}"
    for rel in FILES
]
install_parts += [
    f"rm -f {REMOTE}/traumuhr/display_tune.py",
    f"rm -f {REMOTE}/assets/display_tune.json",
    f"rm -f {REMOTE}/assets/display_tune.json.tmp",
    f"rm -f {REMOTE}/tools/display_tune_pc.py",
    "echo cleaned_tune",
]
run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc "
    + repr(" ; ".join(install_parts))
)

run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr import config; "
    "print('DIAL_X', config.DIAL_X); "
    "print('PEND_X', config.PEND_X); "
    "print('TOP_D', config.PASSEPARTOUT_TOP_D); "
    "print('BOT_D', config.PASSEPARTOUT_BOT_D); "
    "print('TOP_C', config.PASSEPARTOUT_TOP_C); "
    "print('BOT_C', config.PASSEPARTOUT_BOT_C); "
    "print('VIDEO', config.VIDEO_SIZE); "
    "assert config.DIAL_X == -4 and config.PEND_X == -4; "
    "assert config.PASSEPARTOUT_TOP_D == 588; "
    "assert config.PASSEPARTOUT_BOT_D == 350; "
    "assert config.VIDEO_SIZE == 600; "
    "assert config.PASSEPARTOUT_TOP_C == (296.0, 300.0); "
    "assert config.PASSEPARTOUT_BOT_C[0] == 296.0; "
    "assert config.PEND_PIVOT == (296.0, 300.0); "
    "import importlib.util as u; "
    "assert u.find_spec('traumuhr.display_tune') is None; "
    "src=open('traumuhr/web.py',encoding='utf-8').read(); "
    "assert '/api/displayTune' not in src; "
    "print('remote_ok')\""
)

run("rm -f /run/user/1000/traum-menu-hold")
run("pkill -f '/usr/bin/python3 -m traumuhr' || true")
time.sleep(0.5)
run(
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "chmod 644 /run/user/1000/traum-launch-target; "
    "echo display_relaunch"
)

up = False
for i in range(8):
    time.sleep(1.5)
    out = run("pgrep -af '[-]m traumuhr' || true")
    lines = [
        ln
        for ln in out.splitlines()
        if ("-m traumuhr" in ln or "m traumuhr" in ln)
        and "run_web" not in ln
        and "pgrep" not in ln
        and "bash -c" not in ln
    ]
    if lines:
        print("UP after", i + 1, "polls:", lines[0][:140])
        up = True
        break
if not up:
    run("curl -s -m 3 'http://127.0.0.1:8083/launch?app=traumuhr' || true")
    time.sleep(3)
    run("pgrep -af '[-]m traumuhr' || true")

run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc "
    "'pkill -9 -f run_web.py || true'"
)
time.sleep(0.8)
run(
    "systemctl --user reset-failed traum-web.service; "
    "systemctl --user start traum-web.service; "
    "echo traum_web_restarted"
)
time.sleep(2.0)
run("pgrep -af 'run_web|traum-web' || true")
run(
    "curl -s -m 3 -o /dev/null -w 'web=%{http_code}\\n' "
    "http://127.0.0.1:8080/api/status || true"
)
run(
    "curl -s -m 3 -o /tmp/tune_body -w 'tune=%{http_code}\\n' "
    "http://127.0.0.1:8080/api/displayTune; "
    "cat /tmp/tune_body 2>/dev/null; echo"
)
run(
    "ls -la /home/li/Traumuhr_Raspberry/assets/display_tune.json "
    "/home/li/Traumuhr_Raspberry/traumuhr/display_tune.py 2>&1 || true"
)
run(
    "grep -nE 'DIAL_X|PEND_X|PASSEPARTOUT_TOP_D|PASSEPARTOUT_TOP_C|PASSEPARTOUT_BOT_C' "
    "/home/li/Traumuhr_Raspberry/traumuhr/config.py | head -20"
)
c.close()
print("DONE")
