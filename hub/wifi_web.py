#!/usr/bin/env python3
"""Immer-an WLAN-Setup für Hub/Portal (ohne Traumuhr-App)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from traumuhr import i18n  # noqa: E402
from traumuhr import netctl  # noqa: E402

HOST = os.environ.get("HUB_WIFI_HOST", "127.0.0.1")
PORT = int(os.environ.get("HUB_WIFI_PORT", "8085"))
PAGES = Path(__file__).resolve().parent / "webpages"
I18N_JS = REPO / "traumuhr" / "webpages" / "i18n.js"


def _page(name: str) -> bytes:
    return (PAGES / name).read_bytes()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: object) -> None:
        import json

        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _text(self, code: int, text: str) -> None:
        self._send(code, text.encode("utf-8"), "text/plain; charset=utf-8")

    def _redirect(self, loc: str) -> None:
        self.send_response(302)
        self.send_header("Location", loc)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if netctl.ap_active() and netctl.is_captive_probe(path):
            self._redirect(netctl.portal_url() + "wlan")
            return
        if path in ("/wlan", "/wlan.html"):
            self._send(200, _page("wlan.html"), "text/html; charset=utf-8")
            return
        if path == "/close":
            # Display-Chromium beenden → Hub-Menü (menu.py _run) kommt zurück
            try:
                subprocess.run(
                    ["pkill", "-f", "traum-chromium-wlan"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            except Exception:
                pass
            msg = i18n.t("wlan.back_menu").encode("utf-8")
            html = (
                b"<!DOCTYPE html><html><head><meta charset=utf-8>"
                b"<title>Menu</title></head><body style="
                b'"font-family:sans-serif;text-align:center;padding:3rem">'
                b"<p>" + msg + b"</p>"
                b"<script>try{window.close()}catch(e){}</script>"
                b"</body></html>"
            )
            self._send(200, html, "text/html; charset=utf-8")
            return
        if path == "/api/scan":
            self._json(200, netctl.scan_wifi())
            return
        if path in ("/api/wifiStatus", "/api/getStatus"):
            self._json(200, netctl.get_status())
            return
        if path == "/i18n.js":
            try:
                body = I18N_JS.read_bytes()
            except OSError:
                self._json(404, {"ok": False, "error": "no i18n.js"})
                return
            self._send(200, body, "application/javascript; charset=utf-8")
            return
        if path == "/api/i18n":
            self._json(200, i18n.api_payload())
            return
        if path == "/api/lang":
            self._json(200, {"lang": i18n.get_lang(), "langs": list(i18n.LANGS)})
            return
        if path in ("/health", "/status"):
            self._json(200, {"ok": True, "service": "hub-wifi"})
            return
        if path == "/":
            accept = (self.headers.get("Accept") or "").lower()
            if "text/html" in accept:
                self._redirect("/wlan?local=1")
                return
            self._json(200, {"ok": True, "service": "hub-wifi"})
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/api/lang":
            import json

            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                self._json(400, {"error": "bad json"})
                return
            lang = i18n.set_lang((data or {}).get("lang"))
            payload = dict(i18n.api_payload())
            payload.update({"ok": True, "lang": lang})
            self._json(200, payload)
            return
        if path == "/save":
            try:
                form = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
            except Exception:
                self._text(400, "bad body")
                return
            ssid = (form.get("ssid") or [""])[0].strip()
            password = (form.get("password") or [""])[0]
            if not ssid:
                self._text(400, "ssid fehlt")
                return
            old = netctl.load_creds()
            if not (password or "").strip() and (old.get("password") or "").strip():
                password = old.get("password") or ""
            netctl.save_creds(ssid, password)
            self._text(200, "OK")
            # Wie ESP.restart: speichern + Reboot. Soft-Reconnect (ensure_network
            # im laufenden AP/STA) ist deutlich langsamer als der Coldstart-Pfad.
            netctl.schedule_restart(0.4)
            return
        self._json(404, {"ok": False, "error": "not found"})


def main() -> int:
    # Nicht blockierend: langer ensure_network hier hat den Boot/Portal verzögert.
    try:
        netctl.ensure_portal()
    except Exception as e:
        print(f"ensure_portal: {e}", flush=True)

    def _net_bg() -> None:
        try:
            netctl.ensure_network()
        except Exception as e:
            print(f"ensure_network: {e}", flush=True)

    threading.Thread(target=_net_bg, daemon=True).start()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"hub-wifi http://{HOST}:{PORT}", flush=True)
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
