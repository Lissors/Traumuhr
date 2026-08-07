#!/usr/bin/env python3
"""Immer-an: Handy steuert Hub — Traumuhr / Multimedia / Menü."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HOST = "127.0.0.1"
PORT = int(os.environ.get("HUB_LAUNCHER_PORT", "8083"))
TRAUMUHR_WEB_PORT = int(os.environ.get("TRAUMUHR_WEB_PORT", "8080"))
TARGET_FLAG = Path(
    os.environ.get(
        "TRAUM_LAUNCH_TARGET",
        "/run/user/1000/traum-launch-target",
    )
)
# Nach „Menü“: ensure-app vom sterbenden Tab darf nicht sofort neu starten
MENU_HOLD = Path(
    os.environ.get("TRAUM_MENU_HOLD", "/run/user/1000/traum-menu-hold")
)
MENU_HOLD_S = float(os.environ.get("TRAUM_MENU_HOLD_S", "25"))

APPS = frozenset({"traumuhr", "multimedia", "menu"})


def set_menu_hold() -> None:
    MENU_HOLD.parent.mkdir(parents=True, exist_ok=True)
    MENU_HOLD.write_text(f"{time.time():.3f}\n", encoding="utf-8")


def clear_menu_hold() -> None:
    try:
        MENU_HOLD.unlink(missing_ok=True)
    except TypeError:
        try:
            if MENU_HOLD.is_file():
                MENU_HOLD.unlink()
        except OSError:
            pass
    except OSError:
        pass


def menu_hold_active() -> bool:
    try:
        if not MENU_HOLD.is_file():
            return False
        t = float(MENU_HOLD.read_text(encoding="utf-8").strip())
        return (time.time() - t) < MENU_HOLD_S
    except Exception:
        return False


def _pgrep_af(pattern: str) -> list[str]:
    try:
        r = subprocess.run(
            ["pgrep", "-af", pattern],
            capture_output=True,
            text=True,
            check=False,
        )
        return [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
    except Exception:
        return []


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.35):
            return True
    except OSError:
        return False


def detect_app() -> str | None:
    """Welche Child-App läuft (nicht Hub selbst)."""
    for line in _pgrep_af("traum-chromium-mm"):
        return "multimedia"
    for line in _pgrep_af("multimedia/session.py"):
        if "python" in line:
            return "multimedia"
    for line in _pgrep_af("chromium.*127.0.0.1:8081"):
        return "multimedia"
    # [-]m: pgrep darf Muster nicht als Option -m lesen
    # ($| ) — nicht traumuhr.web / run_web
    for line in _pgrep_af(r"[-]m traumuhr($| )"):
        if "hub/menu" in line or "hub_launcher" in line or "run_web" in line:
            continue
        return "traumuhr"
    return None


def write_target(app: str) -> None:
    TARGET_FLAG.parent.mkdir(parents=True, exist_ok=True)
    TARGET_FLAG.write_text(app.strip() + "\n", encoding="utf-8")


def clear_target() -> None:
    try:
        TARGET_FLAG.unlink(missing_ok=True)
    except TypeError:
        try:
            if TARGET_FLAG.is_file():
                TARGET_FLAG.unlink()
        except OSError:
            pass
    except OSError:
        pass


def _pkill(pattern: str) -> None:
    """pattern darf nicht mit '-' beginnen (pkill-Optionen)."""
    subprocess.run(
        ["pkill", "-f", pattern],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def stop_multimedia_audio() -> None:
    """Multimedia verlassen: MPD stop + Spotify Clear (auch wenn session.py nicht _exit schafft)."""
    try:
        subprocess.run(
            ["mpc", "--quiet", "stop"],
            timeout=3,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass
    for url in (
        "http://127.0.0.1:8081/traum/stop",
        "http://127.0.0.1:8099/stop",
        "http://127.0.0.1:8081/traum/clear",
        "http://127.0.0.1:8099/clear",
    ):
        try:
            import urllib.request

            with urllib.request.urlopen(url, timeout=2) as r:
                r.read()
            if "/stop" in url:
                break
        except Exception:
            continue


def kill_children(keep: str | None = None) -> None:
    """Andere Hub-Apps beenden (wie Zurück am Display) — Traumuhr / MPD-Kiosk."""
    if keep != "traumuhr":
        # Nur Display-App — nicht traumuhr/run_web.py (always-on :8080)
        _pkill("[-]m traumuhr($| )")
    if keep != "multimedia":
        stop_multimedia_audio()
        _pkill("traum-chromium-mm")
        _pkill("chromium.*127.0.0.1:8081")
        _pkill("multimedia/session.py")
        _pkill("multimedia/launch_kiosk.sh")


def goto(app: str) -> dict:
    app = (app or "").strip().lower()
    if app not in APPS:
        return {"ok": False, "error": "unknown app", "app": app}
    current = detect_app()
    if app == "menu":
        write_target("menu")
        set_menu_hold()
        kill_children(keep=None)
        return {"ok": True, "app": "menu", "was": current, "killed": True}
    clear_menu_hold()
    kill_children(keep=app)
    # Traumuhr „läuft“ nur wenn :8080 wirklich offen (sonst Handy → 502)
    if current == app:
        if app == "traumuhr" and not _port_open(TRAUMUHR_WEB_PORT):
            _pkill(r"[-]m traumuhr($| )")
            write_target(app)
            return {
                "ok": True,
                "app": app,
                "was": current,
                "launch_requested": True,
                "already_running": False,
                "stale_relaunch": True,
            }
        clear_target()
        return {
            "ok": True,
            "app": app,
            "already_running": True,
            "launch_requested": False,
        }
    write_target(app)
    return {
        "ok": True,
        "app": app,
        "was": current,
        "launch_requested": True,
        "already_running": False,
    }


def _parse_app(body: bytes, content_type: str, query: str) -> str:
    qs = parse_qs(query or "")
    if "app" in qs and qs["app"]:
        return qs["app"][0]
    ct = (content_type or "").lower()
    if body and "json" in ct:
        try:
            obj = json.loads(body.decode("utf-8", "replace"))
            if isinstance(obj, dict) and obj.get("app"):
                return str(obj["app"])
        except Exception:
            pass
    if body:
        try:
            form = parse_qs(body.decode("utf-8", "replace"))
            if "app" in form and form["app"]:
                return form["app"][0]
        except Exception:
            pass
        text = body.decode("utf-8", "replace").strip()
        if text in APPS:
            return text
    return ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/status", "/health"):
            target = ""
            if TARGET_FLAG.is_file():
                try:
                    target = TARGET_FLAG.read_text(encoding="utf-8").strip()
                except OSError:
                    target = "?"
            self._json(
                200,
                {
                    "ok": True,
                    "service": "hub-launcher",
                    "running": detect_app(),
                    "flag": target or None,
                    "target_flag": TARGET_FLAG.is_file(),
                },
            )
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        ctype = self.headers.get("Content-Type") or ""

        if path in ("/goto", "/api/goto"):
            app = _parse_app(body, ctype, parsed.query)
            result = goto(app)
            self._json(200 if result.get("ok") else 400, result)
            return

        self._json(404, {"ok": False, "error": "not found"})


def main() -> None:
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"hub-launcher http://{HOST}:{PORT}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
