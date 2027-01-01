# SST Assistant

**[Open the hosted pilot](https://sst-assistant-xi.vercel.app)** · [Architecture](#system-design) · [Benchmarks](#expanded-evaluation) · [Run the tests](#run-the-tests) · [Engineering guide](ENGINEERING.md)

SST Assistant helps students find the rule behind an academic decision. It answers policy questions with links to the relevant handbook pages, then helps students plan study time around shared exams and assignments.

The pilot requires an enrolled `@sst.scaler.com` Google account. **Reviewers without access** can run the [retrieval and failure tests](#run-the-tests) without the private handbook, a Google account, or a model key.

## What happens when a student asks a question?

| Student question | Expected behavior | Why it matters |
| --- | --- | --- |
| “What CGR do I need to keep my scholarship?” | Show the reviewed retention rules and cite pages 12–13. | A new scholarship and an existing award have different conditions. |
| “What is the scholarship application deadline?” | Withhold an answer if the retrieved passage only describes grades. | A relevant page can still be missing the requested fact. |
| “Did my internship exemption get approved?” | Explain that the assistant cannot access individual records. | The handbook describes a process. Only the institution can confirm the outcome. |

The [study planner](assistant_ai.py) allocates available minutes to the earliest deadlines first and flags work that cannot fit. Students can enter seven daily budgets directly or opt into AI coaching. The [CGR calculator](web/app/plan.mjs) computes credit-weighted ratings and attendance recovery in the browser.

## System design

```mermaid
flowchart LR
    UI[Next.js] --> API[FastAPI]
    API --> Gate{Google identity and enrollment}
    Gate -->|Denied| Stop[401 or 403]
    Gate -->|Allowed| Policy[Policy question]
    Gate -->|Allowed| Plan[Study planner]
    Policy --> Rules{Reviewed answer?}
    Rules -->|Yes| Cite[Answer with sources]
    Rules -->|No| Search[Keyword and vector search]
    Search --> Evidence{Sufficient evidence?}
    Evidence -->|Yes| Cite
    Evidence -->|No| Abstain[Explain the limitation]
    Plan --> Schedule[Seven-day schedule]
    DB[(Neon PostgreSQL)] -->|Upcoming events| Schedule
```

The project has two hybrid search implementations. The hosted pilot packages an approved handbook with the application. The local lab runs separate search services so their rankings, latency and failure modes can be measured independently.

| | Hosted pilot | Local hybrid lab |
| --- | --- | --- |
| Search | BM25 and precomputed MiniLM vectors in a Python function | Elasticsearch BM25 and Qdrant vector search in parallel |
| Query representation | Weighted sum of known term vectors | MiniLM encodes the full question |
| Cache | Bounded cache per warm process | Redis with a five-minute expiry |
| Updates | Rebuild and deploy the packaged index | Workers publish a new revision after both index writes succeed |
| Runtime | Next.js and FastAPI on Vercel, Neon for calendar data | Docker Compose services, FastAPI and optional Ollama |

### Engineering decisions

- **Fuse ranks across search engines.** [Reciprocal rank fusion](hybrid.py) combines positions without assuming BM25 scores and cosine similarities share a scale. For the internship form, both engines ranked page 43 second. They disagreed on first place, so fusion moved page 43 to the top.
- **Separate authentication from authorization.** [Identity checks](identity.py) verify the Google credential and recheck enrollment on protected requests. [Calendar writes](deadlines.py) require an additional editor check.
- **Keep citations under server control.** [Answer selection](app.py) uses reviewed wording for sensitive rules. The server resolves evidence references to source links and can return insufficient evidence. External generation requires consent.

### Redis cache

In the local lab, overlapping requests for the same ranking share one operation per API process. Redis stores passage IDs scoped by revision, audience, query, encoder version and similarity cutoff. PostgreSQL checks access and validity again when it loads the text. If one search engine fails, the surviving ranking can serve the request without entering the cache. [Reproduce a cache hit](ENGINEERING.md#redis-cache).

## Expanded evaluation

On **40 hand-labelled questions**, local fusion ranked an expected handbook page first **36 times**, up from 29 for keyword search and 28 for vector search. The hosted approximation found an expected page in the first three results for **39 of 40** questions.

| Retrieval method | Expected page first | Expected page in top 3 | MRR@3 |
| --- | ---: | ---: | ---: |
| Local BM25 | 29/40 | 36/40 | 0.808 |
| Local MiniLM | 28/40 | 37/40 | 0.808 |
| Local fusion | **36/40** | 37/40 | **0.912** |
| Packaged fusion | 28/40 | **39/40** | — |

Each question has a set of acceptable pages. MRR@3 averages the reciprocal rank of the first match, with zero for a miss. The packaged run recorded hit counts only. These development examples measure retrieval. They do not establish answer accuracy or production capacity.

**A failure that changed the design.** The handbook initially answered three of ten unsupported questions, including a request for the status of a personal certificate. After adding a personal-record check, it abstained on all ten. The same examples informed the fix, so unseen paraphrases remain an important test.

[Inspect the questions and labels](evaluate_hybrid.py) · [Reproduce the local benchmark](ENGINEERING.md#verification) · [Review the hosted ranking code](packed_search.py)

## Run the tests

Use Python 3.13, uv and Node.js 24. From the repository root, run the same backend and browser-logic checks used by [GitHub Actions](.github/workflows/checks.yml).

```sh
uv run --locked --group retrieval python -m unittest -v
node --test web/*.test.mjs
```

Tests that need the private handbook skip on a fresh checkout. To inspect a failure path without external services, run the focused suite below. It simulates a misleading scholarship result, missing consent, invalid model citations, concurrent searches and index outages.

```sh
uv run --locked --group retrieval python -m unittest -v test_retrieval
```

To build the frontend, run `npm ci` and `npm run build` inside `web/`. For a complete local deployment, follow the [setup guide](ENGINEERING.md#run).

## Operating the pilot

The repository excludes the handbook, enrollment roster, API keys and database credentials. Releases use [stage_vercel.py](stage_vercel.py) to assemble the reviewed content and application in a private deployment directory. GitHub Actions runs tests and a build. Production deployment is a separate step.

[Google sign-in and enrollment](ENGINEERING.md#google-sign-in) · [Vercel release](ENGINEERING.md#vercel-pilot) · [Calendar setup](ENGINEERING.md#study-coach-and-batch-calendar) · [Ingestion and recovery](ENGINEERING.md#data-flow-and-recovery)
