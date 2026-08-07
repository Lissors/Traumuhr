#!/usr/bin/env python3
"""Dauerbetrieb: App-Restart, Journal/Log-Limits, optional Hardware-Watchdog."""
from __future__ import annotations

import os
import sys
import textwrap

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 90) -> str:
    print(">>>", cmd[:130])
    _i, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    # Windows-Konsole (cp1252) verträgt nicht alle UTF-8-Zeichen aus systemd
    def _safe(s: str) -> str:
        return s.encode("cp1252", errors="replace").decode("cp1252", errors="replace")

    if out:
        sys.stdout.write(_safe(out))
    if err:
        sys.stdout.write(_safe(err))
    return out + err


def main() -> int:
    if not PASS:
        print("Set TRAUMUHR_PI_PASS", file=sys.stderr)
        return 2

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    # Launcher: Wayland warten, Portrait, App; Exit-Code weitergeben (systemd restart)
    run_sh = textwrap.dedent(
        f"""\
        #!/bin/bash
        # Traumuhr kiosk launcher — portrait even when EDID lost 1024x600
        export XDG_RUNTIME_DIR="${{XDG_RUNTIME_DIR:-/run/user/1000}}"
        export WAYLAND_DISPLAY="${{WAYLAND_DISPLAY:-wayland-0}}"
        export SDL_VIDEODRIVER=wayland
        LOG=/tmp/traumuhr_boot.log
        exec >>"$LOG" 2>&1
        echo "==== $(date -Is) start pid=$$ ===="

        for i in $(seq 1 90); do
          if [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
            echo "wayland ok: $WAYLAND_DISPLAY"
            break
          fi
          if [ -S "$XDG_RUNTIME_DIR/wayland-1" ]; then
            export WAYLAND_DISPLAY=wayland-1
            echo "wayland-1 ok"
            break
          fi
          sleep 0.3
        done

        sleep 0.4

        force_portrait() {{
          if command -v kanshi >/dev/null 2>&1; then
            pkill -x kanshi 2>/dev/null || true
            sleep 0.15
            kanshi >/tmp/kanshi.log 2>&1 &
            sleep 0.35
          fi
          if command -v wlr-randr >/dev/null 2>&1; then
            wlr-randr --output HDMI-A-1 --on || true
            wlr-randr --output HDMI-A-1 --custom-mode 1024x600@60.044 || true
            wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || \\
              wlr-randr --output HDMI-A-1 --mode 1024x600@60.043999Hz --transform 90 || \\
              wlr-randr --output HDMI-A-1 --transform 90 || true
          fi
        }}
        force_portrait
        sleep 0.4
        force_portrait

        cd "{REMOTE}" || {{ echo cd_fail; exit 1; }}
        # nur eigene Instanz ersetzen (systemd restart)
        if pgrep -fx 'python3 -m traumuhr' >/dev/null; then
          echo kill_stale
          pkill -fx 'python3 -m traumuhr' || true
          sleep 0.5
        fi
        echo exec_traumuhr
        # kein exec: Exit-Code an systemd durchreichen
        python3 -m traumuhr >> /tmp/traumuhr.log 2>&1
        rc=$?
        echo "traumuhr_exit rc=$rc $(date -Is)"
        exit $rc
        """
    )

    user_service = textwrap.dedent(
        """\
        [Unit]
        Description=Traumuhr clock (kiosk)
        After=graphical-session.target
        PartOf=graphical-session.target

        [Service]
        Type=simple
        Environment=XDG_RUNTIME_DIR=/run/user/1000
        Environment=WAYLAND_DISPLAY=wayland-0
        Environment=SDL_VIDEODRIVER=wayland
        ExecStart=/home/li/run_traumuhr.sh
        Restart=always
        RestartSec=3
        # Soft-Crash: nicht endlos stampeden
        StartLimitIntervalSec=120
        StartLimitBurst=20

        [Install]
        WantedBy=graphical-session.target
        """
    )

    labwc_autostart = textwrap.dedent(
        """\
        #!/bin/bash
        # Minimal kiosk + systemd-Restart fuer Traumuhr
        pkill -x wf-panel-pi 2>/dev/null || true
        pkill -x pcmanfm 2>/dev/null || true
        pkill -x pcmanfm-pi 2>/dev/null || true
        pkill -x lxpanel 2>/dev/null || true
        pkill -x lwrespawn 2>/dev/null || true

        if command -v swaybg >/dev/null 2>&1; then
          pkill -x swaybg 2>/dev/null || true
          swaybg -c '#000000' >/dev/null 2>&1 &
        fi

        kanshi >/tmp/kanshi.log 2>&1 &
        sleep 0.5
        # Ein Einstieg: systemd restartet die App bei Absturz
        systemctl --user start traumuhr.service
        """
    )

    # Desktop-Autostart nicht parallel starten (nur Service)
    desktop = textwrap.dedent(
        """\
        [Desktop Entry]
        Type=Application
        Name=Traumuhr
        Hidden=true
        X-GNOME-Autostart-enabled=false
        """
    )

    journal_dropin = textwrap.dedent(
        """\
        [Journal]
        SystemMaxUse=80M
        RuntimeMaxUse=40M
        MaxFileSec=7day
        """
    )

    watchdog_conf = textwrap.dedent(
        """\
        [Manager]
        # Kernel-Watchdog: reboot if system hard-hangs
        RuntimeWatchdogSec=20s
        RebootWatchdogSec=2min
        """
    )

    logrotate = textwrap.dedent(
        """\
        /tmp/traumuhr.log /tmp/traumuhr_boot.log /tmp/kanshi.log {
            su li li
            size 5M
            rotate 3
            missingok
            notifempty
            copytruncate
            compress
        }
        """
    )

    sftp = c.open_sftp()
    run(
        c,
        "mkdir -p /home/li/.config/systemd/user /home/li/.config/labwc "
        "/home/li/.config/autostart",
    )
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(run_sh)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    with sftp.file("/home/li/.config/systemd/user/traumuhr.service", "w") as f:
        f.write(user_service)
    with sftp.file("/home/li/.config/labwc/autostart", "w") as f:
        f.write(labwc_autostart)
    sftp.chmod("/home/li/.config/labwc/autostart", 0o755)
    with sftp.file("/home/li/.config/autostart/traumuhr.desktop", "w") as f:
        f.write(desktop)
    with sftp.file("/tmp/traumuhr-journal.conf", "w") as f:
        f.write(journal_dropin)
    with sftp.file("/tmp/traumuhr-logrotate", "w") as f:
        f.write(logrotate)
    with sftp.file("/tmp/traumuhr-watchdog.conf", "w") as f:
        f.write(watchdog_conf)
    sftp.close()

    # User service aktiv
    run(
        c,
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "systemctl --user daemon-reload; "
        "systemctl --user enable traumuhr.service; "
        "systemctl --user restart traumuhr.service; "
        "sleep 2; systemctl --user is-active traumuhr.service; "
        "systemctl --user show traumuhr.service -p Restart -p ActiveState --no-pager",
        timeout=60,
    )

    # Journal-Limits
    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "mkdir -p /etc/systemd/journald.conf.d; "
        "install -m 644 /tmp/traumuhr-journal.conf "
        "/etc/systemd/journald.conf.d/traumuhr.conf; "
        "systemctl restart systemd-journald'",
        timeout=40,
    )

    # logrotate
    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "apt-get install -y logrotate >/dev/null; "
        "install -m 644 /tmp/traumuhr-logrotate /etc/logrotate.d/traumuhr; "
        "logrotate -d /etc/logrotate.d/traumuhr 2>&1 | tail -20'",
        timeout=120,
    )

    # KEIN RuntimeWatchdog — auf diesem Pi loeste RuntimeWatchdogSec=20s
    # Reboot-Loops (~30-60s) aus. App-Restart reicht fuer Dauerbetrieb.
    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "systemctl disable --now watchdog 2>/dev/null || true; "
        "systemctl mask watchdog.service 2>/dev/null || true; "
        "rm -f /etc/systemd/system.conf.d/watchdog.conf; "
        "mkdir -p /etc/systemd/system.conf.d; "
        "printf \"[Manager]\\nRuntimeWatchdogSec=off\\nRebootWatchdogSec=off\\n\" "
        "> /etc/systemd/system.conf.d/watchdog-off.conf; "
        "systemctl daemon-reexec; "
        "systemctl show -p RuntimeWatchdogUSec -p RebootWatchdogUSec --no-pager'",
        timeout=60,
    )

    run(
        c,
        "export XDG_RUNTIME_DIR=/run/user/1000; "
        "pgrep -af 'python3 -m traumuhr' | head -3; "
        "ls -la /etc/logrotate.d/traumuhr /etc/systemd/journald.conf.d/traumuhr.conf "
        "/etc/systemd/system.conf.d/watchdog.conf; "
        "vcgencmd measure_temp 2>/dev/null || true",
    )

    print("DAUERBETRIEB_OK")
    print("- App: systemd --user traumuhr.service Restart=always")
    print("- Journal: max ~80M persistent / 40M runtime")
    print("- logrotate: /tmp/traumuhr*.log, kanshi.log (su li)")
    print("- Watchdog: AUS (RuntimeWatchdog loeste Reboot-Loops aus)")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
