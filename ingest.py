import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from bs4 import BeautifulSoup
from psycopg.types.json import Jsonb

from app import connect, model

DOC = "https://docs.google.com/document/d/1B8-MXU0dE8GzB8tgXJ8H41rj7OQcM1v80WTlm3kSNvc"
TAB = "t.12cxh9eqlhif"
SOURCE = f"{DOC}/edit?tab={TAB}"
SNAPSHOT = Path("data/policy.html")


def links_in(block):
    for anchor in block.select("a[href]"):
        url = anchor["href"]
        parsed = urlsplit(url)
        if parsed.hostname == "www.google.com" and parsed.path == "/url":
            url = parse_qs(parsed.query).get("q", [""])[0]
        if url.startswith("https://"):
            yield {"label": anchor.get_text(strip=True), "url": url}


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    if not soup.find(id="h.mu6f0tl4dme"):
        raise ValueError("Missing expected heading. Check the tab and sharing settings.")
    path = {}
    sections = []
    for block in soup.select("h1,h2,h3,h4,h5,h6,p,li"):
        if block.find_parent("li"):
            continue
        text = " ".join(block.get_text().split())
        if not text:
            continue
        if block.name.startswith("h"):
            level = int(block.name[1])
            path = {k: v for k, v in path.items() if k < level}
            path[level] = text.rstrip(":")
            citation = SOURCE + ("#heading=" + block["id"] if block.get("id") else "")
            sections.append((" / ".join(path.values()), citation, []))
        elif sections:
            sections[-1][2].append((text, list(links_in(block))))
    return sections


def chunks(sections, fits):
    for heading, citation, paragraphs in sections:
        body, links = [], []
        for text, urls in paragraphs:
            if body and not fits(heading, body + [text]):
                yield heading, citation, "\n".join(body), links
                body, links = [], []
            if not fits(heading, [text]):
                raise ValueError(f"Paragraph exceeds model context in {heading}")
            body.append(text)
            links.extend(urls)
        if body:
            yield heading, citation, "\n".join(body), links


def index(html):
    sections = extract(html)
    encoder = model()

    def fits(heading, lines):
        tokens = encoder.tokenizer("\n".join([heading, *lines]), truncation=False)
        return len(tokens["input_ids"]) <= encoder.max_seq_length

    rows = list(chunks(sections, fits))
    if not rows:
        raise ValueError("No passages found")
    vectors = encoder.encode([h + "\n" + body for h, _, body, _ in rows])
    with connect() as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute("""CREATE TABLE IF NOT EXISTS passages (
            source text, ordinal int, heading text, citation text,
            passage text, links jsonb, embedding vector(384),
            PRIMARY KEY (source, ordinal))""")
        db.execute("DELETE FROM passages WHERE source = %s", (SOURCE,))
        for i, ((heading, citation, body, links), vector) in enumerate(zip(rows, vectors, strict=True)):
            db.execute("INSERT INTO passages VALUES (%s,%s,%s,%s,%s,%s,%s::vector)",
                       (SOURCE, i, heading, citation, body, Jsonb(links), str(vector.tolist())))
    print(f"Indexed {len(rows)} passages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    if parser.parse_args().refresh:
        with urlopen(f"{DOC}/export?format=html&tab={TAB}", timeout=30) as response:
            html = response.read().decode()
        index(html)
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(html)
    else:
        index(SNAPSHOT.read_text())
