"""Citation parsing: deterministic regex first, optional LLM pass for gaps."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, ValidationError

from . import cache
from .config import settings
from .schemas import ParsedCitation

PARSE_PROMPT_VERSION = "parse-v1"
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\]\)\"'<>,;]+)")
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})[a-z]?\b")
REF_HEADER_RE = re.compile(r"^\s*(references|bibliography|works cited|sources)\s*:?\s*$", re.I | re.M)
SENT_SPLIT = re.compile(r"(?<!\bal\.)(?<!e\.g\.)(?<!i\.e\.)(?<!\bvs\.)(?<=[.!?])\s+")
NAME = r"[A-ZÀ-ÖØ-Þ][\w'’\-]+"


@dataclass
class ParseResult:
    citations: list[ParsedCitation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source: str = "regex"


def find_doi(s: str) -> Optional[str]:
    m = DOI_RE.search(s or "")
    if not m:
        return None
    return m.group(1).rstrip(".").lower()


def extract_year(s: str) -> Optional[int]:
    # prefer a year in parentheses (APA), else the first plausible year not inside a DOI
    s2 = DOI_RE.sub(" ", s)
    m = re.search(r"\(((?:19|20)\d{2})[a-z]?\)", s2) or YEAR_RE.search(s2)
    return int(m.group(1)) if m else None


def extract_surnames(ref: str) -> list[str]:
    head = ref
    ym = re.search(r"\(?\b(?:19|20)\d{2}[a-z]?\b", DOI_RE.sub(" ", ref))
    if ym:
        head = DOI_RE.sub(" ", ref)[: ym.start()]
    apa = re.findall(rf"({NAME}(?:\s{NAME})?),\s*(?:[A-ZÀ-Ö]\.[\s\-]*)+", head)
    if apa:
        return apa[:6]
    ieee = re.findall(rf"(?:[A-ZÀ-Ö]\.\s*)+({NAME})", head)
    if ieee:
        return ieee[:6]
    m = re.match(rf"\s*({NAME})\s+et al", head)
    if m:
        return [m.group(1)]
    names = [n for n in re.findall(NAME, head) if n.lower() not in ("et", "al")]
    return names[:3]


def extract_title(ref: str) -> Optional[str]:
    m = re.search(r"[“\"]([^”\"]{8,})[”\"]", ref)
    if m:
        return m.group(1).strip().rstrip(",.")
    m = re.search(r"\((?:19|20)\d{2}[a-z]?\)\.?\s*(.+?)\.(?:\s|$)", ref)
    if m and len(m.group(1)) >= 8:
        return m.group(1).strip()
    return None


def build_citation(idx: int, sentence: str, ref_raw: str) -> ParsedCitation:
    return ParsedCitation(
        id=f"c{idx}", sentence=sentence, ref_raw=ref_raw.strip(), doi=find_doi(ref_raw),
        title=extract_title(ref_raw), authors=extract_surnames(ref_raw), year=extract_year(ref_raw),
    )


def tidy(sentence: str) -> str:
    s = re.sub(r"\s+", " ", sentence).strip()
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    return s


# ---------------------------------------------------------------- pairs mode
GROUP_RE = re.compile(r"\[([^\[\]]+)\]|\(([^()]+)\)")


def parse_pairs(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    pairs: list[tuple[str, str]] = []
    skipped = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        refs = []
        for m in GROUP_RE.finditer(line):
            inner = m.group(1) or m.group(2)
            if YEAR_RE.search(inner) or DOI_RE.search(inner):
                refs.append((m.span(), inner.strip()))
        if not refs:
            skipped += 1
            continue
        sent = line
        for (a, b), _ in reversed(refs):
            sent = sent[:a] + sent[b:]
        sent = tidy(sent)
        if len(sent) < 5:
            skipped += 1
            continue
        for _, inner in refs:
            pairs.append((sent, inner))
    warnings = [f"{skipped} line{'s' if skipped != 1 else ''} had no reference and {'were' if skipped != 1 else 'was'} skipped"] if skipped else []
    return pairs, warnings


# ---------------------------------------------------------------- essay mode
def split_references(text: str) -> tuple[str, Optional[str]]:
    m = None
    for m in REF_HEADER_RE.finditer(text):
        pass  # use the last header
    if not m:
        return text, None
    return text[: m.start()], text[m.end():]


def parse_reference_list(block: str) -> tuple[list[str], bool]:
    """Return entries and whether the list is numbered."""
    entries: list[str] = []
    numbered = False
    num_re = re.compile(r"^\s*(?:\[(\d+)\]|(\d+)[.)])\s+")
    for line in block.splitlines():
        if not line.strip():
            continue
        if num_re.match(line):
            numbered = True
            entries.append(line.strip())
        elif line[:1].isspace() and entries:
            entries[-1] += " " + line.strip()
        elif numbered and entries and not num_re.match(line):
            entries[-1] += " " + line.strip()
        else:
            entries.append(line.strip())
    return entries, numbered


def entry_number(entry: str) -> Optional[int]:
    m = re.match(r"^\s*(?:\[(\d+)\]|(\d+)[.)])\s+", entry)
    return int(m.group(1) or m.group(2)) if m else None


def strip_entry_number(entry: str) -> str:
    return re.sub(r"^\s*(?:\[\d+\]|\d+[.)])\s+", "", entry)


PAREN_RE = re.compile(r"\(([^()]*?\b(?:19|20)\d{2}[a-z]?[^()]*?)\)")
NUMERIC_RE = re.compile(r"\[(\d+(?:\s*[,–\-]\s*\d+)*)\]")
CITE_PIECE_RE = re.compile(rf"^\s*(?:e\.g\.,?\s*|see\s+|cf\.\s*)?({NAME})(?:\s+et al\.?|\s*(?:&|and)\s*{NAME}|,\s*{NAME})*\s*,?\s*((?:19|20)\d{{2}})[a-z]?")


def expand_numbers(s: str) -> list[int]:
    out: list[int] = []
    for part in re.split(r"\s*,\s*", s):
        r = re.split(r"\s*[–\-]\s*", part)
        if len(r) == 2 and r[0].isdigit() and r[1].isdigit():
            out.extend(range(int(r[0]), int(r[1]) + 1))
        elif part.strip().isdigit():
            out.append(int(part))
    return out


def parse_essay(text: str) -> tuple[list[tuple[str, str]], list[str], int]:
    """Return (pairs, warnings, unlinked_count)."""
    body, refs_block = split_references(text)
    warnings: list[str] = []
    if not refs_block:
        return [], warnings, 0
    entries, numbered = parse_reference_list(refs_block)
    by_num = {entry_number(e): strip_entry_number(e) for e in entries if entry_number(e) is not None}
    # author-year index
    ay: list[tuple[str, int, str]] = []
    for e in entries:
        raw = strip_entry_number(e)
        sn = extract_surnames(raw)
        yr = extract_year(raw)
        if sn and yr:
            ay.append((_n(sn[0]), yr, raw))

    pairs: list[tuple[str, str]] = []
    unlinked = 0
    for para in re.split(r"\n\s*\n|\n", body):
        para = para.strip()
        if not para:
            continue
        # sentences with offsets
        spans = []
        pos = 0
        for piece in SENT_SPLIT.split(para):
            start = para.find(piece, pos)
            spans.append((start, start + len(piece)))
            pos = start + len(piece)
        for (s0, s1) in spans:
            sent_raw = para[s0:s1]
            cites: list[tuple[tuple[int, int], str]] = []  # (span, ref_raw)
            spans_to_strip: list[tuple[int, int]] = []
            for m in PAREN_RE.finditer(sent_raw):
                found_any = False
                for piece in m.group(1).split(";"):
                    pm = CITE_PIECE_RE.match(piece)
                    if not pm:
                        continue
                    found_any = True
                    ref = next((raw for sn, yr, raw in ay if sn == _n(pm.group(1)) and yr == int(pm.group(2))), None)
                    if ref:
                        cites.append((m.span(), ref))
                    else:
                        unlinked += 1
                if found_any:
                    spans_to_strip.append(m.span())
            for m in NUMERIC_RE.finditer(sent_raw):
                nums = expand_numbers(m.group(1))
                if not nums:
                    continue
                spans_to_strip.append(m.span())
                for n in nums:
                    if n in by_num:
                        cites.append((m.span(), by_num[n]))
                    else:
                        unlinked += 1
            if not spans_to_strip:
                continue
            sent = sent_raw
            for a, b in sorted(set(spans_to_strip), reverse=True):
                sent = sent[:a] + sent[b:]
            sent = tidy(sent)
            for _, ref in cites:
                pairs.append((sent, ref))
    if unlinked:
        warnings.append(f"{unlinked} in-text citation{'s' if unlinked != 1 else ''} could not be linked to the reference list")
    return pairs, warnings, unlinked


def _n(s: str) -> str:
    from .match import norm
    return norm(s)


def regex_parse(text: str, mode: str = "auto") -> tuple[list[tuple[str, str]], list[str], int]:
    has_header = REF_HEADER_RE.search(text) is not None
    use = mode if mode != "auto" else ("essay" if has_header else "pairs")
    if use == "essay":
        pairs, warnings, unlinked = parse_essay(text)
        if not pairs and mode == "auto":
            p2, w2 = parse_pairs(text)
            return p2, w2, 0
        return pairs, warnings, unlinked
    pairs, warnings = parse_pairs(text)
    return pairs, warnings, 0


def finalize(pairs: list[tuple[str, str]]) -> list[ParsedCitation]:
    seen = set()
    out: list[ParsedCitation] = []
    for sent, ref in pairs:
        key = (sent, ref)
        if key in seen:
            continue
        seen.add(key)
        out.append(build_citation(len(out) + 1, sent, ref))
    return out


# ---------------------------------------------------------------- LLM pass
class _LLMCitation(BaseModel):
    sentence: str
    ref_raw: str
    doi: Optional[str] = None
    title: Optional[str] = None
    authors: list[str] = []
    year: Optional[int] = None


class _LLMParse(BaseModel):
    citations: list[_LLMCitation]


PARSE_SYSTEM = (
    "You extract citations from a student's text. For each in-text citation return the claim sentence "
    "(verbatim, without the citation marker), the full reference string it points to (verbatim from the "
    "reference list or the bracket), the DOI if present, the title if you can read it, author surnames and year. "
    "Never invent references that are not in the text."
)
PARSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {"citations": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "sentence": {"type": "STRING"}, "ref_raw": {"type": "STRING"}, "doi": {"type": "STRING"},
        "title": {"type": "STRING"}, "authors": {"type": "ARRAY", "items": {"type": "STRING"}},
        "year": {"type": "INTEGER"}}, "required": ["sentence", "ref_raw"]}}},
    "required": ["citations"],
}


async def llm_parse(text: str) -> Optional[list[_LLMCitation]]:
    from . import llm
    key = [settings.judge_model_key, PARSE_PROMPT_VERSION, hashlib.sha256(text.encode()).hexdigest()]
    hit = cache.get("parse", key)
    if hit is not None:
        return [_LLMCitation(**c) for c in hit["citations"]]
    if not llm.available():
        return None
    err = None
    for attempt in range(2):
        user = f"TEXT:\n{text}" + (f"\n\nYour previous output was invalid: {err}. Return only valid JSON matching the schema." if err else "")
        try:
            raw = await llm.generate(PARSE_SYSTEM, user, PARSE_SCHEMA)
            parsed = _LLMParse.model_validate(json.loads(raw))
            cache.set("parse", key, parsed.model_dump())
            return parsed.citations
        except (json.JSONDecodeError, ValidationError) as e:
            err = str(e)[:300]
        except llm.LLMError:
            return None
    return None


async def parse(text: str, mode: str = "auto") -> ParseResult:
    from . import llm
    pairs, warnings, unlinked = regex_parse(text, mode)
    res = ParseResult(citations=finalize(pairs), warnings=warnings, source="regex")
    if (not res.citations or unlinked) and llm.available():
        extra = await llm_parse(text)
        if extra is None:
            if not res.citations or unlinked:
                res.warnings.append("AI parsing failed; only clearly formatted citations were checked")
        else:
            have = {c.sentence for c in res.citations}
            for c in extra:
                if c.sentence and c.ref_raw and tidy(c.sentence) not in have:
                    pairs.append((tidy(c.sentence), c.ref_raw))
            res.citations = finalize(pairs)
            res.source = "gemini"
            res.warnings = [w for w in res.warnings if "could not be linked" not in w] if res.citations else res.warnings
    return res
