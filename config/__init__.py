from __future__ import annotations

import importlib.util
from pathlib import Path

_BASE_DIR = Path(__file__).resolve().parent.parent
_CAPCUT_CONFIG_PATH = _BASE_DIR / "capcut-mate" / "config.py"

if _CAPCUT_CONFIG_PATH.exists():
    _spec = importlib.util.spec_from_file_location("_capcut_mate_config", _CAPCUT_CONFIG_PATH)
    if _spec and _spec.loader:
        _capcut_config = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_capcut_config)
        for _name in dir(_capcut_config):
            if _name.isupper() and _name not in globals():
                globals()[_name] = getattr(_capcut_config, _name)
