#!/usr/bin/env python3
"""Immer-an: Traumuhr Web-API/Dateien-Upload auf :8080 (ohne Display-App)."""
from __future__ import annotations

import os
import signal
import sys
import time

# Repo-Root auf PYTHONPATH, falls direkt gestartet
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from traumuhr import netctl  # noqa: E402
from traumuhr.web import start_background  # noqa: E402


def main() -> int:
    port = int(os.environ.get("TRAUMUHR_WEB_PORT", str(netctl.BACKEND_WEB_PORT)))
    httpd = start_background(port=port)
    try:
        netctl.ensure_portal(port)
    except Exception as e:
        print(f"Portal-Warnung: {e}", flush=True)
    print(f"traum-web :{port} (always-on)", flush=True)

    def _stop(*_a: object) -> None:
        try:
            httpd.shutdown()
        except Exception:
            pass

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        _stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
