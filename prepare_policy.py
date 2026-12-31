"""Build a private, page-addressable index for the supplied SST 2024 handbook edition."""
import json
from pathlib import Path
import subprocess
import sys

# Boundaries and links reviewed for this particular export, not arbitrary PDFs.
SECTIONS = {
    1: "Academic performance and CGR", 4: "Grading and attendance", 7: "Academic regulations and exams",
    12: "Scholarships", 18: "Personality development credits (PDC)", 24: "Teaching assistants",
    26: "Class leave and attendance exemptions", 29: "Re-exams", 31: "Electives",
    32: "Industry immersion", 37: "Internship attendance exemption · Nov 2025 – Jun 2026",
    41: "Internship attendance exemption · Aug 2026 – Jun 2027",
    45: "Placements", 62: "Fees", 64: "Hostel rules", 98: "Travel requests",
    102: "Hostel leave", 106: "Code of conduct", 113: "Anti-ragging",
    118: "Internal complaints committee", 126: "Student council", 132: "Campus services",
    133: "Lost and found", 135: "Grievances", 138: "Student document requests", 143: "Revision history",
}
LABELS = {1:"Batch 2028 curriculum", 29:"Re-exam form", 43:"Internship exemption form",
          129:"Council form", 135:"Grievance form", 138:"Document request form"}


def prepare(pdf):
    text = subprocess.check_output(["pdftotext", "-layout", pdf, "-"], encoding="utf8")
    pages = text.replace("\u200b", "").rstrip("\f").split("\f")
    if len(pages) != 143 or "Aug 2026" not in pages[40] or "Application" not in pages[42]:
        raise ValueError("Review page boundaries before importing a different handbook edition")
    links = {}
    for line in subprocess.check_output(["pdfinfo","-url",pdf], encoding="utf8").splitlines()[1:]:
        page, _, url = line.split(maxsplit=2)
        page = int(page)
        if page in LABELS and url.startswith(("https://forms.gle/", "https://docs.google.com/forms/d/e/",
                                              "https://docs.google.com/spreadsheets/")):
            links[page] = [{"label": LABELS[page], "url": url}]
    result = {}
    for n, body in enumerate(pages, 1):
        if not body.strip():
            continue
        section = SECTIONS[max(k for k in SECTIONS if k <= n)]
        result[n] = dict(heading=section, text=body.strip(), links=links.get(n, []))
    return result


if __name__ == "__main__":
    result = prepare(sys.argv[1])
    target = Path("data/handbook.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False))
    print(len(result), "nonempty pages;", sum(len(page["links"]) for page in result.values()), "resource links")
