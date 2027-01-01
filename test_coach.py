from datetime import datetime
import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import assistant_ai as ai
import deadlines
from identity import require_student


class CoachTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SST_EDITOR_EMAIL="owner@sst.scaler.com",ANTHROPIC_API_KEY="test-only"))
        self.client=self.enterContext(TestClient(app.app))
        self.email="student@sst.scaler.com"
        self.enterContext(patch.dict(app.app.dependency_overrides,{require_student:lambda:self.email}))

    def test_editor(self):
        record=dict(subject="DSA",title="Trees",kind="exam",minutes=45,due="2099-05-01T15:30:00+05:30")
        with patch("deadlines.execute",return_value=[{"id":1}]) as execute:
            self.assertEqual(self.client.post("/events",json=record).status_code,403)
            self.assertEqual(self.client.delete("/events?id=1").status_code,403)
            execute.assert_not_called()
            self.email="owner@sst.scaler.com"
            self.assertEqual(self.client.post("/events",json=record).status_code,200)
            self.assertEqual(self.client.post("/events?id=1",json=record).status_code,200)
            self.assertEqual(self.client.delete("/events?id=1").status_code,200)
            self.assertEqual(self.client.post("/events",json=record|{"due":"2001-01-01T10:00:00Z"}).status_code,422)

    def test_earliest_deadline_first(self):
        now=datetime(2027,1,1,9,tzinfo=deadlines.IST)
        events=[dict(id=1,minutes=80,title="Exam",due="2027-01-03T09:00+05:30"),
                dict(id=2,minutes=45,title="Lab",due="2027-01-02T16:00+05:30")]
        days,warnings=ai.schedule(events,[60,0,90],"Study",now)
        self.assertEqual([t["minutes"] for t in days[0]["tasks"]],[45,15])
        self.assertEqual(days[1]["tasks"],[])
        self.assertIn("65 min",warnings[0])
        self.assertEqual(days[2]["tasks"][0]["title"],"Study")

    def test_conversation_and_consent(self):
        body={"messages":["I’m anxious about exams","DBMS joins"],"previous":["Which topic?"]}
        with patch("assistant_ai.generate",return_value={"reply":"Try one join."}) as generate, patch("deadlines.upcoming",return_value=[]):
            self.assertEqual(self.client.post("/plan",json=body).status_code,409)
            generate.assert_not_called()
            result=self.client.post("/plan",json=body|{"external":True}).json()
            self.assertEqual(result["reply"],"Try one join.")
            self.assertEqual(result["days"],[])
            self.assertEqual(generate.call_args.args[1]["dialogue"][0]["coach"],"Which topic?")

    def test_claude(self):
        with patch("assistant_ai.urlopen") as send:
            send.return_value.__enter__.return_value.read.return_value=json.dumps(
                {"content":[{"type":"text","text":'{"reply":"Start small."}'}]})
            self.assertEqual(ai.generate("JSON",{})["reply"],"Start small.")
            request=send.call_args.args[0]
            self.assertEqual(request.full_url,"https://api.anthropic.com/v1/messages")
            self.assertTrue(json.loads(request.data)["model"].startswith("claude-haiku"))
            self.assertNotIn("test-only",request.data.decode())

    def test_scholarship_reversal(self):
        with patch("assistant_ai.generate") as generate:
            result={"answer":"Reviewed threshold","sources":[{"citation":"/policy/12"}]}
            self.assertEqual(ai.explain("How do I retain a scholarship?",result),result)
            generate.assert_not_called()

    def test_reject_coerced_availability(self):
        for value in (True, "60", 1.5):
            with self.assertRaises(ValueError):
                ai.Advice.model_validate({"reply": "Study", "minutes": [value] * 7})
