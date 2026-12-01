"""Canonical project paths shared by every stage.

All stages must import paths from here instead of hard-coding them, so that the
pipeline runs identically on every member's machine after `git clone`.
"""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DIR: Path = DATA_DIR / "raw"
PROCESSED_DIR: Path = DATA_DIR / "processed"
LABELED_DIR: Path = DATA_DIR / "labeled"

CONFIG_DIR: Path = PROJECT_ROOT / "configs"
MODELS_DIR: Path = PROJECT_ROOT / "models"

OUTPUTS_DIR: Path = PROJECT_ROOT / "outputs"
FIGURES_DIR: Path = OUTPUTS_DIR / "figures"
TABLES_DIR: Path = OUTPUTS_DIR / "tables"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"

# Default output file names of Stage 1 (Data Contract - see docs/MASTER_PLAN.md)
EVENTS_MASTER_FILE: str = "events_master.csv"
LINK_REGISTRY_FILE: str = "link_registry.csv"
POSTS_CLEAN_FILE: str = "posts_clean.csv"
COMMENTS_CLEAN_FILE: str = "comments_clean.csv"
POSTS_UNMAPPED_FILE: str = "posts_unmapped.csv"
COMMENTS_UNMAPPED_FILE: str = "comments_unmapped.csv"

# Canonical domains (6 lĩnh vực) -> short code used in file names / plots
DOMAINS: dict[str, str] = {
    "FNB": "F&B",
    "FAMILY": "Gia đình & Mẹ và Bé",
    "BEAUTY": "Beauty & Skincare",
    "EDU": "Giáo dục & Hướng nghiệp",
    "SHOWBIZ": "Giải trí & Showbiz",
    "SPORTS": "Thể thao & Esports",
}
UNKNOWN_DOMAIN_CODE: str = "UNKNOWN"
UNKNOWN_DOMAIN: str = "Unknown"

UNMAPPED_EVENT_ID: str = "UNMAPPED"
LOCAL_TIMEZONE: str = "Asia/Ho_Chi_Minh"


def ensure_dirs() -> None:
    """Create every output directory used by the pipeline (idempotent)."""
    for d in (RAW_DIR, PROCESSED_DIR, LABELED_DIR, MODELS_DIR, FIGURES_DIR, TABLES_DIR, REPORTS_DIR):
        d.mkdir(parents=True, exist_ok=True)
