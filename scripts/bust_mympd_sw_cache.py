#!/usr/bin/env python3
"""Clear Chromium SW caches for myMPD on Pi + rewrite custom_css ASCII-only."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ASCII-only CSS (avoid encoding issues in myMPD pipeline)
CSS = r"""
/* Traumuhr portrait: left nav + cover background */
body > .albumartbg,
.albumartbg {
  background-size: cover !important;
  background-position: center center !important;
  background-repeat: no-repeat !important;
}

@media only screen and (orientation: portrait) {
  #header.navbar,
  #header {
    height: 100vh !important;
    width: 4.25rem !important;
    max-width: 4.25rem !important;
    flex-direction: column !important;
    flex-flow: column nowrap !important;
    padding: 0.8rem 0 5.5rem !important;
    justify-content: flex-start !important;
    align-items: center !important;
    background-color: rgba(18, 22, 26, 0.94) !important;
    box-shadow: 2px 0 10px rgba(0, 0, 0, 0.35);
    z-index: 1040 !important;
  }

  body {
    padding-top: 0 !important;
    padding-left: 4.25rem !important;
  }

  #headerLeft {
    margin-bottom: 1.2rem !important;
    margin-right: 0 !important;
  }

  .navText { display: none !important; }

  #navbar-main {
    flex-direction: column !important;
    width: 100% !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
  }

  #navbar-main > div {
    margin-bottom: 0.35rem !important;
    width: 100%;
  }

  #navbar-main .nav-link {
    padding: 0.5rem 0 !important;
    color: #f1f3f5 !important;
  }

  #navbar-main .mi {
    font-size: 1.7rem !important;
    line-height: 1 !important;
  }

  #navbar-main .nav-item.active .nav-link,
  #navbar-main .nav-item.active .mi {
    color: var(--mympd-highlightcolor, #28a745) !important;
  }

  #top-alerts {
    padding-right: 4.25rem !important;
    margin-top: 0 !important;
  }

  #badgeQueueItems {
    position: absolute;
    display: block;
    margin-top: -1.6rem !important;
    margin-left: 1.5rem !important;
  }

  body > .albumartbg {
    position: fixed !important;
    inset: 0 !important;
    width: 100vw !important;
    height: 100vh !important;
    background-size: cover !important;
    background-position: center center !important;
  }

  footer,
  #footer {
    left: 4.25rem !important;
    width: calc(100% - 4.25rem) !important;
  }
}

@media only screen and (orientation: portrait) and (max-width: 700px) {
  #navbar-main .mi { font-size: 1.85rem !important; }
  #navbar-main .nav-link { padding: 0.65rem 0 !important; }
}
"""

JS = r"""
/* Traumuhr: if SW still serves empty custom.css, clear cache once */
(async function () {
  try {
    if (sessionStorage.getItem('traumCssOk')) return;
    var r = await fetch('custom.css', { cache: 'no-store' });
    var t = await r.text();
    if (t && t.indexOf('4.25rem') !== -1) {
      sessionStorage.setItem('traumCssOk', '1');
      return;
    }
    if (sessionStorage.getItem('traumCssBust')) return;
    sessionStorage.setItem('traumCssBust', '1');
    if (window.caches) {
      var keys = await caches.keys();
      for (var i = 0; i < keys.length; i++) await caches.delete(keys[i]);
    }
    if (navigator.serviceWorker) {
      var regs = await navigator.serviceWorker.getRegistrations();
      for (var j = 0; j < regs.length; j++) await regs[j].unregister();
    }
    location.reload();
  } catch (e) {}
})();
"""


def main() -> int:
    # write local copies
    (ROOT / "multimedia" / "mympd-custom.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (ROOT / "multimedia" / "mympd-custom.js").write_text(JS.strip() + "\n", encoding="utf-8")

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST, username="li", password=PASS, timeout=15,
        allow_agent=False, look_for_keys=False,
    )
    sftp = c.open_sftp()
    with sftp.file("/tmp/mympd-custom.css", "w") as f:
        f.write(CSS.strip() + "\n")
    with sftp.file("/tmp/mympd-custom.js", "w") as f:
        f.write(JS.strip() + "\n")
    sftp.close()

    script = r"""
set -e
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom_css
install -m 644 -o li -g li /tmp/mympd-custom.css /var/lib/mympd/config/custom.css
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom_js
install -m 644 -o li -g li /tmp/mympd-custom.js /var/lib/mympd/config/custom.js
# Clear Chromium kiosk + user caches for myMPD SW
pkill -f traum-chromium-mm || true
pkill -f 'chromium.*8081' || true
rm -rf /tmp/traum-chromium-mm/Default/Service\ Worker* \
       /tmp/traum-chromium-mm/Default/Cache \
       /tmp/traum-chromium-mm/Default/Code\ Cache \
       /tmp/traum-chromium-mm/Default/GPUCache 2>/dev/null || true
rm -rf /home/li/.cache/Chromium/*/Service\ Worker \
       /home/li/.config/chromium/*/Service\ Worker 2>/dev/null || true
systemctl restart mympd
sleep 2
curl -s http://127.0.0.1:8081/custom.css | wc -c
curl -s http://127.0.0.1:8081/custom.js | wc -c
"""
    b64 = base64.b64encode(script.encode()).decode()
    _, o, _ = c.exec_command(
        f"echo {PASS!r} | sudo -S -p '' bash -c 'echo {b64} | base64 -d | bash'",
        timeout=60,
        get_pty=True,
    )
    print(o.read().decode("utf-8", "replace"), flush=True)
    c.close()
    print("DONE — Multimedia neu oeffnen / Hard-Reload", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
