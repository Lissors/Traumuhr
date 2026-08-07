#!/usr/bin/env python3
"""Nur sichere Aufräum-Kandidaten auf dem Pi — kein Runtime-Code/Assets."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pi_ssh import connect, pi_host, pi_pass

REMOTE = "/home/li/Traumuhr_Raspberry"

DEBUG_SCRIPTS = [
    "_dbg_alarm_audio.sh",
    "_diag_crash.py",
    "_measure_display_2clients_15.py",
    "_measure_display_fps2.py",
    "_measure_display_fps.py",
    "_measure_display_idle.py",
    "_measure_preview_fps.py",
    "_measure_when_viewer.py",
    "_probe_audio_profiles.sh",
    "_probe_no_signal.sh",
    "_probe_test_audio.py",
    "_set_alarm_2302.py",
    "_set_alarm_in_1min.py",
    "_set_alarm_in_2min.py",
    "_step1_soft_black.py",
    "_step2_wlopm_off.py",
    "_step3_panel_on.py",
    "test_backlight_mute_pi.sh",
    "_test_black_then_wlopm.sh",
    "_test_cec_blank.sh",
    "_test_ddc_standby.sh",
    "_traum-volume-apply.sh",
    "_traum-volume-sync.sh",
    "_warm_browser_audio.py",
]


def _run(c, cmd: str, timeout: int = 60) -> tuple[str, str, int]:
    _, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    code = o.channel.recv_exit_status()
    return out, err, code


def main() -> int:
    print("host", pi_host())
    pw = pi_pass()
    c = connect(timeout=25)

    out, _, _ = _run(c, "df -B1 / | awk 'NR==2{print $4}'")
    before = int((out or "0").strip() or "0")
    print("free_before_b", before)

    # 1) apt cache (sudo)
    print("--- apt clean ---")
    out, err, code = _run(
        c,
        f"echo {pw} | sudo -S apt-get clean && "
        f"echo {pw} | sudo -S bash -c 'rm -f /var/cache/apt/archives/*.deb'",
        timeout=120,
    )
    print(out.strip())
    for ln in err.splitlines():
        if "password" in ln.lower() or "passwort" in ln.lower():
            continue
        if ln.strip():
            print("apt:", ln)
    print("apt_rc", code)

    # 2) user caches / temp / stray
    steps = [
        ("huggingface", "rm -rf /home/li/.cache/huggingface"),
        ("pip", "rm -rf /home/li/.cache/pip"),
        (
            "tmp_logs",
            "rm -f /tmp/traum_hub.log /tmp/traum-usb-music.log "
            "/tmp/kanshi.log /tmp/mpd-traumuhr.log",
        ),
        (
            "xsession",
            "rm -f /home/li/.xsession-errors /home/li/.xsession-errors.old",
        ),
        (
            "home_json",
            "rm -f /home/li/navbar_icons.json /home/li/navbar_icons_ok.json "
            "/home/li/webui_settings.json",
        ),
        (
            "docs",
            f"rm -f {REMOTE}/PFLICHTENHEFT.md {REMOTE}/README.md "
            f"{REMOTE}/multimedia/README.md",
        ),
        ("font", f"rm -f {REMOTE}/hub/assets/fonts/AlexBrush-Regular.ttf"),
        (
            "pycache",
            f"rm -rf {REMOTE}/hub/__pycache__ {REMOTE}/traumuhr/__pycache__",
        ),
    ]
    for name, cmd in steps:
        out, err, code = _run(c, cmd)
        print(f"{name}_rc", code)
        if err.strip():
            print(name, err.strip()[:200])

    # 3) debug scripts
    print("--- debug scripts ---")
    rm_list = " ".join(f"{REMOTE}/scripts/{n}" for n in DEBUG_SCRIPTS)
    out, err, code = _run(c, f"rm -f {rm_list}")
    print("scripts_rc", code)
    out, _, _ = _run(c, f"ls -la {REMOTE}/scripts")
    print(out)

    out, _, _ = _run(c, "df -B1 / | awk 'NR==2{print $4}'")
    after = int((out or "0").strip() or "0")
    freed = after - before
    print(f"free_after_b={after}")
    print(f"freed_mb={freed // (1024 * 1024)}")
    out, _, _ = _run(c, "df -h / | tail -1")
    print(out.strip())

    # quick verify leftovers gone
    out, _, _ = _run(
        c,
        "du -sh /home/li/.cache/huggingface /home/li/.cache/pip "
        "/var/cache/apt/archives 2>&1; "
        f"ls {REMOTE}/scripts/_*.py {REMOTE}/scripts/_*.sh 2>&1 | head; "
        "test ! -f /home/li/navbar_icons.json && echo stray_json=gone; "
        f"test ! -f {REMOTE}/hub/assets/fonts/AlexBrush-Regular.ttf && echo alex=gone",
    )
    print(out)
    c.close()
    print("CLEANUP_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
