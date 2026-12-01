"""Vietnamese social-media text normalisation (shared by Stage 1, 3, 4).

Design goals
------------
* Deterministic and dependency-free (only `re` + `unicodedata`) so every member
  gets byte-identical output.
* Produces two views of each text:
    - ``text_clean``: NFC unicode, lower-case, URLs / phone numbers / mentions
      removed, teencode expanded, elongations reduced, emoticons converted to
      emoji, **emoji kept** (one per run). Suitable for social-media-aware
      transformers (ViSoBERT, PhoBERT-v2 with emoji) and LLM prompts.
    - ``text_plain``: same as ``text_clean`` but every emoji is replaced by a
      Vietnamese category word (``haha``, ``yêu_thích``, ``buồn``...). Suitable
      for TF-IDF, BERTopic c-TF-IDF, lexicon methods.
* Also returns lightweight lexical signals (emoji categories, laugh tokens,
  toxic words, question / exclamation marks) that Stage 2/3 reuse as features.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Iterable, Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Emoji & emoticons
# ---------------------------------------------------------------------------
EMOJI_CATEGORIES: dict[str, str] = {
    "laugh": "😂🤣😆😁😄😃😀😅😹😝😜😛🤪",
    "love": "❤♥💖💕💗💓💞💘💝😍🥰😘😻💜💙💚💛🧡🤍🫶💟❣😚😙",
    "sad": "😢😭😞😔😟🥺😿💔☹🙁😥😪😓😩😫",
    "angry": "😡😠🤬👿💢🖕😤👎",
    "mock": "🙄😏🤡💩🙃😒😑🤨🫠🐸🤭😐😶",
    "surprise": "😮😯😲😱😳🤯😨😰🫢😦😧",
    "positive": "👍👏🙌💯🔥✨🎉🥳🌟⭐💪🙏🤝🫡🏆🥇🎊😊☺🙂😇🤗",
}
EMOJI_CATEGORY_WORD: dict[str, str] = {
    "laugh": "haha",
    "love": "yêu_thích",
    "sad": "buồn",
    "angry": "phẫn_nộ",
    "mock": "mỉa_mai",
    "surprise": "bất_ngờ",
    "positive": "tuyệt_vời",
}
EMO_COLUMNS: list[str] = [f"emo_{c}" for c in EMOJI_CATEGORIES]

_EMOJI_TO_CAT: dict[str, str] = {}
for _cat, _chars in EMOJI_CATEGORIES.items():
    for _ch in _chars:
        _EMOJI_TO_CAT[_ch] = _cat

_EMOJI_CHAR_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"  # pictographs, emoticons, transport, symbols & pictographs ext
    "\U00002600-\U000027BF"  # misc symbols + dingbats
    "\U00002B00-\U00002BFF"  # arrows / stars
    "\U0001F1E6-\U0001F1FF"  # flags
    "\u203C\u2049\u2122\u2139\u2194-\u21AA\u231A-\u23FF\u24C2\u25AA-\u25FE\u2934\u2935\u3030\u303D\u3297\u3299"
    "]"
)
# Joiners / variation selectors / skin tones / tags: dropped silently
_EMOJI_MODIFIERS_RE = re.compile("[\u200d\ufe0e\ufe0f\U0001F3FB-\U0001F3FF\U000E0020-\U000E007F\u20e3]")
_INVISIBLE_RE = re.compile("[\u200b\u200c\u200e\u200f\u2060\ufeff\u00ad]")

# Emoticons -> representative emoji (processed on original-case text, longest first)
_EMOTICONS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"[=:;]\){2,}|[=:;]\]{2,}|:v\b|:V\b|=D\b|:D\b|xD\b|XD\b"), "😂"),
    (re.compile(r"<3+"), "❤"),
    (re.compile(r"[=:;]'?\({1,}|T_T|T\.T|ToT|;_;"), "😢"),
    (re.compile(r"-_-|-\.-|=\.=|-,-|\._\."), "😒"),
    (re.compile(r"\^_?\^|[=:;]\)(?!\))|:3\b"), "🙂"),
    (re.compile(r":O\b|:o\b|O_O|o_O|O_o"), "😮"),
]

# ---------------------------------------------------------------------------
# Regexes for noise
# ---------------------------------------------------------------------------
_URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b\S+\.(?:com|vn|net|org|me|ly|link|io)(?:/\S*)?\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.-]?\d){8,10}(?!\d)")
_MENTION_RE = re.compile(r"@[\w.]+")
_HASHTAG_RE = re.compile(r"#(\w+)")
_LAUGH_RE = re.compile(
    r"(?<!\w)(?:k{2,}|(?:ha|he|hi|hj|ka|ke|há|hí|hé){2,}[hk]?|hahah?|hihih?|hehe)(?!\w)"
)
_ELONGATION_RE = re.compile(r"([^\W\d_])\1{2,}")
_MULTI_DOT_RE = re.compile(r"\.{2,}|…+")
_MULTI_EXCL_RE = re.compile(r"!{2,}")
_MULTI_QUES_RE = re.compile(r"\?{2,}")
_DISALLOWED_RE = re.compile(r"[^\w\s.,!?…" + "\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2764\u2665\u2763" + "]")
_SPACES_RE = re.compile(r"\s+")
_HAS_LETTER_RE = re.compile(r"[^\W\d_]")

# ---------------------------------------------------------------------------
# Old-style vs new-style tone mark placement (normalise to "òa/úy" style)
# Only at syllable end; "qu" is excluded because "u" belongs to the consonant.
# ---------------------------------------------------------------------------
_TONE_MAP: dict[str, str] = {
    "oà": "òa", "oá": "óa", "oả": "ỏa", "oã": "õa", "oạ": "ọa",
    "oè": "òe", "oé": "óe", "oẻ": "ỏe", "oẽ": "õe", "oẹ": "ọe",
    "uỳ": "ùy", "uý": "úy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy",
}
_TONE_RE = re.compile(r"(?<!q)(" + "|".join(_TONE_MAP) + r")(?!\w)")

# ---------------------------------------------------------------------------
# Teencode dictionary (conservative: only unambiguous abbreviations)
# ---------------------------------------------------------------------------
TEENCODE: dict[str, str] = {
    # phủ định
    "k": "không", "ko": "không", "kh": "không", "khg": "không", "hok": "không",
    "hông": "không", "hem": "không", "khum": "không", "khôg": "không", "kô": "không",
    "hk": "không", "khong": "không", "kp": "không phải", "hum nay": "hôm nay",
    # được / với / vợ chồng
    "dc": "được", "đc": "được", "dk": "được", "đk": "được", "duoc": "được", "đươc": "được",
    "vs": "với", "ck": "chồng", "chồg": "chồng", "vk": "vợ",
    # đại từ / người
    "mn": "mọi người", "mng": "mọi người", "mọi ng": "mọi người", "ng": "người", "ngta": "người ta",
    "mk": "mình", "mik": "mình", "mìh": "mình", "mềnh": "mình", "ae": "anh em", "ny": "người yêu",
    "gđ": "gia đình", "cđm": "cộng đồng mạng", "cdm": "cộng đồng mạng",
    # hỏi / trạng từ
    "j": "gì", "ji": "gì", "z": "vậy", "dz": "vậy", "v": "vậy", "zậy": "vậy", "ntn": "như thế nào",
    "sao z": "sao vậy", "bh": "bây giờ", "bjo": "bây giờ", "hnay": "hôm nay", "hqua": "hôm qua",
    "cx": "cũng", "cg": "cũng", "cũg": "cũng", "r": "rồi", "rùi": "rồi", "ròi": "rồi",
    "nma": "nhưng mà", "nhma": "nhưng mà", "trc": "trước", "ms": "mới", "lun": "luôn", "luon": "luôn",
    "wá": "quá", "qá": "quá", "wa": "quá", "nhìu": "nhiều", "nhiu": "nhiều", "trùi": "trời",
    "đag": "đang", "bth": "bình thường", "đhs": "không hiểu sao", "lquan": "liên quan",
    # động từ
    "bít": "biết", "bik": "biết", "bt": "biết", "thik": "thích", "thick": "thích", "iu": "yêu",
    "iêu": "yêu", "lm": "làm", "ns": "nói", "nch": "nói chuyện", "tl": "trả lời", "ib": "nhắn tin",
    "inb": "nhắn tin", "nt": "nhắn tin", "kt": "kiểm tra", "xl": "xin lỗi", "sr": "xin lỗi",
    "sorry": "xin lỗi", "tks": "cảm ơn", "thanks": "cảm ơn", "thank": "cảm ơn", "thx": "cảm ơn",
    "camon": "cảm ơn", "cám ơn": "cảm ơn",
    # mạng xã hội / kinh doanh
    "cmt": "bình luận", "stt": "trạng thái", "fb": "facebook", "ad": "admin", "sp": "sản phẩm",
    "qc": "quảng cáo", "qcao": "quảng cáo", "ctv": "cộng tác viên", "đt": "điện thoại", "sđt": "số điện thoại",
    "kq": "kết quả", "livestream": "livestream", "live": "livestream",
    # cảm thán
    "ok": "ok", "oke": "ok", "okie": "ok", "oki": "ok", "okela": "ok", "okê": "ok",
    "hix": "huhu", "hic": "huhu", "huhu": "huhu", "uh": "ừ", "uk": "ừ", "uhm": "ừ", "ừm": "ừ",
    "ạk": "à", "ak": "à",
}
_TEENCODE_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(TEENCODE, key=len, reverse=True)) + r")(?!\w)"
)

TOXIC_WORDS: list[str] = [
    "đm", "dm", "đmm", "dmm", "đcm", "dcm", "vcl", "vkl", "clgt", "cl", "cc", "đéo", "đếch", "éo",
    "địt", "đjt", "lồn", "l0n", "cặc", "buồi", "đĩ", "óc chó", "ngu", "ngu học", "mẹ mày", "con chó",
    "súc vật", "cút", "khốn nạn", "mất dạy", "rác rưởi", "thất đức",
]
_TOXIC_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(w) for w in sorted(TOXIC_WORDS, key=len, reverse=True)) + r")(?!\w)"
)

CLEAN_FEATURE_COLUMNS: list[str] = [
    "text_clean", "text_plain", "n_words", "n_chars", "n_emoji", *EMO_COLUMNS,
    "n_laugh_token", "n_toxic", "n_question", "n_exclaim", "has_url", "is_empty_text",
]


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def normalize_unicode(text: str) -> str:
    """NFC normalisation + removal of invisible characters."""
    text = unicodedata.normalize("NFC", text)
    return _INVISIBLE_RE.sub("", text)


def normalize_tone_marks(text: str) -> str:
    """Normalise new-style tone placement (hoà, thuý) to old-style (hòa, thúy)."""
    return _TONE_RE.sub(lambda m: _TONE_MAP[m.group(1)], text)


def expand_teencode(text: str) -> str:
    return _TEENCODE_RE.sub(lambda m: TEENCODE[m.group(1)], text)


def _process_emoji(text: str) -> tuple[str, str, dict[str, int], int]:
    """Return (text_with_emoji, text_with_words, category_counts, n_emoji)."""
    text = _EMOJI_MODIFIERS_RE.sub("", text)
    counts = {c: 0 for c in EMOJI_CATEGORIES}
    n_emoji = 0
    out_clean: list[str] = []
    out_plain: list[str] = []
    last_emoji: Optional[str] = None
    last_word: Optional[str] = None
    for ch in text:
        if _EMOJI_CHAR_RE.match(ch) or ch in _EMOJI_TO_CAT:
            n_emoji += 1
            cat = _EMOJI_TO_CAT.get(ch)
            if cat:
                counts[cat] += 1
            if ch != last_emoji:
                out_clean.append(f" {ch} ")
            last_emoji = ch
            word = EMOJI_CATEGORY_WORD.get(cat) if cat else None
            if word and word != last_word:
                out_plain.append(f" {word} ")
            last_word = word if word else last_word
            continue
        if not ch.isspace():
            last_emoji = None
            last_word = None
        out_clean.append(ch)
        out_plain.append(ch)
    return "".join(out_clean), "".join(out_plain), counts, n_emoji


def clean_text(raw: object, strip_prefix: object = None) -> dict:
    """Clean one Vietnamese social-media text and extract lexical signals.

    Parameters
    ----------
    raw:
        Original text (may be NaN/None).
    strip_prefix:
        Optional name (e.g. ``reply_to_name``) that Facebook prepends to replies;
        removed when the text starts with it.
    """
    result = {c: 0 for c in CLEAN_FEATURE_COLUMNS}
    result["text_clean"] = ""
    result["text_plain"] = ""
    if _is_missing(raw):
        result["is_empty_text"] = 1
        return result

    text = normalize_unicode(str(raw)).strip()
    if not _is_missing(strip_prefix):
        prefix = normalize_unicode(str(strip_prefix)).strip()
        if prefix and text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].lstrip(" ,:-–")

    result["n_question"] = text.count("?")
    result["n_exclaim"] = text.count("!")

    has_url = bool(_URL_RE.search(text))
    text = _URL_RE.sub(" ", text)
    text = _EMAIL_RE.sub(" ", text)
    text = _PHONE_RE.sub(" ", text)
    text = _MENTION_RE.sub(" ", text)

    for pattern, emoji_char in _EMOTICONS:
        text = pattern.sub(f" {emoji_char} ", text)

    text = text.lower()
    text = _HASHTAG_RE.sub(r"\1", text)

    n_laugh = len(_LAUGH_RE.findall(text))
    text = _LAUGH_RE.sub(" haha ", text)

    text = _ELONGATION_RE.sub(r"\1", text)
    text = _MULTI_DOT_RE.sub(" … ", text)
    text = _MULTI_EXCL_RE.sub("!", text)
    text = _MULTI_QUES_RE.sub("?", text)

    text = expand_teencode(text)
    text = normalize_tone_marks(text)

    text_clean, text_plain, emo_counts, n_emoji = _process_emoji(text)
    text_clean = _SPACES_RE.sub(" ", _DISALLOWED_RE.sub(" ", text_clean)).strip()
    text_plain = _SPACES_RE.sub(" ", _DISALLOWED_RE.sub(" ", text_plain))
    text_plain = _SPACES_RE.sub(" ", _EMOJI_CHAR_RE.sub(" ", text_plain)).strip()

    word_tokens = [t for t in text_clean.split() if _HAS_LETTER_RE.search(t)]
    result.update(
        {
            "text_clean": text_clean,
            "text_plain": text_plain,
            "n_words": len(word_tokens),
            "n_chars": len(text_clean),
            "n_emoji": n_emoji,
            "n_laugh_token": n_laugh,
            "n_toxic": len(_TOXIC_RE.findall(text_clean)),
            "has_url": int(has_url),
            "is_empty_text": int(len(word_tokens) == 0),
        }
    )
    for cat, cnt in emo_counts.items():
        result[f"emo_{cat}"] = cnt
    return result


def clean_series(texts: Iterable, prefixes: Optional[Iterable] = None) -> pd.DataFrame:
    """Vectorised wrapper: returns a DataFrame with ``CLEAN_FEATURE_COLUMNS``."""
    texts = list(texts)
    prefixes = list(prefixes) if prefixes is not None else [None] * len(texts)
    if len(prefixes) != len(texts):
        raise ValueError("texts and prefixes must have the same length")
    rows = [clean_text(t, p) for t, p in zip(texts, prefixes)]
    return pd.DataFrame(rows, columns=CLEAN_FEATURE_COLUMNS)
