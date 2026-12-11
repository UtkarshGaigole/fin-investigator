"""Load config/config.yaml once and resolve paths relative to the project root."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "config.yaml"


def load_config(path: Path | str | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else DEFAULT_CONFIG
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    # Turn relative paths into absolute ones so scripts work from any directory.
    for key, value in cfg.get("paths", {}).items():
        p = Path(value)
        cfg["paths"][key] = p if p.is_absolute() else PROJECT_ROOT / p
    # Contact e-mail comes from the environment so it never has to be committed.
    cfg["sec"]["user_agent"] = os.environ.get("SEC_USER_AGENT", cfg["sec"]["user_agent"])
    return cfg
