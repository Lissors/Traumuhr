#!/usr/bin/env python3
"""Login Raspotify via Spotify OAuth so Connect device appears in the app.

Without account login, many Spotify phone apps never list zeroconf-only devices.
This starts headless OAuth on the Pi, forwards port 5588 to the PC, and prints
the authorize URL. After you finish login in the browser, credentials are cached
and raspotify is restarted as "Traumuhr".
"""
from __future__ import annotations

import base64
import os
import re
import subprocess
import sys
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PREPARE = r"""
set -e
CONF=/etc/raspotify/conf

# Must NOT disable credential cache — otherwise login never sticks
sed -i 's/^LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/#LIBRESPOT_DISABLE_CREDENTIAL_CACHE=/' "$CONF" || true
sed -i 's/^LIBRESPOT_DISABLE_DISCOVERY=/#LIBRESPOT_DISABLE_DISCOVERY=/' "$CONF" || true
sed -i 's/^#\?LIBRESPOT_NAME=.*/LIBRESPOT_NAME="Traumuhr"/' "$CONF"
sed -i 's/^#\?LIBRESPOT_DEVICE_TYPE=.*/LIBRESPOT_DEVICE_TYPE=speaker/' "$CONF"
sed -i 's/^#\?LIBRESPOT_ZEROCONF_BACKEND=.*/LIBRESPOT_ZEROCONF_BACKEND=avahi/' "$CONF"
sed -i 's/^#\?LIBRESPOT_BACKEND=.*/LIBRESPOT_BACKEND=pulseaudio/' "$CONF"
sed -i 's/^LIBRESPOT_QUIET=/#LIBRESPOT_QUIET=/' "$CONF" || true

install -d -m 755 /var/lib/raspotify /var/cache/raspotify
cat > /var/lib/raspotify/onevent.sh << 'EOF'
#!/bin/bash
case "${PLAYER_EVENT:-}" in
  playing|started|session_connected)
    runuser -u li -- env XDG_RUNTIME_DIR=/run/user/1000 \
      DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
      mpc --quiet pause 2>/dev/null || true
    ;;
esac
EOF
chmod 755 /var/lib/raspotify/onevent.sh
sed -i '/LIBRESPOT_ONEVENT=/d' "$CONF"
echo 'LIBRESPOT_ONEVENT="/var/lib/raspotify/onevent.sh"' >> "$CONF"

mkdir -p /etc/systemd/system/raspotify.service.d
cat > /etc/systemd/system/raspotify.service.d/pulse.conf << 'EOF'
[Service]
Environment=XDG_RUNTIME_DIR=/run/user/1000
Environment=PULSE_SERVER=unix:/run/user/1000/pulse/native
EOF
if [ -S /run/user/1000/pulse/native ]; then
  chmod 755 /run/user/1000 /run/user/1000/pulse 2>/dev/null || true
  chmod 777 /run/user/1000/pulse/native 2>/dev/null || true
fi

systemctl daemon-reload
systemctl stop raspotify
pkill -x librespot 2>/dev/null || true
sleep 1
rm -f /tmp/traum-spotify-oauth.log /tmp/traum-spotify-oauth.pid

# OAuth with local redirect server on Pi:5588 (forwarded to PC)
nohup /usr/bin/librespot \
  --name Traumuhr \
  --device-type speaker \
  --backend pulseaudio \
  --bitrate 160 \
  --cache /var/cache/raspotify \
  --system-cache /var/lib/raspotify \
  --enable-oauth \
  --oauth-port 5588 \
  --disable-discovery \
  -v \
  > /tmp/traum-spotify-oauth.log 2>&1 &
echo $! > /tmp/traum-spotify-oauth.pid
for i in 1 2 3 4 5 6 7 8 9 10; do
  if grep -q 'accounts.spotify.com/authorize' /tmp/traum-spotify-oauth.log 2>/dev/null; then
    break
  fi
  sleep 1
done
echo '=== oauth log ==='
cat /tmp/traum-spotify-oauth.log
echo '=== URL ==='
grep -oE 'https://accounts\.spotify\.com/authorize[^[:space:]]+' /tmp/traum-spotify-oauth.log | tail -1
ss -lntp | grep 5588 || echo 'WARN: oauth port 5588 not listening'
"""


