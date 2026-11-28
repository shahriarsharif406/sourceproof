from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    NOT_SUPPORTED = "NOT_SUPPORTED"
    UNVERIFIABLE = "UNVERIFIABLE"
    NOT_FOUND = "NOT_FOUND"


class ReasonCode(str, Enum):
    OK = "ok"
    NO_ABSTRACT = "no_abstract"
    NOT_IN_INDEXES = "not_in_indexes"
    SOURCES_UNAVAILABLE = "sources_unavailable"
    LLM_INVALID_JSON = "llm_invalid_json"
    LLM_UNAVAILABLE = "llm_unavailable"
    EVIDENCE_NOT_IN_ABSTRACT = "evidence_not_in_abstract"
    LOW_CONFIDENCE = "low_confidence"
    ABSTRACT_TOO_SHORT = "abstract_too_short"


class ParsedCitation(BaseModel):
    id: str
    sentence: str
    ref_raw: str
    doi: Optional[str] = None
    title: Optional[str] = None
    authors: list[str] = []
    year: Optional[int] = None


class VerifyRequest(BaseModel):
    text: str = Field(min_length=10, max_length=20000)
    mode: Literal["auto", "essay", "pairs"] = "auto"
    use_cache: bool = True
    only_ids: Optional[list[str]] = None
    citations: Optional[list[ParsedCitation]] = None
    model: Optional[str] = None  # eval only; honoured when ENABLE_FAULTS=1


class PaperRecord(BaseModel):
    source: Literal["crossref", "openalex", "semantic_scholar"]
    doi: Optional[str]
    title: str
    authors: list[str]
    year: Optional[int]
    venue: Optional[str]
    url: str
    work_type: Optional[str]
    match_score: float


class Candidate(BaseModel):
    title: str
    doi: Optional[str]
    year: Optional[int]
    url: str
    match_score: float


class Judgement(BaseModel):
    label: Literal["SUPPORTED", "PARTIAL", "NOT_SUPPORTED", "INSUFFICIENT"]
    evidence_quote: str
    reason: str = Field(max_length=200)
    confidence: float = Field(ge=0, le=1)


class StepTrace(BaseModel):
    step: Literal["parse", "resolve", "abstract", "judge"]
    source: Optional[str] = None
    status: Literal["ok", "miss", "retry", "fallback", "error", "cached", "injected_fault"]
    attempts: int = 1
    ms: int = 0
    note: Optional[str] = None


class CitationResult(BaseModel):
    id: str
    citation: ParsedCitation
    verdict: Verdict
    reason_code: ReasonCode
    reason: str
    confidence: Optional[float] = None
    paper: Optional[PaperRecord] = None
    abstract: Optional[str] = None
    abstract_source: Optional[str] = None
    evidence_quote: Optional[str] = None
    evidence_span: Optional[tuple[int, int]] = None
    candidates: list[Candidate] = []
    trace: list[StepTrace] = []
    cached: bool = False
    retryable: bool = False
    # additions beyond SPEC section 3 (documented in README "Deviations")
    seeded: bool = False                    # served (in part) from the committed demo seed
    why: Optional[str] = None               # plain-language calibration note for "Why this label?"
    judgement: Optional[Judgement] = None   # raw model output, used by eval threshold sweep


class VerifySummary(BaseModel):
    total: int
    counts: dict[Verdict, int]
    elapsed_ms: int
    cache_hits: int
    model: str
    run_id: str
    input_hash: str
    data_mode: Literal["live", "demo_seed"] = "live"


class VerifyResponse(BaseModel):
    citations: list[CitationResult]
    summary: VerifySummary
    warnings: list[str] = []


VerifyRequest.model_rebuild()
