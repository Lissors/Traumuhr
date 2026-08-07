#!/usr/bin/env python3
"""Force portrait + restore kanshi / run_traumuhr on the Pi."""
from __future__ import annotations

import os
import sys
import textwrap
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "")


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 30) -> str:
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
        HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False
    )

    kanshi = textwrap.dedent(
        """\
        profile traumuhr_portrait {
        \toutput HDMI-A-1 {
        \t\tmode 1024x600@60.043999Hz
        \t\ttransform 90
        \t\tscale 1.000000
        \t\tposition 0,0
        \t}
        }
        """
    )

    run_sh = textwrap.dedent(
        """\
        #!/bin/bash
        # Traumuhr kiosk launcher (autostart)
        export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
        export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
        export SDL_VIDEODRIVER=wayland

        for i in $(seq 1 60); do
          if [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
            break
          fi
          sleep 0.5
        done

        if command -v wlr-randr >/dev/null 2>&1; then
          wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || true
        fi
        if command -v kanshi >/dev/null 2>&1; then
          pgrep -x kanshi >/dev/null || kanshi >/tmp/kanshi.log 2>&1 &
          sleep 0.3
          wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || true
        fi

        cd /home/li/Traumuhr_Raspberry || exit 1
        if pgrep -fx 'python3 -m traumuhr' >/dev/null; then
          exit 0
        fi
        exec python3 -m traumuhr >> /tmp/traumuhr.log 2>&1
        """
    )

    autostart = textwrap.dedent(
        """\
        # Portrait + Traumuhr
        kanshi >/tmp/kanshi.log 2>&1 &
        sleep 0.5
        /home/li/run_traumuhr.sh &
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

    labwc_rc = textwrap.dedent(
        """\
        <?xml version="1.0"?>
        <openbox_config xmlns="http://openbox.org/3.4/rc">
        \t<touch mapToOutput="HDMI-A-1" mouseEmulation="no"/>
        </openbox_config>
        """
    )

    run(c, "mkdir -p /home/li/.config/kanshi /home/li/.config/autostart /home/li/.config/labwc")
    sftp = c.open_sftp()
    with sftp.file("/home/li/.config/kanshi/config", "w") as f:
        f.write(kanshi)
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(run_sh)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    with sftp.file("/home/li/.config/labwc/autostart", "w") as f:
        f.write(autostart)
    with sftp.file("/home/li/.config/autostart/traumuhr.desktop", "w") as f:
        f.write(desktop)
    with sftp.file("/home/li/.config/labwc/rc.xml", "w") as f:
        f.write(labwc_rc)
    sftp.close()

    env = "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0"
    run(c, f"{env}; wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90")
    run(c, f"{env}; pgrep -x kanshi >/dev/null || (kanshi >/tmp/kanshi.log 2>&1 & sleep 0.5)")
    run(c, f"{env}; wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90")
    run(c, "pkill -f 'python3 -m traumuhr' || true")
    run(c, "pkill -f run_traumuhr.sh || true")
    run(c, "fuser -k 8080/tcp 2>/dev/null || true")
    time.sleep(1)
    run(c, "nohup bash /home/li/run_traumuhr.sh >/tmp/traumuhr_nohup.out 2>&1 & echo PID:$!")
    time.sleep(2)
    run(c, f"{env}; wlr-randr | grep -E 'Transform|current|Enabled'")
    run(
        c,
        "pgrep -af 'python3 -m traumuhr' || (echo FAIL; tail -30 /tmp/traumuhr.log)",
    )
    print("PORTRAIT_OK")
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
