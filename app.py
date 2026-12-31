import os
import logging
from functools import cache

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

import handbook
import hybrid
import streaming
from fastapi.responses import StreamingResponse
import assistant_ai
import deadlines
from database import connect
from answers import select_lines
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
        return [dict(heading=handbook.pages()[n]["heading"], citation=f"/policy/{n}",
                     passage=text, links=handbook.pages()[n]["links"])
                for n,text in handbook.lookup(q,limit)]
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


@app.post("/ask", dependencies=[Depends(require_student)])
def ask(request: Question):
    question = request.question.strip()
    cited = handbook.answer(question)
    if cited and hybrid.enabled() and not HOSTED and cited["answer"].startswith("Handbook excerpt"):
        cited = None
    if cited:
        if request.ai and (not os.getenv("ANTHROPIC_API_KEY") or request.external):
            return assistant_ai.explain(question,cited)
        return cited
    rows = [] if HOSTED else search(question, 3)
    try:
        excerpts = select_lines(question, rows) if rows else []
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Local model unavailable or returned an invalid response.") from exc
    if not excerpts:
        return {"status": "insufficient_evidence", "sources": [],
                "answer": "I couldn't find an answer in the indexed SST documents."}
    return {"status": "answered", "answer": "\n".join(item["text"] for item in excerpts),
            "sources": excerpts}

def stream_answer(request):
    question = request.question.strip()
    yield streaming.event("progress", "Finding policy evidence…")
    try:
        reviewed = handbook.answer(question)
        if (not hybrid.enabled() or HOSTED or
                (reviewed and not reviewed["answer"].startswith("Handbook excerpt"))):
            yield streaming.event("done",ask(request))
            return
        rows = search(question, 3)
        if not request.ai or (os.getenv("ANTHROPIC_API_KEY") and not request.external):
            if reviewed:
                yield streaming.event("done",reviewed)
                return
            rows = []
        sources = []
        if rows and not os.getenv("ANTHROPIC_API_KEY"):
            yield streaming.event("progress","Selecting relevant excerpts…")
            for source in streaming.evidence(question,rows):
                sources.append(source)
                yield streaming.event("excerpt",source)
        elif rows and request.external:
            cited = dict(status="answered",answer="Handbook excerpt · "+rows[0]["passage"],sources=rows)
            yield streaming.event("done",assistant_ai.explain(question,cited))
            return
        if sources:
            result = dict(status="answered",answer="\n".join(s["text"] for s in sources),sources=sources)
        else:
            result = dict(status="insufficient_evidence",answer="I couldn’t verify that in the handbook.",sources=[])
        yield streaming.event("done",result)
    except Exception:
        logging.getLogger(__name__).exception("Streaming retrieval failed")
        yield streaming.event("error","Unable to complete the answer.")


@app.post("/ask/stream", dependencies=[Depends(require_student)])
def ask_stream(request: Question):
    return StreamingResponse(stream_answer(request),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
