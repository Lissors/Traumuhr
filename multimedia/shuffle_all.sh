#!/bin/bash
# Music-Button: USB-Bibliothek in die Warteschlange, Zufall, Play.
# Fallback: gesamte MPD-DB, falls USB leer/nicht gemountet.
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=${XDG_RUNTIME_DIR}/bus}"

log() { echo "$*"; }

# USB-Automount (falls noch nicht)
if [ -x /usr/local/sbin/traumuhr-usb-music.sh ]; then
  sudo -n /usr/local/sbin/traumuhr-usb-music.sh auto >/dev/null 2>&1 || true
fi

mpc --quiet update >/dev/null 2>&1 || true
# DB-Update abwarten (USB kann groß sein)
for _ in $(seq 1 30); do
  mpc status 2>/dev/null | grep -q 'Updating DB' || break
  sleep 1
done

mpc --quiet clear
mpc --quiet random on
mpc --quiet repeat on
mpc --quiet single off
mpc --quiet consume off

# Bevorzugt USB/
n_usb=$(mpc listall USB 2>/dev/null | wc -l | tr -d ' ')
if [ "${n_usb:-0}" -gt 0 ]; then
  mpc --quiet add USB/ || mpc listall USB | mpc --quiet add
  src="USB"
else
  mpc --quiet add / || mpc listall | mpc --quiet add
  src="all"
fi

n=$(mpc playlist 2>/dev/null | wc -l | tr -d ' ')
if [ "${n:-0}" -gt 0 ]; then
  mpc --quiet play
  log "queue=${n} src=${src} random=on playing"
else
  log "queue=0 src=${src} nothing_to_play"
  exit 1
fi
