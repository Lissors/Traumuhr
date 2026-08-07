#!/bin/bash
# Pi-Autostart: Portrait + Auswahlmenü (Traumuhr | Multimedia | WLAN).
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
export SDL_VIDEODRIVER=wayland
export TK_SILENCE_DEPRECATION=1
# Unsichtbarer Cursor (Touch-Kiosk)
export XCURSOR_THEME=traum-invisible
export XCURSOR_SIZE=32

REPO="${TRAUMUHR_DIR:-/home/li/Traumuhr_Raspberry}"
TRAUMUHR_DIR="$REPO"
MULTIMEDIA_DIR="${MULTIMEDIA_DIR:-$REPO/multimedia}"
HUB_DIR="${HUB_DIR:-$REPO/hub}"
export TRAUMUHR_DIR MULTIMEDIA_DIR
export MYMPD_URL="${MYMPD_URL:-http://127.0.0.1:8081}"
export HUB_FULLSCREEN=1
export HUB_CHILD_FULLSCREEN=1

LOG=/tmp/traum_hub.log
exec >>"$LOG" 2>&1
echo "==== $(date -Is) hub start pid=$$ ===="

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

force_portrait() {
  if command -v kanshi >/dev/null 2>&1; then
    pkill -x kanshi 2>/dev/null || true
    sleep 0.15
    kanshi >/tmp/kanshi.log 2>&1 &
    sleep 0.35
  fi
  if command -v wlr-randr >/dev/null 2>&1; then
    wlr-randr --output HDMI-A-1 --on || true
    wlr-randr --output HDMI-A-1 --custom-mode 1024x600@60.044 || true
    wlr-randr --output HDMI-A-1 --mode 1024x600 --transform 90 || \
      wlr-randr --output HDMI-A-1 --mode 1024x600@60.043999Hz --transform 90 || \
      wlr-randr --output HDMI-A-1 --transform 90 || true
  fi
}
force_portrait
sleep 0.4
force_portrait

pkill -fx 'python3 -m traumuhr' 2>/dev/null || true
pkill -f '[-]m traumuhr($| )' 2>/dev/null || true
pkill -f 'launch_kiosk.sh' 2>/dev/null || true
pkill -f 'chromium.*8081' 2>/dev/null || true
# Nur ein Hub-Menü (sonst doppelte Child-Starts → doppelter Sekundentick)
pkill -f 'hub/menu.py' 2>/dev/null || true
mpc --quiet stop 2>/dev/null || true
sleep 0.3

cd "$HUB_DIR" || { echo "cd_fail $HUB_DIR"; exit 1; }

# Hub-Python: hub/.venv (system-site-packages) oder System-Python
if [ -n "${HUB_PYTHON:-}" ] && [ -x "$HUB_PYTHON" ]; then
  PY="$HUB_PYTHON"
elif [ -x "$HUB_DIR/.venv/bin/python3" ]; then
  PY="$HUB_DIR/.venv/bin/python3"
elif [ -x /usr/bin/python3 ]; then
  PY=/usr/bin/python3
else
  echo "kein Python für Hub (hub/.venv oder /usr/bin/python3)"
  exit 1
fi

export TRAUMUHR_PYTHON="${TRAUMUHR_PYTHON:-/usr/bin/python3}"
export PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}"

# WLAN-Setup immer erreichbar (auch ohne Traumuhr-App)
if ! pgrep -f 'hub/wifi_web.py' >/dev/null 2>&1; then
  echo "start hub-wifi :8085"
  nohup "$PY" "$HUB_DIR/wifi_web.py" >>"$LOG" 2>&1 &
  sleep 0.4
fi

# Traumuhr-Web/API immer an (:8080) — Dateien-Upload auch ohne Display-App
if ! pgrep -f 'traumuhr/run_web.py' >/dev/null 2>&1; then
  echo "start traum-web :8080"
  # falls alte Display-App den Port hält: nicht doppelstarten
  if ! ss -lptn 2>/dev/null | grep -q ':8080'; then
    nohup env PYTHONPATH="$REPO" "${TRAUMUHR_PYTHON}" "$REPO/traumuhr/run_web.py" >>"$LOG" 2>&1 &
    sleep 0.5
  fi
fi

# Künstlerisches Intro + Systemtest vor dem Hub (Boot / Service-Start)
if [ -f "$HUB_DIR/intro.py" ]; then
  echo "exec_intro $PY $HUB_DIR/intro.py"
  "$PY" "$HUB_DIR/intro.py" --fullscreen >>"$LOG" 2>&1 || echo "intro_fail=$?"
fi
SYS_RC=0
if [ -f "$HUB_DIR/systemtest.py" ]; then
  echo "exec_systemtest $PY $HUB_DIR/systemtest.py"
  "$PY" "$HUB_DIR/systemtest.py" --fullscreen >>"$LOG" 2>&1
  SYS_RC=$?
  echo "systemtest_rc=$SYS_RC"
fi

# 20 = Uhr direkt starten (AP-Setup: manuelle Zeit / ohne Heimnetz)
if [ "$SYS_RC" = "20" ]; then
  echo "exec_traumuhr after systemtest"
  exec env PYTHONPATH="$REPO" "${TRAUMUHR_PYTHON}" -m traumuhr --fullscreen
fi

echo "exec_menu $PY $HUB_DIR/menu.py"
exec "$PY" "$HUB_DIR/menu.py" --fullscreen
