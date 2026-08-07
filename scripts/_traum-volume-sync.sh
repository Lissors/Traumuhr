#!/bin/bash
# Watch MPD mixer changes (myMPD slider / mpc) → keep Pulse at 200% (or mute at 0).
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"
/usr/local/bin/traum-volume-apply.sh
while mpc idle mixer >/dev/null 2>&1; do
  /usr/local/bin/traum-volume-apply.sh
done
