"""Versioned search projections. PostgreSQL owns content, release state and permissions."""
import hashlib
import json
import logging
import os
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date
from functools import cache
from pathlib import Path
from threading import Lock
from time import perf_counter

import requests

try:
    from redis.exceptions import RedisError
except ImportError:
    RedisError = None

import handbook
from database import connect

LOG = logging.getLogger(__name__)
METRICS = logging.getLogger("uvicorn.error.sst")
ES = "http://127.0.0.1:9200/sst-passages-v1"
QD = "http://127.0.0.1:6333/collections/sst-passages-v1"
POOL = ThreadPoolExecutor(max_workers=8)
_pending = {}
_pending_lock = Lock()
SCHEMA = Path(__file__).with_name("retrieval.sql")
VERSION = "v1-minilm-l6-384"


def enabled():
    return os.getenv("SST_RETRIEVAL") == "hybrid"


def call(method, url, **kwargs):
    response = requests.request(method, url, timeout=(2, 10), **kwargs)
    if response.status_code == 422:
        raise ValueError(response.text[:300])
    response.raise_for_status()
    return response.json()


def ensure_indexes():
    if requests.get(ES, timeout=4).status_code == 404:
        call("PUT", ES, json={"settings":{"number_of_replicas":0}, "mappings":{"properties":{
            "revision":{"type":"keyword"}, "audience":{"type":"keyword"},
            "heading":{"type":"text"}, "passage":{"type":"text","similarity":"BM25"}
        }}})
    if requests.get(QD, timeout=4).status_code == 404:
        call("PUT", QD, json={"vectors":{"size":384,"distance":"Cosine"},
                             "optimizers_config":{"indexing_threshold":64}})


def split_page(page, encoder):
    words = page["text"].split()
    start = 0
    while start < len(words):
        end = min(len(words), start+115)
        while end > start:
            body = " ".join(words[start:end])
            tokens = encoder.tokenizer(page["heading"]+"\n"+body, truncation=False,verbose=False)
            if len(tokens["input_ids"]) <= encoder.max_seq_length:
                break
            end -= 1
        if end == start:
            raise ValueError("Cannot fit a word in the encoder context")
        yield body
        if end == len(words):
            break
        start = max(start+1,end-15)


def publish(pages, encoder, *, job=None, db=None):
    audience = "student"
    from psycopg.types.json import Jsonb
    revision = str(uuid.uuid4())
    rows = []
    for number,page in sorted(pages.items()):
        if 37 <= number <= 40 or number == 143:
            continue
        for body in split_page(page,encoder):
            rows.append(dict(id=str(uuid.uuid4()), page=number, heading=page["heading"],
                             passage=body, links=page["links"], audience=audience,revision=revision))
    if not rows:
        raise ValueError("No searchable content")
    ensure_indexes()
    with (nullcontext(db) if db is not None else connect()) as db:
        db.execute(SCHEMA.read_text())
        with db.cursor() as cursor:
            cursor.executemany("""INSERT INTO sst_chunks
              (id,revision,audience,page,heading,passage,links)
              VALUES (%(id)s,%(revision)s,%(audience)s,%(page)s,%(heading)s,%(passage)s,%(links)s)""",
              [dict(row,links=Jsonb(row["links"])) for row in rows])
        for offset in range(0,len(rows),64):
            batch = rows[offset:offset+64]
            vectors = encoder.encode([r["heading"]+"\n"+r["passage"] for r in batch])
            points, lines = [], []
            for row,vector in zip(batch,vectors,strict=True):
                payload = {k:row[k] for k in ("audience","revision")}
                points.append(dict(id=row["id"],vector=vector.tolist(),payload=payload))
                lines.extend([json.dumps({"index":{"_id":row["id"]}}),
                              json.dumps(dict(payload,heading=row["heading"],passage=row["passage"]))])
            result = call("POST",ES+"/_bulk",data="\n".join(lines)+"\n",
                          headers={"Content-Type":"application/x-ndjson"})
            if result["errors"]:
                raise RuntimeError("Elasticsearch rejected a batch")
            if call("PUT",QD+"/points?wait=true",json={"points":points})["result"]["status"]!="completed":
                raise RuntimeError("Qdrant write incomplete")
        call("POST",ES+"/_refresh")
        if job is not None:
            db.execute("SELECT pg_advisory_xact_lock(552910)")
            newer = db.execute("SELECT 1 FROM sst_imports WHERE sequence>%s AND state='active'", (job,)).fetchone()
            state = "superseded" if newer else "active"
            db.execute("UPDATE sst_imports SET state=%s,revision=%s WHERE sequence=%s", (state,revision,job))
            if newer:
                return
            db.execute("UPDATE sst_imports SET state='superseded' WHERE sequence<%s AND state='active'", (job,))
        db.execute("""INSERT INTO sst_active VALUES ('handbook',%s)
                    ON CONFLICT (source) DO UPDATE SET revision=excluded.revision""",(revision,))
    print(f"Published {len(rows)} chunks in revision {revision}")


