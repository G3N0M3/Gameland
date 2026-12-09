"""Gameland terminal game suite."""

from __future__ import annotations

from pathlib import Path

APP_NAME = "Gameland"

_VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"


def _read_version() -> str:
    try:
        return _VERSION_FILE.read_text(encoding="utf-8").strip() or "0.2.0"
    except OSError:
        return "0.2.0"


__version__ = _read_version()
