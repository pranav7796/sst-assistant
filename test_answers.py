import unittest
from unittest.mock import patch

from fastapi import HTTPException

import app

ROW = {"heading": "Policy", "passage": "First\nSecond", "links": [],
       "citation": "https://example.org/policy", "similarity": 0.4}
QUESTION = app.Question(question="What does the policy say?")


@patch("answers.choose")
class AnswerTests(unittest.TestCase):
    def test_threshold_inclusive(self, choose):
        with patch.object(app, "model"), patch.object(app, "connect") as connect, \
                patch.object(app, "MIN_SIMILARITY", 0.4):
            db = connect.return_value.__enter__.return_value
            db.execute.return_value.fetchall.return_value = [ROW, dict(ROW, similarity=0.399)]
            self.assertEqual(app.search("question", 3), [ROW])

    def test_no_match_skips_model(self, choose):
        with patch.object(app, "search", return_value=[]):
            self.assertEqual(app.ask(QUESTION)["status"], "insufficient_evidence")
        choose.assert_not_called()

    @patch("app.search", return_value=[ROW])
    def test_grounding(self, search, choose):
        choose.return_value = [2, 2]
        result = app.ask(QUESTION)
        self.assertEqual(result["answer"], "Second")
        self.assertEqual(result["sources"][0]["citation"], ROW["citation"])
        choose.return_value = []
        self.assertEqual(app.ask(QUESTION)["sources"], [])

    @patch("app.search", return_value=[ROW])
    def test_model_failures(self, search, choose):
        choose.side_effect = [[0], [3], [True], TimeoutError()]
        for _ in range(4):
            with self.assertRaises(HTTPException) as error:
                app.ask(QUESTION)
            self.assertEqual(error.exception.status_code, 503)

    def test_missing_date(self, choose):
        choose.return_value = [1]
        with patch.object(app, "search", return_value=[ROW]):
            result = app.ask(app.Question(question="What is the deadline?"))
            self.assertEqual(result["status"], "insufficient_evidence")

    def test_list_context(self, choose):
        choose.return_value = [2]
        row = dict(ROW, passage="Assessment includes:\nExam\nOptional viva")
        with patch.object(app, "search", return_value=[row]):
            self.assertEqual(app.ask(QUESTION)["answer"], row["passage"])
