from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, cache, http as http_mod
from .config import settings
from .faults import Faults
from .pipeline import NoCitations, TooMany, verify_events
from .schemas import VerifyRequest, VerifyResponse, VerifySummary

log = logging.getLogger("sourceproof")
ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = cache.init_cache()
    log.info("cache %s (%s mode)", state, settings.data_mode)
    yield
    await http_mod.close_client()


app = FastAPI(title="SourceProof", version=__version__, lifespan=lifespan)


def err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, exc: RequestValidationError):
    return err(422, "invalid_input", "Please paste between 10 and 20,000 characters of text.")


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": __version__,
            "llm": "configured" if settings.llm_configured else "not_configured",
            "model": settings.GEMINI_MODEL, "mode": settings.data_mode,
            "openalex_key": bool(settings.OPENALEX_API_KEY), "cache_entries": cache.count(),
            "faults_enabled": settings.ENABLE_FAULTS, "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7]}


@app.get("/api/sample")
async def sample():
    p = STATIC / "sample" / "essay.json"
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


NO_CITES_MSG = ("We couldn't find citations. Accepted formats: one per line like "
                "\"Sentence [Author, Year, DOI]\", or a whole essay with (Author, Year) or [n] citations "
                "and a References section.")


@app.post("/api/verify")
async def verify(req: VerifyRequest, request: Request, stream: int = Query(0), faults: Optional[str] = Query(None),
                 x_sp_fault: Optional[str] = Header(None)):
    spec = ",".join(s for s in (faults, x_sp_fault) if s)
    warnings: list[str] = []
    f: Optional[Faults] = None
    if spec:
        if settings.ENABLE_FAULTS:
            f = Faults.parse(spec)
            if f.unknown:
                warnings.append("Unknown fault names ignored: " + ", ".join(f.unknown))
        else:
            warnings.append("Fault injection is disabled on this server; the fault request was ignored.")

    # Run until the first event ('parsed') so request-level errors become HTTP errors.
    gen = verify_events(req, f, warnings)
    try:
        first = await gen.__anext__()
    except NoCitations:
        return err(422, "no_citations", NO_CITES_MSG)
    except TooMany as e:
        return err(413, "too_many_citations", f"{e.n} citations found but the limit is {settings.MAX_CITATIONS}. "
                   f"Trim the text so the first {settings.MAX_CITATIONS} can be checked.")
    except Exception:  # noqa: BLE001
        log.exception("verify failed")
        return err(500, "internal", "Something went wrong on our side. Please try again.")

    if stream:
        async def ndjson():
            yield json.dumps(first) + "\n"
            try:
                async for ev in gen:
                    ev.pop("_results", None)
                    yield json.dumps(ev) + "\n"
            except Exception:  # noqa: BLE001
                log.exception("stream failed")
                yield json.dumps({"type": "error", "error": {"code": "internal", "message": "Stream interrupted."}}) + "\n"
        return StreamingResponse(ndjson(), media_type="application/x-ndjson")

    results, summary = [], None
    try:
        async for ev in gen:
            if ev["type"] == "done":
                results = ev["_results"]
                summary = VerifySummary(**ev["summary"])
    except Exception:  # noqa: BLE001
        log.exception("verify failed")
        return err(500, "internal", "Something went wrong on our side. Please try again.")
    return VerifyResponse(citations=results, summary=summary, warnings=first["warnings"])


@app.post("/api/eval")
async def run_eval():
    if not settings.ENABLE_FAULTS:
        return err(404, "not_found", "Not available.")
    from eval.run import run_config
    return await run_config("full", limit=10)


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")
