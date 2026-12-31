"""Exercise real retrieval and local generation in an isolated FastAPI test process."""
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import identity

html = Path("data/policy.html").read_text()

questions = [
    ("What CGR do I need to keep my scholarship?", "7.5"),
    ("What CGR do I need for on-campus internships?", "5.5"),
    ("Where is the Batch 28 curriculum?", "Curriculum"),
    ("How is academic performance calculated?", "Continuous Grade Rating"),
    ("What is the cafeteria menu?", None),
]

def run(client):
    for question, expected in questions:
        response = client.get("/search", params={"q": question})
        response.raise_for_status()
        rows = response.json()
        print(question, [(r["heading"], round(r["similarity"], 3)) for r in rows])
        if expected:
            for row in rows:
                anchor = row["citation"].split("#heading=")[1]
                assert f'id="{anchor}"' in html, row["citation"]
            rank = next((i for i, r in enumerate(rows, 1) if expected in r["passage"]), None)
            print("Expected text rank", rank)
            assert rank == 1, question
            if expected == "Curriculum":
                assert any(link["url"].startswith("https://docs.google.com/spreadsheets/")
                           for link in rows[0]["links"])
        else:
            assert not rows

    for question, expected in questions + [("What is the CGR scholarship application deadline?", None)]:
        started = monotonic()
        response = client.post("/ask", json={"question": question})
        response.raise_for_status()
        result = response.json()
        print(round(monotonic()-started, 2), question, result["status"], result["answer"][:150])
        if expected:
            assert expected in result["answer"]
            assert result["sources"]
            for source in result["sources"]:
                assert source["text"] in result["answer"]
                if source["citation"].startswith("/policy/"):
                    number = int(source["citation"].split("/")[-1])
                    assert client.get(source["citation"]).json()["text"]
                    assert 1 <= number <= 143
                else:
                    assert source["citation"].split("#heading=")[1] in html
        else:
            assert result["status"] == "insufficient_evidence" and not result["sources"]



if __name__ == "__main__":
    # Simulate identity only in this process. The running API and roster are untouched.
    with TestClient(app.app) as client, patch.object(identity, "require_enrollment"), \
            patch.object(identity.id_token, "verify_oauth2_token", return_value={
                "sub": "fixture", "hd": "sst.scaler.com", "email_verified": True,
                "email": "fixture@sst.scaler.com", "exp": identity.time.time() + 3600
            }):
        client.post("/session", headers={"Authorization": "Bearer local.test.fixture"}).raise_for_status()
        run(client)
