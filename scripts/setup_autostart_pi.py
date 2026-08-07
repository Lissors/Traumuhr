#!/usr/bin/env python3
"""Persist Traumuhr kiosk: labwc without desktop chrome, direct clock."""
from __future__ import annotations

import os
import sys
import textwrap

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")
REMOTE = "/home/li/Traumuhr_Raspberry"


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 60) -> str:
    print(">>>", cmd[:120])
    _i, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        sys.stdout.write(out)
    if err:
        sys.stdout.write(err)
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

    kanshi = textwrap.dedent(
        """\
        profile {
          output HDMI-A-1 {
            mode 1024x600@60.044Hz
            transform 90
            scale 1.000000
            position 0,0
          }
        }
        """
    )

    # Faster wait once Wayland is up; still force portrait for flaky EDID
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
            wlr-randr 2>/dev/null | head -25 || true
          fi
        }}
        force_portrait
        sleep 0.4
        force_portrait

        cd "{REMOTE}" || {{ echo cd_fail; exit 1; }}
        if pgrep -fx 'python3 -m traumuhr' >/dev/null; then
          echo kill_stale
          pkill -fx 'python3 -m traumuhr' || true
          sleep 0.5
        fi
        echo exec_traumuhr
        python3 -m traumuhr >> /tmp/traumuhr.log 2>&1
        rc=$?
        echo "traumuhr_exit rc=$rc $(date -Is)"
        exit $rc
        """
    )

    desktop = textwrap.dedent(
        """\
        [Desktop Entry]
        Type=Application
        Name=Traumuhr
        Comment=Traumuhr fullscreen clock + web UI
        Exec=/home/li/run_traumuhr.sh
        X-GNOME-Autostart-enabled=true
        StartupNotify=false
        Terminal=false
        """
    )

    # Hide desktop chrome that otherwise flashes before the clock
    hide_desktop = textwrap.dedent(
        """\
        [Desktop Entry]
        Hidden=true
        NoDisplay=true
        """
    )

    labwc_autostart = textwrap.dedent(
        """\
        #!/bin/bash
        # Minimal kiosk: no panel / no desktop icons — black + Traumuhr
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
        systemctl --user start traumuhr.service
        """
    )

    labwc_rc = textwrap.dedent(
        """\
        <?xml version="1.0"?>
        <openbox_config xmlns="http://openbox.org/3.4/rc">
        \t<touch mapToOutput="HDMI-A-1" mouseEmulation="no"/>
        \t<keyboard>
        \t\t<default />
        \t\t<!-- Debug: Ctrl+Alt+T Terminal -->
        \t\t<keybind key="C-A-t">
        \t\t\t<action name="Execute" command="x-terminal-emulator" />
        \t\t</keybind>
        \t</keyboard>
        </openbox_config>
        """
    )

    labwc_environment = textwrap.dedent(
        """\
        # Traumuhr kiosk session
        XCURSOR_SIZE=0
        """
    )

    sftp = c.open_sftp()
    run(
        c,
        "mkdir -p /home/li/.config/kanshi /home/li/.config/autostart "
        "/home/li/.config/labwc",
    )
    with sftp.file("/home/li/.config/kanshi/config", "w") as f:
        f.write(kanshi)
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(run_sh)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    with sftp.file("/home/li/.config/autostart/traumuhr.desktop", "w") as f:
        f.write(desktop)
    # Suppress stock Pi desktop chrome
    for name in (
        "wf-panel-pi.desktop",
        "pcmanfm-desktop.desktop",
        "pcmanfm.desktop",
        "lxpanel.desktop",
        "pi-desktop.desktop",
    ):
        with sftp.file(f"/home/li/.config/autostart/{name}", "w") as f:
            f.write(hide_desktop)
    with sftp.file("/home/li/.config/labwc/autostart", "w") as f:
        f.write(labwc_autostart)
    sftp.chmod("/home/li/.config/labwc/autostart", 0o755)
    with sftp.file("/home/li/.config/labwc/rc.xml", "w") as f:
        f.write(labwc_rc)
    with sftp.file("/home/li/.config/labwc/environment", "w") as f:
        f.write(labwc_environment)
    sftp.close()

    # Desktop autologin (B4) — not console
    run(
        c,
        f"echo {PASS} | sudo -S raspi-config nonint do_boot_behaviour B4",
        timeout=60,
    )

    # Boot splash off (Pi OS Bookworm: /boot/firmware/config.txt)
    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "CFG=/boot/firmware/config.txt; "
        "test -f \"$CFG\" || CFG=/boot/config.txt; "
        "grep -q \"^disable_splash=\" \"$CFG\" || echo \"disable_splash=1\" >> \"$CFG\"; "
        "grep -q \"^boot_delay=\" \"$CFG\" || echo \"boot_delay=0\" >> \"$CFG\"; "
        "echo CFG=$CFG; grep -E \"disable_splash|boot_delay\" \"$CFG\"'",
        timeout=30,
    )

    # System labwc autostart respawns panel/desktop via lwrespawn — replace it
    system_labwc = textwrap.dedent(
        """\
        # Traumuhr kiosk (ersetzt Stock-Desktop-Autostart)
        # Backup: /etc/xdg/labwc/autostart.stock
        /usr/bin/kanshi &
        """
    )
    sftp = c.open_sftp()
    with sftp.file("/tmp/labwc-autostart-kiosk", "w") as f:
        f.write(system_labwc)
    sftp.close()
    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "mkdir -p /etc/xdg/labwc; "
        "if [ -f /etc/xdg/labwc/autostart ] && [ ! -f /etc/xdg/labwc/autostart.stock ]; then "
        "  cp -a /etc/xdg/labwc/autostart /etc/xdg/labwc/autostart.stock; "
        "fi; "
        "install -m 755 /tmp/labwc-autostart-kiosk /etc/xdg/labwc/autostart; "
        "echo SYSTEM_AUTOSTART:; cat /etc/xdg/labwc/autostart'",
        timeout=30,
    )

    # Stop currently respawning desktop chrome
    run(
        c,
        "pkill -x lwrespawn 2>/dev/null; pkill -x wf-panel-pi 2>/dev/null; "
        "pkill -x pcmanfm 2>/dev/null; pkill -x pcmanfm-pi 2>/dev/null; true; "
        "command -v swaybg >/dev/null && (pkill -x swaybg; swaybg -c '#000000' >/dev/null 2>&1 &) || true; "
        "sleep 0.5; ps -eo comm | grep -E 'wf-panel|pcmanfm|lwrespawn|swaybg|kanshi' | sort -u",
    )

    print("KIOSK_AUTOSTART_OK")
    print("Nach Reboot: schwarzer labwc-Hintergrund -> Traumuhr (ohne Panel/Desktop).")
    print("Zum Testen: sudo reboot")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
