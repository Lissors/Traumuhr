#!/usr/bin/env python3
"""Find Traumuhr Pi on LAN and print status."""
from __future__ import annotations

import concurrent.futures
import os
import socket
import subprocess
import sys
import urllib.request

import paramiko

PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
NET = os.environ.get("TRAUMUHR_PI_NET", "192.168.2.")


def probe(ip: str) -> tuple[str, list[int]]:
    hits: list[int] = []
    for port in (22, 8080):
        s = socket.socket()
        s.settimeout(0.35)
        try:
            if s.connect_ex((ip, port)) == 0:
                hits.append(port)
        except OSError:
            pass
        finally:
            s.close()
    return ip, hits


def main() -> int:
    print("scanning...", flush=True)
    found: list[tuple[str, list[int]]] = []
    with concurrent.futures.ThreadPoolExecutor(100) as ex:
        for ip, hits in ex.map(probe, [f"{NET}{i}" for i in range(1, 255)]):
            if hits:
                found.append((ip, hits))
                print(ip, hits, flush=True)

    try:
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Resolve-DnsName Traumuhr -Type A -ErrorAction SilentlyContinue | Select-Object -ExpandProperty IPAddress",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        print("dns A:", " ".join(r.stdout.split()), flush=True)
    except Exception as e:
        print("dns fail:", e, flush=True)

    for ip, hits in found:
        if 8080 in hits:
            try:
                with urllib.request.urlopen(f"http://{ip}:8080/", timeout=2) as resp:
                    body = resp.read(400).decode("utf-8", "replace")
                if "Traumuhr" in body or "traumuhr" in body.lower():
                    print("WEB_OK", ip, flush=True)
            except Exception:
                pass

    for ip, hits in found:
        if 22 not in hits:
            continue
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(
                ip,
                username=USER,
                password=PASS,
                timeout=6,
                allow_agent=False,
                look_for_keys=False,
            )
        except Exception as e:
            print(ip, "ssh:", type(e).__name__, str(e)[:100], flush=True)
            continue
        cmd = (
            "hostname; hostname -I; "
            "export XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0; "
            "wlr-randr 2>/dev/null | grep -E 'Transform|current' || true; "
            "pgrep -af 'python3 -m traumuhr' || echo NO_APP"
        )
        _i, o, e = c.exec_command(cmd, timeout=15)
        out = o.read().decode("utf-8", "replace")
        err = e.read().decode("utf-8", "replace")
        print("SSH_OK", ip, flush=True)
        sys.stdout.write(out)
        if err:
            sys.stdout.write(err)
        c.close()
        print(f"\nTRAUMUHR_PI_HOST={ip}", flush=True)
        return 0

    print("NOT_FOUND", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
