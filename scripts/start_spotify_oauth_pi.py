#!/usr/bin/env python3
"""Start Spotify OAuth on Pi and print authorize URL + open local port forward."""
from __future__ import annotations

import base64
import os
import re
import select
import socket
import sys
import threading
import time

import paramiko

HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PREPARE = r"""
set -e
CONF=/etc/raspotify/conf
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
nohup /usr/bin/librespot \
  --name Traumuhr --device-type speaker --backend pulseaudio --bitrate 160 \
  --cache /var/cache/raspotify --system-cache /var/lib/raspotify \
  --enable-oauth --oauth-port 5588 --disable-discovery -v \
  > /tmp/traum-spotify-oauth.log 2>&1 &
echo $! > /tmp/traum-spotify-oauth.pid
for i in $(seq 1 15); do
  grep -q 'accounts.spotify.com/authorize' /tmp/traum-spotify-oauth.log && break
  sleep 1
done
grep -oE 'https://accounts\.spotify\.com/authorize[^[:space:]]+' /tmp/traum-spotify-oauth.log | tail -1
ss -lntp | grep 5588 || true
"""


def main() -> int:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PASS, timeout=15, allow_agent=False, look_for_keys=False)
    b64 = base64.b64encode(PREPARE.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=90,
        get_pty=True,
    )
    out = o.read().decode("utf-8", "replace")
    print(out, flush=True)
    m = re.search(r"https://accounts\.spotify\.com/authorize\S+", out)
    if not m:
        print("FEHLER: keine OAuth-URL", flush=True)
        c.close()
        return 1
    url = m.group(0)

    transport = c.get_transport()
    assert transport

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", 5588))
    except OSError as e:
        print(f"Port 5588 lokal belegt ({e}). Bitte Prozess beenden und Script neu starten.", flush=True)
        c.close()
        return 1
    sock.listen(8)

    def handler(client: socket.socket) -> None:
        try:
            chan = transport.open_channel(
                "direct-tcpip", ("127.0.0.1", 5588), client.getpeername()
            )
        except Exception as e:
            print("tunnel:", e, flush=True)
            client.close()
            return
        try:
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
        finally:
            chan.close()
            client.close()

    def accept_loop() -> None:
        while True:
            try:
                client, _ = sock.accept()
            except OSError:
                break
            threading.Thread(target=handler, args=(client,), daemon=True).start()

    threading.Thread(target=accept_loop, daemon=True).start()
    print("Tunnel: localhost:5588 -> Pi:5588", flush=True)
    print("\nOAUTH_URL=" + url, flush=True)
    print(
        "\nBitte Link oeffnen, Premium-Login erlauben, dann hier schreiben: fertig\n"
        "(Tunnel bleibt ~4 Min offen)\n",
        flush=True,
    )

    # keep process alive for tunnel; write marker file with URL
    marker = os.path.join(os.environ.get("TEMP", "."), "traum_spotify_oauth_url.txt")
    with open(marker, "w", encoding="utf-8") as f:
        f.write(url + "\n")

    # Wait up to 4 minutes for auth success on Pi
    ok = False
    for i in range(120):
        time.sleep(2)
        _, o2, _ = c.exec_command(
            "grep -qiE 'Authenticated as|Login successful|Country:' /tmp/traum-spotify-oauth.log "
            "&& echo AUTH_OK; tail -3 /tmp/traum-spotify-oauth.log",
            timeout=20,
        )
        txt = o2.read().decode("utf-8", "replace")
        if i % 10 == 0:
            print(f"warte... {i*2}s", flush=True)
        if "AUTH_OK" in txt:
            print(txt, flush=True)
            ok = True
            break

    finish = r"""
set +e
kill "$(cat /tmp/traum-spotify-oauth.pid 2>/dev/null)" 2>/dev/null || true
pkill -x librespot 2>/dev/null || true
sleep 1
systemctl restart raspotify
sleep 2
systemctl is-active raspotify
journalctl -u raspotify -n 15 --no-pager
ls /var/lib/raspotify
"""
    b64f = base64.b64encode(finish.encode()).decode()
    _, o3, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64f} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o3.read().decode("utf-8", "replace"), flush=True)
    try:
        sock.close()
    except Exception:
        pass
    c.close()
    print("AUTH_OK" if ok else "AUTH_TIMEOUT", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
