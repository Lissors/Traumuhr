#!/usr/bin/env python3
"""Read-only volume diagnostics on Pi."""
from __future__ import annotations
import os

import sys

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = "piin"


def main() -> None:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username="li",
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    def run(cmd: str, t: int = 25) -> str:
        _, o, e = c.exec_command(cmd, timeout=t)
        return (o.read() + e.read()).decode("utf-8", "replace")

    cmds = [
        ("alarm.json", "cat /home/li/Traumuhr_Raspberry/assets/alarm.json"),
        (
            "alarm_vol",
            "ls -la /home/li/Traumuhr_Raspberry/assets/alarm_vol.json 2>&1; "
            "cat /home/li/Traumuhr_Raspberry/assets/alarm_vol.json 2>&1",
        ),
        (
            "assets jsons",
            "ls -la /home/li/Traumuhr_Raspberry/assets/*.json 2>&1",
        ),
        (
            "brightness cfg",
            "find /home/li/Traumuhr_Raspberry -name '*bright*' -type f 2>/dev/null | head; "
            "cat /home/li/Traumuhr_Raspberry/assets/brightness.json 2>&1; "
            "cat /home/li/.config/traumuhr/brightness.json 2>&1",
        ),
        (
            "wpctl",
            "wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>&1; "
            "wpctl status 2>&1 | sed -n '/Audio/,/Video/p' | head -40",
        ),
        (
            "API getAlarm",
            "curl -s --max-time 3 http://127.0.0.1:8080/api/getAlarm 2>&1",
        ),
        (
            "deployed volume helpers",
            "grep -n 'chime_volume_pct\\|tick_volume_pct\\|set_volume\\|play_queue\\|av\\|cv\\|tv' "
            "/home/li/Traumuhr_Raspberry/traumuhr/alarm_cfg.py | head -40; "
            "echo ---; "
            "grep -n 'volume\\|vol_pct\\|apply_live\\|set_volume\\|av\\|cv' "
            "/home/li/Traumuhr_Raspberry/traumuhr/chime.py | head -40; "
            "echo ---; "
            "grep -n 'set_volume\\|vol_pct\\|tick_volume\\|td' "
            "/home/li/Traumuhr_Raspberry/traumuhr/tick.py | head -30; "
            "echo ---; "
            "grep -n 'set_volume\\|music.set_volume\|_volume' "
            "/home/li/Traumuhr_Raspberry/traumuhr/audio.py | head -20",
        ),
        (
            "recent logs",
            "ls -lt /tmp/traum*.log /tmp/*traum* 2>/dev/null | head -20; "
            "journalctl --user -n 300 --no-pager 2>/dev/null | "
            "grep -iE 'Audio|Chime|Alarm:|Tick:|Sink|volume|wpctl' | tail -50; "
            "for f in /tmp/traum-web.log /tmp/traumuhr.log /tmp/hub.log; do "
            "  if [ -f \"$f\" ]; then echo ==== \"$f\" ====; "
            "  grep -iE 'Audio|Chime|Alarm:|Tick:|Sink|volume' \"$f\" | tail -30; fi; "
            "done",
        ),
        (
            "sound files peak (quiet probe)",
            "python3 - <<'PY'\n"
            "import wave, struct, math, pathlib\n"
            "root = pathlib.Path('/home/li/Traumuhr_Raspberry/assets/sounds')\n"
            "cands = []\n"
            "for p in [\n"
            "  root/'clock'/'einfach',\n"
            "  root/'clock'/'westminster',\n"
            "  root/'tick',\n"
            "  root/'alarmsounds',\n"
            "]:\n"
            "  if p.is_dir():\n"
            "    cands += sorted(p.glob('*.wav'))[:4]\n"
            "for p in cands:\n"
            "  try:\n"
            "    with wave.open(str(p),'rb') as w:\n"
            "      nch, sw, rate, nframes = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()\n"
            "      raw = w.readframes(min(nframes, rate*3))\n"
            "    if sw != 2:\n"
            "      print(f'{p.relative_to(root)} ch={nch} rate={rate} sw={sw} (skip peak)'); continue\n"
            "    n = len(raw)//2\n"
            "    samples = struct.unpack('<'+'h'*n, raw[:n*2])\n"
            "    if nch>1:\n"
            "      mono=[(samples[i]+samples[i+1])/2 for i in range(0,len(samples)-1,nch)]\n"
            "    else:\n"
            "      mono=list(samples)\n"
            "    peak=max(abs(x) for x in mono) if mono else 0\n"
            "    rms=math.sqrt(sum(x*x for x in mono)/len(mono)) if mono else 0\n"
            "    print(f'{p.relative_to(root)} peak={peak/32768:.3f} rms={rms/32768:.3f} rate={rate} ch={nch}')\n"
            "  except Exception as e:\n"
            "    print(p, e)\n"
            "PY",
        ),
    ]

    for title, cmd in cmds:
        print(f"\n===== {title} =====")
        print(run(cmd).rstrip() or "(empty)")

    c.close()
    print("\nDONE")


if __name__ == "__main__":
    main()
