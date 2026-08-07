#!/usr/bin/env python3
import os
"""Probe Live-Preview on Pi (traum-web vs display)."""
import paramiko

HOST, USER, PW = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip(), "li", "piin"

cmds = [
    "pgrep -af 'traumuhr|run_web|traum-web' || true",
    "ss -ltnp | grep 8080 || true",
    "curl -sS -o /tmp/p.jpg -w 'jpg:%{http_code} type=%{content_type} bytes=%{size_download}\\n' --max-time 3 http://127.0.0.1:8080/api/preview.jpg; head -c 80 /tmp/p.jpg; echo",
    "curl -sS -o /dev/null -w 'mjpeg:%{http_code} type=%{content_type} bytes=%{size_download}\\n' --max-time 2 http://127.0.0.1:8080/api/preview.mjpeg || true",
    "curl -sS -o /dev/null -w 'nginx_jpg:%{http_code} type=%{content_type} bytes=%{size_download}\\n' --max-time 3 http://127.0.0.1/api/preview.jpg || true",
    "curl -sS -o /dev/null -w 'live:%{http_code}\\n' --max-time 3 http://127.0.0.1/live || true",
    "ls -la /home/li/Traumuhr_Raspberry/assets/preview* 2>/dev/null || true",
    "systemctl --user is-active traum-web.service 2>/dev/null || true",
]

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, username=USER, password=PW, timeout=10)
for cmd in cmds:
    print("===", cmd)
    _, o, e = c.exec_command(cmd, timeout=15)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    if out:
        print(out.rstrip())
    if err:
        print("ERR", err.rstrip()[:400])
c.close()
