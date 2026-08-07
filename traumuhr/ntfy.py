"""Ntfy settings + send (file-backed, ESP-compatible API)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from . import config

NTFY_PATH = config.VID_DIR.parent / "ntfy.json"
DEFAULT_SERVER = "https://ntfy.sh"

_DEFAULT = {
    "act": 0,
    "topic": "",
    "prio": "default",
    "server": DEFAULT_SERVER,
}


def _normalize(data: dict | None) -> dict:
    d = {**_DEFAULT, **(data or {})}
    act = d.get("act", 0)
    if isinstance(act, bool):
        act = 1 if act else 0
    else:
        try:
            act = 1 if int(act) else 0
        except (TypeError, ValueError):
            act = 0
    topic = str(d.get("topic") or "").strip()
    prio = str(d.get("prio") or "default").strip() or "default"
    if prio not in ("min", "low", "default", "high", "urgent"):
        prio = "default"
    server = str(d.get("server") or DEFAULT_SERVER).strip().rstrip("/")
    if not server.startswith("http"):
        server = DEFAULT_SERVER
    return {"act": act, "topic": topic, "prio": prio, "server": server}


def load() -> dict:
    try:
        raw = json.loads(NTFY_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return _normalize(raw)
    except Exception:
        pass
    return _normalize(None)


def save(patch: dict) -> dict:
    cur = load()
    cur.update(patch)
    cur = _normalize(cur)
    NTFY_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {**cur, "updated": time.time()}
    tmp = NTFY_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(NTFY_PATH)
    return cur


def send(
    message: str,
    *,
    title: str = "Traumuhr",
    topic: str | None = None,
    prio: str | None = None,
    force: bool = False,
    actions: str | None = None,
) -> tuple[bool, str]:
    """Publish to ntfy. If not force, requires act=1 and non-empty topic."""
    cfg = load()
    if not force and not cfg["act"]:
        return False, "ntfy aus"
    t = (topic if topic is not None else cfg["topic"]).strip()
    if not t:
        return False, "kein Thema"
    p = prio if prio is not None else cfg["prio"]
    url = f"{cfg['server']}/{quote(t, safe='')}"
    data = message.encode("utf-8")
    headers = {
        "Title": title,
        "Priority": p,
        "Content-Type": "text/plain; charset=utf-8",
    }
    if actions:
        headers["Actions"] = actions
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            resp.read()
            return True, "OK"
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        detail = f"HTTP {e.code}" + (f" {body}" if body else "")
        return False, detail
    except Exception as e:
        return False, str(e)[:120]


def test() -> tuple[bool, str]:
    """Always try send with saved topic (for the Test button)."""
    cfg = load()
    if not cfg["topic"]:
        return False, "kein Thema"
    return send(
        "Test von Traumuhr",
        title="Traumuhr Test",
        force=True,
    )
