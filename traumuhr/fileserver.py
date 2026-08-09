"""File manager over assets/ (ESP /sd analogue) + USB-Musik (/music/USB)."""
from __future__ import annotations

import shutil
from pathlib import Path

from . import config

ROOT = config.VID_DIR.parent  # .../assets
# USB-Musikkarte (siehe scripts/traumuhr-usb-music.sh)
USB_MOUNT = Path("/mnt/traumuhr-usb")
USB_UI_PREFIX = "/music/USB"

# App / OS clutter — never show or mutate via the web file UI
_SYSTEM_NAMES = frozenset(
    {
        "state.json",
        "themes.json",
        "wifi.json",
        "ntfy.json",
        "brightness.json",
        "alarm.json",
        "alarm_cmd.txt",
        "alarm_vol.json",
        "alarm_test_status.json",
        "sound_events.json",
        "preview.jpg",
        "preview_seq",
        "preview_view",
        ".gitkeep",
        "__pycache__",
        "thumbs",
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
    }
)


def _is_system(name: str) -> bool:
    n = Path(name).name
    if not n or n in (".", ".."):
        return True
    if n.startswith("."):
        return True
    if n in _SYSTEM_NAMES:
        return True
    # Live-Preview / IPC (assets/preview*, alarm_*, sound_events*)
    low = n.lower()
    if low.startswith("preview"):
        return True
    if low.startswith("sound_events"):
        return True
    if low.startswith("alarm_") and low.endswith((".json", ".txt")):
        return True
    if n.endswith(".tmp") or n.endswith(".swp") or n.endswith("~") or n.endswith(".stamp"):
        return True
    return False


def _under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _allowed_roots() -> list[Path]:
    roots = [ROOT.resolve()]
    link = ROOT / "music" / "USB"
    for cand in (USB_MOUNT, link):
        try:
            if cand.exists() or cand.is_symlink():
                r = cand.resolve()
                if r not in roots:
                    roots.append(r)
        except Exception:
            pass
    return roots


def _norm_rel(rel: str) -> str:
    rel = (rel or "/").replace("\\", "/")
    if not rel.startswith("/"):
        rel = "/" + rel
    while "//" in rel:
        rel = rel.replace("//", "/")
    if rel != "/" and rel.endswith("/"):
        rel = rel[:-1]
    return rel


def _safe(rel: str) -> Path:
    rel = _norm_rel(rel)
    if rel == "/":
        target = ROOT.resolve()
    else:
        target = (ROOT / rel.lstrip("/")).resolve()
    if not any(_under(target, r) for r in _allowed_roots()):
        raise PermissionError("path escapes assets")
    return target


def _display_rel(path: Path) -> str:
    """UI-Pfad: USB-Inhalte als /music/USB/... (nicht als /mnt/...)."""
    path = path.resolve()
    root = ROOT.resolve()
    if _under(path, root):
        if path == root:
            return "/"
        return "/" + str(path.relative_to(root)).replace("\\", "/")
    for usb_root in _allowed_roots()[1:]:
        if _under(path, usb_root):
            if path == usb_root:
                return USB_UI_PREFIX
            return USB_UI_PREFIX + "/" + str(path.relative_to(usb_root)).replace("\\", "/")
    raise PermissionError("path escapes assets")


def list_dir(rel: str) -> dict:
    try:
        path = _safe(rel)
    except PermissionError as e:
        return {"ok": False, "err": str(e)}
    if not path.exists() or not path.is_dir():
        return {"ok": False, "err": "not a dir"}
    try:
        usage = shutil.disk_usage(str(path))
    except Exception:
        usage = shutil.disk_usage(str(ROOT))
    files = []
    for p in sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if _is_system(p.name):
            continue
        # Broken USB-Symlink ausblenden
        try:
            is_dir = p.is_dir()
        except OSError:
            continue
        try:
            size = 0 if is_dir else p.stat().st_size
        except OSError:
            continue
        files.append({"name": p.name, "dir": is_dir, "size": size})
    try:
        rel_norm = _display_rel(path)
    except PermissionError as e:
        return {"ok": False, "err": str(e)}
    return {
        "ok": True,
        "dir": rel_norm,
        "total": usage.total,
        "used": usage.used,
        "files": files,
    }


def delete_path(rel: str) -> bool:
    path = _safe(rel)
    if path == ROOT.resolve():
        return False
    try:
        if USB_MOUNT.exists() and path == USB_MOUNT.resolve():
            return False
    except Exception:
        pass
    if _is_system(path.name):
        return False
    name = path.name
    if path.is_dir():
        path.rmdir()
        return True
    if path.is_file():
        path.unlink()
        if name.lower().startswith("dial") and name.lower().endswith(".mp4"):
            try:
                from . import thumbs

                thumbs.invalidate(name)
            except Exception:
                pass
        return True
    return False


def mkdir_path(rel: str) -> bool:
    path = _safe(rel)
    if _is_system(path.name):
        return False
    path.mkdir(parents=True, exist_ok=True)
    return path.is_dir()


def resolve_file(rel: str) -> Path:
    path = _safe(rel)
    if _is_system(path.name):
        raise PermissionError("system file")
    if not path.is_file():
        raise FileNotFoundError(rel)
    return path


def save_upload(dir_rel: str, filename: str, data: bytes) -> Path:
    d = _safe(dir_rel)
    d.mkdir(parents=True, exist_ok=True)
    name = Path(filename).name
    if _is_system(name):
        raise PermissionError("system file")
    dest = d / name
    dest.write_bytes(data)
    # dial video replaced → drop cached thumb so next request rebuilds
    if name.lower().startswith("dial") and name.lower().endswith(".mp4"):
        try:
            from . import thumbs

            thumbs.invalidate(name)
        except Exception:
            pass
    return dest
