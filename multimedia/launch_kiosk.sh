#!/bin/bash
# Exklusiv-Modus: session.py (myMPD-Kiosk + Zurück / 3× Tippen).
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"

REPO="${TRAUMUHR_DIR:-/home/li/Traumuhr_Raspberry}"
MM="${MULTIMEDIA_DIR:-$REPO/multimedia}"
HUB_DIR="${HUB_DIR:-$REPO/hub}"
export MYMPD_URL="${MYMPD_URL:-http://127.0.0.1:8081}"
LOG=/tmp/traum_multimedia.log
exec >>"$LOG" 2>&1
echo "==== $(date -Is) multimedia session ===="

PY="${TRAUMUHR_PYTHON:-/usr/bin/python3}"
if [ -n "${HUB_PYTHON:-}" ] && [ -x "$HUB_PYTHON" ]; then
  PY="$HUB_PYTHON"
elif [ -x "$HUB_DIR/.venv/bin/python3" ]; then
  PY="$HUB_DIR/.venv/bin/python3"
fi
exec "$PY" "$MM/session.py"
