from __future__ import annotations

import os
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


def data_dir() -> Path:
    return Path(os.getenv("SCRAPING_DATA_DIR") or (PROJECT_ROOT / "scraping_data"))
