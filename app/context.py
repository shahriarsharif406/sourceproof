"""Per-citation run context (trace, faults, cache flags) carried in a ContextVar."""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from typing import Callable, Optional

from .schemas import StepTrace


@dataclass
class RunContext:
    citation_id: str = ""
    faults: Optional[object] = None          # app.faults.Faults
    use_cache: bool = True
    model_override: Optional[str] = None
    trace: list = field(default_factory=list)
    emit: Optional[Callable[[dict], None]] = None
    cache_hits: int = 0
    live_calls: int = 0
    seeded: bool = False
    injected: list = field(default_factory=list)

    def add(self, st: StepTrace) -> None:
        self.trace.append(st)
        if self.emit and st.status in ("retry", "fallback", "injected_fault"):
            self.emit({"type": "step", "id": self.citation_id, "step": st.step,
                       "status": st.status, "source": st.source, "attempts": st.attempts,
                       "note": st.note})


_ctx: contextvars.ContextVar[RunContext] = contextvars.ContextVar("sp_ctx")


def get_ctx() -> RunContext:
    try:
        return _ctx.get()
    except LookupError:
        c = RunContext()
        _ctx.set(c)
        return c


def set_ctx(c: RunContext):
    return _ctx.set(c)
