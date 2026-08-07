#!/usr/bin/env python3
"""Install MPD, myMPD, Raspotify on Pi; upload multimedia configs (local SSH)."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
REPO = Path(__file__).resolve().parents[1]
REMOTE = "/home/li/Traumuhr_Raspberry"


def sh(c: paramiko.SSHClient, cmd: str, timeout: int = 300) -> str:
    print(">>>", cmd[:100], flush=True)
    _, o, e = c.exec_command(cmd, timeout=timeout, get_pty=True)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out[-2000:] if len(out) > 2000 else out, flush=True)
    if err.strip():
        print(err[-500:], flush=True)
    return out + err


def sudo(c: paramiko.SSHClient, cmd: str, timeout: int = 300) -> str:
    """sudo with password via stdin (Pi has no passwordless sudo -n)."""
    b64 = base64.b64encode(cmd.encode("utf-8")).decode("ascii")
    wrapped = (
        f"echo {PASS!r} | sudo -S -p '' bash -c "
        f"'echo {b64} | base64 -d | bash'"
    )
    return sh(c, wrapped, timeout=timeout)


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=20,
        allow_agent=False,
        look_for_keys=False,
    )
    sftp = c.open_sftp()

    def mkdir_p(remote: str) -> None:
        sh(c, f"mkdir -p {remote}")

    mkdir_p(f"{REMOTE}/multimedia/mpd")
    mkdir_p(f"{REMOTE}/multimedia/playlists")
    mkdir_p(f"{REMOTE}/assets/music")
    mkdir_p(f"{REMOTE}/hub/assets")

    uploads = [
        ("hub/menu.py", f"{REMOTE}/hub/menu.py"),
        ("hub/pi_kiosk.sh", f"{REMOTE}/hub/pi_kiosk.sh"),
        ("traumuhr/webpages/index.html", f"{REMOTE}/traumuhr/webpages/index.html"),
        ("multimedia/mpd.conf", f"{REMOTE}/multimedia/mpd.conf"),
        ("multimedia/launch_kiosk.sh", f"{REMOTE}/multimedia/launch_kiosk.sh"),
        ("multimedia/session.py", f"{REMOTE}/multimedia/session.py"),
        ("multimedia/spotify_onevent.sh", f"{REMOTE}/multimedia/spotify_onevent.sh"),
        ("multimedia/README.md", f"{REMOTE}/multimedia/README.md"),
    ]
    for rel, remote in uploads:
        local = REPO / rel.replace("/", os.sep)
        if local.is_file():
            data = local.read_bytes()
            if rel.endswith(".sh") or rel.endswith(".py"):
                data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            with sftp.file(remote, "wb") as f:
                f.write(data)
            if rel.endswith(".sh"):
                sftp.chmod(remote, 0o755)
            print("put", remote, flush=True)

    kiosk = (REPO / "hub" / "pi_kiosk.sh").read_text(encoding="utf-8")
    kiosk = kiosk.replace("\r\n", "\n").replace("\r", "\n")
    with sftp.file(f"{REMOTE}/hub/pi_kiosk.sh", "w") as f:
        f.write(kiosk)
    with sftp.file("/home/li/run_traumuhr.sh", "w") as f:
        f.write(kiosk)
    sftp.chmod(f"{REMOTE}/hub/pi_kiosk.sh", 0o755)
    sftp.chmod("/home/li/run_traumuhr.sh", 0o755)
    sftp.chmod(f"{REMOTE}/multimedia/spotify_onevent.sh", 0o755)
    sftp.chmod(f"{REMOTE}/multimedia/launch_kiosk.sh", 0o755)
    sftp.close()

    sudo(
        c,
        "apt-get update -qq && "
        "DEBIAN_FRONTEND=noninteractive apt-get install -y "
        "mpd mpc curl ca-certificates gpg",
        timeout=600,
    )

    # myMPD: openSUSE OBS (GitHub releases have no .deb assets)
    sudo(
        c,
        r"""
set -e
if ! command -v mympd >/dev/null 2>&1; then
  curl -fsSL https://download.opensuse.org/repositories/home:/jcorporation/Debian_13/Release.key \
    | gpg --dearmor | tee /usr/share/keyrings/mympd.gpg >/dev/null
  for DIST in Debian_13 Debian_12; do
    echo "deb [signed-by=/usr/share/keyrings/mympd.gpg] https://download.opensuse.org/repositories/home:/jcorporation/${DIST}/ ./" \
      > /etc/apt/sources.list.d/mympd.list
    apt-get update -qq && apt-get install -y mympd && break || true
  done
