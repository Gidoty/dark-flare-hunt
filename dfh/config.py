"""Load config.toml (stdlib tomllib, Python 3.11+)."""
from __future__ import annotations

import tomllib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _ns(d):
    return SimpleNamespace(**{k: (_ns(v) if isinstance(v, dict) else v) for k, v in d.items()})


def load(path: str | Path | None = None) -> SimpleNamespace:
    p = Path(path) if path else ROOT / "config.toml"
    with open(p, "rb") as f:
        return _ns(tomllib.load(f))