def ssh_sudo(c: paramiko.SSHClient, script: str, timeout: int = 90) -> str:
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=timeout,
        get_pty=True,
    )
    return o.read().decode("utf-8", "replace")


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    out = ssh_sudo(c, PREPARE)
    print(out, flush=True)

    m = re.search(r"https://accounts\.spotify\.com/authorize\S+", out)
    url = m.group(0) if m else ""

    # Local port forward PC:5588 -> Pi:5588 so browser redirect works
    tunnel = None
    try:
        tunnel = subprocess.Popen(
            [
                "ssh",
                "-N",
                "-L",
                "5588:127.0.0.1:5588",
                "-o",
                "StrictHostKeyChecking=no",
                "-o",
                "UserKnownHostsFile=NUL",
                f"{USER}@{HOST}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # ssh may ask password — use plink/paramiko forward instead
    except Exception:
        tunnel = None

    # Paramiko local forward (more reliable than passwordless ssh)
    transport = c.get_transport()
    assert transport is not None

    class Forward:
        def __init__(self):
            self.server = None

        def start(self):
            import select
            import socket
            import threading

            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", 5588))
            sock.listen(5)
            self.server = sock
            print("Port-Forward aktiv: localhost:5588 -> Pi:5588", flush=True)

            def handler(client):
                try:
                    chan = transport.open_channel(
                        "direct-tcpip",
                        ("127.0.0.1", 5588),
                        client.getpeername(),
                    )
                except Exception as e:
                    print("forward open failed", e, flush=True)
                    client.close()
                    return
                while True:
                    r, _, _ = select.select([client, chan], [], [], 1.0)
                    if client in r:
                        data = client.recv(65535)
                        if not data:
                            break
                        chan.send(data)
                    if chan in r:
                        data = chan.recv(65535)
                        if not data:
                            break
                        client.send(data)
                chan.close()
                client.close()

            def accept_loop():
                while True:
                    try:
                        client, _addr = sock.accept()
                    except OSError:
                        break
                    threading.Thread(target=handler, args=(client,), daemon=True).start()

            threading.Thread(target=accept_loop, daemon=True).start()

        def stop(self):
            if self.server:
                try:
                    self.server.close()
                except Exception:
                    pass

    fwd = Forward()
    try:
        fwd.start()
    except OSError as e:
        print(f"Port 5588 belegt ({e}) — ggf. alten Tunnel beenden.", flush=True)

    if not url:
        print("Keine OAuth-URL — Abbruch.", flush=True)
        c.close()
        return 1

    print(
        "\n========================================\n"
        "SPOTIFY LOGIN (Premium noetig)\n"
        "========================================\n"
        "1) Diesen Link JETZT im Browser oeffnen:\n\n"
        f"{url}\n\n"
        "2) Mit Premium-Account einloggen und erlauben.\n"
        "3) Warten bis die Seite 'OK' / Erfolg zeigt.\n"
        "========================================\n"
        "Ich warte hier max. 3 Minuten auf erfolgreichen Login...\n",
        flush=True,
    )

    # Wait for credentials file / success in log
    ok = False
    for i in range(90):
        time.sleep(2)
        check = ssh_sudo(
            c,
            r"""
if grep -qiE 'Authenticated as|Login successful|Country:|using AUTHENTICATION' /tmp/traum-spotify-oauth.log 2>/dev/null; then
  echo AUTH_OK
fi
ls -la /var/lib/raspotify 2>/dev/null | head
tail -5 /tmp/traum-spotify-oauth.log 2>/dev/null
""",
            timeout=30,
        )
        if i % 5 == 0:
            print(f"... warte ({i*2}s)", flush=True)
        if "AUTH_OK" in check:
            print(check, flush=True)
            ok = True
            break

    # stop oauth librespot, start raspotify
    finish = r"""
set +e
if [ -f /tmp/traum-spotify-oauth.pid ]; then
  kill "$(cat /tmp/traum-spotify-oauth.pid)" 2>/dev/null || true
fi
pkill -x librespot 2>/dev/null || true
sleep 1
systemctl restart raspotify
sleep 2
systemctl is-active raspotify
journalctl -u raspotify -n 20 --no-pager
ls -la /var/lib/raspotify
avahi-browse -r _spotify-connect._tcp -t 2>&1 | grep -A3 Traumuhr | head -20
"""
    print(ssh_sudo(c, finish, timeout=60), flush=True)
    fwd.stop()
    if tunnel and tunnel.poll() is None:
        tunnel.terminate()
    c.close()

    if ok:
        print(
            "\nLogin OK. In Spotify-App: Geraete-Liste oeffnen — **Traumuhr** sollte erscheinen.\n"
            "App ggf. komplett schliessen und neu oeffnen. Gleiches WLAN, Premium-Account.\n",
            flush=True,
        )
        return 0

    print(
        "\nLogin nicht automatisch erkannt.\n"
        "Falls du im Browser schon erlaubt hast: Spotify-App neu starten und Traumuhr suchen.\n"
        "Sonst Script nochmal starten und den Link erneut oeffnen.\n",
        flush=True,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
