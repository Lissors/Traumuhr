#!/usr/bin/env python3
"""Deploy milder <2% attenuation (alarm_cfg + sounds.html only)."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

sys.path.insert(0, str(ROOT))
from traumuhr.alarm_cfg import pct_to_gain  # noqa: E402

g1, g2 = pct_to_gain(1), pct_to_gain(2)
print(f"local 1%={g1:.6f} 2%={g2:.6f}")
assert abs(g1 - 0.006545) < 1e-4, g1
assert abs(g2 - 0.010965) < 1e-4, g2
ac = (ROOT / "traumuhr/alarm_cfg.py").read_text(encoding="utf-8")
sh = (ROOT / "traumuhr/webpages/sounds.html").read_text(encoding="utf-8")
assert "0.25 + 0.75 * (p / 0.02)" in ac
assert "0.25 + 0.75 * (p / 0.02)" in sh
assert "0.5 + 0.5 * (p / 0.02)" not in ac
assert "0.5 + 0.5 * (p / 0.02)" not in sh
print("local_ok")

FILES = [
    ("traumuhr/alarm_cfg.py", "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py"),
    ("traumuhr/webpages/sounds.html", "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html"),
]

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect((os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(),
    username="li",
    password=PASS,
    timeout=20,
    allow_agent=False,
    look_for_keys=False,
)


def put(remote: str, local: Path) -> None:
    text = local.read_text(encoding="utf-8").replace("\r\n", "\n")
    with c.open_sftp() as sftp:
        with sftp.file("/tmp/" + Path(remote).name, "w") as f:
            f.write(text)


def run(cmd: str, t: int = 30) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    print(out)
    return out


for rel, remote in FILES:
    put(remote, ROOT / rel)
    print("put", rel)

run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc "
    "'install -m 644 -o li -g li /tmp/alarm_cfg.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
    "install -m 644 -o li -g li /tmp/sounds.html "
    "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html; "
    "install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html; "
    "echo installed'"
)

run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "assert abs(pct_to_gain(1)-0.006545)<1e-4; "
    "assert abs(pct_to_gain(2)-0.010965)<1e-4; "
    "assert '0.25 + 0.75' in open('traumuhr/alarm_cfg.py',encoding='utf-8').read(); "
    "print('curve_ok')\""
)

run("pkill -9 -f traumuhr/run_web.py; echo web_killed")
time.sleep(0.5)
run(
    "nohup env PYTHONPATH=/home/li/Traumuhr_Raspberry "
    "/usr/bin/python3 /home/li/Traumuhr_Raspberry/traumuhr/run_web.py "
    ">/tmp/traum-web.log 2>&1 & echo web_started"
)
time.sleep(1)
run(
    "pkill -f '/usr/bin/python3 -m traumuhr' || true; "
    "printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; "
    "echo display_relaunch"
)
time.sleep(2)
run("pgrep -af 'python3.*(traumuhr|run_web)' || true")
run(
    "grep -n '0.25 + 0.75' "
    "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py "
    "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html "
    "/var/www/traumuhr/sounds.html"
)
print("DONE")
c.close()
