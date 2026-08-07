"""Per-video nick + colors + numeral flag (file-backed)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import config

THEMES_PATH = config.VID_DIR / "themes.json"

# defaults match current config.py look
DEFAULT = {
    "nick": "",
    "hand": "#c4c4c4",
    "bob": "#c4c4c4",
    "rod": "#292828",
    "pend_bg": "#e7dcc8",
    "dial_bg": "#000000",  # Hintergrund Zeiger / Pur-Dial
    "numerals": False,
}

_THEME_KEYS = ("nick", "hand", "bob", "rod", "pend_bg", "dial_bg", "numerals")
_COLOR_KEYS = ("hand", "bob", "rod", "pend_bg", "dial_bg", "numerals")


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = (h or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (196, 196, 196)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return (196, 196, 196)


def _rgb_to_hex(c: tuple[int, int, int] | list[int] | str) -> str:
    if isinstance(c, str):
        if c.startswith("#") and len(c) in (4, 7):
            return c.lower() if len(c) == 7 else "#" + "".join(ch * 2 for ch in c[1:])
        return _rgb_to_hex(_hex_to_rgb(c))
    r, g, b = (int(c[0]), int(c[1]), int(c[2]))
    return f"#{r:02x}{g:02x}{b:02x}"


def normalize(theme: dict | None, video: str = "") -> dict:
    base = {**DEFAULT, **(theme or {})}
    stem = Path(video).stem if video else ""
    nick = str(base.get("nick") or "").strip() or stem or "Video"
    return {
        "nick": nick,
        "hand": _rgb_to_hex(base.get("hand", DEFAULT["hand"])),
        "bob": _rgb_to_hex(base.get("bob", DEFAULT["bob"])),
        "rod": _rgb_to_hex(base.get("rod", DEFAULT["rod"])),
        "pend_bg": _rgb_to_hex(base.get("pend_bg", DEFAULT["pend_bg"])),
        "dial_bg": _rgb_to_hex(base.get("dial_bg", DEFAULT["dial_bg"])),
        "numerals": bool(base.get("numerals", False)),
    }


def load_all() -> dict:
    try:
        data = json.loads(THEMES_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"updated": 0.0, "items": {}}
        items = data.get("items") or {}
        if not isinstance(items, dict):
            items = {}
        return {"updated": float(data.get("updated") or 0.0), "items": items}
    except Exception:
        return {"updated": 0.0, "items": {}}


def save_all(data: dict) -> None:
    config.VID_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated": time.time(),
        "items": data.get("items") or {},
    }
    tmp = THEMES_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(THEMES_PATH)


def get_theme(video: str) -> dict:
    from . import state

    if state.is_pur(video):
        name = state.PUR_ID
        items = load_all()["items"]
        t = normalize(items.get(name), name)
        t["nick"] = state.PUR_NICK
        t["locked"] = True
        t["pur"] = True
        return t
    name = Path(video).name
    items = load_all()["items"]
    t = normalize(items.get(name), name)
    t["locked"] = False
    t["pur"] = False
    return t


def set_theme(video: str, patch: dict) -> dict:
    from . import state

    if state.is_pur(video):
        name = state.PUR_ID
        data = load_all()
        cur = normalize(data["items"].get(name), name)
        for key in _COLOR_KEYS:
            if key in patch:
                cur[key] = patch[key]
        # nick always Pur
        cur["nick"] = state.PUR_NICK
        cur = normalize(cur, name)
        cur["nick"] = state.PUR_NICK
        data["items"][name] = {k: cur[k] for k in _THEME_KEYS}
        data["items"][name]["nick"] = state.PUR_NICK
        save_all(data)
        return get_theme(name)

    name = Path(video).name
    data = load_all()
    cur = normalize(data["items"].get(name), name)
    for key in _THEME_KEYS:
        if key in patch:
            cur[key] = patch[key]
    cur = normalize(cur, name)
    data["items"][name] = cur
    save_all(data)
    return get_theme(name)


def theme_rgb(theme: dict) -> dict:
    t = normalize(theme)
    return {
        "nick": t["nick"],
        "hand": _hex_to_rgb(t["hand"]),
        "bob": _hex_to_rgb(t["bob"]),
        "rod": _hex_to_rgb(t["rod"]),
        "pend_bg": _hex_to_rgb(t["pend_bg"]),
        "dial_bg": _hex_to_rgb(t["dial_bg"]),
        "numerals": bool(t["numerals"]),
        "hand_hex": t["hand"],
        "bob_hex": t["bob"],
        "rod_hex": t["rod"],
        "pend_bg_hex": t["pend_bg"],
        "dial_bg_hex": t["dial_bg"],
    }


def list_video_meta() -> list[dict]:
    from . import state
    from . import thumbs

    out = []
    # Pur always first
    tp = get_theme(state.PUR_ID)
    out.append(
        {
            "file": state.PUR_ID,
            "rev": thumbs.video_rev(state.PUR_ID),
            **tp,
        }
    )
    for name in state.list_videos():
        t = get_theme(name)
        out.append({"file": name, "rev": thumbs.video_rev(name), **t})
    return out
