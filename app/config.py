from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "Боғи Ноз POS"
APP_VERSION = "1.2.1"


def application_dir() -> Path:
    """Каталог рядом с приложением, чтобы сборка оставалась полностью локальной."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_DIR = application_dir()
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))


def application_data_dir() -> Path:
    """Return a writable data directory without mixing data with program files."""
    override = os.environ.get("BOGI_NOZ_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        common_data = os.environ.get("PROGRAMDATA")
        if common_data:
            return Path(common_data) / "BogiNozPOS"
    return APP_DIR / "data"


DATA_DIR = application_data_dir()
BACKUP_DIR = DATA_DIR / "backups"
BRANDING_DIR = DATA_DIR / "branding"
CUSTOM_LOGO_PATH = BRANDING_DIR / "logo.png"
DATABASE_PATH = DATA_DIR / "bogi_noz.db"


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    BRANDING_DIR.mkdir(parents=True, exist_ok=True)
