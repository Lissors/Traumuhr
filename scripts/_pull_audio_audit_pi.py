#!/usr/bin/env python3
"""Pull live audio-related sources from Pi for volume audit."""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = "li"
PASSWORD = "piin"
REMOTE_ROOT = "/home/li/Traumuhr_Raspberry"
LOCAL_ROOT = Path(__file__).resolve().parents[1]

PULL_REL = [
    "traumuhr/alarm_cfg.py",
    "traumuhr/chime.py",
    "traumuhr/tick.py",
    "traumuhr/audio.py",
    "traumuhr/browser_audio.py",
    "traumuhr/web.py",
    "traumuhr/app.py",
    "traumuhr/brightness.py",
    "traumuhr/config.py",
    "traumuhr/preview.py",
    "traumuhr/run_web.py",
    "traumuhr/webpages/sounds.html",
    "traumuhr/webpages/volume_tune.html",
    "assets/alarm.json",
    "assets/brightness.json",
    "assets/alarm_test_status.json",
]


def connect() -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        HOST,
        username=USER,
        password=PASSWORD,
        timeout=20,
        allow_agent=False,
        look_for_keys=False,
    )
    return client


def run(client: paramiko.SSHClient, cmd: str) -> str:
    _, stdout, stderr = client.exec_command(cmd, timeout=60)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    return out + (("\n[stderr]\n" + err) if err.strip() else "")


def sftp_get(sftp: paramiko.SFTPClient, remote: str, local: Path) -> bool:
    try:
        sftp.stat(remote)
    except FileNotFoundError:
        return False
    local.parent.mkdir(parents=True, exist_ok=True)
    sftp.get(remote, str(local))
    return True


def _safe_print(text: str) -> None:
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    sys.stdout.buffer.write((text + "\n").encode(enc, errors="replace"))
    sys.stdout.flush()


def main() -> int:
    _safe_print(f"Connecting to {USER}@{HOST} ...")
    client = connect()
    _safe_print("Connected.")

    _safe_print("\n=== REMOTE ROOT ===")
    _safe_print(run(client, f"ls -la {REMOTE_ROOT} | head -40"))

    _safe_print("\n=== TRAUMUHR DIR ===")
    _safe_print(run(client, f"ls -la {REMOTE_ROOT}/traumuhr | head -60"))

    _safe_print("\n=== ASSETS DIR ===")
    _safe_print(run(client, f"ls -la {REMOTE_ROOT}/assets 2>&1 | head -40"))

    _safe_print("\n=== /var/www ===")
    _safe_print(run(client, "ls -la /var/www 2>&1 | head -40; ls -la /var/www/traumuhr 2>&1"))

    _safe_print("\n=== FIND AUDIO-RELATED ===")
    find_cmd = (
        f"find {REMOTE_ROOT} -maxdepth 5 "
        r'\( -name "audio*.py" -o -name "*mute*" -o -name "*volume*" '
        r'-o -name "alarm.json" -o -name "brightness.json" '
        r'-o -name "sounds.html" -o -name "volume_tune.html" '
        r'-o -name "alarm_cfg.py" -o -name "chime.py" -o -name "tick.py" '
        r'-o -name "web.py" -o -name "app.py" -o -name "brightness.py" '
        r'-o -name "config.py" -o -name "preview.py" -o -name "browser_audio.py" \) 2>/dev/null'
    )
    _safe_print(run(client, find_cmd))

    _safe_print("\n=== WWW FIND ===")
    _safe_print(
        run(
            client,
            r'find /var/www -maxdepth 6 \( -name "sounds.html" -o -name "volume_tune.html" '
            r'-o -name "alarm.json" -o -name "audio.py" -o -name "chime.py" '
            r'-o -name "*volume*" \) 2>/dev/null',
        )
    )

    _safe_print("\n=== RUNNING PROCESSES / SERVICES ===")
    _safe_print(
        run(
            client,
            "ps aux | grep -iE 'traum|app.py|web.py|run_web|menu.py|pygame' | grep -v grep || true; "
            "ls -la /var/www/traumuhr 2>&1; "
            "md5sum /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html /var/www/traumuhr/sounds.html 2>&1; "
            "stat -c '%y %n' /home/li/Traumuhr_Raspberry/traumuhr/*.py /home/li/Traumuhr_Raspberry/traumuhr/webpages/sounds.html /home/li/Traumuhr_Raspberry/traumuhr/webpages/volume_tune.html 2>&1 | sort",
        )
    )

    sftp = client.open_sftp()
    pulled = []
    missing = []
    for rel in PULL_REL:
        remote = f"{REMOTE_ROOT}/{rel}"
        local = LOCAL_ROOT / rel
        ok = sftp_get(sftp, remote, local)
        if ok:
            st = sftp.stat(remote)
            print(f"PULLED {rel}  ({st.st_size} bytes) -> {local}")
            pulled.append(rel)
        else:
            print(f"MISSING {rel}")
            missing.append(rel)

    # Also pull any extra audio*.py found
    extra = run(
        client,
        f'find {REMOTE_ROOT}/traumuhr -maxdepth 2 -name "audio*.py" 2>/dev/null',
    ).strip().splitlines()
    for remote in extra:
        remote = remote.strip()
        if not remote:
            continue
        rel = remote[len(REMOTE_ROOT) + 1 :]
        if rel in pulled:
            continue
        local = LOCAL_ROOT / rel
        if sftp_get(sftp, remote, local):
            print(f"PULLED EXTRA {rel}")
            pulled.append(rel)

    # Note www copies if different
    print("\n=== COMPARE /var/www vs repo (md5) ===")
    print(
        run(
            client,
            "for f in sounds.html volume_tune.html; do "
            f"r={REMOTE_ROOT}/traumuhr/webpages/$f; "
            "w=$(find /var/www -name \"$f\" 2>/dev/null | head -1); "
            'echo "FILE $f"; '
            'if [ -f "$r" ]; then md5sum "$r"; else echo "repo missing"; fi; '
            'if [ -n "$w" ] && [ -f "$w" ]; then md5sum "$w"; ls -la "$w"; else echo "www missing"; fi; '
            "done",
        )
    )

    sftp.close()
    client.close()

    print("\n=== SUMMARY ===")
    print(f"pulled={len(pulled)} missing={len(missing)}")
    for m in missing:
        print(f"  missing: {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
