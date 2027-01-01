# SST Assistant interview guide

Use this guide in a mock interview. Give your own answer before reading the right column. Then open the referenced implementation and show one measurement, condition or failure check. Distinguish the local lab, the base profile and the packaged web pilot.

[Architecture](README.md#system-design) · [Retrieval benchmark](evaluate_hybrid.py) · [Hands-on exercises](#hands-on-exercises)

## Five-minute demo

From the project root with dependencies installed, run

```sh
.venv/bin/python -m unittest -v test_retrieval.HybridAnswerTests test_retrieval.HybridTests.test_concurrent_misses_share_only_inflight_ranking test_retrieval.HybridTests.test_cache_scope_and_fallback
```

1. **Show the failure first.** Open [the deadline test](test_retrieval.py). A student asks for a scholarship deadline. The search stub returns a paragraph about grades. Previously the streaming Claude path could present that paragraph as the answer. Trace [answer_events](app.py) and [explain_candidates](assistant_ai.py). Both transports now abstain in this case. Show how a valid page number still cannot prove a claim.
2. **Explain the concurrency test.** The first keyword lookup waits until a second caller joins. With Redis disabled, both callers receive the same IDs after one keyword call and one vector call. A later call runs a fresh search. Point to the lock in [hybrid.py](hybrid.py) and explain why it is released before network I/O.
3. **Break a dependency.** The fallback test simulates one branch failing, then both, then recovery. The warnings are expected. A partial ranking can serve the current callers but stays out of Redis.
4. **Separate evidence from estimates.** These tests use mocks. The nine-question benchmark measures page ranking. For a hypothetical ten million documents with eight chunks each, 384 float32 values per chunk require 122.88 GB for raw vectors alone. Using 1,536 dimensions raises that to 491.52 GB before graph indexes, metadata and replicas. The pilot uses 384 dimensions.

For a live comparison, use the [expanded evaluation](README.md#expanded-evaluation). In the 40-question run, fusion placed seven more expected pages first than BM25. Three expected pages still fell outside the first three results. Use the committee membership example to explain why you would inspect missed candidates before adding a reranker. Run `.venv/bin/python evaluate_hybrid.py --suite abstention` with the private handbook to demonstrate the separate missing-answer check.

The demo covers schema validation and deterministic routing. The application selects retrieval and planning operations in Python. It does not implement an autonomous tool-calling loop or semantic answer cache. Exact keys keep similar questions about different conditions separate.

## A two-minute walkthrough

> Students need fast access to official rules. A question about retaining a scholarship can match a paragraph about winning a new award. I built a policy assistant that shows its sources and uses reviewed language for rules that are easy to reverse. I separated sign-in from enrollment because an institutional account can outlive a student's enrollment.
>
> I started with exact vector search, then built a local comparison using Elasticsearch and Qdrant. I ran both retrieval branches concurrently and combined their ranks. On 40 hand-labelled questions the expected page came first 29 times with lexical search, 28 with vector search and 36 with fusion. I'd expand the evaluation with negative examples and questions written by students before generalizing.
>
> I measured retrieval and generation separately. Repeat lookups took about 38 ms on average. The local model took about 41 seconds to return the first cited excerpt on one request. That result tells me to profile the model path before spending more time on the cache.

Use first-person claims only for work you personally understand and can reproduce. Explain how AI-assisted implementation was checked. Include failures and scope limits.

## 1. Product and requirements

| # | Interview question | Answer you should be able to defend |
| --- | --- | --- |
| 1 | Who has the problem? | Enrolled students repeatedly search for policies, forms and rules across college resources. A useful success measure is time to a verified answer or correct form. |
| 2 | What does a successful lookup look like? | The answer identifies the correct edition and cohort, gives the relevant condition, and links to a page or resource the student can inspect. |
| 3 | Where could ordinary search suffice? | Exact titles, known forms and curriculum links. A reviewed mapping avoids an inference call and gives predictable navigation. |
| 4 | Why retrieval at all? | Rules change and exceptions matter. Versioned passages can be updated independently and cited at response time. |
| 5 | Why avoid fine-tuning for policy facts? | Updating a date would require additional training or retrieval anyway. A document index supports release checks and source inspection. |
| 6 | How would you measure adoption? | Measure successful source opens and voluntary helpfulness feedback in a small approved pilot. Avoid logging raw questions and individual grades. |
| 7 | What counts as a failure? | A confidently wrong deadline, missed exception, stale rule, inaccessible form, unsupported answer or unauthorized disclosure. |
| 8 | What would you remove on a constrained server? | Start with reviewed handbook lookup. Retain access checks, citations and abstention. Evaluate the incremental retrieval gain before provisioning more services. |

## 2. Authentication, authorization and privacy

Read [identity.py](identity.py), [deadlines.py](deadlines.py) and [test_access.py](test_access.py).

| # | Interview question | Answer |
| --- | --- | --- |
| 9 | Why is a student ID insufficient? | Anyone who knows the ID can type it. The login requires proof of account control through a verified Google credential. |
| 10 | Which claims do you validate? | Google verifies signature, audience, issuer and validity. The application checks sub, a verified email, the exact institutional domain and the hosted-domain claim. |
| 11 | Can the browser enforce the email domain? | A user can call the API directly. The server must enforce the check. The Google account picker hint is only a convenience. |
| 12 | How do you handle alumni? | A valid email still needs a current enrollment entry. An operator reviews enrollment and sets its last permitted date in India. |
| 13 | What happens when a user is removed mid-session? | The next protected request rechecks enrollment. A stream already in flight can finish unless a separate revocation check interrupts it. |
| 14 | How do authentication and authorization differ here? | Identity verification establishes the account. The enrollment rule permits access. The editor rule grants calendar writes. |
| 15 | Who can see editor-only passages? | The current import assigns student scope throughout. The API fixes that audience. An editor-only index would also need role checks on page readers and every alternate lookup path. |
| 16 | Can a student submit another email as a request parameter? | Editor checks use the verified identity returned by the dependency. Student-provided role claims have no authority. |
| 17 | Why use an HttpOnly cookie? | It reduces script access to the session value. Origin checks and SameSite settings reduce cross-site submission risks. Malicious scripts could still act within an authenticated page. |
| 18 | What changes when adding multiple API replicas? | Process memory is isolated. A shared session store or revalidated tokens are needed. The hosted pilot rechecks a token and the deployment's enrollment configuration. |
| 19 | What happens on logout? | The local process invalidates its random key. Hosted logout clears the browser cookie. A copied identity token can remain usable until expiry or permission removal. |
| 20 | How are confidential documents excluded? | The operator controls ingestion. PDF boundaries and links have a review step. An upload feature would need quarantine, file limits and access classification before indexing. |
| 21 | What reaches an external model? | With permission the backend sends selected policy evidence and the question, or planner messages and upcoming calendar entries. API keys stay on the server. |
| 22 | Why exclude the roster from source control? | It contains identifiable student data and changes independently of the software. Removing it in a later commit would leave the earlier commit accessible. |

## 3. Data ingestion and distributed workers

Read [workers.py](workers.py), [prepare_policy.py](prepare_policy.py) and [hybrid.py](hybrid.py).

| # | Interview question | Answer |
| --- | --- | --- |
| 23 | Why store raw bytes? | A parsing fix or new embedding model requires a reproducible input. The object key and digest connect each job to the source bytes. |
| 24 | How does prefix partitioning work? | A SHA-256 digest supplies two two-character directories. There are 256 possible values at each level. This organizes keys and helps distribute work by prefix. |
| 25 | Is the object key the document version? | It identifies a byte sequence. A logical document can have many exports. An index revision also depends on parsing, enrichment and embedding choices. |
| 26 | What if a single byte changes? | The digest generally changes. The reviewed text comparison decides whether the edition is acceptable. |
| 27 | Why send a job ID through SQS? | Small messages simplify retries. The worker can read the trusted digest and job state in PostgreSQL. |
| 28 | What if upload succeeds and SQL fails? | The object can be orphaned. Re-submit the source and inventory unreferenced objects before any retention cleanup. |
| 29 | What if SQL succeeds and queue submission fails? | The job remains pending. The ZooKeeper backfill can find it. An outbox relay would close the publisher gap for continuous production use. |
| 30 | Why do you need ZooKeeper if you use SQS? | The backfill is a separate scan of pending history. ZooKeeper distributes job claims among backfill workers. PostgreSQL also arbitrates races with queue consumers. |
| 31 | Is ZooKeeper essential for this corpus? | A PostgreSQL work queue using row locks and SKIP LOCKED could handle this pilot. The lab lets us observe independent coordinators competing for work. |
| 32 | Is processing exactly once? | Delivery can repeat. Completed jobs exit on the state check. A crash after a partial remote write can create unused entries on retry. |
| 33 | What if processing exceeds the queue lease? | The message can be delivered again. The job row lock blocks conflicting work. A long-running deployment should renew visibility and bound attempts. |
| 34 | What happens after ZooKeeper session loss? | The job lock may be released. SQL serializes the same job. Fencing tokens would be needed if workers could issue conflicting writes to the same live object. |
| 35 | Why hold a database transaction during encoding? | It simplifies duplicate exclusion for a small pilot. Long transactions tie up a connection and delay cleanup. At scale, use short leases and verify ownership when publishing. |
| 36 | How do you handle a poison message? | The local SQS policy moves the message to a dead-letter queue after three failed receives and another poll. The SQL job remains pending. Backfill can retry it, so investigate the cause before running recovery. |
| 37 | Can you import every PDF automatically? | The worker targets one reviewed export. Multi-document support would need per-document revision pointers, reliable headings, source-specific access and edition-aware citations. |
| 38 | What does the queue experiment establish? | Both local import paths published and a duplicate job preserved the revision. Moto exercises the API locally. AWS IAM, network policies and live service behavior still require separate checks. |

## 4. Extraction, embeddings and storage

| # | Interview question | Answer |
| --- | --- | --- |
| 39 | Why use HTML for Google Docs? | Heading anchors and hyperlink labels survive in the export. The student can jump to the specific rule or form. |
| 40 | How do PDF citations work? | The importer retains physical page numbers. The protected page reader opens that number in the extracted handbook edition. |
| 41 | What can go wrong with tables? | Text extraction can detach a requirement from its action. Inspect threshold tables visually and preserve the source link. |
| 42 | How would you support scanned forms? | Detect pages with insufficient text, queue OCR, inspect confidence and page coordinates, then review before publication. |
| 43 | Why include section names in the embedding? | A sentence such as “submit within 15 days” lacks a subject. A section title can add critical context. |
| 44 | How are chunks sized? | Start from a bounded word window. Enforce the tokenizer limit including the title. Overlap the tail so a rule crossing a boundary stays discoverable. |
| 45 | How can overlap hurt? | Neighboring chunks compete for the same evidence budget. Several top passages can cite a single page. Evaluate page diversity and condition coverage. |
| 46 | Why use 384 dimensions? | The selected MiniLM encoder produces 384 coordinates. A compatible collection and query encoder must agree on both dimension and representation. |
| 47 | What is the raw vector footprint? | 434 × 384 × 4 = 666,624 bytes for one float32 copy before graph edges, IDs, replicas or metadata. |
| 48 | How would you change embedding models? | Create a new versioned collection, re-embed, compare recall, switch the query encoder and corpus together and retain a rollback path. |
| 49 | Why PostgreSQL plus two indexes? | SQL gives transactions for source text, roles, job state and rollout. The two search engines specialize in ranking and can be reconstructed. |
| 50 | Why keep the original pgvector path? | It is a small, exact semantic baseline for the original tab. Hybrid retrieval measures a different handbook corpus. Comparing them directly requires matching the data first. |

## 5. Search, fusion and evaluation

| # | Interview question | Answer |
| --- | --- | --- |
| 51 | What does BM25 reward? | Rare matching terms, frequency with diminishing returns and document-length normalization. Exact names, policy codes and terms often benefit. |
| 52 | Where does semantic search help? | “Class leave” can match an attendance exemption paragraph with different wording. The encoder projects the question and chunks into a common space. |
| 53 | Why use cosine similarity? | It compares direction and divides out vector length. The threshold is model- and corpus-dependent. |
| 54 | What does HNSW trade for speed? | Extra memory and index construction in exchange for traversing a limited set of neighbors. Higher search effort can improve recall at higher latency. |
| 55 | How do you verify ANN recall? | Compare approximate results with exact results on the same filtered collection for many queries. Record recall at k and p95 latency while varying search effort. |
| 56 | Why query in parallel? | On a cold miss, independent branch times overlap. The slower branch, queue delay, fusion and hydration still contribute to latency. |
| 57 | Why apply filters before ranking? | Ineligible IDs consume the candidate budget and can push eligible answers out of the shortlist. Recheck constraints when loading the final text. |
| 58 | Why use RRF? | BM25 and cosine have different score scales. Rank fusion rewards agreement using only positions. |
| 59 | Work through one RRF example. | For lists [A,B] and [C,B], B gets 2/62. A and C each get 1/61. B wins. Ties follow insertion order. |
| 60 | What does k=60 control? | Larger k reduces the advantage of the first few ranks and favors agreement. Compare alternatives on validation labels. |
| 61 | How do you handle one failed branch? | Use the surviving ranking for that request, log the branch failure and avoid storing a degraded result in Redis. |
| 62 | Why can unrelated questions still retrieve chunks? | A nearest neighbor always exists in a populated collection. A lexical match may also cover only part of the question. Validate evidence and abstain when the requested fact is absent. |
| 63 | Explain the internship result. | Each branch put the expected form on page 43 in second position. They disagreed about first place. Two second-place contributions moved page 43 to first. |
| 64 | What does MRR@3 reward? | First relevant passage at rank one contributes 1, rank two contributes 0.5, rank three contributes 0.333, and later matches contribute zero. Average over all queries. |
| 65 | Does 9/9 prove production accuracy? | The labels cover nine expected page sets. The score measures ranking on those questions. Evaluate unseen paraphrases, tables, missing answers and edition conflicts separately. |
| 66 | What would you add to the evaluation set? | Anonymous real pilot phrasings, requests with similar vocabulary but different intent, out-of-scope requests and multi-page answers checked by two reviewers. |
| 67 | How would you compare improvements fairly? | Freeze the corpus, model and cutoff. Change one ranking factor. Measure per-question wins, losses and latency across cold and warm runs. |
| 68 | Why can a correct page still produce a bad answer? | A chunk can omit a condition, a table can be misread or a generator can reverse a comparison. Evaluate the final claim and its exact evidence separately. |

## 6. Redis and consistency

Read [hybrid.py](hybrid.py) and [test_retrieval.py](test_retrieval.py).

| # | Interview question | Answer |
| --- | --- | --- |
| 69 | Where exactly do you cache results? | After the active revision lookup and before parallel retrieval. Redis stores JSON arrays of fused IDs. |
| 70 | What makes two lookups equivalent? | Encoder and retrieval version, query text after trimming, revision, audience and similarity threshold match. |
| 71 | Why omit the requested limit from the key? | The stored list is the full fused ranking. The service slices it after permission and date checks. |
| 72 | Why avoid an answer cache? | Reviewed wording, consent, provider settings and enrollment can change. Rebuilding the response from current evidence limits stale text reuse. |
| 73 | Would you store the coach transcript here? | The retrieval cache is shared within a scope. Individual planner data would need separate consent, ownership, retention and access controls. |
| 74 | What does five minutes buy you? | A short reuse window for common queries and bounded stale entries. Measure reuse distance, memory and invalidation rate to tune it. |
| 75 | How does a new revision invalidate old entries? | A request reads the SQL pointer first. The revision is part of the key. An in-flight query can lose its results if the active pointer changes before hydration. |
| 76 | What if permissions change while entries are warm? | Enrollment is checked before the ID lookup and audience is checked again in SQL. If finer permissions arrive, add those constraints to both candidate searches, the key and final source access. |
| 77 | Can a cache hit bypass PostgreSQL? | It still reads the release pointer and loads authorized chunks. If SQL is down, fail closed. |
| 78 | How do you prevent cache poisoning after a branch timeout? | The service skips writes when only one branch completed. It also checks the result type and reloads ID content through constrained SQL. |
| 79 | Is a miss cached? | Two completed branches can return an empty list. Redis stores it as JSON. New corpus versions change the key. |
| 80 | What happens if 100 students ask the same question at once? | Overlapping lookups for the same key share a future within one process. SQL hydration and model calls remain per request. Other processes can still miss independently. |
| 81 | What is the difference between TTL and LRU? | TTL limits entry lifetime. The eviction policy frees memory when capacity is reached. A key may disappear before its TTL. |
| 82 | Why hash questions? | Fixed-length keys avoid placing raw text in key listings. Someone can still hash common questions and compare them. |
| 83 | How would you estimate hit rate? | Count reads, hits, misses, errors and bypasses per profile. Use hits divided by completed lookups. Keep raw questions and student identities out of metric labels. |
| 84 | How did you verify a real Redis hit? | Check SETEX and TTL using a synthetic fixture. Repeat a live query with both search calls patched to fail on invocation. Compare the returned citations. |

## 7. Database design and reliability

| # | Interview question | Answer |
| --- | --- | --- |
| 85 | Why use JSONB for links? | A chunk may have different numbers of labelled links. The API usually reads the full list. Normalize them if updates or joins on resource identity dominate. |
| 86 | How does the database preserve ranking order? | ANY filters by ID. An explicit ordering by input array position retains fused order. SQL does not otherwise guarantee row order. |
| 87 | How does an old reindex avoid overwriting a new one? | The publisher serializes release updates and checks newer active jobs. A stale historical job is marked superseded. |
| 88 | How do you roll back a release? | Verify the matching reader, permissions, database rows and both projections. In a transaction coordinate the pointer and job state. Verify representative citations after the switch. |
| 89 | What if a database read replica lags? | It can expose a stale active pointer. Use the primary for permission-sensitive release decisions or require read-after-write consistency. |
| 90 | How do you clean up unused revisions? | Inventory the active revision, pending work and rollback window. Identify old orphaned projections, wait for in-flight requests, and delete by exact revision after operator review. |
| 91 | Why use a content checksum and a random chunk ID? | A checksum detects identical bytes. A random projection ID isolates retry attempts. An idempotent deterministic chunk ID would need stable source, version and splitting rules. |
| 92 | Does Postgres make Elasticsearch and Qdrant transactional? | Each service has its own durability model. Atomic pointer publication controls which revision can be read. Failed remote writes may require repair. |
| 93 | Is the database connection pooled? | The current helper opens a connection per use. Measure connection creation and server limits. A connection pool or managed pooler becomes valuable under concurrent load. |
| 94 | What if the queue emulator restarts? | Its in-memory S3 and SQS state can disappear. The published chunks remain in their volumes. Re-register authorized originals for lost pending objects before replay. |
| 95 | Which database queries deserve EXPLAIN ANALYZE? | Hydration by passage ID, pending-job scanning and event lookup by due date. Compare actual rows with estimates and inspect buffer reads on representative data. |

## 8. Model behavior and streaming

Read [app.py](app.py), [answers.py](answers.py), [streaming.py](streaming.py), [assistant_ai.py](assistant_ai.py) and [the client parser](web/app/readEvents.js).

| # | Interview question | Answer |
| --- | --- | --- |
| 96 | What was a concrete generation failure? | A model reversed the scholarship inequality while using the right numbers. The reviewed answer path protects threshold-sensitive questions. Test comparative direction as well as numbers. |
| 97 | Can a prompt guarantee factuality? | No. The application constrains evidence IDs, validates references and numbers, and sometimes uses vetted answers. Unsupported claims and incomplete excerpts still need evaluation. |
| 98 | What is the difference between ranking and answer selection? | A document can be relevant to scholarships while omitting the deadline. The selector must check that it contains the requested fact. |
| 99 | Why return a server-derived link? | The model supplies a selected identifier. The backend maps it to an approved heading, page and resource URL. |
| 100 | How do you handle an invalid model response? | Reject out-of-range IDs and invalid structures. The explanation path can fall back to reviewed text. Stream errors reach the retry state. |
| 101 | What is the time-to-first-answer metric? | Measure request to first useful evidence independently of a progress message and full completion. One trace took about 41 seconds to first evidence. |
| 102 | Why use SSE here? | Each question generates an ordered response with one-way updates. A fetch request can carry JSON and session context while the browser consumes its response incrementally. |
| 103 | Why use fetch over EventSource? | The chat already posts a question and provider-consent choices. It uses an abort signal to cancel and a reader to handle response frames. |
| 104 | How do you handle a partial UTF-8 character? | TextDecoderStream preserves decoder state across network reads. The parser buffers until a complete event delimiter arrives. |
| 105 | Why wait for a comma or bracket after an ID? | A partial 1 could still be the beginning of 12. Premature selection could show the wrong source even if the final output is valid. |
| 106 | What if the model repeats the same evidence ID? | A set in the local stream removes duplicates before the UI receives them. Multiple different IDs may still reference the same page. |
| 107 | What happens after the HTTP status is sent and the model fails? | The stream emits an error event. A missing final frame also triggers the retry path. Authorization errors are returned before streaming starts. |
| 108 | How does the proxy affect streaming? | Reading the whole body as JSON would buffer the answer. The Next.js handler forwards the stream and sets no-store and anti-buffering headers. Actual hosted proxy buffering needs a live check. |
| 109 | How do you handle model prompt injection in a document? | Treat passages as data. Limit model output to validated references and give it no write credentials. Include adversarial passages and mismatched evidence in a test set. |
| 110 | How do you reduce paid inference costs? | Review repeated policy cases, trim irrelevant evidence, require explicit provider consent, measure tokens per answer and set spending caps before public use. |
| 111 | Which answer path does the hosted pilot use? | Reviewed rules and packaged BM25 plus precomputed MiniLM vectors. OpenRouter can explain supported excerpts with consent. Query vectors approximate a sentence using known terms. Local Ollama, Docker and the hybrid indexes require their own infrastructure. |
| 112 | Where would you optimize first? | Profile cold model startup, prompt evaluation and generation separately. Compare fewer candidates, smaller contexts and a warm model while checking citation completeness. |

## 9. Academic planner and calendar

| # | Interview question | Answer |
| --- | --- | --- |
| 113 | Why keep numerical work in code? | The inputs and formula can be validated and tested. The model can ask about goals and extract availability while the calculator and scheduler perform the arithmetic. |
| 114 | Work a credit-weighted example. | Ratings 9 and 5 with credits 3 and 1 produce (27+5)/4 = 8. An 8.5 target needs two additional weighted points. |
| 115 | Why avoid converting every percentage to a rating? | The handbook treats bands as illustrative. Actual faculty ratings and course-specific adjustments determine the input. |
| 116 | Derive attendance recovery. | With A attended out of H held, (A+x)/(H+x) ≥ 0.75 gives x ≥ 3H−4A. Clamp at zero. Six attended out of ten requires six consecutive classes. |
| 117 | How do you prioritize shared work? | Query upcoming events in due-time order. Allocate available minutes before each due date and use remaining time for the focus topic. |
| 118 | What if a student has work due tonight? | The conservative scheduler excludes the due date and reports a deficit. A more precise scheduler would need actual time windows. |
| 119 | How do you avoid double-counting finished assignments? | The student selects event IDs to skip in the next turn. The backend filters those entries from the upcoming list for that request. |
| 120 | What happens when a teacher changes a deadline? | A new planning call fetches current calendar entries. An existing plan in the tab can become stale. A calendar revision indicator could prompt recalculation. |
| 121 | Why use timezone-aware datetimes? | The same instant can fall on different local dates. PostgreSQL stores the instant. The scheduling logic converts deadlines to Asia/Kolkata. |
| 122 | How can a student ask for help without disclosing marks? | They can describe one academic difficulty or task. The coach can suggest a small action and ask one follow-up before requesting a weekly budget. |
| 123 | Can the operator read private coaching history? | There is no transcript table or operator transcript view. The backend processes requests in memory. External-provider processing follows the student's selection. |
| 124 | What happens if the model invents free time? | The backend validates the seven-element budget and its bounds. The student can correct availability. A confirmation step would improve confidence for complex constraints. |

## 10. Operations, deployment and scale

| # | Interview question | Answer |
| --- | --- | --- |
| 125 | Why does the web page sometimes load while chat fails? | Next.js and FastAPI have separate processes. Check the proxy response, API reachability, SQL, model availability and the selected profile in that order. |
| 126 | How do you deploy the pilot safely? | Build a fresh allowlisted package, inspect uploaded files, set server-side environment values, register the HTTPS OAuth origin and verify allowed and denied users. |
| 127 | Why avoid raw credentials in Git? | Code is copied and cached. Provision database passwords and API keys through the environment. Commit only placeholders. Rotate any exposed value at its provider. |
| 128 | What would you monitor? | Per-branch latency, cache hit rate, retrieval failures, abstention frequency, time to first evidence, completion latency, token cost, queue age and unprocessed import count. |
| 129 | How would you size inference for 400 students? | Measure arrivals near deadlines and model service time. At 0.2 requests per second and 42 seconds per response, Little's law suggests about 8.4 requests in flight in steady state. This is a hypothetical load. |
| 130 | What is the bottleneck at exam time? | The observed local generation is slow. Measure model queue depth, CPU, pending requests and timeouts. Bound concurrency, reject excess work cleanly and offer verified excerpts. |
| 131 | Why are p95 and p99 useful? | Averages hide slow requests. A percentile indicates the wait experienced by students near the slow end. A nine-query sample is too small for a stable tail estimate. |
| 132 | Which service failures should fail closed? | Identity, enrollment and authoritative content access. A failed cache can be skipped. A failed ranking branch can degrade to the survivor. |
| 133 | What is your disaster recovery plan? | Preserve authorized original objects, page maps, SQL backups, encoder version and infrastructure definitions. Restore a test environment, rebuild projections and verify labels and roles before switching traffic. |
| 134 | How would you support several colleges? | Introduce an explicit tenant key chosen server-side. Include it in job ownership, SQL constraints, projection filters, citations, cache identity, calendar access and evaluations. |
| 135 | How do you prevent a stampede when a policy changes? | The process coalesces simultaneous lookups by key and removes the future on success or failure. Multiple replicas can still duplicate work. Measure that cost before adding distributed coordination. |
| 136 | How do you control public API costs? | Set limits per verified user, batch and provider budget. Track token counts without retaining questions. Reject excess requests before inference. |
| 137 | What would you do about source staleness? | Track the handbook edition, academic term and publication date. Add a source-owner review for conflicting deadlines. Require a fresh evaluation before switching editions. |
| 138 | What is your strongest example of a design trade-off? | RRF improved first-page accuracy on the small local set while adding two projections, optional dependencies and rollout complexity. The hosted handbook path remains simpler to operate. |

## Hands-on exercises

| # | Prompt | Evidence to produce |
| --- | --- | --- |
| 139 | Reproduce a Redis hit. | Follow the [cache experiment](README.md#redis-cache), disable both search calls on the second request and show identical citations. |
| 140 | Measure a cold search. | Use a new query and a warmed encoder. Time PostgreSQL pointer read, parallel branches, fusion and hydration independently. |
| 141 | Diagnose a stale cache report. | Check the active revision, audience, filter times, cache version, scope and whether the question used a reviewed rule. |
| 142 | Simulate an index outage. | Mock one branch raising a timeout, assert only surviving IDs are returned and verify no cache write. Then fail both branches. |
| 143 | Prove replay behavior. | Read the active job sequence. Reprocess the same job in an isolated lab. Compare active revision and counts. Contrast this with explicitly submitting the PDF again. |
| 144 | Draw the publication race. | Mark the point where a newer job finishes first. Explain how the advisory lock and newer-active check affect the old job. |
| 145 | Build a missing-answer set. | Ask about an unlisted cafeteria menu, a scholarship application deadline, a future policy, a different institution and a specific personal grade. Record abstentions and false answers. |
| 146 | Verify authorization after a cache hit. | Use a temporary roster and simulated identity. Remove the fixture account, reuse the session and assert 403 before retrieval. |
| 147 | Trace a slow streaming answer. | Time the POST, first progress frame, first cited passage and done frame independently. Repeat with a warm cache to locate the bottleneck. |
| 148 | Reproduce a split SSE frame. | Run `node web/stream.test.mjs`. Explain why decoding individual bytes as complete strings corrupts Unicode. |
| 149 | Design a mid-import crash experiment. | In an isolated test inject a partial bulk failure. Assert that the previous active pointer remains, identify abandoned records and retry from the pending job. |
| 150 | Defend the project in five minutes. | Draw both flows, explain one access failure, work the RRF math, show the cache hit and finish with the measurements and their limits. |

## Behavioral prompts

- **What assumption changed?** Explain how the scholarship deadline query retrieved a relevant page that lacked the requested deadline. Describe the evidence checks and their limitations.
- **How did you review generated code?** Walk through the check for split model IDs and the byte-by-byte stream test. Explain which bug each catches.
- **How did you decide what to postpone?** Use journal persistence or university data integration. Describe the student benefit, the extra data exposure and the decision to test manual input first.
- **What would you do with a week of pilot feedback?** Group questions by failure type. Verify the biggest category with a labelled sample. Change one component, compare against the previous release and keep a rollback path.
- **What would you avoid claiming?** Measured simultaneous-user capacity, live AWS performance, guaranteed correctness, administrative enrollment synchronization and cross-region recovery need independent evidence.
