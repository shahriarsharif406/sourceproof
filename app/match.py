from __future__ import annotations

import re
import unicodedata
from typing import Optional

from rapidfuzz import fuzz

ACCEPT = 0.80
CANDIDATE_MIN = 0.45


def norm(s: Optional[str]) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_score(cand: dict, title: Optional[str], authors: list[str], year: Optional[int], ref_raw: str = "") -> float:
    ct = norm(cand.get("title"))
    if title:
        nt = norm(title)
        t = fuzz.token_set_ratio(ct, nt) / 100
        # token_set_ratio is 100 whenever one title's words are a subset of the other's, so
        # "Denoising Diffusion Probabilistic Models" would fully match "... for Missing Methylation Data".
        # Scale down by the word-count ratio so extra words in the candidate title cost points.
        lc, ln = len(ct.split()), len(nt.split())
        if lc and ln:
            t *= (min(lc, ln) / max(lc, ln)) ** 0.5
    else:
        t = fuzz.partial_ratio(ct, norm(ref_raw)) / 100
    cy = cand.get("year")
    if year is None or cy is None:
        y = 0.5
    else:
        y = 1.0 if abs(int(cy) - int(year)) <= 1 else 0.0
    if not authors:
        a = 0.5
    else:
        first = norm(authors[0])
        cauth = [norm(x) for x in cand.get("authors", [])]
        a = 1.0 if first and any(first == x or first in x.split() for x in cauth) else 0.0
    score = round(0.7 * t + 0.15 * y + 0.15 * a, 4)
    if authors and a == 0.0 and score >= ACCEPT:
        # Same (or near-same) title but the cited first author is not among the candidate's authors:
        # a different paper with a shared title. Keep it as a candidate, never auto-accept it.
        score = round(ACCEPT - 0.01, 4)
    return score