fi
command -v mympd
mympd --version | head -1
""",
        timeout=600,
    )

    sudo(
        c,
        r"""
set -e
systemctl stop mympd || true
# DynamicUser=yes → use mympd-config -s 1 + env names
mympd-config -s 1 MYMPD_HTTP_PORT 8081 MYMPD_SSL false MYMPD_HTTP true 2>&1 || true
for d in /var/lib/mympd/config /var/lib/private/mympd/config; do
  if [ -d "$d" ]; then
    printf '8081' > "$d/http_port"
    printf 'false' > "$d/ssl"
    printf 'true' > "$d/http"
    printf 'true' > "$d/radiobrowser"
    printf 'true' > "$d/webradiodb"
  fi
done
mkdir -p /etc/systemd/system/mympd.service.d
cat > /etc/systemd/system/mympd.service.d/port.conf << 'EOF'
[Service]
Environment=MYMPD_HTTP_PORT=8081
Environment=MYMPD_SSL=false
EOF
systemctl daemon-reload
systemctl enable mympd
systemctl restart mympd
sleep 2
systemctl is-active mympd
curl -sf -o /dev/null http://127.0.0.1:8081 && echo MYMPD_8081_OK || echo MYMPD_8081_FAIL
""",
        timeout=90,
    )

    unit = f"""[Unit]
Description=Traumuhr MPD
After=network.target sound.target

[Service]
Type=simple
ExecStart=/usr/bin/mpd --no-daemon {REMOTE}/multimedia/mpd.conf
Restart=on-failure

[Install]
WantedBy=default.target
"""
    sh(
        c,
        f"""
mkdir -p /home/li/.config/systemd/user
cat > /home/li/.config/systemd/user/traumuhr-mpd.service << 'EOF'
{unit}
EOF
""",
        timeout=20,
    )
    sudo(c, "systemctl stop mpd; systemctl disable mpd; true", timeout=30)
    sh(
        c,
        """
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
systemctl --user daemon-reload
systemctl --user enable traumuhr-mpd.service
systemctl --user restart traumuhr-mpd.service
sleep 1
systemctl --user is-active traumuhr-mpd.service
mpc status || true
""",
        timeout=40,
    )

    sh(
        c,
        f"""
if command -v librespot >/dev/null 2>&1 || systemctl list-unit-files | grep -q raspotify; then
  echo raspotify_present
else
  curl -sL https://dtcooper.github.io/raspotify/install.sh -o /tmp/raspotify-install.sh
  echo {PASS!r} | sudo -S -p '' bash /tmp/raspotify-install.sh || true
fi
""",
        timeout=600,
    )
    sudo(
        c,
        f"""
if [ -f /etc/raspotify/conf ]; then
  sed -i 's/^#\\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' /etc/raspotify/conf || true
  grep -q '^LIBRESPOT_NAME=' /etc/raspotify/conf || echo 'LIBRESPOT_NAME="Traumuhr"' >> /etc/raspotify/conf
  sed -i '/LIBRESPOT_ONEVENT=/d' /etc/raspotify/conf
  echo 'LIBRESPOT_ONEVENT="{REMOTE}/multimedia/spotify_onevent.sh"' >> /etc/raspotify/conf
  chmod +x {REMOTE}/multimedia/spotify_onevent.sh
  systemctl enable raspotify
  systemctl restart raspotify || true
fi
systemctl is-active raspotify || echo raspotify_inactive
""",
        timeout=60,
    )

    sudo(
        c,
        "DEBIAN_FRONTEND=noninteractive apt-get install -y chromium 2>/dev/null || "
        "DEBIAN_FRONTEND=noninteractive apt-get install -y chromium-browser 2>/dev/null || true",
        timeout=600,
    )

    sh(
        c,
        """
export XDG_RUNTIME_DIR=/run/user/1000
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus
systemctl --user restart traumuhr.service
sleep 2
systemctl --user is-active traumuhr.service
pgrep -af menu.py || echo NO_MENU
curl -sf -o /dev/null http://127.0.0.1:8081 && echo MYMPD_HTTP_OK || echo MYMPD_HTTP_FAIL
systemctl --user is-active traumuhr-mpd
systemctl is-active raspotify
mpc status 2>/dev/null | head -5 || true
""",
        timeout=40,
    )
    c.close()
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
