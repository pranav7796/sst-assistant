"""Read-only hybrid ranking for the packaged handbook, without a model server."""
from collections import Counter
from datetime import datetime
from functools import cache, lru_cache
import json
from math import log
from operator import mul
import re
from zoneinfo import ZoneInfo

import handbook
import hybrid

INDEX = handbook.INDEX.with_name("search.json")


def tokens(text):
    for word in re.findall(r"[a-z0-9]+", text.lower().replace("re-exam", "reexam")):
        yield from handbook.terms(word)


def build(encoder, output):
    """Run only while staging. Save compact unit vectors for terms and passages."""
    chunks = []
    vocabulary = set()
    texts = []
    for number, page in handbook.pages().items():
        if 37 <= number <= 40 or number == 143:
            continue
        for passage in hybrid.split_page(page, encoder):
            chunks.append((number, passage))
            text = page["heading"] + "\n" + passage
            texts.append(text)
            vocabulary.update(tokens(text))
    terms = sorted(vocabulary)
    vectors = encoder.encode(texts + terms, normalize_embeddings=True)
    vectors = (vectors * 127).round().astype("int8").tolist()
    output.write_text(json.dumps({"chunks": chunks, "vectors": vectors[:len(chunks)],
                                  "terms": dict(zip(terms, vectors[len(chunks):], strict=True))},
                                 separators=(",", ":")))


@cache
def index():
    data = json.loads(INDEX.read_text())
    counts = []
    frequency = Counter()
    for page, text in data["chunks"]:
        words = Counter(tokens(text))
        words.update(tokens(handbook.pages()[page]["heading"]))
        counts.append(words)
        frequency.update(words.keys())
    average = sum(c.total() for c in counts) / len(counts)
    idf = {w: log((len(counts)+1)/(n+0.5)) for w, n in frequency.items()}
    return data, counts, average, idf


@lru_cache(maxsize=256)
def ranking(words, current_term):
    data, counts, average, idf = index()
    known = sorted(words & idf.keys())
    if not known:
        return ()
    # Approximate query embedding from pre-encoded vocabulary. No user text leaves the API.
    query = [sum(idf[w] * data["terms"][w][j] for w in known)
             for j in range(len(data["vectors"][0]))]
    lexical, dense = {}, {}
    for i, (page, _) in enumerate(data["chunks"]):
        if 41 <= page <= 44 and not current_term:
            continue
        tf = counts[i]
        length = 1.2 * (0.25 + 0.75 * tf.total() / average)
        score = sum(idf[w] * tf[w] * 2.2 / (tf[w] + length) for w in known)
        if score:
            lexical[i] = score
        dense[i] = sum(map(mul, query, data["vectors"][i]))
    return tuple(hybrid.fuse([sorted(scores, key=scores.get, reverse=True)[:30]
                              for scores in (lexical, dense)]))


def search(question, limit, *, evidence_only=False):
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    current = "2026-08-01" <= today <= "2027-06-30"
    data, counts, _, _ = index()
    words = frozenset(handbook.terms(question))
    results = []
    if not words or words == {"deadline"}:
        return []
    for i in ranking(frozenset(words.intersection(data["terms"])), current):
        page, text = data["chunks"][i]
        # Require evidence beyond a topic match before returning an excerpt.
        if evidence_only and len(words.intersection(counts[i])) < 0.75 * len(words):
            continue
        if evidence_only and "deadline" in words and "deadline" not in text.lower():
            continue
        source = handbook.pages()[page]
        results.append(dict(heading=f"{source['heading']} · p. {page}", citation=f"/policy/{page}",
                            passage=text, links=source["links"]))
        if len(results) == limit:
            break
    return results
