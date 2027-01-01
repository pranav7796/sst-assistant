import os
import logging
from functools import cache

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

import handbook
import hybrid
import packed_search
import streaming
from fastapi.responses import StreamingResponse
import assistant_ai
import deadlines
from database import connect
from answers import insufficient, select_lines
from identity import HOSTED, require_student, router


app = FastAPI(title="SST Assistant · local Q&A")
app.include_router(router)
app.include_router(deadlines.router)
app.include_router(assistant_ai.router)
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.40"))
if not 0 <= MIN_SIMILARITY <= 1:
    raise ValueError("MIN_SIMILARITY must be between 0 and 1")


@cache
def model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")


@app.get("/search", dependencies=[Depends(require_student)])
def search(q: str = Query(min_length=1, max_length=500, pattern=r"\S"),
           limit: int = Query(3, ge=1, le=10)):
    if hybrid.enabled() and not HOSTED:
        try:
            return hybrid.search(q.strip(),limit,model,MIN_SIMILARITY)
        except (RuntimeError, ImportError) as exc:
            raise HTTPException(503,"Hybrid index unavailable") from exc
    if HOSTED:
        return packed_search.search(q, limit)
    vector = model().encode(q.strip()).tolist()
    with connect() as db:
        rows = db.execute("""
            SELECT heading, passage, citation, links, 1 - (embedding <=> %s::vector) AS similarity
            FROM passages ORDER BY similarity DESC, ordinal LIMIT %s
        """, (str(vector), limit)).fetchall()
    return [row for row in rows if row["similarity"] >= MIN_SIMILARITY]


@app.get("/policy/{number}", dependencies=[Depends(require_student)])
def policy_page(number: int):
    page = handbook.pages().get(number)
    if not page:
        raise HTTPException(404, "Page unavailable")
    return page


class Question(BaseModel):
    ai: bool = False
    external: bool = False
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")


def answer_events(request):
    """Keep JSON and SSE on the same evidence and provider policy."""
    question = request.question.strip()
    if handbook.PERSONAL_RECORD.search(question):
        yield "done", dict(insufficient(), answer="I can explain SST policies, but I can’t access personal records or request status.")
        return
    cited = handbook.answer(question)
    external = assistant_ai.external_provider()
    use_ai = request.ai and (not external or request.external)
    use_hybrid = hybrid.enabled() and not HOSTED
    if HOSTED and (not cited or cited["answer"].startswith("Handbook excerpt")):
        rows = packed_search.search(question, 3, evidence_only=True)
        if rows:
            source = dict(rows[0], text=rows[0]["passage"])
            cited = dict(status="answered", answer="Handbook excerpt · " + source["text"], sources=[source])
            if not (use_ai and external):
                yield "excerpt", source
    if cited and (not use_hybrid or not cited["answer"].startswith("Handbook excerpt")):
        yield "done", assistant_ai.explain(question, cited) if use_ai and (not HOSTED or external) else cited
        return
    if HOSTED or (use_hybrid and not use_ai):
        yield "done", cited or insufficient()
        return

    rows = search(question, 3)
    if not rows:
        yield "done", insufficient()
        return
    if use_hybrid and external:
        # A high ranking alone never qualifies a passage as an answer.
        yield "done", assistant_ai.explain_candidates(question, rows, cited or insufficient())
        return
    try:
        if use_hybrid:
            yield "progress", "Selecting relevant excerpts…"
            excerpts = []
            for source in streaming.evidence(question, rows):
                excerpts.append(source)
                yield "excerpt", source
        else:
            excerpts = select_lines(question, rows)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Local model unavailable or returned an invalid response.") from exc
    if excerpts:
        yield "done", {"status": "answered", "answer": "\n".join(s["text"] for s in excerpts),
                       "sources": excerpts}
    else:
        yield "done", insufficient()


@app.post("/ask", dependencies=[Depends(require_student)])
def ask(request: Question):
    for kind, data in answer_events(request):
        if kind == "done":
            return data
    raise HTTPException(503, "Incomplete answer")


def stream_answer(request):
    yield streaming.event("progress", "Finding policy evidence…")
    try:
        for kind, data in answer_events(request):
            yield streaming.event(kind, data)
    except Exception:
        logging.getLogger(__name__).exception("Streaming retrieval failed")
        yield streaming.event("error", "Unable to complete the answer.")


@app.post("/ask/stream", dependencies=[Depends(require_student)])
def ask_stream(request: Question):
    return StreamingResponse(stream_answer(request),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
