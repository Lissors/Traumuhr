#!/usr/bin/env python3
"""TRAUMUHR_DOKU.md is hand-maintained — do not regenerate from this stub.

Historically this script wrote a full MD+DOCX with obsolete Übersetzer/Waveshare
content. Canonical docs are now:

  - README.md
  - TRAUMUHR_DOKU.md  (Stand 2026-08-03+, Display: iPistBit)

Optional: convert the markdown to DOCX with pandoc yourself if needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_MD = ROOT / "TRAUMUHR_DOKU.md"


def main() -> int:
    print(
        "Abgebrochen: TRAUMUHR_DOKU.md wird von Hand gepflegt "
        f"({OUT_MD.name}). Siehe README.md — Display-Hersteller: iPistBit.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
