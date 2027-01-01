# SST Assistant

SST Assistant helps enrolled students find the policy behind an answer and plan coursework around shared deadlines. A student can find the internship exemption form, read the cited page and plan around an upcoming exam.

[Architecture](#system-design) · [Redis](#redis-cache) · [Evaluation](#evaluation) · [Run locally](#run) · [Interview questions and answers](INTERVIEW.md) · [Vercel pilot](#vercel-pilot)

## Quick interview demo

Run the [failure and concurrency demo](INTERVIEW.md#five-minute-demo) with local Python dependencies. It uses synthetic passages and simulated providers. The [live benchmark](#verification) requires the indexed hybrid stack.

## System design

| Runtime | How it finds evidence | Where it runs |
| --- | --- | --- |
| Base | Reviewed summaries, handbook keyword lookup, original tab in pgvector | Local API, PostgreSQL and Ollama |
| Hybrid | Reviewed rules for known cases, then parallel BM25 and MiniLM retrieval with reciprocal rank fusion (RRF) | Local API and the retrieval Compose profile |
| Hosted pilot | Reviewed summaries, packaged BM25 and MiniLM vectors with RRF | Next.js and Python functions on Vercel. The calendar needs managed PostgreSQL. Cloud AI needs a server key and consent. |

### Write path

```mermaid
flowchart TD
    Operator[Submit PDF] --> S3[Raw PDF in S3]
    Operator --> Jobs[(PostgreSQL import jobs)]
    Jobs --> Queue[SQS job ID]
    Queue --> Worker[Ingestion worker]
    Jobs --> Historical[Backfill scan]
    ZK[ZooKeeper lock per job] --> Historical
    Historical --> Worker
    S3 --> Worker
    Worker --> Parse[Verify SHA-256 and extract pages]
    Parse --> Chunks[Chunk and attach citations]
    Chunks --> DB[(PostgreSQL passages)]
    Chunks --> Model[MiniLM encoder]
    Model --> QD[Qdrant vectors]
    Chunks --> ES[Elasticsearch text]
    DB --> Gate[Publish after index writes succeed]
    ES --> Gate
    QD --> Gate
    Gate --> Active[(Active handbook revision)]
```

- **Object identity.** Hash the exact PDF bytes. For a SHA-256 digest starting with `abcd` the object key starts with `raw/ab/cd/`. The layout resembles Git loose objects. The digest verifies bytes on read. Two explicit submissions can create separate jobs for the same digest.
- **Scheduling.** The operator writes a pending job in PostgreSQL and sends its ID to SQS. A consumer acknowledges a delivery after commit. Backfill workers scan pending jobs and compete for a ZooKeeper lock per job. Both paths use the same PostgreSQL row lock and state check. Moto emulates S3 and SQS on loopback.
- **Extraction.** Poppler reads text and link annotations. The importer checks the edition against the reviewed page map and the citation reader. A changed export requires review. The chunker accounts for the heading, measures the encoder token budget and overlaps adjacent chunks by up to 15 words. Historical sections and the change log are excluded from automatic search.
- **Search indexes.** PostgreSQL owns passages and their page numbers, headings, resource links, revision and audience. Elasticsearch indexes text for BM25. Qdrant stores 384-dimensional MiniLM vectors for cosine search. The projections share IDs. The importer sends batches of 64 and checks for individual write failures before publishing the revision.
- **Recovery.** PostgreSQL commits the active revision pointer and job state together. A failed import can leave inactive entries in the external indexes. The previous release stays searchable. On redelivery the worker checks completion before embedding. Publication ordering uses a transaction-scoped advisory lock to keep a slow old job from replacing a newer release. Backfill can recover a job whose queue send failed. An upload that fails before registration requires resubmission.

Read [workers.py](workers.py), [hybrid.py](hybrid.py) and [retrieval.sql](retrieval.sql) alongside the [local lab commands](#local-hybrid-search-lab).

### Read path

```mermaid
flowchart TD
    Browser[Next.js chat] --> Proxy[Same-origin proxy]
    Proxy --> Access[FastAPI verifies session and enrollment]
    Access --> Rules{Reviewed rule applies?}
    Rules -->|Yes| Verified[Reviewed answer and citations]
    Rules -->|No| Scope[Active revision and student audience]
    Scope --> Cache{Redis ranked IDs}
    Cache -->|Miss| BM[Elasticsearch BM25]
    Cache -->|Miss| Vec[MiniLM and Qdrant]
    BM --> Fusion[Reciprocal rank fusion]
    Vec --> Fusion
    Fusion -->|Both branches completed| Cache
    Cache -->|Hit| SQL[PostgreSQL permission and revision check]
    Fusion --> SQL
    SQL --> Select[Select evidence and validate citations]
    Select --> Events[SSE through Next.js]
    Verified --> Events
    Events --> Browser
```

1. **Authentication and authorization.** Next.js forwards the HttpOnly cookie to FastAPI. The server verifies enrollment for every protected request. It chooses the student audience and checks editor privileges separately for calendar writes. The current policy collection is shared across enrolled students. Department-specific collections are future work.
2. **Parallel retrieval.** The service reads the active release, then checks Redis. On a miss it schedules two searches on a shared thread pool. Elasticsearch boosts the section heading and uses BM25 over the passage. Qdrant searches the embedded query with revision and audience filters. Each branch contributes up to 30 IDs. The similarity cutoff applies to the vector branch. Qdrant chooses the search algorithm for the collection and filters. An indexed vector count alone cannot establish which requests used graph traversal.
3. **Ranking.** RRF adds `1 / (60 + rank)` per distinct ID in each branch, starting at rank one. Rank two in both lists scores 0.03226. Rank one in a single list scores 0.01639. This lets agreement across branches outweigh a single strong match without calibrating BM25 against cosine scores.
4. **Hydration.** PostgreSQL reloads text in rank order and rechecks the active revision, audience and the validity window on pages 41–44. The caller gets up to the requested limit. Several passages may cite the same page. Google Docs ingestion has its own pgvector table.
5. **Answering.** Known policy rules keep their reviewed wording. The local hybrid model streams passage IDs. Python validates each complete ID and sends its excerpt and citation. For Claude, the server checks the complete explanation before release. A cited passage may still omit a qualifier or refer to a different cohort. Verify decisions with the official source.
6. **Transport.** The client requests `text/event-stream` through `POST /api/ask`. Next.js forwards the response body without reading it into memory first. FastAPI emits progress, excerpt, done and error frames. The client handles split UTF-8 characters and offers retry for an interrupted response. JSON clients can still use `POST /ask`.

### Redis cache

**Redis stores ranked passage IDs for five minutes** on the local hybrid path. A hit skips embedding generation, both searches and fusion. It still requires an authorized session and the database.

| Decision | Implementation | Consequence |
| --- | --- | --- |
| Cache key | SHA-256 of retrieval version, active revision, audience, similarity cutoff and trimmed question | Changes to scope or release produce separate entries. Bump the version when changing ranking or embeddings. |
| Value | JSON list of IDs, including an empty list after two successful searches | Text, model responses, planner messages and enrollment details stay out of this cache. Query hashes can still be guessed. |
| Concurrent requests | Within one API process, overlapping calls with the same key share one ranking operation. | Each caller still loads authorized text separately. Other processes can miss concurrently. |
| Expiry | Redis SETEX with 300 seconds | Publishing a revision immediately switches keys. Old entries expire naturally. |
| Failure | Timeouts bypass Redis. A surviving search branch can answer. Degraded results skip cache writes. | Both branches failing on a miss returns an unavailable response. PostgreSQL still gates cache hits. |
| Capacity | 64 MB, allkeys-lru, loopback port 6381, persistence disabled | Eviction increases retrieval work. The projections and source database can repopulate the cache. |

To reproduce a hit, run this from the project root with the hybrid profile indexed. The second call fails the test if it sends either search request.

```sh
uv run --group retrieval --env-file .env python - <<'PY'
from unittest.mock import patch
from app import model, MIN_SIMILARITY
from hybrid import search
q = "How is academic performance calculated?"
first = search(q, 3, model, MIN_SIMILARITY)
assert first
with patch("hybrid.lexical", side_effect=AssertionError), patch("hybrid.semantic", side_effect=AssertionError):
    assert first == search(q, 3, model, MIN_SIMILARITY)
print([row["citation"] for row in first])
PY
```

### Data boundaries

| Store | Information | Write authority |
| --- | --- | --- |
| S3 API | Raw handbook objects | Operator running the import CLI |
| PostgreSQL | Imports, chunks, active revision, tab embeddings and shared events | Ingestion jobs and the verified event editor through separate paths |
| Redis | Five-minute ID rankings | Retrieval service |
| Private allowlist | Institutional emails and last valid pilot dates | Operator with file access or hosted settings |
| Browser tab | Chat turns, planner dialogue, marks and attendance entered manually | Current student |
| AI provider | Consented question and evidence, or coach conversation and upcoming batch events | Server request for the selected feature |

The coach turns a student's estimates into seven time budgets. Python allocates work by due time, reserves the due date and reports shortfalls. The calculator weights official subject ratings by credits. Its inputs stay in the tab. Browser state clears on reload. The college portal has no automated connection to this pilot.

### Evaluation

A previous local run indexed 434 handbook chunks. [evaluate_hybrid.py](evaluate_hybrid.py) compares three rankings on nine hand-labelled questions before generation.

| Method | Top 1 | Hits in top 3 | MRR@3 |
| --- | ---: | ---: | ---: |
| Elasticsearch BM25 | 5/9 | 8/9 | 0.722 |
| Qdrant MiniLM | 7/9 | 9/9 | 0.889 |
| RRF | 9/9 | 9/9 | 1.000 |

For class leave, BM25 put page 44 first. Semantic retrieval and RRF put page 26 first. For the internship exemption form, both branches put page 43 second and RRF moved it to first. A live Redis fixture had a TTL of 300 seconds and returned its IDs even when both branches were disabled.

Mean repeated retrieval time was **37.6 ms** including PostgreSQL in one local run. A separate loopback Ollama request sent progress at 0.01 s, first cited evidence at 41.09 s and completion at 42.21 s. These timings measure different operations. A small page-ranking benchmark leaves answer quality, abstention and latency under concurrent load open.

### Expanded evaluation

The extended suite includes the original nine questions and 31 additional prompts labelled against the reviewed handbook. Each hit means the passage belongs to an expected page. Multiple passages can come from one page.

| Method | Top 1 | Hits in top 3 | MRR@3 |
| --- | ---: | ---: | ---: |
| BM25 | 29/40 | 36/40 | 0.808 |
| MiniLM | 28/40 | 37/40 | 0.808 |
| RRF | 36/40 | 37/40 | 0.912 |

One local run averaged **40.7 ms** for the repeat lookup including SQL. Fusion improved first place while matching vector search at three. For example, the committee membership question expected page 118 but retrieved 119, 120 and 120. Review the candidate set before deciding whether a reranker would help. These are development examples, with no independent test set or generation score.

A separate check of ten unanswerable handbook questions initially found three false answers. A personal-record check raised abstentions from 7/10 to 10/10 on those examples. The English patterns can miss paraphrases or reject genuine policy questions. The check runs before provider selection in chat. It does not measure live model behavior.

### Operating limits

This local pilot uses single instances, local trusted ports and a reviewed handbook edition. A production rollout still needs managed storage, restricted service networking, monitoring, safe retirement of old revisions, queue failure handling and a load test. The hosted package runs the lighter handbook path. Keep the pilot restricted to verified accounts.

## Run

On a fresh checkout, create the private enrollment file and prepare the handbook before trying sign-in and page citations. The application starts with an empty allowlist. Access requires a current approved entry. See [student enrollment](#enrolling-a-student) and [the PDF import](#sst-policies-2024-and-the-academic-planner).

```sh
mkdir -p data
test -e data/enrollment.json || (umask 077; echo '{}' > data/enrollment.json)
```

Use Docker Compose, uv, Node.js 22+ and Python 3.13. See [.env.example](.env.example) for configuration. On first setup only, create the database password if missing.

```sh
test -f .env || (umask 077; sed "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env.example > .env)
docker compose up -d --wait
uv sync --locked --group retrieval
export OMP_NUM_THREADS=2
uv run --group retrieval --env-file .env python ingest.py --refresh
uv run --group retrieval --env-file .env uvicorn app:app --host 127.0.0.1 --port 8765
```

Search and chat require a session. Run `uv run --group retrieval python -m unittest` for unit and access tests. Run `SST_RETRIEVAL=base uv run --group retrieval --env-file .env python smoke.py` to test the original tab with real PostgreSQL and Ollama. This test simulates identity and enrollment only within an isolated process. Stop with Ctrl+C and `docker compose stop`.

The first run downloads MiniLM. Once cached, use `export HF_HUB_OFFLINE=1` and omit --refresh to reuse data/policy.html. Refresh replaces only this tab's passages in one transaction. Review updates before indexing. Linked documents are not ingested.

## Engineering notes

- HTML preserves heading IDs for citations and links to forms or spreadsheets. The parser targets the supplied tab only. A missing anchor or oversized paragraph stops indexing.
- Group paragraphs by heading within the encoder token budget. Include the heading path in each embedding to retain context.
- Exact cosine search over 384-dimensional vectors is easy to check at this scale. The ranking score is not a probability of correctness.
- MIN_SIMILARITY defaults to 0.40 (inclusive). Set it in .env and restart to tune. Empty results bypass Ollama. A related passage can still lack the requested fact.

First local smoke run on the supplied tab produced 10 passages. All four answerable queries matched expected text at rank one. The cafeteria query returned an unrelated curriculum passage (0.228 cosine similarity). This tiny sample does not establish a reliable threshold.

## Local answers

Run Ollama on localhost with gemma3:4b installed (`ollama list`). Search works without it. Use the interactive docs or run

```sh
curl -H 'Content-Type: application/json' -d '{"question":"What CGR do I need to keep my scholarship?"}' http://127.0.0.1:8765/ask
```

Gemma sees up to three matching passages and selects line IDs. Python validates the IDs and copies the original lines, heading URLs and passage links. This preserves wording but cannot guarantee that the selection is relevant or complete. The endpoint returns insufficient_evidence for no matches or an empty selection, and HTTP 503 for model timeout or invalid output. CPU inference can be slow.

Before a pilot, evaluate on a larger set of paraphrases and missing facts. Track false answers and missed answers separately when tuning the cutoff.

The first live test missed an optional list item and returned a grade for a deadline. The app now expands passages with an “includes” list introduction and checks deadline answers for time-related wording. These are narrow English heuristics, not fact verification. A time reference could concern a different event, and an unfamiliar date format can be missed.

## Chat interface

With the API and Ollama running, open a second terminal at the project root.

```sh
cd web
npm ci
npm run build
npm start
```

Visit http://localhost:3010. For development use `npm run dev` instead of build/start. The Next.js POST route forwards requests to FastAPI on 127.0.0.1:8765. The browser displays progress while the server selects evidence. History stays in React state until reset or refresh. Each request contains only the current question. The policy shortcut and sample questions refer to the first indexed tab.

## Restart the prepared stack on Linux

Once the database is indexed, MiniLM is cached, Ollama is running and the frontend is built, run `bash start-local.sh` from the project root. This starts the database and missing API or web servers on loopback. Existing listeners remain untouched. New servers run as temporary systemd user services, independent of the terminal. They restart on failure and are not enabled at boot.

For a “Couldn’t reach the assistant” error, check `systemctl --user status sst-assistant-api sst-assistant-web` and `ollama list`. Inspect API logs with `journalctl --user -u sst-assistant-api -n 30`. Stop script-managed servers with `systemctl --user stop sst-assistant-api sst-assistant-web`, then `docker compose stop`. For manually launched servers use Ctrl+C in their terminals.

## Google sign-in

Use http://localhost:3010/signin (not the numeric IP). The existing web client ID is shared by FastAPI and Next.js through `web/google.json`. For a replacement client, rebuild the frontend and restart both services after updating this file.

1. Open [Google Auth Platform clients](https://console.cloud.google.com/auth/clients) in a project you control. Configure branding and audience if prompted. For an external app in testing, add only the intended test accounts where required.
2. Create a Web application OAuth client. For Google Identity Services popup sign-in add both `http://localhost` and `http://localhost:3010` under Authorized JavaScript origins. Use the localhost hostname during sign-in. The popup callback requires no redirect URL.
3. Copy the public web client ID ending in `.apps.googleusercontent.com`. No client secret is needed for this approach.

Google proves institutional identity. The server checks the token against the configured audience, Google issuer, expiry and signature with google-auth, then checks the verified email and hosted domain. Enrollment is a separate check.

### Enrolling a student

Confirm current enrollment in the pilot batch independently. Edit the private, Git-ignored `data/enrollment.json` on the API host. Start with `{}`. Each entry maps one lowercase institutional email address to the last valid date in India. For example, this fictional record is already expired.

```json
{
  "example@sst.scaler.com": "2025-12-31"
}
```

Remove an entry to revoke access. The next protected request rechecks the file. No restart is required. Missing entries and malformed data deny access. Keep the file readable only by the operator and separate from document ingestion. Manual verification depends on timely updates when students leave.

### Sessions

Locally FastAPI issues a random HttpOnly, SameSite=Strict cookie after both checks. Sessions expire after one hour or when the Google token expires, whichever comes first. Logout invalidates the server session. Sessions live in one API process and end when it restarts. Before a public deployment, configure the production origin, HTTPS with Secure cookies and a shared session store if using multiple workers.

[Google client setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) · [Google token verification](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

## SST Policies 2024 and the academic planner

Run `python prepare_policy.py "/path/to/SST Policies_2024.pdf"` with Poppler installed. Restart FastAPI after updating the index. This importer is specific to the 143-page export. Page 17 is blank. Pages 37–40 are historical and page 143 is a change log. The reader preserves those pages but automatic excerpt retrieval excludes them. Table spacing may differ from the original. The reader displays extracted text, not a public copy of the PDF.

The chat first checks reviewed summaries for frequent questions, then keyword-ranked excerpts. The local app retains the original Google Docs semantic search and Gemma fallback. The hosted pilot abstains on unmatched queries. The PDF text is not embedded in pgvector. Source summaries and page boundaries require review when the edition changes. The page 26 annotation points at a responses editor, so it is deliberately excluded.

The planner uses manual input and React state only. It weights official subject ratings by course credits. Scores help prioritize practice and never determine a grade band. Attendance recovery assumes equal-weight sessions and a 75% target. Changing courses or faculty rules may change the result. Run `node --test web/plan.test.mjs` for the arithmetic checks.

## Vercel pilot

The staging script runs the existing MiniLM encoder locally and packages quantized passage and vocabulary vectors with the reviewed handbook. [Hosted search](packed_search.py) combines BM25 with a dense ranking built from the IDF-weighted sum of known term vectors. RRF merges the two lists. A bounded cache reuses rankings within each warm process. New deployments replace the index and cache together.

The hosted approximation loses word order and cannot embed unseen words. In the staged package, 28/40 labelled questions retrieved an expected page first and 39/40 in the top three. Chat applies additional coverage checks before returning an excerpt. The staged chat abstained on all ten development negatives without a provider. These results measure the packaged path separately from Elasticsearch and Qdrant.

Set `OPENROUTER_API_KEY` as a sensitive production variable and redeploy. The server selects `openrouter/free` with JSON responses and never retries via a paid provider. The key takes precedence over Anthropic. Model availability varies. Reviewed rules, handbook excerpts and manual seven-day planning work without external generation. Choose **Plan without AI** to schedule a focus and daily minutes without sending the conversation to a model.

The Next.js app lives under `web/` and the FastAPI modules live at the root. The build script assembles both in `.pilot`. A GitHub checkout intentionally excludes the policy corpus. Prepare the authorized index first. The student roster is configured separately. Deploy from the staged directory so the raw handbook, private roster, local database settings and model cache stay on your machine.

```sh
uv run --locked python stage_vercel.py
cd .pilot
npx vercel login
npx vercel deploy --prod
```

Use the production HTTPS URL as an authorized JavaScript origin in the Google OAuth client. Configure sensitive variables for the production environment using the provider dashboard, then redeploy. Verify anonymous access returns a redirect to `/signin` and a protected API returns HTTP 401. Verify a real enrolled student can sign in, read a cited page and sign out. Check an unlisted account separately.


Run `uv run --locked python stage_vercel.py` after preparing the handbook and before each deployment. Deploy only the generated `.pilot` directory. It combines Next.js with a Python function and excludes the local roster, raw document, PostgreSQL credentials, and model weights. Do not add secrets or private records to this folder.

Use a Vercel account you control. Configure SST_ENROLLMENT as a sensitive production environment variable with the approved roster JSON. An absent roster denies access. Redeploy after changes. The hosted pilot uses a Secure HttpOnly cookie containing the Google credential and revalidates it against Google and the roster on each protected request. Logout clears the browser cookie. Copied credentials remain valid until expiry or roster removal. Only use the production domain, with Vercel system environment variables enabled. Register the production HTTPS origin on the Google OAuth web client. Check a real allowed login, blocked login, chat, page citations and logout before sharing.

Local tests do not verify Vercel routing, provider permissions or production Google sign-in.

## Study coach and batch calendar

Apply `calendar.sql` once to the same PostgreSQL database as the backend. Locally use `docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 < calendar.sql`. Set SST_EDITOR_EMAIL in the backend environment to the lowercase verified SST address of the operator. The operator must also have current enrollment. Under Planner → Batch calendar, add assignments and exams in India time with estimated preparation minutes. Only the operator can edit. Dates are shared across the pilot. No individual student profile belongs in the calendar.

To use Claude Haiku 4.5, set ANTHROPIC_API_KEY in the private root .env, then run `systemctl --user restart sst-assistant-api` and reload the page. Never use a NEXT_PUBLIC variable for this key. Without a key, the local app uses Ollama. For hosted use set the key, SST_EDITOR_EMAIL, and DATABASE_URL as server secrets and initialize the managed PostgreSQL database. The hosted calendar requires durable database storage.

The student chooses whether to send details to the displayed provider and its inference providers. With consent, the coach sends the conversation text and upcoming calendar entries on each turn. Policy explanations send the question and relevant page text. The app keeps the conversation in the tab and stores no transcript in PostgreSQL. Clearing the tab does not delete data already sent to a provider. Do not share passwords, IDs or confidential records.

The model extracts seven daily time budgets. The server orders events by due time, reserves the due date itself and warns about work that does not fit. It uses the remaining time for the suggested focus topic. Check the model's interpretation of availability. Tell it about rest days or changes, and skip any completed events. The calculator remains independent of the coach.

## Local hybrid search lab

Use this profile on the development machine. Keep the loopback bindings. Elasticsearch, Qdrant, Redis, Moto and ZooKeeper use local trust and single instances. The hosted pilot uses handbook lookup and does not connect to these processes.

From the repository root, with a reviewed handbook export, its matching citation index, Poppler and the cached MiniLM encoder:

```sh
uv sync --locked --group retrieval
docker compose -f compose.yaml -f compose.ingestion.yaml --profile retrieval up -d --wait
curl -fsS --retry 20 --retry-all-errors --retry-delay 2 http://127.0.0.1:9200/_cluster/health
export OMP_NUM_THREADS=2 HF_HUB_OFFLINE=1
uv run --group retrieval --env-file .env python workers.py submit "$HOME/Downloads/SST Policies_2024.pdf"
uv run --group retrieval --env-file .env python workers.py consume
```

The consumer polls once. Repeat the consume command to process another message. To exercise historical registration, use `archive` instead of `submit` and run `backfill` instead of `consume`. The latter scans pending jobs and takes a nonblocking ZooKeeper lock per job. Run multiple backfill processes to distribute work. Moto stores S3 and SQS state in memory for this lab. Check that PostgreSQL has an active revision before setting `SST_RETRIEVAL=hybrid` in the private .env and restarting the local API. Removing that setting restores the existing local retrieval path after a restart. Include `--group retrieval` on uv commands while the pilot is enabled.

### Data flow and recovery

1. Hash the PDF bytes using SHA-256. Split the first four hex digits into two prefix directories. Only the code in workers.py writes raw objects. Both AWS clients point to Moto on loopback.
2. Register a pending job before queue delivery. A failed queue send is recoverable via backfill. Workers lock the job in PostgreSQL and verify the digest. The reviewed page map and citation text must match. Different editions require a separate review. Treat the PDF as an authorized administrative import.
3. Bound each passage by the MiniLM context, with up to 15 words of overlap. Store the section, page, official links, student audience and revision in PostgreSQL. Write Elasticsearch and Qdrant projections in batches of 64. Switch the active pointer in the same SQL transaction as the job status only after both writes succeed. Replay of a completed queue delivery exits before encoding. The visibility timeout is ten minutes. The database lock serializes duplicate deliveries.
4. A failed job can leave unreachable index entries. Previous revisions occupy space until an operator retires them. Inspect the active pointer and running jobs before cleanup. The local SQS redrive policy sends messages to `sst-imports-dlq` after three unsuccessful receives on subsequent polling. Each consume command polls once. Inspect the job ID and fix the cause before retrying. Queue redrive leaves the SQL job pending, so manually running backfill can retry it independently. Moto loses queue contents on restart. The lab has no automatic garbage collection or managed AWS setup.
5. Verified enrollment gates all three read endpoints. Only the student handbook is published. The service chooses the audience. Revision and audience restrict both searches and PostgreSQL hydration. Redis holds ranked IDs for five minutes keyed by query hash, revision, audience, encoder version and threshold. A cache miss starts both searches concurrently. A single failed search branch degrades to the surviving one without caching. Two failed branches return an unavailable response on a cache miss.
6. Reciprocal rank fusion adds 1/(60 + position) per distinct ID per list. Cosine similarity filters the vector branch only. A fused score measures ranking agreement and cannot establish factual support. Check coverage on unsupported questions before expanding the pilot.

### Verification

GitHub Actions runs locked Python tests, Node tests and the Next.js production build on pushes and pull requests. Tests requiring the private handbook skip on a clean checkout. No deployment runs from this workflow.

For local diagnostics, Uvicorn logs cache outcomes (`hit`, `miss`, `joined`, `disabled`) and BM25 and vector branch times in milliseconds. The timing includes query embedding in the vector branch. The new log records omit queries, IDs and student identities. Normal HTTP access logs may still contain query strings. Use synthetic requests for demos.

```sh
uv run --group retrieval python -m unittest
uv run --group retrieval --env-file .env python evaluate_hybrid.py
uv run --group retrieval --env-file .env python evaluate_hybrid.py --suite extended
uv run --group retrieval python evaluate_hybrid.py --suite abstention
node --test web/*.test.mjs
```

The default diagnostic uses nine expected page sets. The extended suite uses 40. The abstention suite requires only the prepared handbook and exits with a failure if any negative example receives an answer. Inspect the labels in evaluate_hybrid.py before changing the handbook. It reports first-place hits, hits in the first three positions, truncated mean reciprocal rank and repeated lookup time including PostgreSQL reads. It does not evaluate answer correctness or throughput.

Both answer endpoints use the same decision logic. In hybrid mode, send `"ai": true` for model selection and also `"external": true` to consent when a remote provider is configured. Otherwise the hybrid endpoints use handbook lookup alone. If Claude fails validation or a sensitive question bypasses generation, the server uses an independently matched handbook answer or reports insufficient evidence. The base profile retains local extractive QA for unmatched questions.

The web client requests a POST event stream via /api/ask, and JSON callers can still use /ask. The local hybrid path emits progress, model-selected excerpts with source links and a final result. Reviewed rules and validated model answers are delivered as complete results. For the local model, only a complete validated ID triggers display of a cited passage. An interrupted stream results in a retry prompt.

To stop the optional services after switching back to the base profile, run
`docker compose -f compose.yaml -f compose.ingestion.yaml --profile retrieval stop elasticsearch qdrant redis aws-local coordinator`.
