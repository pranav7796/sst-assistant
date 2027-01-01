"""Small, hand-labelled diagnostic for the reviewed SST handbook."""
import argparse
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


# Keep the original nine comparable to the published baseline.
EXTENDED = [
    ("What are personality development credits for?", {2, 18}),
    ("What puts a student in SEV High?", {3}),
    ("Can I switch browser tabs in an exam?", {8}),
    ("Do I have to attend lectures when repeating a course?", {9}),
    ("Who decides whether a grade can be corrected retroactively?", {10}),
    ("Where are new in-program scholarship awards explained?", {13}),
    ("When are scholarship review metrics frozen?", {14}),
    ("Does the PDC policy include English improvement?", {19}),
    ("Can volunteering earn me credits?", {21, 22}),
    ("How do I request an attendance exemption for an external event?", {23, 27, 28}),
    ("What is a teaching assistant supposed to do?", {24}),
    ("How frequently is TA performance reviewed?", {25}),
    ("How far in advance should I request an attendance exemption?", {27}),
    ("What medical proof do I need for a re-exam?", {29, 30}),
    ("Can I try elective classes before choosing?", {31}),
    ("What is industry immersion?", {32}),
    ("How do progressive industry immersion credits work?", {34}),
    ("What happens if I fail to complete industry immersion credits?", {36}),
    ("Must I keep my education loan details confidential?", {63}),
    ("Where are the rules for travel to competitions?", {98}),
    ("Which micro campuses does the hostel leave policy cover?", {102}),
    ("Is digital ragging covered?", {114}),
    ("What does the anti-ragging committee investigate?", {116}),
    ("Where is the Internal Complaints Committee membership listed?", {118}),
    ("What does the student council do?", {126}),
    ("How is a student council election tie broken after CGR?", {129}),
    ("What should I do with a lost item on campus?", {133}),
    ("Where do I submit a student grievance?", {135}),
    ("How soon will the grievance cell acknowledge my complaint?", {136}),
    ("Can I get a hostel residence certificate if I live off campus?", {141}),
    ("Where do I collect signed physical documents?", {142}),
]

UNANSWERABLE = [
    "What is the cafeteria menu today?",
    "What is the CGR scholarship application deadline?",
    "What was my personal CGR last semester?",
    "What is my current hostel room number?",
    "Did my internship exemption get approved yesterday?",
    "What is my attendance percentage this morning?",
    "What is the status of my bonafide certificate request?",
    "What will the scholarship rules be in 2040?",
    "What time is tomorrow's shuttle to the airport?",
    "How many credits have I earned so far?",
]


def check_abstentions():
    import handbook
    if not handbook.INDEX.exists():
        raise RuntimeError("Prepare the private handbook before running the abstention check")
    failures = [q for q in UNANSWERABLE if handbook.answer(q) is not None]
    for question in failures:
        print("Unexpected handbook answer:", question)
    print("Handbook abstentions", len(UNANSWERABLE) - len(failures), "of", len(UNANSWERABLE))
    return len(failures)


def run(cases):
    with connect() as db:
        revision = db.execute("SELECT revision FROM sst_active WHERE source='handbook'").fetchone()["revision"]
        pages = {r["id"]: r["page"] for r in db.execute(
            "SELECT id,page FROM sst_chunks WHERE revision=%s AND audience='student'", (revision,))}
    filters = dict(revision=revision, audience="student")
    model()
    ranks = {"BM25": [], "vector": [], "RRF": []}
    elapsed = []
    for question, expected in cases:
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("baseline", "extended", "abstention"), default="baseline")
    suite = parser.parse_args().suite
    if suite == "abstention":
        raise SystemExit(bool(check_abstentions()))
    run(CASES if suite == "baseline" else CASES + EXTENDED)
