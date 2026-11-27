"""Deterministic fault injection. Inactive unless settings.ENABLE_FAULTS."""
from __future__ import annotations

from typing import Optional

from .config import settings
from .context import get_ctx
from .schemas import StepTrace

KNOWN = {"crossref_429", "all_sources_down", "llm_malformed", "no_abstract"}
MALFORMED = '{"label": "SUPPORTED", "evidence_quote": '


class Faults:
    def __init__(self, rules: Optional[list[tuple[str, str, Optional[str]]]] = None, first_id: str = "c1"):
        # rule = (name, scope, cid) scope in first|all|id
        self.rules = rules or []
        self.first_id = first_id
        self.unknown: list[str] = []

    @classmethod
    def parse(cls, spec: Optional[str]) -> "Faults":
        f = cls()
        for part in (spec or "").split(","):
            part = part.strip()
            if not part:
                continue
            if "@" in part:
                name, cid = part.split("@", 1)
                rule = (name, "id", cid.strip())
            elif part.endswith(":all"):
                rule = (part[:-4], "all", None)
            else:
                rule = (part, "first", None)
            if rule[0] not in KNOWN:
                f.unknown.append(part)
                continue
            f.rules.append(rule)
        return f

    def __bool__(self) -> bool:
        return bool(self.rules)

    def active(self, name: str, citation_id: str) -> bool:
        for n, scope, cid in self.rules:
            if n != name:
                continue
            if scope == "all" or (scope == "first" and citation_id == self.first_id) or (scope == "id" and citation_id == cid):
                return True
        return False


def is_active(name: str) -> bool:
    if not settings.ENABLE_FAULTS:
        return False
    ctx = get_ctx()
    f = ctx.faults
    return bool(f) and f.active(name, ctx.citation_id)  # type: ignore[union-attr]


def mark(name: str, step: str, source: Optional[str] = None, note: Optional[str] = None) -> None:
    ctx = get_ctx()
    ctx.injected.append(name)
    ctx.add(StepTrace(step=step, source=source, status="injected_fault", note=note or name))  # type: ignore[arg-type]
