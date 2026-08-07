#!/usr/bin/env python3
"""Deploy sample-level gain (beat SDL 1/128 mute) to Pi."""
from __future__ import annotations
import os

import sys
import time
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
PASS = "piin"

FILES = [
    ("traumuhr/alarm_cfg.py", "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py"),
    ("traumuhr/audio.py", "/home/li/Traumuhr_Raspberry/traumuhr/audio.py"),
    ("traumuhr/tick.py", "/home/li/Traumuhr_Raspberry/traumuhr/tick.py"),
    ("traumuhr/webpages/sounds.html", "/home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html"),
]

ac = (ROOT / "traumuhr/alarm_cfg.py").read_text(encoding="utf-8")
assert "def make_scaled_sound" in ac
assert "g *= p / 0.02" in ac
assert "0.25 + 0.75" not in ac
au = (ROOT / "traumuhr/audio.py").read_text(encoding="utf-8")
assert "sample-gain" in au and "_materialize_gain" in au and "_try_scaled_sound" in au
tk = (ROOT / "traumuhr/tick.py").read_text(encoding="utf-8")
assert "make_scaled_sound" in tk
sh = (ROOT / "traumuhr/webpages/sounds.html").read_text(encoding="utf-8")
assert "g *= (p / 0.02)" in sh
assert "0.25 + 0.75" not in sh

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

install = [
    f"install -m 644 -o li -g li /tmp/{Path(remote).name} {remote}"
    for _, remote in FILES
]
install.append("install -m 644 /tmp/sounds.html /var/www/traumuhr/sounds.html")
install.append("echo installed")
run(f"echo {PASS!r} | sudo -S -p '' bash -lc '{'; '.join(install)}'")

run(
    "cd /home/li/Traumuhr_Raspberry && PYTHONPATH=. python3 -c "
    "\"from traumuhr.alarm_cfg import pct_to_gain, make_scaled_sound; "
    "g1,g2=pct_to_gain(1),pct_to_gain(2); "
    "assert 0.004<g1<0.008 and g1<g2; "
    "print([(p,round(pct_to_gain(p),6)) for p in (1,2,40,50,100)]); "
    "import pygame; pygame.mixer.init(frequency=48000,size=-16,channels=2,buffer=512); "
    "import numpy as np; import pygame.sndarray as sn; "
    "a=np.zeros((100,2),dtype=np.int16); a[:,0]=10000; "
    "s=sn.make_sound(a); sc=make_scaled_sound(s,0.005); "
    "assert sc is not None; "
    "arr=sn.array(sc); assert abs(int(arr[0,0])-50)<=1; "
    "print('sample_scale_ok', int(arr[0,0])); "
    "pygame.mixer.quit()\""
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
    "grep -c make_scaled_sound /home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py; "
    "grep -c sample-gain /home/li/Traumuhr_Raspberry/traumuhr/audio.py; "
    "grep -c make_scaled_sound /home/li/Traumuhr_Raspberry/traumuhr/tick.py"
)
print("DONE")
c.close()
