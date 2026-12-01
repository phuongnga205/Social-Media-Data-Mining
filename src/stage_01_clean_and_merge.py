#!/usr/bin/env python3
"""Stage 1: Data Ingestion, Cleaning, Deduplication, Event Mapping & Data QA.

Reads raw Facebook scrape CSVs (`output_posts.csv`, `output_comments.csv`) and
the team's ground-truth registry (`links.xlsx`), validates schemas, normalises
timestamps and Vietnamese social-media text, handles Facebook Reel missing
reaction breakdowns without false zero-imputation, detects seeding/spam and
near-duplicate comments, maps posts and comments to the 36 ground-truth events,
and exports cleaned datasets + automated Data Quality reports.

Usage
-----
    python3 src/stage_01_clean_and_merge.py
    python3 src/stage_01_clean_and_merge.py \\
        --posts-path data/raw/output_posts.csv \\
        --comments-path data/raw/output_comments.csv \\
        --links-path data/raw/links.xlsx
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import glob
import json
import logging
import math
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

# Allow running both as `python3 src/stage_01_clean_and_merge.py` and `-m src.stage_01_clean_and_merge`
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.common.paths import (  # noqa: E402
    COMMENTS_CLEAN_FILE,
    COMMENTS_UNMAPPED_FILE,
    CONFIG_DIR,
    DOMAINS,
    EVENTS_MASTER_FILE,
    LINK_REGISTRY_FILE,
    POSTS_CLEAN_FILE,
    POSTS_UNMAPPED_FILE,
    PROCESSED_DIR,
    RAW_DIR,
    TABLES_DIR,
    UNKNOWN_DOMAIN,
    UNKNOWN_DOMAIN_CODE,
    UNMAPPED_EVENT_ID,
    ensure_dirs,
)
from src.common.text_vi import CLEAN_FEATURE_COLUMNS, clean_series, normalize_unicode  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
LOGGER = logging.getLogger("stage_01")

# ---------------------------------------------------------------------------
# Expected raw CSV schemas (exact column contract from scraper)
# ---------------------------------------------------------------------------
POST_REQUIRED_COLS: list[str] = [
    "post_id", "post_url", "input_author_name", "target_entity", "target_input",
    "post_type", "author_name", "author_id", "author_url", "published_time",
    "text", "post_text", "shared_text", "total_reactions", "total_comments",
    "total_shares", "react_like", "react_love", "react_care", "react_haha",
    "react_wow", "react_sad", "react_angry",
]
POST_REACT_COLS: list[str] = [
    "react_like", "react_love", "react_care", "react_haha",
    "react_wow", "react_sad", "react_angry",
]
POST_COUNT_COLS: list[str] = ["total_reactions", "total_comments", "total_shares"]

COMMENT_REQUIRED_COLS: list[str] = [
    "post_id", "comment_id", "comment_level", "parent_comment_id",
    "reply_to_name", "reply_count", "commenter_name", "commenter_id",
    "commenter_url", "comment_time", "comment_text", "cmt_total_reactions",
    "cmt_react_like", "cmt_react_love", "cmt_react_care", "cmt_react_haha",
    "cmt_react_wow", "cmt_react_sad", "cmt_react_angry",
]
CMT_REACT_COLS: list[str] = [
    "cmt_react_like", "cmt_react_love", "cmt_react_care", "cmt_react_haha",
    "cmt_react_wow", "cmt_react_sad", "cmt_react_angry",
]

# Sheets in links.xlsx to exclude when collecting member link tabs
EXCLUDED_LINK_SHEETS: set[str] = {
    "36_Ground_Truth_Events",
    "12_Ground_Truth_Events",
    "KOL_Profiles",
    "_Ngoc",
}

# Spam / affiliate seeding / betting regexes observed on Vietnamese Facebook
_SPAM_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:info|in4)\s*(?:đồ|set|váy|áo|quần|giày|túi|mỹ phẩm|sp|sản phẩm)", re.IGNORECASE),
    re.compile(r"(?:bộ|set|đồ)\s*(?:cổ|chị|bả|nó|em ấy|idol)\s*mặc\s*(?:nà|nè|ạ|nha|đây)", re.IGNORECASE),
    re.compile(r"(?:em|e|mình|mk|shop)\s*gửi\s*(?:ạ|nha|nè|hi|link)\s*\(?.*(?:facebook\.com/share|shopee|lazada|tiktok)", re.IGNORECASE),
    re.compile(r"dưới\s*(?:nha|nè|ạ|hi|đây)\s*[⤵️👇🏻👇⬇️]*$", re.IGNORECASE),
    re.compile(r"^(?:nè|đây\s*nha|đâyy?\s*ạ|link\s*đây)\s*[:：]?\s*[⤵️👇🏻👇⬇️]*$", re.IGNORECASE),
    re.compile(r"(?:shopee\.vn|s\.shopee\.vn|shp\.ee|lazada\.vn|tiki\.vn|s\.net\.vn)", re.IGNORECASE),
    re.compile(r"(?:bấm\s*vào\s*link|click\s*link|nhận\s*đc\s*1\s*ít\s*hoa\s*hồng|mã\s*giảm\s*giá)", re.IGNORECASE),
    re.compile(r"\b[A-Z]{3}-[A-Z]{3}-[A-Z]{3}\b"),  # Shopee/affiliate voucher codes e.g. ADZ-SBZ-PUK
    re.compile(r"(?:nhà\s*cái|nổ\s*hũ|tài\s*xỉu|lô\s*đề|bắn\s*cá|kubet|789bet|jun88|f8bet|hi88|vay\s*tiền\s*nhanh)", re.IGNORECASE),
    re.compile(r"(?:tuyển\s*ctv|việc\s*nhẹ\s*lương\s*cao|kiếm\s*tiền\s*online|inbox\s*tư\s*vấn|zalo\s*0\d{8,9})", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?facebook\.com/share/(?:[prv]/)?[A-Za-z0-9]{8,}", re.IGNORECASE),
    re.compile(r"\.?facebook\.com/share/(?:[prv]/)?[A-Za-z0-9]{8,}", re.IGNORECASE),
]

# Words that strongly indicate a real Vietnamese sentence rather than a pure name-tag
_NON_NAME_WORDS: set[str] = {
    "không", "có", "là", "của", "và", "nhưng", "mà", "thì", "quá", "lắm", "luôn",
    "đẹp", "xấu", "giỏi", "hay", "đỉnh", "tốt", "tệ", "ghê", "sợ", "buồn", "vui",
    "khóc", "cười", "diễn", "giả", "thật", "đúng", "sai", "rồi", "chưa", "đang",
    "này", "kia", "đó", "vậy", "sao", "gì", "ai", "đâu", "khi", "nếu", "vì",
    "chúc", "mừng", "cảm", "ơn", "xin", "lỗi", "yêu", "thích", "ghét", "tẩy", "chay",
    "hóng", "ké", "dạ", "vâng", "ok", "nhỉ", "nhé", "nha", "ơi", "à", "ạ", "ư",
    "tự", "hào", "xinh", "mê", "chờ", "phim", "bài", "clip", "video", "rất", "hơn",
    "nhất", "quá", "trời", "mọi", "người", "anh", "chị", "em", "cô", "chú", "bà",
    "ông", "thầy", "bạn", "mình", "tôi", "tao", "mày", "nó", "họ", "chúng",
}


# ---------------------------------------------------------------------------
# Generic helpers: string cleaning, IDs, dates, URL canonicalization
# ---------------------------------------------------------------------------
def is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    try:
        if pd.isna(val):
            return True
    except (TypeError, ValueError):
        pass
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def clean_id(val: Any) -> str:
    """Safely normalise a 15-18 digit Facebook ID string without float corruption."""
    if is_missing(val):
        return ""
    s = str(val).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def strip_accents(text: str) -> str:
    """Fold Vietnamese text to lowercase ASCII for fuzzy/canonical entity matching."""
    text = normalize_unicode(text).lower().strip()
    text = text.replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    ascii_str = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", ascii_str).strip()


def normalize_domain(raw_domain: Any) -> tuple[str, str]:
    """Map raw category string from Excel to canonical (domain_code, domain_name)."""
    if is_missing(raw_domain):
        return UNKNOWN_DOMAIN_CODE, UNKNOWN_DOMAIN
    key = strip_accents(str(raw_domain))
    if "f b" in key or "fb" in key or "am thuc" in key:
        return "FNB", DOMAINS["FNB"]
    if "gia dinh" in key or "me va be" in key or "me be" in key:
        return "FAMILY", DOMAINS["FAMILY"]
    if "beauty" in key or "skincare" in key or "lam dep" in key or "my pham" in key:
        return "BEAUTY", DOMAINS["BEAUTY"]
    if "giao duc" in key or "huong nghiep" in key:
        return "EDU", DOMAINS["EDU"]
    if "giai tri" in key or "showbiz" in key:
        return "SHOWBIZ", DOMAINS["SHOWBIZ"]
    if "the thao" in key or "esport" in key:
        return "SPORTS", DOMAINS["SPORTS"]
    return UNKNOWN_DOMAIN_CODE, str(raw_domain).strip()


def normalize_event_type(raw_type: Any) -> tuple[str, int]:
    """Return canonical (event_type, is_crisis) pair."""
    if is_missing(raw_type):
        return "Unknown", -1
    key = strip_accents(str(raw_type))
    if "drama" in key or "crisis" in key or "tieu cuc" in key or "khung hoang" in key:
        return "Drama", 1
    if "positive" in key or "normal" in key or "tich cuc" in key or "doi chung" in key:
        return "Positive", 0
    return str(raw_type).strip(), -1


def parse_excel_or_str_date(val: Any) -> Optional[datetime.date]:
    """Parse Excel serial dates, ISO dates, and common typos (e.g. '2025-0625')."""
    if is_missing(val):
        return None
    if isinstance(val, datetime.datetime):
        return val.date()
    if isinstance(val, datetime.date):
        return val
    s = str(val).strip()
    # Excel serial number (e.g., 45712 or 45712.0)
    try:
        num = float(s)
        if 30000 <= num <= 65000:
            return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(round(num)))
    except ValueError:
        pass
    # Handle typo like "2025-0625" -> "2025-06-25"
    m_compact = re.fullmatch(r"(\d{4})-(\d{2})(\d{2})", s)
    if m_compact:
        try:
            return datetime.date(int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3)))
        except ValueError:
            return None
    # Standard formats
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s[:19], fmt).date()
        except ValueError:
            continue
    ts = pd.to_datetime(s, errors="coerce")
    if pd.notna(ts):
        return ts.date()
    return None


def canonicalize_fb_url(url: Any) -> tuple[str, str, bool]:
    """Return (canonical_url, extracted_fb_id_or_token, is_group_url).

    Normalises tracking params (`locale`, `rdid`, `mibextid`, `set`, `#`) so
    URLs from `links.xlsx` match `target_input` / `post_url` in scraped CSVs.
    """
    if is_missing(url):
        return "", "", False
    raw = str(url).strip()
    if not raw.lower().startswith(("http://", "https://")):
        return raw.lower(), "", False

    parsed = urlparse(raw)
    host = parsed.netloc.lower().replace("m.facebook.com", "www.facebook.com").replace("mbasic.facebook.com", "www.facebook.com")
    if host == "facebook.com":
        host = "www.facebook.com"
    path = re.sub(r"/+", "/", parsed.path).rstrip("/")
    query = parse_qs(parsed.query)
    is_group = "/groups/" in path.lower()

    extracted = ""
    # 1. photo?fbid=12345
    if "fbid" in query and query["fbid"]:
        extracted = clean_id(query["fbid"][0])
        canon = f"https://{host}/photo?fbid={extracted}"
        return canon, extracted, is_group
    # 2. /reel/<id> or /videos/<id>
    m_reel = re.search(r"/(?:reel|videos)/(\d+)", path)
    if m_reel:
        extracted = m_reel.group(1)
        canon = f"https://{host}{path}"
        return canon, extracted, is_group
    # 3. /share/[prv]/<token> or /share/<token>
    m_share = re.search(r"/share/(?:([prv])/)?([^/?#]+)", path)
    if m_share:
        kind = m_share.group(1) or "u"
        token = m_share.group(2)
        extracted = f"share:{kind}:{token}"
        canon = f"https://{host}/share/{m_share.group(1)}/{token}" if m_share.group(1) else f"https://{host}/share/{token}"
        return canon, extracted, is_group
    # 4. /posts/<pfbid or numeric id> or /permalink/<id>
    m_post = re.search(r"/(?:posts|permalink)/(?:[^/]+/)?(pfbid[A-Za-z0-9]+|\d+)", path)
    if m_post:
        extracted = m_post.group(1)
        canon = f"https://{host}{path}"
        return canon, extracted, is_group
    # 5. Direct /<numeric_id>
    m_num = re.fullmatch(r"/(\d{10,20})", path)
    if m_num:
        extracted = m_num.group(1)

    canon = f"https://{host}{path}"
    return canon, extracted, is_group


# ---------------------------------------------------------------------------
# Excel reader with stdlib fallback (works with or without openpyxl installed)
# ---------------------------------------------------------------------------
def _col_letters_to_idx(letters: str) -> int:
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def read_xlsx_sheets(xlsx_path: Path) -> dict[str, pd.DataFrame]:
    """Read all sheets of an `.xlsx` workbook into `{sheet_name: DataFrame}`.

    Uses `openpyxl` if installed; otherwise falls back to a deterministic
    standard-library XML parser so Stage 1 runs anywhere without extra setup.
    """
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file Excel ground truth: {xlsx_path}")

    try:
        import openpyxl  # noqa: F401

        xl = pd.ExcelFile(xlsx_path, engine="openpyxl")
        sheets: dict[str, pd.DataFrame] = {}
        for name in xl.sheet_names:
            df = xl.parse(name, dtype=object)
            df = df.dropna(how="all").reset_index(drop=True)
            sheets[name] = df
        LOGGER.info("Đã đọc %d sheet từ %s bằng openpyxl.", len(sheets), xlsx_path.name)
        return sheets
    except ImportError:
        LOGGER.warning("Chưa cài `openpyxl` -> chuyển sang bộ đọc XLSX chuẩn (stdlib zipfile/XML).")

    ns_main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    ns_rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

    sheets = {}
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall(f"{ns_main}si"):
                shared_strings.append("".join(t.text or "" for t in si.iter(f"{ns_main}t")))

        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        for sheet_el in wb.find(f"{ns_main}sheets"):
            name = sheet_el.attrib["name"]
            rel_id = sheet_el.attrib[f"{ns_rel}id"]
            target = rel_map[rel_id].lstrip("/")
            if not target.startswith("xl/"):
                target = f"xl/{target}"
            if target not in zf.namelist():
                continue

            ws = ET.fromstring(zf.read(target))
            sheet_data = ws.find(f"{ns_main}sheetData")
            if sheet_data is None:
                sheets[name] = pd.DataFrame()
                continue

            raw_rows: list[dict[int, Any]] = []
            max_col = 0
            for row_el in sheet_data:
                row_dict: dict[int, Any] = {}
                for cell in row_el:
                    ref = cell.attrib.get("r", "")
                    col_letters = "".join(ch for ch in ref if ch.isalpha())
                    if not col_letters:
                        continue
                    col_idx = _col_letters_to_idx(col_letters)
                    cell_type = cell.attrib.get("t")
                    v_el = cell.find(f"{ns_main}v")
                    val: Any = None
                    if v_el is not None and v_el.text is not None:
                        if cell_type == "s":
                            val = shared_strings[int(v_el.text)]
                        elif cell_type == "b":
                            val = v_el.text == "1"
                        else:
                            val = v_el.text
                    elif cell_type == "inlineStr":
                        val = "".join(t.text or "" for t in cell.iter(f"{ns_main}t"))
                    if val is not None and str(val) != "":
                        row_dict[col_idx] = val
                        if col_idx > max_col:
                            max_col = col_idx
                if row_dict:
                    raw_rows.append(row_dict)

            if not raw_rows:
                sheets[name] = pd.DataFrame()
                continue

            header_row = raw_rows[0]
            headers: list[str] = []
            seen: dict[str, int] = {}
            for idx in range(max_col + 1):
                h = str(header_row.get(idx, "")).strip() or f"Unnamed: {idx}"
                if h in seen:
                    seen[h] += 1
                    h = f"{h}_{seen[h]}"
                else:
                    seen[h] = 0
                headers.append(h)

            data_records: list[list[Any]] = []
            for row_dict in raw_rows[1:]:
                data_records.append([row_dict.get(idx, np.nan) for idx in range(max_col + 1)])

            df = pd.DataFrame(data_records, columns=headers)
            df = df.dropna(how="all").reset_index(drop=True)
            sheets[name] = df

    LOGGER.info("Đã đọc %d sheet từ %s bằng stdlib XML.", len(sheets), xlsx_path.name)
    return sheets


# ---------------------------------------------------------------------------
# Config loaders
# ---------------------------------------------------------------------------
def load_csv_if_exists(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


def load_kol_aliases(config_dir: Path) -> dict[str, str]:
    """Return mapping `{normalized_alias: canonical_kol_name}`."""
    df = load_csv_if_exists(config_dir / "kol_aliases.csv")
    aliases: dict[str, str] = {}
    if df.empty:
        return aliases
    for _, row in df.iterrows():
        alias = str(row.get("alias", "")).strip()
        kol = str(row.get("kol_name", "")).strip()
        if alias and kol:
            aliases[strip_accents(alias)] = kol
    return aliases


def load_event_overrides(config_dir: Path) -> dict[str, dict[str, str]]:
    df = load_csv_if_exists(config_dir / "event_overrides.csv")
    overrides: dict[str, dict[str, str]] = {}
    if df.empty:
        return overrides
    for _, row in df.iterrows():
        ev_id = str(row.get("event_id", "")).strip()
        if ev_id:
            overrides[ev_id] = {k: str(v).strip() for k, v in row.items() if str(v).strip()}
    return overrides


def load_post_event_overrides(config_dir: Path) -> dict[str, str]:
    df = load_csv_if_exists(config_dir / "post_event_overrides.csv")
    overrides: dict[str, str] = {}
    if df.empty:
        return overrides
    for _, row in df.iterrows():
        pid = clean_id(row.get("post_id", ""))
        ev_id = str(row.get("event_id", "")).strip()
        if pid and ev_id:
            overrides[pid] = ev_id
    return overrides


# ---------------------------------------------------------------------------
# Step 1: Build events_master & link_registry from links.xlsx
# ---------------------------------------------------------------------------
def _find_col(df: pd.DataFrame, keywords: list[str]) -> Optional[str]:
    for col in df.columns:
        low = strip_accents(str(col))
        if any(kw in low for kw in keywords):
            return col
    return None


def build_events_and_links(
    links_path: Path,
    kol_aliases: dict[str, str],
    event_overrides: dict[str, dict[str, str]],
    qa_issues: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse `links.xlsx` into canonical `events_master` and `link_registry`."""
    sheets = read_xlsx_sheets(links_path)

    if "36_Ground_Truth_Events" not in sheets:
        raise ValueError(f"Sheet '36_Ground_Truth_Events' không tồn tại trong {links_path}")

    df_ev_raw = sheets["36_Ground_Truth_Events"].copy()
    df_kol_raw = sheets.get("KOL_Profiles", pd.DataFrame()).copy()

    # Build KOL -> domain lookup from KOL_Profiles
    kol_to_domain: dict[str, tuple[str, str]] = {}
    if not df_kol_raw.empty:
        c_kol = _find_col(df_kol_raw, ["ten kol", "kol"])
        c_cat = _find_col(df_kol_raw, ["nganh hang", "category", "linh vuc", "domain"])
        if c_kol and c_cat:
            for _, row in df_kol_raw.iterrows():
                kol_name = normalize_unicode(str(row.get(c_kol, ""))).strip()
                if not kol_name or kol_name.lower() == "nan":
                    continue
                dom_code, dom_name = normalize_domain(row.get(c_cat))
                kol_to_domain[strip_accents(kol_name)] = (dom_code, dom_name)

    # Extract events_master
    c_id = _find_col(df_ev_raw, ["event_id", "id su kien"])
    c_name = _find_col(df_ev_raw, ["event_name", "ten su kien"])
    c_kol = _find_col(df_ev_raw, ["ten kol", "kol"])
    c_type = _find_col(df_ev_raw, ["event_type", "phan loai"])
    c_anchor = _find_col(df_ev_raw, ["anchor_date", "cot moc"])
    c_start = _find_col(df_ev_raw, ["start_date", "bat dau"])
    c_end = _find_col(df_ev_raw, ["end_date", "ket thuc"])
    c_assignee = _find_col(df_ev_raw, ["assignee", "phu trach"])
    c_status = _find_col(df_ev_raw, ["status", "trang thai"])

    events_rows: list[dict[str, Any]] = []
    for idx, row in df_ev_raw.iterrows():
        event_id = str(row.get(c_id, "")).strip() if c_id else ""
        if not event_id or event_id.lower() == "nan":
            continue

        kol_name = "" if is_missing(row.get(c_kol)) else re.sub(r"\s+", " ", normalize_unicode(str(row.get(c_kol)))).strip()
        event_name = "" if is_missing(row.get(c_name)) else re.sub(r"\s+", " ", normalize_unicode(str(row.get(c_name)))).strip()
        event_type, is_crisis = normalize_event_type(row.get(c_type))
        anchor_date = parse_excel_or_str_date(row.get(c_anchor))
        raw_start = parse_excel_or_str_date(row.get(c_start))
        raw_end = parse_excel_or_str_date(row.get(c_end))
        assignee = "" if is_missing(row.get(c_assignee)) else str(row.get(c_assignee)).strip()
        crawl_status = "" if is_missing(row.get(c_status)) else str(row.get(c_status)).strip()

        # Apply manual overrides from configs/event_overrides.csv
        ov = event_overrides.get(event_id, {})
        if "kol_name" in ov:
            kol_name = ov["kol_name"]
        if "event_name" in ov:
            event_name = ov["event_name"]
        if "event_type" in ov:
            event_type, is_crisis = normalize_event_type(ov["event_type"])
        if "anchor_date" in ov:
            anchor_date = parse_excel_or_str_date(ov["anchor_date"])

        # Resolve domain
        if "domain" in ov:
            domain_code, domain_name = normalize_domain(ov["domain"])
        else:
            kol_norm = strip_accents(kol_name)
            canonical_kol = kol_aliases.get(kol_norm, kol_name)
            dom = kol_to_domain.get(strip_accents(canonical_kol)) or kol_to_domain.get(kol_norm)
            if dom:
                domain_code, domain_name = dom
            else:
                domain_code, domain_name = UNKNOWN_DOMAIN_CODE, UNKNOWN_DOMAIN

        # Canonical 60-day window [anchor - 30d, anchor + 30d]
        window_start: Optional[datetime.date] = None
        window_end: Optional[datetime.date] = None
        if anchor_date is not None:
            window_start = anchor_date - datetime.timedelta(days=30)
            window_end = anchor_date + datetime.timedelta(days=30)
            if raw_start and raw_start != window_start:
                qa_issues.append(
                    {
                        "source": "links.xlsx::36_Ground_Truth_Events",
                        "severity": "WARNING",
                        "entity_id": event_id,
                        "issue_type": "window_date_mismatch",
                        "detail": f"start_date gốc ({raw_start}) != anchor_date - 30 ({window_start}); đã tự chuẩn hóa theo anchor_date.",
                    }
                )
            if raw_end and raw_end != window_end:
                qa_issues.append(
                    {
                        "source": "links.xlsx::36_Ground_Truth_Events",
                        "severity": "WARNING",
                        "entity_id": event_id,
                        "issue_type": "window_date_mismatch",
                        "detail": f"end_date gốc ({raw_end}) != anchor_date + 30 ({window_end}); đã tự chuẩn hóa theo anchor_date.",
                    }
                )

        # Completeness check
        missing_fields = [
            f for f, v in [("kol_name", kol_name), ("event_name", event_name), ("anchor_date", anchor_date)]
            if not v
        ]
        metadata_status = "complete" if not missing_fields else "incomplete_metadata"
        if missing_fields:
            qa_issues.append(
                {
                    "source": "links.xlsx::36_Ground_Truth_Events",
                    "severity": "ERROR",
                    "entity_id": event_id,
                    "issue_type": "incomplete_event_metadata",
                    "detail": f"Thiếu trường bắt buộc: {', '.join(missing_fields)} (assignee={assignee}).",
                }
            )
        elif domain_code == UNKNOWN_DOMAIN_CODE:
            qa_issues.append(
                {
                    "source": "links.xlsx::36_Ground_Truth_Events",
                    "severity": "WARNING",
                    "entity_id": event_id,
                    "issue_type": "missing_domain",
                    "detail": f"KOL '{kol_name}' không khớp sheet KOL_Profiles; cần bổ sung vào configs/event_overrides.csv.",
                }
            )

        events_rows.append(
            {
                "event_id": event_id,
                "kol_name": kol_name,
                "kol_key": strip_accents(kol_name),
                "event_name": event_name,
                "domain_code": domain_code,
                "domain": domain_name,
                "event_type": event_type,
                "is_crisis": is_crisis,
                "anchor_date": anchor_date.isoformat() if anchor_date else "",
                "window_start": window_start.isoformat() if window_start else "",
                "window_end": window_end.isoformat() if window_end else "",
                "assignee": assignee,
                "crawl_status": crawl_status,
                "metadata_status": metadata_status,
            }
        )

    events_master = pd.DataFrame(events_rows)

    # Check class balance per domain in events_master
    complete_ev = events_master[events_master["metadata_status"] == "complete"]
    for dom, grp in complete_ev.groupby("domain"):
        n_drama = int((grp["is_crisis"] == 1).sum())
        n_pos = int((grp["is_crisis"] == 0).sum())
        if n_drama != 3 or n_pos != 3:
            qa_issues.append(
                {
                    "source": "links.xlsx::36_Ground_Truth_Events",
                    "severity": "WARNING",
                    "entity_id": str(dom),
                    "issue_type": "domain_class_imbalance",
                    "detail": f"Lĩnh vực '{dom}' hiện có {n_drama} Drama / {n_pos} Positive (mục tiêu cân bằng 3/3).",
                }
            )

    # Build entity_key -> event_id lookup (canonical + aliases + stripped parenthetical names)
    entity_to_event: dict[str, str] = {}
    for _, erow in events_master.iterrows():
        ev_id = erow["event_id"]
        kol = erow["kol_name"]
        if not kol:
            continue
        k_full = strip_accents(kol)
        entity_to_event[k_full] = ev_id
        # Also register short name before first '(' e.g. "Phạm Minh Lộc (Zeros)..." -> "pham minh loc"
        short_name = re.sub(r"\s*\(.*$", "", kol).strip()
        if short_name and strip_accents(short_name) not in entity_to_event:
            entity_to_event[strip_accents(short_name)] = ev_id

    for alias_key, canonical_kol in kol_aliases.items():
        target_key = strip_accents(canonical_kol)
        if target_key in entity_to_event:
            entity_to_event[alias_key] = entity_to_event[target_key]

    # Extract link_registry from member tabs (_Nga, _Luan, _Thanh, ...)
    link_rows: list[dict[str, Any]] = []
    seen_canon_urls: dict[str, str] = {}

    for sheet_name, df_s in sheets.items():
        if sheet_name in EXCLUDED_LINK_SHEETS or sheet_name.lower().startswith("copy of"):
            continue
        if not sheet_name.startswith("_") or df_s.empty:
            continue

        c_author = _find_col(df_s, ["author_name", "author"])
        c_target = _find_col(df_s, ["target_entity", "target", "kol"])
        c_url = _find_col(df_s, ["url", "link"])
        c_pub = _find_col(df_s, ["ngay dang", "published", "date"])
        c_note = _find_col(df_s, ["note", "ghi chu"])

        if not c_url or not c_target:
            continue

        current_entity = ""
        for r_idx, row in df_s.iterrows():
            raw_ent = row.get(c_target)
            if not is_missing(raw_ent):
                current_entity = re.sub(r"\s+", " ", normalize_unicode(str(raw_ent))).strip()

            raw_url = row.get(c_url)
            if is_missing(raw_url):
                continue
            url_str = str(raw_url).strip()
            if not url_str.lower().startswith(("http://", "https://")):
                qa_issues.append(
                    {
                        "source": f"links.xlsx::{sheet_name}",
                        "severity": "WARNING",
                        "entity_id": f"row_{r_idx + 2}",
                        "issue_type": "invalid_url",
                        "detail": f"Bỏ qua URL không hợp lệ: '{url_str}' (entity='{current_entity}').",
                    }
                )
                continue

            canon_url, fb_token, is_group = canonicalize_fb_url(url_str)
            ent_key = strip_accents(current_entity)
            ev_id = entity_to_event.get(ent_key, UNMAPPED_EVENT_ID)
            if ev_id == UNMAPPED_EVENT_ID and ent_key in kol_aliases:
                ev_id = entity_to_event.get(strip_accents(kol_aliases[ent_key]), UNMAPPED_EVENT_ID)

            if ev_id == UNMAPPED_EVENT_ID:
                qa_issues.append(
                    {
                        "source": f"links.xlsx::{sheet_name}",
                        "severity": "WARNING",
                        "entity_id": f"row_{r_idx + 2}",
                        "issue_type": "unmapped_link_entity",
                        "detail": f"target_entity='{current_entity}' không khớp event_id nào (URL={canon_url}).",
                    }
                )

            is_dup_url = canon_url in seen_canon_urls
            if is_dup_url:
                qa_issues.append(
                    {
                        "source": f"links.xlsx::{sheet_name}",
                        "severity": "WARNING",
                        "entity_id": ev_id,
                        "issue_type": "duplicate_link_in_registry",
                        "detail": f"URL trùng lặp trong danh sách link: {canon_url} (đã xuất hiện ở {seen_canon_urls[canon_url]}).",
                    }
                )
            else:
                seen_canon_urls[canon_url] = f"{sheet_name}:row_{r_idx + 2}"

            if is_group:
                qa_issues.append(
                    {
                        "source": f"links.xlsx::{sheet_name}",
                        "severity": "INFO",
                        "entity_id": ev_id,
                        "issue_type": "facebook_group_link",
                        "detail": f"Link bài viết thuộc Facebook Group (có thể hạn chế cào): {canon_url}",
                    }
                )

            pub_date = parse_excel_or_str_date(row.get(c_pub)) if c_pub else None
            link_rows.append(
                {
                    "sheet_source": sheet_name,
                    "event_id": ev_id,
                    "target_entity_raw": current_entity,
                    "input_author_name": "" if (not c_author or is_missing(row.get(c_author))) else str(row.get(c_author)).strip(),
                    "raw_url": url_str,
                    "canonical_url": canon_url,
                    "fb_url_token": fb_token,
                    "is_group_url": int(is_group),
                    "is_duplicate_url": int(is_dup_url),
                    "sheet_post_date": pub_date.isoformat() if pub_date else "",
                    "sheet_note": "" if (not c_note or is_missing(row.get(c_note))) else str(row.get(c_note)).strip(),
                }
            )

    link_registry = pd.DataFrame(link_rows)
    if link_registry.empty:
        link_registry = pd.DataFrame(
            columns=[
                "sheet_source", "event_id", "target_entity_raw", "input_author_name",
                "raw_url", "canonical_url", "fb_url_token", "is_group_url",
                "is_duplicate_url", "sheet_post_date", "sheet_note",
            ]
        )
    return events_master, link_registry


