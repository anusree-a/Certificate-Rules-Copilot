"""Deterministic cleaning: dates, serials, SWL, intervals, jurisdiction. No LLM."""
import re
from datetime import date, datetime, timedelta
from dateutil import parser as dparser

MISSING = {"", "n/a", "na", "-", "--", "nil", "none", "null", "tbc", "tbd", "?", "nan"}


def clean_text(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def clean_serial(v) -> str | None:
    s = clean_text(v).upper()
    return None if s.lower() in MISSING else s


def parse_date(v, flags: list | None = None) -> date | None:
    """Returns a date or None. Appends flag codes (e.g. AMBIGUOUS_DATE) to `flags`."""
    flags = flags if flags is not None else []
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < float(v) < 80000:  # Excel serial
        return (datetime(1899, 12, 30) + timedelta(days=float(v))).date()
    s = clean_text(v)
    if s.lower() in MISSING:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    if re.fullmatch(r"\d{5}", s):  # Excel serial stored as text
        return (datetime(1899, 12, 30) + timedelta(days=int(s))).date()
    m = re.fullmatch(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", s)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2}|\d{4})", s)
        if m:
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            y = y + 2000 if y < 100 else y
            if a <= 12 and b <= 12 and a != b:
                flags.append("AMBIGUOUS_DATE")  # read as dd/mm (UAE convention)
            if b > 12 and a <= 12:  # clearly mm/dd
                flags.append("MMDD_ASSUMED")
                return date(y, a, b)
            return date(y, b, a)
        if re.search(r"[A-Za-z]{3}", s):
            return dparser.parse(s, dayfirst=True, default=datetime(1900, 1, 1)).date() if re.search(r"\d", s) else None
    except (ValueError, OverflowError):
        return None
    return None


def parse_months(v) -> int | None:
    s = clean_text(v).lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(m|mo|mon|month|months|y|yr|yrs|year|years)?\b", s)
    if not m:
        return None
    n = float(m[1]); unit = (m[2] or "m")
    return int(round(n * 12)) if unit.startswith("y") else int(round(n))


def parse_swl_kg(v) -> float | None:
    s = clean_text(v).lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(tonnes?|tons?|t|kgs?|kilograms?|kg)\b", s)
    if not m:
        return None
    n, u = float(m[1]), m[2]
    return n * 1000 if u.startswith("t") else n


_JUR = [
    ("rak", r"ras al.?khaimah|\brak\b|rakez|al hamra|al jazeera|ras al khaima|r\.a\.k"),
    ("abu_dhabi", r"abu.?dhabi|mussafah|musaffah|icad|khalifa|mafraq|ruwais|\bad\b|al ain|zayed port"),
    ("dubai", r"dubai|jafza|jebel ali|al quoz|dafza|dip\b|investments park|deira|trakhees|business bay|\bdxb\b"),
]


def detect_jurisdiction(text: str) -> str | None:
    t = clean_text(text).lower()
    for key, pat in _JUR:
        if re.search(pat, t):
            return key
    return None


def detect_zone(text: str) -> str | None:
    t = clean_text(text).lower()
    for z, pat in [("JAFZA", r"jafza|jebel ali"), ("DAFZA", r"dafza"), ("RAKEZ", r"rakez|al hamra"), ("ICAD", r"icad")]:
        if re.search(pat, t):
            return z
    return None
