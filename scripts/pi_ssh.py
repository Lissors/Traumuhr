"""SSH-Zugang zum Pi — Host/User/Pass nur aus Umgebung (keine Default-IP).

Env:
  TRAUMUHR_PI_HOST  (optional Fallback: Traumuhr.local — Hostname, keine IP)
  TRAUMUHR_PI_USER  (default: li)
  TRAUMUHR_PI_PASS  (pflicht)
"""
from __future__ import annotations

import os
import sys

import paramiko


def pi_host() -> str:
    host = (os.environ.get("TRAUMUHR_PI_HOST") or "").strip()
    if host:
        return host
    # Hostname, keine IP-Adresse
    return (os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()


def pi_user() -> str:
    return (os.environ.get("TRAUMUHR_PI_USER") or "li").strip()


def pi_pass() -> str:
    pw = (os.environ.get("TRAUMUHR_PI_PASS") or "").strip()
    if not pw:
        print(
            "TRAUMUHR_PI_PASS fehlt (SSH-Passwort). "
            "Kein Default — bitte in der Umgebung setzen.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    return pw


def connect(timeout: float = 15.0) -> paramiko.SSHClient:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        pi_host(),
        username=pi_user(),
        password=pi_pass(),
        timeout=timeout,
        allow_agent=False,
        look_for_keys=False,
    )
    return c
