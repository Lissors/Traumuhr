#!/usr/bin/env python3
"""Trigger a 12:00 hour chime on the Pi at configured cv (not full paplay)."""
from __future__ import annotations

import os

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or "192.168.2.159").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )
    # paplay --volume uses Pulse soft-volume 0..65536 (= 0 dB).
    # Map clock cv% through the same pct_to_gain curve as the display app.
    cmd = r"""cd /home/li/Traumuhr_Raspberry && PYTHONPATH=/home/li/Traumuhr_Raspberry python3 - <<'PY'
import shutil, subprocess
from traumuhr import alarm_cfg, chime, sound_events

cfg = alarm_cfg.load()
cmm = int(cfg.get("cmm", 0))
sv = int(cfg.get("sv", 0))
cv = int(cfg.get("cv", 10))
paths = chime.build_chime_paths(12, 0, cmm, sv)
gain = float(alarm_cfg.pct_to_gain(cv))
pa_vol = max(1, min(65536, int(round(65536 * gain))))
print("cv_pct", cv, "gain", round(gain, 6), "paplay_vol", pa_vol, "/65536")
print("mode_cmm", cmm, "files", len(paths))
for p in paths:
    print(" -", p.name)
if not paths:
    raise SystemExit("no chime files")
sound_events.publish_chime(h=12, m=0, cmm=cmm, sv=sv, count=len(paths), vol=gain)
print("published sound_events")
player = shutil.which("paplay")
if not player:
    print("no paplay — phone Live only")
else:
    for p in paths:
        print("play", p.name)
        subprocess.run([player, f"--volume={pa_vol}", str(p)], check=False)
print("done")
PY"""
    print(">>> 12:00 chime @ normal cv")
    _, o, e = c.exec_command(cmd, timeout=180)
    print((o.read() + e.read()).decode("utf-8", "replace"))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
