"""Small, hand-labelled diagnostic for the reviewed SST handbook."""
from statistics import mean
from time import perf_counter

from app import model, MIN_SIMILARITY
from database import connect
import hybrid

CASES = [
    ("What CGR do I need to keep my scholarship?", {12}),
    ("Where is the internship exemption form?", {43}),
    ("How do I apply for class leave?", {26, 27, 28}),
    ("How is academic performance calculated?", {1}),
    ("What is the minimum attendance in each course?", {6, 26}),
    ("How is cumulative CGR weighted by credit hours?", {6}),
    ("Where do I request a bonafide certificate?", {138, 139}),
    ("Who handles ragging complaints?", {113, 114, 115, 116}),
    ("What is the re-exam eligibility policy?", {29, 30}),
]


def run():
    with connect() as db:
        revision = db.execute("SELECT revision FROM sst_active WHERE source='handbook'").fetchone()["revision"]
        pages = {r["id"]: r["page"] for r in db.execute(
            "SELECT id,page FROM sst_chunks WHERE revision=%s AND audience='student'", (revision,))}
    filters = dict(revision=revision, audience="student")
    model()
    ranks = {"BM25": [], "vector": [], "RRF": []}
    elapsed = []
    for question, expected in CASES:
        keyword = hybrid.lexical(question, filters)
        vector = hybrid.semantic(question, filters, model, MIN_SIMILARITY)
        for name, order in zip(ranks, [keyword, vector, hybrid.fuse([keyword, vector])], strict=True):
            rank = next((i for i,item in enumerate(order[:3], 1) if pages[item] in expected), None)
            ranks[name].append(1/rank if rank else 0)
        first = hybrid.search(question, 3, model, MIN_SIMILARITY)
        start = perf_counter()
        repeat = hybrid.search(question, 3, model, MIN_SIMILARITY)
        elapsed.append(1000*(perf_counter()-start))
        assert first == repeat
        print(question, [r["citation"] for r in first])
    for name, rr in ranks.items():
        print(name, "top-1", rr.count(1), "hits@3", sum(bool(i) for i in rr), "MRR@3", round(mean(rr),3))
    print("Mean repeat lookup (ms)", round(mean(elapsed),1))


if __name__ == "__main__":
    run()
