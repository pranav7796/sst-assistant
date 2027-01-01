"""Page search and reviewed answers for the SST Policies_2024 PDF."""
import json
import math
import re
from collections import Counter
from datetime import date
from functools import cache
from pathlib import Path

INDEX = Path(__file__).parent / "data/handbook.json"
STOP = set("the and or what where which when how why can should could would will does do did i we my is of a an for at to please about are in from on need me give get apply applying application procedure policy policies sst student students tell find show want".split())


def terms(text):
    words = re.findall(r"[a-z0-9]+", text.lower().replace("re-exam", "reexam"))
    return {word.removesuffix("s") if len(word)>4 and not word.endswith(("us","ss")) else word for word in words if word not in STOP}


@cache
def pages():
    return {int(n): page for n, page in json.loads(INDEX.read_text()).items()}


@cache
def passages():
    chunks, counts = [], Counter()
    for n, page in pages().items():
        if 37 <= n <= 40 or n == 143:
            continue
        heading = terms(page["heading"])
        for block in re.split(r"\n\s*\n", page["text"]):
            words = block.split()
            for i in range(0, len(words), 100):
                text = " ".join(words[i:i+115])
                keys = terms(text)
                counts.update(keys)
                chunks.append((n, text, keys, heading))
    return chunks, counts


def lookup(question, limit=3):
    keys = terms(question)
    if not keys or keys == {"deadline"}:
        return []
    chunks, counts = passages()
    ranked = []
    for n, text, words, heading in chunks:
        if 41 <= n <= 44 and not date(2026,8,1) <= date.today() <= date(2027,6,30):
            continue
        hits = words & keys
        if not hits or len((words | heading) & keys) < math.ceil(len(keys)*0.75):
            continue
        score = sum(math.log((len(chunks)+1)/(counts[w]+1)) for w in hits)
        ranked.append((score + len(heading & keys), n, text))
    return [(n, text) for _, n, text in sorted(ranked, reverse=True)[:limit]]


# The handbook contains procedures. It cannot look up individual records.
PERSONAL_RECORD = re.compile(
    r"\b(?:what(?:'s| is| was)|show me|tell me|check|find) my "
    r"(?:(?:current|personal|actual|latest|hostel) )*(?:room number|cgr|grades?|attendance percentage)\b"
    r"|\b(?:status of my|track my|has my|was my|did my|is my)\b.{0,80}"
    r"\b(?:request|application|approved|accepted|rejected|processed|pending|ready)\b"
    r"|\bhow many credits (?:have i|did i) (?:earn|earned|complete|completed)\b", re.I)


def answer(question):
    if not INDEX.exists() or PERSONAL_RECORD.search(question):
        return None
    keys = terms(question)
    def result(text, *numbers):
        sources = [{"heading": f"{pages()[n]['heading']} · p. {n}", "citation": f"/policy/{n}",
                    "links": pages()[n]["links"], "text": text} for n in numbers]
        return dict(status="answered", answer=text, sources=sources)

    if {"internship","exemption"} <= keys and keys & {"form","link","request","process","deadline"}:
        if not date(2026,8,1) <= date.today() <= date(2027,6,30):
            return None
        return result("Batch 2028 · Aug 2026 – Jun 2027. Submit the internship attendance exemption form within the first 15 days of the term. Include your offer details and proof of at least one eligibility criterion. The Academic Office must approve the request.",43,41)
    if "scholarship" in keys and keys & {"keep","maintain","retention","retain"} and not keys & {"deadline","entrepreneurial","date"}:
        return result("For entrance and in-program scholarships, the annual review lists two thresholds: 7.5 comprehensive cumulative CGR and 7.0 annual academic CGR. Severe disciplinary violations also matter. Page 12 lists separate revocation triggers but its example uses both together. Confirm borderline cases with the academic office.",12,13)
    if "leave" in keys and "hostel" not in keys and keys <= {"leave","medical","class","personal","take","request","approval","attendance","process"}:
        return result("For classes, you can manage ordinary leave without prior approval while maintaining the attendance requirement in each subject. The usual minimum is 75% unless your faculty or SST specifies otherwise. Emergency exemptions follow a separate process.",26,27,28)
    if "attendance" in keys and keys & {"minimum","required","threshold"} and len(keys)<=4 and not keys & {"internship","exemption","hostel"}:
        return result("SST expects full attendance. The usual minimum is 75% in each subject unless the faculty or management specifies otherwise. Check your course requirements.",26,6)
    if "bonafide" in keys and keys & {"letter","certificate","form","request"} and not keys & {"duration","time","fee"}:
        return result("Use the official student document request form for a bonafide certificate. Check the supporting documents and collection steps on the linked pages.",138,139,140)
    if "curriculum" in keys and keys <= {"curriculum","batch","28","2028","link"}:
        return result("Batch 2028 Curriculum and credit structure",1)
    if keys in ({"reexam"}, {"reexam","form"}, {"reexam","eligibility"}):
        return result("Re-exam exemptions are limited to exceptional circumstances with valid proof. Check the requirements and supporting documents before using the form.",29,30)
    if keys == {"cgr","campus","internship"}:
        return result("Page 1 lists a minimum CGR of 5.5 for on-campus corporate internships and innovation lab projects. Additional placement requirements may apply.",1,48)
    matches = lookup(question)
    if not matches:
        return None
    n, text = matches[0]
    if "deadline" in keys and "deadline" not in text.lower():
        return None
    return result(f"Handbook excerpt · page {n}\n{text}", n)
