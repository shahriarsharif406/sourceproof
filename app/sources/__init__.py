import html
import re
import unicodedata
from typing import Optional


def clean_abstract(s: Optional[str]) -> Optional[str]:
    """Strip JATS/HTML tags, unescape entities, collapse whitespace, drop a leading 'Abstract'."""
    if not s:
        return None
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^abstract[\s:.\-]*", "", s, flags=re.I).strip()
    return s or None


def norm_doi(doi: Optional[str]) -> Optional[str]:
    if not doi:
        return None
    d = doi.strip().lower()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.rstrip(".") or None


def surname_of(name: str) -> str:
    name = (name or "").strip()
    if "," in name:
        return name.split(",")[0].strip()
    parts = name.split()
    return parts[-1] if parts else ""


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
