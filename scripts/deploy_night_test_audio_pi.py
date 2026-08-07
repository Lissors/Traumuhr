#!/usr/bin/env python3
"""Deploy night sound-test bypass (panel mute must not block tests)."""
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
        with sftp.file(remote, "w") as f:
            f.write(text)


def run(cmd: str, t: int = 40) -> str:
    _, o, e = c.exec_command(cmd, timeout=t)
    out = (o.read() + e.read()).decode("utf-8", "replace").strip()
    if out:
        print(out)
    return out


for name in ("brightness.py", "chime.py", "tick.py"):
    text = (ROOT / "traumuhr" / name).read_text(encoding="utf-8")
    assert "_sound_test_active" in text or name != "brightness.py"
    assert "_wake_audio_for_test" in text or name != "chime.py"
    assert "Test-Wake" in text or name == "brightness.py"
    put(f"/tmp/{name}", ROOT / "traumuhr" / name)
    print(f"put {name}")

run(
    f"echo {PASS!r} | sudo -S -p '' bash -lc '"
    f"install -m 644 -o li -g li /tmp/brightness.py {REMOTE}/traumuhr/brightness.py; "
    f"install -m 644 -o li -g li /tmp/chime.py {REMOTE}/traumuhr/chime.py; "
    f"install -m 644 -o li -g li /tmp/tick.py {REMOTE}/traumuhr/tick.py; "
    "echo installed'"
)

# Display-App neu (pygame/mixer/panel-Logik); Web nur falls nötig
run("pkill -f '[-]m traumuhr($| )' || true; printf 'traumuhr\\n' > /run/user/1000/traum-launch-target; echo display_relaunch")
time.sleep(4)
run("ps aux | grep -E '[-]m traumuhr|run_web' | grep -v grep")
run(
    f"grep -n '_sound_test_active\\|_wake_audio_for_test\\|Test-Wake' "
    f"{REMOTE}/traumuhr/brightness.py {REMOTE}/traumuhr/chime.py {REMOTE}/traumuhr/tick.py"
)
print("DONE")
c.close()