# ---------------------------------------------------------------------------
# Step 2: Load & clean output_posts.csv (supports single file or glob/dir)
# ---------------------------------------------------------------------------
def resolve_input_csvs(path_arg: str, default_pattern: str) -> list[Path]:
    """Support passing a single CSV file, a directory of CSVs, or a glob pattern."""
    p = Path(path_arg)
    if p.is_file():
        return [p]
    if p.is_dir():
        found = sorted(p.glob(default_pattern))
        if found:
            return found
    matched = sorted(Path(m) for m in glob.glob(path_arg))
    return [m for m in matched if m.is_file()]


def load_concat_csvs(paths: list[Path], required_cols: list[str], label: str) -> pd.DataFrame:
    if not paths:
        raise FileNotFoundError(f"Không tìm thấy file CSV đầu vào cho {label}.")
    frames: list[pd.DataFrame] = []
    for fp in paths:
        df = pd.read_csv(fp, dtype=str, encoding="utf-8-sig", keep_default_na=True)
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise ValueError(f"File {fp} thiếu các cột bắt buộc của {label}: {missing}")
        df["_source_file"] = fp.name
        frames.append(df)
        LOGGER.info("Đã đọc %s: %d dòng, %d cột.", fp.name, len(df), len(df.columns))
    return pd.concat(frames, ignore_index=True)


