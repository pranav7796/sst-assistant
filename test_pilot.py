import os
import unittest
from unittest.mock import patch
from time import time

from fastapi.testclient import TestClient
import app
import identity
import handbook


@unittest.skipUnless(handbook.INDEX.exists(), "Prepare the handbook first")
class HostedTests(unittest.TestCase):
    def test_pilot(self):
        self.enterContext(patch.object(app,"HOSTED",True))
        self.enterContext(patch.object(identity,"HOSTED",True))
        self.enterContext(patch.dict(os.environ,SST_ENROLLMENT='{"test@sst.scaler.com":"2099-12-31"}'))
        verify = self.enterContext(patch.object(identity.id_token,"verify_oauth2_token"))
        verify.return_value = dict(sub="123",email="test@sst.scaler.com",hd="sst.scaler.com",
                                   email_verified=True,exp=time()+3500)
        with TestClient(app.app,base_url="https://pilot.example") as client:
            self.assertEqual(client.get("/policy/43").status_code,401)
            login=client.post("/session",headers={"Authorization":"Bearer local.test.fixture"})
            self.assertIn("Secure",login.headers["set-cookie"])
            self.assertEqual(client.get("/policy/43").status_code,200)
            self.assertEqual(client.get("/policy/17").status_code,404)
            with patch.object(app,"model",side_effect=AssertionError), patch("packed_search.search",return_value=[]):
                for question,expected in [("How do I apply for leave?","answered"),
                                          ("What is the cafeteria menu?","insufficient_evidence")]:
                    self.assertEqual(client.post("/ask",json={"question":question}).json()["status"],expected)
            os.environ["SST_ENROLLMENT"]="{}"
            self.assertEqual(client.get("/policy/43").status_code,403)
            self.assertGreater(verify.call_count,1)


class PackedSearchTests(unittest.TestCase):
    def test_ranking_and_evidence_are_separate(self):
        import packed_search as packed
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json

        root = Path(self.enterContext(TemporaryDirectory()))
        index = root / "search.json"
        index.write_text(json.dumps({"chunks": [[1, "Course grades"], [41, "Historical"]],
                                     "terms": {"grade": [1, 0]}, "vectors": [[1, 0], [0, 1]]}))
        self.enterContext(patch.object(packed, "INDEX", index))
        self.enterContext(patch.object(handbook, "pages", return_value={
            1: {"heading": "Grades", "links": []}, 41: {"heading": "Old", "links": []}}))
        for fn in (packed.index, packed.ranking):
            fn.cache_clear()
            self.addCleanup(fn.cache_clear)
        self.enterContext(patch.object(app, "HOSTED", True))
        self.enterContext(patch("handbook.answer", return_value=None))
        self.assertEqual(app.search("grade deadline", 1)[0]["citation"], "/policy/1")
        self.assertEqual(app.ask(app.Question(question="grade deadline"))["sources"], [])
        events = list(app.answer_events(app.Question(question="Course grades")))
        self.assertEqual([kind for kind, _ in events], ["excerpt", "done"])
        self.assertEqual(events[0][1]["text"], "Course grades")
