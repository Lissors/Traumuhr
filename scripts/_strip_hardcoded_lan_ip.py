#!/usr/bin/env python3
"""Remove hardcoded Pi-LAN-IP from the repo (maintainer tool)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# literal only in this maintainer tool
BAD = ".".join(("192", "168", "2", "159"))
HOST_EXPR = (
    '(os.environ.get("TRAUMUHR_PI_HOST") or '
    'os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()'
)

SCAN_ROOTS = [
    ROOT / "scripts",
    ROOT / "traumuhr",
    ROOT / "hub",
    ROOT / "multimedia",
    ROOT / "README.md",
    ROOT / "UEBERGABE.md",
    ROOT / "TRAUMUHR_DOKU.md",
]


def files_with_bad() -> list[Path]:
    out: list[Path] = []
    for root in SCAN_ROOTS:
        if root.is_file():
            try:
                if BAD in root.read_text(encoding="utf-8", errors="ignore"):
                    out.append(root)
            except Exception:
                pass
            continue
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.name == "_strip_hardcoded_lan_ip.py":
                continue
            if p.suffix.lower() not in {".py", ".md", ".sh", ".txt", ".html", ".js", ".conf"}:
                continue
            if any(x in p.parts for x in (".venv", "__pycache__", ".git")):
                continue
            try:
                if BAD in p.read_text(encoding="utf-8", errors="ignore"):
                    out.append(p)
            except Exception:
                pass
    return out


def ensure_os_import(text: str) -> str:
    if re.search(r"(?m)^import os\b", text):
        return text
    m = re.search(r"(?m)^from __future__ import .+\n", text)
    if m:
        return text[: m.end()] + "import os\n" + text[m.end() :]
    m = re.search(r"(?m)^#!.*\n", text)
    if m:
        return text[: m.end()] + "import os\n" + text[m.end() :]
    return "import os\n" + text


def patch_py(text: str) -> str:
    orig = text
    text = re.sub(
        r'os\.environ\.get\(\s*["\']TRAUMUHR_PI_HOST["\']\s*,\s*["\']'
        + re.escape(BAD)
        + r'["\']\s*\)',
        HOST_EXPR,
        text,
    )
    text = re.sub(
        r'HOST\s*,\s*USER\s*,\s*PASS\s*=\s*["\']'
        + re.escape(BAD)
        + r'["\']\s*,\s*["\']li["\']\s*,\s*["\'][^"\']*["\']',
        "HOST, USER, PASS = "
        + HOST_EXPR
        + ', os.environ.get("TRAUMUHR_PI_USER", "li"), '
        'os.environ.get("TRAUMUHR_PI_PASS", "")',
        text,
    )
    text = re.sub(
        r'(?m)^(HOST\s*=\s*)["\']' + re.escape(BAD) + r'["\']\s*$',
        r"\1" + HOST_EXPR,
        text,
    )
    text = re.sub(
        r'\.connect\(\s*["\']' + re.escape(BAD) + r'["\']\s*,',
        ".connect(" + HOST_EXPR + ",",
        text,
    )
    text = text.replace(f'"{BAD}"', HOST_EXPR)
    text = text.replace(f"'{BAD}'", HOST_EXPR)

    def _url_repl(m: re.Match[str]) -> str:
        quote = m.group(1)
        rest = m.group(2)
        return f'("http://" + {HOST_EXPR} + {quote}{rest}{quote})'

    text = re.sub(
        r'(["\'])http://' + re.escape(BAD) + r'([^"\']*)\1',
        _url_repl,
        text,
    )
    if BAD in text:
        text = text.replace(BAD, "<pi-host>")
    if text != orig:
        text = ensure_os_import(text)
    return text


def patch_md(text: str) -> str:
    text = text.replace(
        f'$env:TRAUMUHR_PI_HOST = "{BAD}"',
        '$env:TRAUMUHR_PI_HOST = "Traumuhr.local"  # Hostname oder aktuelle IP',
    )
    text = text.replace(f"li@{BAD}", "li@$TRAUMUHR_PI_HOST")
    text = text.replace(f"`{BAD}`", "`$TRAUMUHR_PI_HOST` / `Traumuhr.local`")
    text = text.replace(f"http://{BAD}", "http://$TRAUMUHR_PI_HOST")
    text = text.replace(BAD, "Traumuhr.local")
    return text


def main() -> int:
    files = files_with_bad()
    print(f"found {len(files)} files", flush=True)
    changed = 0
    for p in files:
        text = p.read_text(encoding="utf-8")
        new = patch_py(text) if p.suffix == ".py" else patch_md(text) if p.suffix == ".md" else text.replace(BAD, "Traumuhr.local")
        if new != text:
            p.write_text(new, encoding="utf-8", newline="\n")
            changed += 1
            print("patched", p.relative_to(ROOT), flush=True)
    left = files_with_bad()
    # docx etc.
    extra = []
    for p in ROOT.glob("*.md"):
        try:
            if BAD in p.read_text(encoding="utf-8", errors="ignore"):
                extra.append(p)
        except Exception:
            pass
    print(f"changed={changed} remaining={len(left)}", flush=True)
    for p in left[:30]:
        print(" LEFT", p.relative_to(ROOT), flush=True)
    return 0 if not left else 1


if __name__ == "__main__":
    raise SystemExit(main())