def clean_and_map_posts(
    df_raw: pd.DataFrame,
    events_master: pd.DataFrame,
    link_registry: pd.DataFrame,
    kol_aliases: dict[str, str],
    post_overrides: dict[str, str],
    qa_issues: list[dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Clean posts, handle Reel NaNs safely, normalise text, and map event_id."""
    stats: dict[str, int] = {"posts_raw_rows": len(df_raw)}
    df = df_raw.copy()

    # Clean IDs as strings
    df["post_id"] = df["post_id"].map(clean_id)
    df["author_id"] = df["author_id"].map(clean_id)
    df["post_type"] = df["post_type"].fillna("unknown").astype(str).str.strip().str.lower()
    df["author_name"] = df["author_name"].fillna("").map(lambda x: normalize_unicode(str(x)).strip())
    df["input_author_name"] = df["input_author_name"].fillna("").map(lambda x: normalize_unicode(str(x)).strip())
    df["target_entity"] = df["target_entity"].fillna("").map(lambda x: re.sub(r"\s+", " ", normalize_unicode(str(x))).strip())

    # Drop rows with missing post_id
    empty_pid = df["post_id"] == ""
    if empty_pid.any():
        qa_issues.append(
            {
                "source": "output_posts.csv",
                "severity": "ERROR",
                "entity_id": "post_id_missing",
                "issue_type": "missing_post_id",
                "detail": f"Loại bỏ {int(empty_pid.sum())} dòng bài đăng thiếu post_id.",
            }
        )
        df = df[~empty_pid].copy()

    # Numeric engagement counts
    for col in POST_COUNT_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
    for col in POST_REACT_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")

    # Deduplicate by post_id: prefer row with highest non-null count then highest total_reactions
    df["_non_nulls"] = df.notna().sum(axis=1)
    df["_sort_react"] = df["total_reactions"].fillna(-1).astype(float)
    df = df.sort_values(["post_id", "_non_nulls", "_sort_react"], ascending=[True, False, False])
    n_before = len(df)
    df = df.drop_duplicates(subset=["post_id"], keep="first").reset_index(drop=True)
    stats["posts_dup_removed"] = n_before - len(df)
    df = df.drop(columns=["_non_nulls", "_sort_react"])

    # Parse timestamps
    pub_dt = pd.to_datetime(df["published_time"], errors="coerce")
    bad_ts = pub_dt.isna()
    if bad_ts.any():
        qa_issues.append(
            {
                "source": "output_posts.csv",
                "severity": "WARNING",
                "entity_id": ",".join(df.loc[bad_ts, "post_id"].head(5).tolist()),
                "issue_type": "invalid_published_time",
                "detail": f"Có {int(bad_ts.sum())} bài đăng không parse được published_time.",
            }
        )
    df["published_time_iso"] = pub_dt.dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")
    df["published_date"] = pub_dt.dt.strftime("%Y-%m-%d").fillna("")
    df["published_hour"] = pub_dt.dt.hour.astype("Int64")

    # Reel / missing reaction breakdown handling (NEVER fake 0s for Reels!)
    any_react_present = df[POST_REACT_COLS].notna().any(axis=1)
    df["has_reaction_breakdown"] = any_react_present.astype(int)
    # Only fill missing sub-reactions with 0 if at least one sub-reaction column is populated
    for col in POST_REACT_COLS:
        df.loc[any_react_present & df[col].isna(), col] = 0

    react_sum = df[POST_REACT_COLS].sum(axis=1, min_count=1)
    df["react_breakdown_sum"] = react_sum.astype("Int64")

    denom = react_sum.astype(float).replace(0.0, np.nan)
    df["post_like_ratio"] = (df["react_like"].astype(float) / denom).round(6)
    df["post_love_ratio"] = ((df["react_love"].astype(float) + df["react_care"].astype(float)) / denom).round(6)
    df["post_haha_ratio"] = (df["react_haha"].astype(float) / denom).round(6)
    df["post_angry_ratio"] = (df["react_angry"].astype(float) / denom).round(6)
    df["post_sad_ratio"] = (df["react_sad"].astype(float) / denom).round(6)
    df["post_neg_react_ratio"] = ((df["react_angry"].astype(float) + df["react_sad"].astype(float)) / denom).round(6)

    stats["posts_reel_count"] = int((df["post_type"] == "reel").sum())
    stats["posts_missing_react_breakdown"] = int((df["has_reaction_breakdown"] == 0).sum())

    # Consolidate post text (post_text + shared_text, fallback to text)
    raw_texts: list[str] = []
    for _, row in df.iterrows():
        pt = "" if is_missing(row["post_text"]) else str(row["post_text"]).strip()
        st = "" if is_missing(row["shared_text"]) else str(row["shared_text"]).strip()
        tx = "" if is_missing(row["text"]) else str(row["text"]).strip()
        if pt and st and st != pt:
            combined = f"{pt}\n{st}"
        elif pt:
            combined = pt
        elif st:
            combined = st
        else:
            combined = tx
        raw_texts.append(combined)

    df["raw_text"] = raw_texts
    cleaned_post_text = clean_series(df["raw_text"])
    df["post_text_clean"] = cleaned_post_text["text_clean"]
    df["post_text_plain"] = cleaned_post_text["text_plain"]
    df["post_n_words"] = cleaned_post_text["n_words"]
    df["post_n_emoji"] = cleaned_post_text["n_emoji"]
    df["has_post_text"] = (cleaned_post_text["is_empty_text"] == 0).astype(int)

    # Canonicalise URLs
    post_url_info = df["post_url"].map(canonicalize_fb_url)
    target_url_info = df["target_input"].map(canonicalize_fb_url)
    df["canonical_post_url"] = [x[0] for x in post_url_info]
    df["post_url_token"] = [x[1] for x in post_url_info]
    df["canonical_target_url"] = [x[0] for x in target_url_info]
    df["target_url_token"] = [x[1] for x in target_url_info]
    df["is_group_post"] = [int(a[2] or b[2]) for a, b in zip(post_url_info, target_url_info)]

    # Build lookup maps for 4-tier Event Mapping Waterfall
    url_to_event: dict[str, str] = {}
    token_to_event: dict[str, str] = {}
    for _, lrow in link_registry.iterrows():
        ev_id = str(lrow["event_id"])
        if ev_id == UNMAPPED_EVENT_ID:
            continue
        if lrow["canonical_url"]:
            url_to_event[lrow["canonical_url"]] = ev_id
        if lrow["fb_url_token"]:
            token_to_event[lrow["fb_url_token"]] = ev_id

    entity_to_event: dict[str, str] = {}
    for _, erow in events_master.iterrows():
        ev_id = str(erow["event_id"])
        kol = str(erow["kol_name"])
        if not kol:
            continue
        entity_to_event[strip_accents(kol)] = ev_id
        short_name = re.sub(r"\s*\(.*$", "", kol).strip()
        if short_name:
            entity_to_event.setdefault(strip_accents(short_name), ev_id)
    for alias_key, canonical_kol in kol_aliases.items():
        ck = strip_accents(canonical_kol)
        if ck in entity_to_event:
            entity_to_event[alias_key] = entity_to_event[ck]

    matched_events: list[str] = []
    match_methods: list[str] = []
    for _, row in df.iterrows():
        pid = row["post_id"]
        if pid in post_overrides:
            matched_events.append(post_overrides[pid])
            match_methods.append("override_post_id")
            continue

        ev_id = ""
        method = ""
        # Tier 2a: canonical URL match
        for url_col in ("canonical_target_url", "canonical_post_url"):
            u = row[url_col]
            if u and u in url_to_event:
                ev_id = url_to_event[u]
                method = f"url_match:{url_col}"
                break
        # Tier 2b: extracted FB ID / pfbid / share token match
        if not ev_id:
            for tok in (row["target_url_token"], row["post_url_token"], pid):
                if tok and tok in token_to_event:
                    ev_id = token_to_event[tok]
                    method = "fb_token_match"
                    break
        # Tier 3: target_entity -> kol_aliases -> events_master
        if not ev_id and row["target_entity"]:
            ent_key = strip_accents(row["target_entity"])
            if ent_key in entity_to_event:
                ev_id = entity_to_event[ent_key]
                method = "target_entity_match"
        # Tier 4: unmapped
        if not ev_id:
            ev_id = UNMAPPED_EVENT_ID
            method = "unmapped"
            qa_issues.append(
                {
                    "source": "output_posts.csv",
                    "severity": "WARNING",
                    "entity_id": pid,
                    "issue_type": "unmapped_post",
                    "detail": (
                        f"Không ghép được event_id cho post_id={pid} "
                        f"(target_entity='{row['target_entity']}', author='{row['author_name']}')."
                    ),
                }
            )
        matched_events.append(ev_id)
        match_methods.append(method)

    df["event_id"] = matched_events
    df["event_match_method"] = match_methods

    # Join events_master metadata
    ev_cols = [
        "event_id", "kol_name", "event_name", "domain_code", "domain",
        "event_type", "is_crisis", "anchor_date", "window_start", "window_end",
    ]
    df = df.merge(events_master[ev_cols], on="event_id", how="left")
    df["kol_name"] = df["kol_name"].fillna("")
    df["event_name"] = df["event_name"].fillna("")
    df["domain_code"] = df["domain_code"].fillna(UNKNOWN_DOMAIN_CODE)
    df["domain"] = df["domain"].fillna(UNKNOWN_DOMAIN)
    df["event_type"] = df["event_type"].fillna("Unmapped")
    df["is_crisis"] = df["is_crisis"].fillna(-1).astype(int)
    df["anchor_date"] = df["anchor_date"].fillna("")
    df["window_start"] = df["window_start"].fillna("")
    df["window_end"] = df["window_end"].fillna("")

    # Temporal offset relative to anchor_date
    anchor_dt = pd.to_datetime(df["anchor_date"], errors="coerce")
    pub_date_dt = pd.to_datetime(df["published_date"], errors="coerce")
    df["days_from_anchor"] = (pub_date_dt - anchor_dt).dt.days.astype("Int64")
    df["in_60d_window"] = (
        df["days_from_anchor"].notna()
        & (df["days_from_anchor"] >= -30)
        & (df["days_from_anchor"] <= 30)
    ).astype(int)

    # Flag whether the post is published directly by the KOL
    is_kol_own: list[int] = []
    for _, row in df.iterrows():
        ak = strip_accents(row["author_name"])
        kk = strip_accents(re.sub(r"\s*\(.*$", "", str(row["kol_name"])))
        is_kol_own.append(int(bool(ak and kk and (ak == kk or kk in ak or ak in kk))))
    df["is_kol_own_post"] = is_kol_own

    stats["posts_clean_rows"] = len(df)
    stats["posts_mapped"] = int((df["event_id"] != UNMAPPED_EVENT_ID).sum())
    stats["posts_unmapped"] = int((df["event_id"] == UNMAPPED_EVENT_ID).sum())
    return df, stats


# ---------------------------------------------------------------------------
# Step 3: Load, clean, spam-flag & deduplicate output_comments.csv
# ---------------------------------------------------------------------------
def is_spam_seeding_text(raw_text: str, text_clean: str) -> bool:
    if not raw_text:
        return False
    for pat in _SPAM_PATTERNS:
        if pat.search(raw_text) or pat.search(text_clean):
            return True
    return False


def is_tag_only_comment(raw_text: str, text_clean: str, n_words: int, n_emoji: int) -> bool:
    """Detect pure friend-tagging comments (e.g., 'Karl Rin', 'Ngoc Pham', 'Kiều Chinh')."""
    if n_emoji > 0 or n_words < 2 or n_words > 4:
        return False
    raw = normalize_unicode(raw_text).strip()
    if any(ch in raw for ch in "?!.,:;…/\\()\"'0123456789"):
        return False
    raw_tokens = raw.split()
    if len(raw_tokens) != n_words:
        return False
    # All tokens must start with an uppercase letter (Title Case proper name)
    if not all(tok[0].isupper() for tok in raw_tokens if tok):
        return False
    clean_tokens = text_clean.split()
    if any(tok in _NON_NAME_WORDS for tok in clean_tokens):
        return False
    return True


def detect_near_duplicates_within_post(
    df: pd.DataFrame,
    threshold: float = 0.90,
) -> pd.Series:
    """Flag near-duplicate comments (`>= threshold` similarity) within each post.

    Uses character 3-gram pre-filtering + `difflib.SequenceMatcher` so runtime
    stays fast even on 50k+ comments while catching bot/seeding template clones.
    """
    is_near_dup = np.zeros(len(df), dtype=int)
    if threshold <= 0.0 or threshold > 1.0:
        return pd.Series(is_near_dup, index=df.index)

    for _, grp in df.groupby("post_id", sort=False):
        # Only compare non-empty comments with >= 4 words (short phrases like "xinh quá chị ơi" are naturally shared)
        candidates = grp[(grp["n_words"] >= 4) & (grp["is_exact_text_dup"] == 0)]
        if len(candidates) < 2:
            continue

        # Sort chronologically so the earliest comment is kept as original
        candidates = candidates.sort_values("comment_time_iso", kind="mergesort")
        accepted: list[tuple[str, set[str], int]] = []

        for idx, row in candidates.iterrows():
            txt = str(row["comment_text_plain"])
            if len(txt) < 15:
                continue
            shingles = {txt[i : i + 3] for i in range(len(txt) - 2)}
            txt_len = len(txt)
            matched = False
            for prev_txt, prev_shingles, prev_len in accepted:
                # Length ratio quick bound for SequenceMatcher: 2*min/(len1+len2) >= threshold
                if (2.0 * min(txt_len, prev_len) / (txt_len + prev_len)) < threshold:
                    continue
                # Fast shingle overlap filter
                union_sz = len(shingles | prev_shingles)
                if union_sz == 0:
                    continue
                jaccard = len(shingles & prev_shingles) / union_sz
                if jaccard < max(0.45, threshold - 0.30):
                    continue
                ratio = difflib.SequenceMatcher(None, txt, prev_txt).ratio()
                if ratio >= threshold:
                    matched = True
                    break
            if matched:
                is_near_dup[idx] = 1
            else:
                accepted.append((txt, shingles, txt_len))

    return pd.Series(is_near_dup, index=df.index)


def clean_and_enrich_comments(
    df_raw: pd.DataFrame,
    posts_clean: pd.DataFrame,
    near_dup_threshold: float,
    qa_issues: list[dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Clean comments, normalise Vietnamese text, flag spam/dups, join post/event."""
    stats: dict[str, int] = {"comments_raw_rows": len(df_raw)}
    df = df_raw.copy()

    # Normalise IDs as strings
    df["post_id"] = df["post_id"].map(clean_id)
    df["comment_id"] = df["comment_id"].map(clean_id)
    df["parent_comment_id"] = df["parent_comment_id"].map(clean_id)
    df["commenter_id"] = df["commenter_id"].map(clean_id)
    df["comment_level"] = df["comment_level"].fillna("root").astype(str).str.strip().str.lower()
    df["reply_to_name"] = df["reply_to_name"].fillna("").map(lambda x: normalize_unicode(str(x)).strip())
    df["commenter_name"] = df["commenter_name"].fillna("").map(lambda x: normalize_unicode(str(x)).strip())
    df["comment_text_raw"] = df["comment_text"].fillna("").map(lambda x: normalize_unicode(str(x)))

    # Numeric columns
    df["reply_count"] = pd.to_numeric(df["reply_count"], errors="coerce").fillna(0).round().astype("Int64")
    df["cmt_total_reactions"] = pd.to_numeric(df["cmt_total_reactions"], errors="coerce").round().astype("Int64")
    for col in CMT_REACT_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")

    # Deduplicate by comment_id (keep row with richest metadata)
    df["_non_nulls"] = df.notna().sum(axis=1)
    df["_sort_react"] = df["cmt_total_reactions"].fillna(-1).astype(float)
    df = df.sort_values(["comment_id", "_non_nulls", "_sort_react"], ascending=[True, False, False])
    n_before = len(df)
    has_cid = df["comment_id"] != ""
    df_with_id = df[has_cid].drop_duplicates(subset=["comment_id"], keep="first")
    df_no_id = df[~has_cid].drop_duplicates(subset=["post_id", "commenter_id", "comment_time", "comment_text_raw"], keep="first")
    df = pd.concat([df_with_id, df_no_id], ignore_index=True)
    df = df.drop(columns=["_non_nulls", "_sort_react"])
    stats["comments_dup_id_removed"] = n_before - len(df)

    # Parse timestamps
    cmt_dt = pd.to_datetime(df["comment_time"], errors="coerce")
    bad_ts = cmt_dt.isna()
    if bad_ts.any():
        qa_issues.append(
            {
                "source": "output_comments.csv",
                "severity": "WARNING",
                "entity_id": "comment_time_invalid",
                "issue_type": "invalid_comment_time",
                "detail": f"Có {int(bad_ts.sum())} bình luận không parse được comment_time.",
            }
        )
    df["comment_time_iso"] = cmt_dt.dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")
    df["comment_date"] = cmt_dt.dt.strftime("%Y-%m-%d").fillna("")
    df["comment_hour"] = cmt_dt.dt.hour.astype("Int64")

    # Handle comment reaction NaNs accurately:
    # - When cmt_total_reactions == 0 and all sub-reactions are NaN -> genuine 0s.
    # - When cmt_total_reactions > 0 and all sub-reactions are NaN -> preserve NaN & flag 0.
    any_sub_present = df[CMT_REACT_COLS].notna().any(axis=1)
    is_zero_total = df["cmt_total_reactions"].fillna(-1) == 0
    df["has_cmt_reaction_breakdown"] = (any_sub_present | is_zero_total).astype(int)
    fill_zero_mask = is_zero_total | any_sub_present
    for col in CMT_REACT_COLS:
        df.loc[fill_zero_mask & df[col].isna(), col] = 0

    cmt_sub_sum = df[CMT_REACT_COLS].sum(axis=1, min_count=1).astype(float)
    df["cmt_haha_ratio"] = np.where(cmt_sub_sum > 0, df["cmt_react_haha"].astype(float) / cmt_sub_sum, 0.0)
    df["cmt_angry_ratio"] = np.where(cmt_sub_sum > 0, df["cmt_react_angry"].astype(float) / cmt_sub_sum, 0.0)
    df["cmt_love_ratio"] = np.where(
        cmt_sub_sum > 0,
        (df["cmt_react_love"].astype(float) + df["cmt_react_care"].astype(float)) / cmt_sub_sum,
        0.0,
    )
    df.loc[df["has_cmt_reaction_breakdown"] == 0, ["cmt_haha_ratio", "cmt_angry_ratio", "cmt_love_ratio"]] = np.nan
    for rcol in ("cmt_haha_ratio", "cmt_angry_ratio", "cmt_love_ratio"):
        df[rcol] = df[rcol].round(6)

    # Thread structure features
    root_ids = set(df.loc[df["comment_level"] == "root", "comment_id"])
    df["is_reply"] = (df["comment_level"] != "root").astype(int)
    df["is_orphan_reply"] = ((df["is_reply"] == 1) & (df["parent_comment_id"] == "")).astype(int)
    reply_depth: list[int] = []
    for lvl, pid in zip(df["comment_level"], df["parent_comment_id"]):
        if lvl == "root":
            reply_depth.append(0)
        elif pid and pid in root_ids:
            reply_depth.append(1)
        else:
            reply_depth.append(2)
    df["reply_depth"] = reply_depth

    # Clean Vietnamese text (strip reply_to_name prefix if Facebook prepended it)
    cleaned = clean_series(df["comment_text_raw"], prefixes=df["reply_to_name"])
    cleaned = cleaned.rename(
        columns={
            "text_clean": "comment_text_clean",
            "text_plain": "comment_text_plain",
        }
    )
    for col in cleaned.columns:
        df[col] = cleaned[col].values

    # Noise / Spam / Tag-only / Emoji-only flags
    df["is_spam_seeding"] = [
        int(is_spam_seeding_text(raw, cln))
        for raw, cln in zip(df["comment_text_raw"], df["comment_text_clean"])
    ]
    df["is_punctuation_only"] = ((df["n_words"] == 0) & (df["n_emoji"] == 0)).astype(int)
    df["is_emoji_only"] = ((df["n_words"] == 0) & (df["n_emoji"] > 0)).astype(int)
    df["is_tag_only"] = [
        int(is_tag_only_comment(raw, cln, nw, ne))
        for raw, cln, nw, ne in zip(df["comment_text_raw"], df["comment_text_clean"], df["n_words"], df["n_emoji"])
    ]

    # Exact duplicate text detection:
    # (a) Same commenter repeating identical cleaned text on the same post
    df = df.sort_values(["post_id", "comment_time_iso", "comment_id"], kind="mergesort").reset_index(drop=True)
    non_empty_mask = df["comment_text_plain"] != ""
    dup_same_user = non_empty_mask & df.duplicated(subset=["post_id", "commenter_id", "comment_text_plain"], keep="first")
    # (b) Copy-paste spam across users: identical >= 4-word text repeated >= 3 times on the same post
    text_freq = df.groupby(["post_id", "comment_text_plain"])["comment_id"].transform("count")
    dup_mass_copy = (
        non_empty_mask
        & (df["n_words"] >= 4)
        & (text_freq >= 3)
        & df.duplicated(subset=["post_id", "comment_text_plain"], keep="first")
    )
    df["is_exact_text_dup"] = (dup_same_user | dup_mass_copy).astype(int)

    # Near-duplicate detection within each post
    df["is_near_dup"] = detect_near_duplicates_within_post(df, threshold=near_dup_threshold)

    # Composite usability flags for downstream stages
    df["is_valid_for_nlp"] = (
        (df["is_empty_text"] == 0)
        & (df["is_punctuation_only"] == 0)
        & (df["is_spam_seeding"] == 0)
        & (df["is_tag_only"] == 0)
        & (df["is_exact_text_dup"] == 0)
        & (df["is_near_dup"] == 0)
        & ((df["n_words"] >= 2) | ((df["n_words"] >= 1) & (df["n_emoji"] >= 1)))
    ).astype(int)

    df["is_valid_for_temporal"] = (
        (df["comment_time_iso"] != "")
        & (df["is_spam_seeding"] == 0)
        & (df["is_exact_text_dup"] == 0)
    ).astype(int)

    # Join post + event metadata
    post_meta_cols = [
        "post_id", "event_id", "kol_name", "domain_code", "domain",
        "event_type", "is_crisis", "anchor_date", "post_type",
        "author_id", "published_time_iso",
    ]
    post_meta = posts_clean[post_meta_cols].rename(columns={"author_id": "post_author_id"})
    df = df.merge(post_meta, on="post_id", how="left")

    orphan_post_mask = df["event_id"].isna()
    if orphan_post_mask.any():
        qa_issues.append(
            {
                "source": "output_comments.csv",
                "severity": "WARNING",
                "entity_id": "orphan_comments",
                "issue_type": "comment_without_post",
                "detail": f"Có {int(orphan_post_mask.sum())} bình luận có post_id không nằm trong output_posts.csv.",
            }
        )
    df["event_id"] = df["event_id"].fillna(UNMAPPED_EVENT_ID)
    df["kol_name"] = df["kol_name"].fillna("")
    df["domain_code"] = df["domain_code"].fillna(UNKNOWN_DOMAIN_CODE)
    df["domain"] = df["domain"].fillna(UNKNOWN_DOMAIN)
    df["event_type"] = df["event_type"].fillna("Unmapped")
    df["is_crisis"] = df["is_crisis"].fillna(-1).astype(int)
    df["anchor_date"] = df["anchor_date"].fillna("")
    df["post_type"] = df["post_type"].fillna("unknown")
    df["post_author_id"] = df["post_author_id"].fillna("")
    df["published_time_iso"] = df["published_time_iso"].fillna("")

    df["is_author_reply"] = (
        (df["commenter_id"] != "") & (df["commenter_id"] == df["post_author_id"])
    ).astype(int)

    # Temporal lag metrics
    cmt_ts = pd.to_datetime(df["comment_time_iso"], errors="coerce")
    post_ts = pd.to_datetime(df["published_time_iso"], errors="coerce")
    anchor_ts = pd.to_datetime(df["anchor_date"], errors="coerce")
    cmt_date_ts = pd.to_datetime(df["comment_date"], errors="coerce")

    hours_since = (cmt_ts - post_ts).dt.total_seconds() / 3600.0
    neg_lag = hours_since.notna() & (hours_since < -0.5)
    if neg_lag.any():
        qa_issues.append(
            {
                "source": "output_comments.csv",
                "severity": "INFO",
                "entity_id": "negative_comment_lag",
                "issue_type": "comment_before_post_time",
                "detail": f"Có {int(neg_lag.sum())} bình luận có comment_time sớm hơn published_time > 30 phút (lệch múi giờ/crawler).",
            }
        )
    df["hours_since_post"] = hours_since.round(3)
    df["days_from_anchor"] = (cmt_date_ts - anchor_ts).dt.days.astype("Int64")

    # Drop duplicate original text column name cleanly (keep comment_text as raw, add clean/plain)
    df = df.drop(columns=["comment_text_raw", "post_author_id"])

    # Stats
    stats["comments_clean_rows"] = len(df)
    stats["comments_mapped"] = int((df["event_id"] != UNMAPPED_EVENT_ID).sum())
    stats["comments_unmapped"] = int((df["event_id"] == UNMAPPED_EVENT_ID).sum())
    stats["comments_valid_nlp"] = int(df["is_valid_for_nlp"].sum())
    stats["comments_valid_temporal"] = int(df["is_valid_for_temporal"].sum())
    stats["comments_spam_seeding"] = int(df["is_spam_seeding"].sum())
    stats["comments_tag_only"] = int(df["is_tag_only"].sum())
    stats["comments_emoji_only"] = int(df["is_emoji_only"].sum())
    stats["comments_punctuation_only"] = int(df["is_punctuation_only"].sum())
    stats["comments_exact_text_dup"] = int(df["is_exact_text_dup"].sum())
    stats["comments_near_dup"] = int(df["is_near_dup"].sum())
    stats["comments_orphan_reply"] = int(df["is_orphan_reply"].sum())
    return df, stats


# ---------------------------------------------------------------------------
# Step 4: Automated Data Quality & Coverage Reports
# ---------------------------------------------------------------------------
def build_reports(
    events_master: pd.DataFrame,
    link_registry: pd.DataFrame,
    posts_clean: pd.DataFrame,
    comments_clean: pd.DataFrame,
    post_stats: dict[str, int],
    cmt_stats: dict[str, int],
    qa_issues: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Build Stage 1 QA tables for `outputs/tables/`."""
    # 1. Event coverage table (all 36 events)
    link_counts = (
        link_registry[link_registry["is_duplicate_url"] == 0]
        .groupby("event_id")
        .size()
        .rename("n_links_in_excel")
    )
    post_agg = (
        posts_clean[posts_clean["event_id"] != UNMAPPED_EVENT_ID]
        .groupby("event_id")
        .agg(
            n_posts_scraped=("post_id", "count"),
            n_reels=("post_type", lambda s: int((s == "reel").sum())),
            n_posts_with_react_breakdown=("has_reaction_breakdown", "sum"),
            n_posts_in_60d_window=("in_60d_window", "sum"),
            sum_post_reactions=("total_reactions", "sum"),
            sum_post_comments_reported=("total_comments", "sum"),
        )
    )
    cmt_agg = (
        comments_clean[comments_clean["event_id"] != UNMAPPED_EVENT_ID]
        .groupby("event_id")
        .agg(
            n_comments_scraped=("comment_id", "count"),
            n_comments_valid_nlp=("is_valid_for_nlp", "sum"),
            n_comments_spam=("is_spam_seeding", "sum"),
            n_unique_commenters=("commenter_id", "nunique"),
            n_active_comment_days=("comment_date", "nunique"),
            first_comment_date=("comment_date", "min"),
            last_comment_date=("comment_date", "max"),
        )
    )

    ev_cov = events_master[
        ["event_id", "kol_name", "domain", "event_type", "is_crisis", "anchor_date", "assignee", "metadata_status"]
    ].copy()
    ev_cov = ev_cov.merge(link_counts, on="event_id", how="left")
    ev_cov = ev_cov.merge(post_agg, on="event_id", how="left")
    ev_cov = ev_cov.merge(cmt_agg, on="event_id", how="left")

    int_fill_cols = [
        "n_links_in_excel", "n_posts_scraped", "n_reels", "n_posts_with_react_breakdown",
        "n_posts_in_60d_window", "sum_post_reactions", "sum_post_comments_reported",
        "n_comments_scraped", "n_comments_valid_nlp", "n_comments_spam",
        "n_unique_commenters", "n_active_comment_days",
    ]
    for col in int_fill_cols:
        ev_cov[col] = pd.to_numeric(ev_cov[col], errors="coerce").fillna(0).astype(int)
    ev_cov["first_comment_date"] = ev_cov["first_comment_date"].fillna("")
    ev_cov["last_comment_date"] = ev_cov["last_comment_date"].fillna("")
    ev_cov["ready_for_modeling"] = (
        (ev_cov["metadata_status"] == "complete")
        & (ev_cov["n_posts_scraped"] >= 3)
        & (ev_cov["n_comments_valid_nlp"] >= 30)
    ).astype(int)

    # 2. Domain summary table
    dom_summary = (
        ev_cov.groupby("domain", as_index=False)
        .agg(
            n_events_total=("event_id", "count"),
            n_events_complete=("metadata_status", lambda s: int((s == "complete").sum())),
            n_drama=("is_crisis", lambda s: int((s == 1).sum())),
            n_positive=("is_crisis", lambda s: int((s == 0).sum())),
            n_links_in_excel=("n_links_in_excel", "sum"),
            n_posts_scraped=("n_posts_scraped", "sum"),
            n_reels=("n_reels", "sum"),
            n_comments_scraped=("n_comments_scraped", "sum"),
            n_comments_valid_nlp=("n_comments_valid_nlp", "sum"),
            n_events_ready=("ready_for_modeling", "sum"),
        )
        .sort_values("domain")
        .reset_index(drop=True)
    )

    # 3. Overall Data Quality Summary table
    n_posts = max(len(posts_clean), 1)
    n_cmts = max(len(comments_clean), 1)
    summary_rows = [
        ("events", "total_events_in_registry", len(events_master), "Tổng số sự kiện trong sheet 36_Ground_Truth_Events"),
        ("events", "events_complete_metadata", int((events_master["metadata_status"] == "complete").sum()), "Đủ kol_name, event_name, anchor_date"),
        ("events", "events_incomplete_metadata", int((events_master["metadata_status"] != "complete").sum()), "Thiếu thông tin cần bổ sung trước khi cào đủ"),
        ("events", "events_drama_complete", int(((events_master["metadata_status"] == "complete") & (events_master["is_crisis"] == 1)).sum()), "Số sự kiện Drama hoàn chỉnh"),
        ("events", "events_positive_complete", int(((events_master["metadata_status"] == "complete") & (events_master["is_crisis"] == 0)).sum()), "Số sự kiện Positive hoàn chỉnh"),
        ("events", "events_with_scraped_posts", int((ev_cov["n_posts_scraped"] > 0).sum()), "Số sự kiện đã có dữ liệu bài đăng cào về"),
        ("events", "events_ready_for_modeling", int(ev_cov["ready_for_modeling"].sum()), "Đủ >=3 bài và >=30 bình luận NLP sạch"),
        ("links", "unique_links_in_excel", int((link_registry["is_duplicate_url"] == 0).sum()), "Tổng link duy nhất từ các tab thành viên"),
        ("links", "duplicate_links_in_excel", int(link_registry["is_duplicate_url"].sum()), "Số link bị lặp trong links.xlsx"),
        ("links", "group_links_in_excel", int(link_registry["is_group_url"].sum()), "Số link thuộc Facebook Group"),
        ("posts", "posts_raw_rows", post_stats["posts_raw_rows"], "Tổng dòng đọc từ output_posts.csv"),
        ("posts", "posts_dup_removed", post_stats["posts_dup_removed"], "Số bài trùng post_id bị loại"),
        ("posts", "posts_clean_rows", post_stats["posts_clean_rows"], "Tổng bài duy nhất sau làm sạch"),
        ("posts", "posts_mapped_to_event", post_stats["posts_mapped"], "Số bài ghép được event_id"),
        ("posts", "posts_unmapped", post_stats["posts_unmapped"], "Số bài chưa ghép được event_id (xem posts_unmapped.csv)"),
        ("posts", "posts_reel_count", post_stats["posts_reel_count"], f"Tỷ lệ Reel: {post_stats['posts_reel_count'] / n_posts:.1%}"),
        ("posts", "posts_missing_react_breakdown", post_stats["posts_missing_react_breakdown"], "Giữ nguyên NaN + cờ has_reaction_breakdown=0"),
        ("posts", "posts_without_text", int((posts_clean["has_post_text"] == 0).sum()), "Bài chỉ có ảnh/video không có caption"),
        ("comments", "comments_raw_rows", cmt_stats["comments_raw_rows"], "Tổng dòng đọc từ output_comments.csv"),
        ("comments", "comments_dup_id_removed", cmt_stats["comments_dup_id_removed"], "Số bình luận trùng comment_id bị loại"),
        ("comments", "comments_clean_rows", cmt_stats["comments_clean_rows"], "Tổng bình luận duy nhất"),
        ("comments", "comments_mapped_to_event", cmt_stats["comments_mapped"], "Số bình luận thuộc sự kiện đã map"),
        ("comments", "comments_unmapped", cmt_stats["comments_unmapped"], "Số bình luận thuộc bài unmapped"),
        ("comments", "comments_valid_for_nlp", cmt_stats["comments_valid_nlp"], f"Tỷ lệ giữ lại cho NLP: {cmt_stats['comments_valid_nlp'] / n_cmts:.1%}"),
        ("comments", "comments_valid_for_temporal", cmt_stats["comments_valid_temporal"], f"Tỷ lệ giữ lại cho chuỗi thời gian: {cmt_stats['comments_valid_temporal'] / n_cmts:.1%}"),
        ("comments", "comments_spam_seeding", cmt_stats["comments_spam_seeding"], "Affiliate Shopee/seeding/link rác"),
        ("comments", "comments_tag_only", cmt_stats["comments_tag_only"], "Chỉ tag tên bạn bè không có nội dung"),
        ("comments", "comments_emoji_only", cmt_stats["comments_emoji_only"], "Chỉ có emoji (dùng cho Stage 2, loại ở BERTopic)"),
        ("comments", "comments_punctuation_only", cmt_stats["comments_punctuation_only"], "Chỉ có dấu chấm / ký tự rác / rỗng"),
        ("comments", "comments_exact_text_dup", cmt_stats["comments_exact_text_dup"], "Trùng nội dung y hệt cùng user hoặc spam >=3 lần"),
        ("comments", "comments_near_dup", cmt_stats["comments_near_dup"], "Trùng gần đúng (>= ngưỡng similarity) trong cùng bài"),
        ("comments", "comments_orphan_reply", cmt_stats["comments_orphan_reply"], "Reply cấp 2+ bị thiếu parent_comment_id"),
        ("qa", "qa_error_count", sum(1 for x in qa_issues if x["severity"] == "ERROR"), "Số lỗi mức ERROR cần nhóm xử lý"),
        ("qa", "qa_warning_count", sum(1 for x in qa_issues if x["severity"] == "WARNING"), "Số cảnh báo mức WARNING cần kiểm tra"),
    ]
    dq_summary = pd.DataFrame(summary_rows, columns=["category", "metric", "value", "notes"])

    qa_df = pd.DataFrame(qa_issues, columns=["source", "severity", "entity_id", "issue_type", "detail"])
    if not qa_df.empty:
        sev_order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
        qa_df["_ord"] = qa_df["severity"].map(sev_order).fillna(3)
        qa_df = qa_df.sort_values(["_ord", "source", "issue_type"]).drop(columns=["_ord"]).reset_index(drop=True)

    json_summary = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "metrics": {row[1]: row[2] for row in summary_rows},
        "qa_counts": {
            "ERROR": sum(1 for x in qa_issues if x["severity"] == "ERROR"),
            "WARNING": sum(1 for x in qa_issues if x["severity"] == "WARNING"),
            "INFO": sum(1 for x in qa_issues if x["severity"] == "INFO"),
        },
    }
    return dq_summary, ev_cov, dom_summary, qa_df, json_summary


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stage 1: Làm sạch, khử trùng lặp, ghép nhãn sự kiện và xuất báo cáo QA."
    )
    parser.add_argument(
        "--posts-path",
        default=str(RAW_DIR / "output_posts.csv"),
        help="Đường dẫn tới output_posts.csv, thư mục chứa nhiều file posts*.csv, hoặc glob pattern.",
    )
    parser.add_argument(
        "--comments-path",
        default=str(RAW_DIR / "output_comments.csv"),
        help="Đường dẫn tới output_comments.csv, thư mục chứa nhiều file comments*.csv, hoặc glob pattern.",
    )
    parser.add_argument(
        "--links-path",
        default="",
        help="Đường dẫn tới links.xlsx (mặc định tự tìm data/raw/links.xlsx hoặc data/raw/links (1).xlsx).",
    )
    parser.add_argument(
        "--out-dir",
        default=str(PROCESSED_DIR),
        help="Thư mục lưu dữ liệu sạch (mặc định: data/processed).",
    )
    parser.add_argument(
        "--tables-dir",
        default=str(TABLES_DIR),
        help="Thư mục lưu bảng báo cáo QA (mặc định: outputs/tables).",
    )
    parser.add_argument(
        "--config-dir",
        default=str(CONFIG_DIR),
        help="Thư mục chứa file cấu hình alias/override (mặc định: configs).",
    )
    parser.add_argument(
        "--near-dup-threshold",
        type=float,
        default=0.90,
        help="Ngưỡng độ tương đồng [0, 1] để gắn cờ bình luận gần trùng trong cùng bài (mặc định: 0.90).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Thoát với mã lỗi khác 0 nếu có bài đăng unmapped hoặc lỗi QA mức ERROR.",
    )
    return parser.parse_args()


def resolve_links_path(arg: str) -> Path:
    if arg:
        p = Path(arg)
        if not p.exists():
            raise FileNotFoundError(f"Không tìm thấy file Excel tại: {p}")
        return p
    for candidate in (RAW_DIR / "links.xlsx", RAW_DIR / "links (1).xlsx"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "Không tìm thấy data/raw/links.xlsx (hoặc data/raw/links (1).xlsx). "
        "Hãy copy file Excel vào data/raw/ hoặc truyền --links-path."
    )


def main() -> int:
    args = parse_args()
    ensure_dirs()

    out_dir = Path(args.out_dir)
    tables_dir = Path(args.tables_dir)
    config_dir = Path(args.config_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    qa_issues: list[dict[str, Any]] = []

    # 1. Load configs & links.xlsx
    links_path = resolve_links_path(args.links_path)
    kol_aliases = load_kol_aliases(config_dir)
    event_overrides = load_event_overrides(config_dir)
    post_overrides = load_post_event_overrides(config_dir)

    LOGGER.info("Bước 1/4: Đọc & chuẩn hóa ground truth từ %s ...", links_path)
    events_master, link_registry = build_events_and_links(
        links_path=links_path,
        kol_aliases=kol_aliases,
        event_overrides=event_overrides,
        qa_issues=qa_issues,
    )

    # 2. Load & clean posts
    LOGGER.info("Bước 2/4: Đọc & làm sạch dữ liệu bài đăng ...")
    post_files = resolve_input_csvs(args.posts_path, "*posts*.csv")
    df_posts_raw = load_concat_csvs(post_files, POST_REQUIRED_COLS, "output_posts")
    posts_clean, post_stats = clean_and_map_posts(
        df_raw=df_posts_raw,
        events_master=events_master,
        link_registry=link_registry,
        kol_aliases=kol_aliases,
        post_overrides=post_overrides,
        qa_issues=qa_issues,
    )

    # 3. Load & clean comments
    LOGGER.info("Bước 3/4: Đọc, làm sạch & khử trùng lặp bình luận ...")
    cmt_files = resolve_input_csvs(args.comments_path, "*comments*.csv")
    df_cmts_raw = load_concat_csvs(cmt_files, COMMENT_REQUIRED_COLS, "output_comments")
    comments_clean, cmt_stats = clean_and_enrich_comments(
        df_raw=df_cmts_raw,
        posts_clean=posts_clean,
        near_dup_threshold=args.near_dup_threshold,
        qa_issues=qa_issues,
    )

    # 4. Generate QA reports
    LOGGER.info("Bước 4/4: Xuất dữ liệu sạch & báo cáo chất lượng dữ liệu ...")
    dq_summary, ev_cov, dom_summary, qa_df, json_summary = build_reports(
        events_master=events_master,
        link_registry=link_registry,
        posts_clean=posts_clean,
        comments_clean=comments_clean,
        post_stats=post_stats,
        cmt_stats=cmt_stats,
        qa_issues=qa_issues,
    )

    # Save processed datasets (UTF-8 with BOM for seamless Vietnamese Excel viewing)
    events_master.to_csv(out_dir / EVENTS_MASTER_FILE, index=False, encoding="utf-8-sig")
    link_registry.to_csv(out_dir / LINK_REGISTRY_FILE, index=False, encoding="utf-8-sig")
    posts_clean.to_csv(out_dir / POSTS_CLEAN_FILE, index=False, encoding="utf-8-sig")
    comments_clean.to_csv(out_dir / COMMENTS_CLEAN_FILE, index=False, encoding="utf-8-sig")

    posts_unmapped = posts_clean[posts_clean["event_id"] == UNMAPPED_EVENT_ID]
    comments_unmapped = comments_clean[comments_clean["event_id"] == UNMAPPED_EVENT_ID]
    posts_unmapped.to_csv(out_dir / POSTS_UNMAPPED_FILE, index=False, encoding="utf-8-sig")
    comments_unmapped.to_csv(out_dir / COMMENTS_UNMAPPED_FILE, index=False, encoding="utf-8-sig")

    # Save QA tables
    dq_summary.to_csv(tables_dir / "stage_01_data_quality_summary.csv", index=False, encoding="utf-8-sig")
    ev_cov.to_csv(tables_dir / "stage_01_event_coverage.csv", index=False, encoding="utf-8-sig")
    dom_summary.to_csv(tables_dir / "stage_01_domain_summary.csv", index=False, encoding="utf-8-sig")
    qa_df.to_csv(tables_dir / "stage_01_qa_issues.csv", index=False, encoding="utf-8-sig")
    with open(tables_dir / "stage_01_summary.json", "w", encoding="utf-8") as f:
        json.dump(json_summary, f, ensure_ascii=False, indent=2)

    # Concise console summary
    LOGGER.info("============================================================")
    LOGGER.info("HOÀN TẤT STAGE 1")
    LOGGER.info(
        "Events   : %d tổng | %d hoàn chỉnh | %d đã có bài cào",
        len(events_master),
        int((events_master["metadata_status"] == "complete").sum()),
        int((ev_cov["n_posts_scraped"] > 0).sum()),
    )
    LOGGER.info(
        "Posts    : %d sạch (%d mapped, %d unmapped, %d reel thiếu react_*)",
        post_stats["posts_clean_rows"],
        post_stats["posts_mapped"],
        post_stats["posts_unmapped"],
        post_stats["posts_missing_react_breakdown"],
    )
    LOGGER.info(
        "Comments : %d sạch | %d hợp lệ NLP (%.1f%%) | %d spam | %d tag-only | %d near-dup",
        cmt_stats["comments_clean_rows"],
        cmt_stats["comments_valid_nlp"],
        100.0 * cmt_stats["comments_valid_nlp"] / max(cmt_stats["comments_clean_rows"], 1),
        cmt_stats["comments_spam_seeding"],
        cmt_stats["comments_tag_only"],
        cmt_stats["comments_near_dup"],
    )
    LOGGER.info(
        "QA Issues: %d ERROR | %d WARNING | %d INFO -> %s",
        json_summary["qa_counts"]["ERROR"],
        json_summary["qa_counts"]["WARNING"],
        json_summary["qa_counts"]["INFO"],
        tables_dir / "stage_01_qa_issues.csv",
    )
    LOGGER.info("============================================================")

    if args.strict and (json_summary["qa_counts"]["ERROR"] > 0 or post_stats["posts_unmapped"] > 0):
        LOGGER.error("Chế độ --strict phát hiện lỗi ERROR hoặc bài đăng unmapped.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
