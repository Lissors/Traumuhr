#!/bin/bash
# Traumuhr multimedia loudness: single layer via mpc UI%.
#
#   - mpc volume = what the user sets (myMPD slider / Spotify keys)
#   - Pulse = 200% fixed headroom while UI% > 0
#   - UI% = 0 → Pulse 0% + mute (silent)
#   - Do NOT force mpc to 100 (that stuck the UI at 100%)
#
# Optional arg: explicit UI% (Spotify onevent); otherwise read mpc.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export PULSE_SERVER="${PULSE_SERVER:-unix:/run/user/1000/pulse/native}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=/run/user/1000/bus}"

read_mpc_vol() {
  mpc volume 2>/dev/null | sed -n 's/^volume: *\([0-9][0-9]*\).*/\1/p' | head -1
}

if [[ -n "${1:-}" ]]; then
  v="$1"
  [[ "$v" -lt 0 ]] && v=0
  [[ "$v" -gt 100 ]] && v=100
  # Keep mpc in sync so myMPD shows the real level
  cur=$(read_mpc_vol)
  if [[ "${cur:-}" != "$v" ]]; then
    mpc --quiet volume "$v" 2>/dev/null || true
  fi
else
  v=$(read_mpc_vol)
  [[ -z "$v" ]] && exit 0
fi

[[ "$v" -gt 100 ]] && v=100
[[ "$v" -lt 0 ]] && v=0

if [[ "$v" -eq 0 ]]; then
  pactl set-sink-volume @DEFAULT_SINK@ 0% 2>/dev/null || true
  pactl set-sink-mute @DEFAULT_SINK@ 1 2>/dev/null || true
else
  # Max Pulse headroom; loudness changes only via mpc
  pactl set-sink-volume @DEFAULT_SINK@ 200% 2>/dev/null || true
  pactl set-sink-mute @DEFAULT_SINK@ 0 2>/dev/null || true
fi