def lexical(question, filters):
    query = {"bool":{"filter":[{"term":{k:v}} for k,v in filters.items()],
                     "must":[{"multi_match":{"query":question,"fields":["passage","heading^1.5"],
                                             "minimum_should_match":"40%"}}]}}
    data = call("POST",ES+"/_search",json={"size":30,"_source":False,"query":query})
    if data["timed_out"] or data["_shards"]["failed"]:
        raise RuntimeError("Incomplete keyword search")
    return [hit["_id"] for hit in data["hits"]["hits"]]


def semantic(question, filters, encoder, threshold):
    conditions = [{"key":k,"match":{"value":v}} for k,v in filters.items()]
    data = call("POST",QD+"/points/query",json={
        "query":encoder().encode(question).tolist(), "limit":30,"score_threshold":threshold,
        "filter":{"must":conditions},"params":{"hnsw_ef":96}})
    return [point["id"] for point in data["result"]["points"]]


def fuse(rankings, k=60):
    scores = {}
    for ranking in rankings:
        for rank, key in enumerate(dict.fromkeys(ranking),1):
            scores[key] = scores.get(key,0) + 1/(k+rank)
    return sorted(scores,key=scores.get,reverse=True)


@cache
def redis_client():
    import redis
    return redis.Redis(host="127.0.0.1",port=6381,socket_connect_timeout=0.3,
                       socket_timeout=0.3,retry_on_timeout=False)


def ranked_ids(question, filters, encoder, threshold):
    key = "sst:" + hashlib.sha256(json.dumps([VERSION, filters, threshold, question],
                                             sort_keys=True).encode()).hexdigest()
    # Share only the ranking. Every caller still hydrates under its own SQL checks.
    with _pending_lock:
        flight = _pending.get(key)
        leader = flight is None
        if leader:
            flight = _pending[key] = Future()
    if not leader:
        METRICS.info("retrieval cache=joined")
        return flight.result()
    try:
        ids = _load_ranking(key, question, filters, encoder, threshold)
        flight.set_result(ids)
        return ids
    except BaseException as error:
        flight.set_exception(error)
        raise
    finally:
        with _pending_lock:
            del _pending[key]


def _timed_search(branch, search_fn, *args):
    start = perf_counter()
    try:
        return search_fn(*args)
    finally:
        METRICS.info("retrieval branch=%s elapsed_ms=%.1f", branch, 1000 * (perf_counter() - start))


def _load_ranking(key, question, filters, encoder, threshold):
    if RedisError is not None:
        try:
            hit = redis_client().get(key)
            if hit:
                decoded = json.loads(hit)
                if isinstance(decoded,list) and all(isinstance(item,str) for item in decoded):
                    METRICS.info("retrieval cache=hit candidates=%d", len(decoded))
                    return decoded
        except (RedisError,ValueError):
            LOG.warning("Cache read failed")
    METRICS.info("retrieval cache=%s", "miss" if RedisError is not None else "disabled")
    futures = [POOL.submit(_timed_search, "BM25", lexical, question, filters),
               POOL.submit(_timed_search, "vector", semantic, question, filters, encoder, threshold)]
    rankings = []
    for branch, future in zip(("BM25", "vector"), futures, strict=True):
        try:
            rankings.append(future.result())
        except (requests.RequestException, RuntimeError, KeyError, ValueError, OSError) as error:
            LOG.warning("%s retrieval failed: %s", branch, type(error).__name__)
    if not rankings:
        raise RuntimeError("Both retrieval services failed")
    ids = fuse(rankings)
    if len(rankings)==2 and RedisError is not None:
        try:
            redis_client().setex(key,300,json.dumps(ids))
        except RedisError:
            LOG.warning("Cache write failed")
    return ids


def search(question, limit, encoder, threshold, audience="student"):
    with connect() as db:
        version = db.execute("SELECT revision FROM sst_active WHERE source='handbook'").fetchone()
    if not version:
        raise RuntimeError("No active handbook")
    filters = {"revision":version["revision"],"audience":audience}
    ids = ranked_ids(question, filters, encoder, threshold)
    if not ids:
        return []
    with connect() as db:
        matches = db.execute("""SELECT heading || ' · p. ' || page AS heading, passage,
                          '/policy/' || page AS citation, links FROM sst_chunks
                          WHERE id=ANY(%s) AND revision=%s AND audience=%s
                          AND revision=(SELECT revision FROM sst_active WHERE source='handbook')
                          AND (page NOT BETWEEN 41 AND 44 OR %s BETWEEN DATE '2026-08-01' AND DATE '2027-06-30')
                          ORDER BY array_position(%s::text[],id)""",
                          (ids,filters["revision"],audience,date.today(),ids)).fetchall()
    return matches[:limit]


if __name__ == "__main__":
    from app import model
    publish(handbook.pages(),model())
