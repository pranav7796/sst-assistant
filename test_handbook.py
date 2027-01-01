import unittest
from unittest.mock import patch
from datetime import date
import handbook


@unittest.skipUnless(handbook.INDEX.exists(), "Prepare the SST handbook first")
class HandbookTests(unittest.TestCase):
    def test_pages(self):
        self.assertEqual(set(handbook.pages()), set(range(1,144)) - {17})
        for page in handbook.pages().values():
            for link in page['links']:
                self.assertNotIn("#responses", link["url"])

    def test_internship(self):
        with patch("handbook.date", wraps=date) as clock:
            clock.today.return_value = date(2026,12,30)
            result=handbook.answer("Where is the internship exemption form?")
            self.assertEqual(result["sources"][0]["citation"],"/policy/43")
            self.assertTrue(result["sources"][0]["links"][0]["url"].startswith("https://forms.gle/"))
            self.assertFalse(any(37<=n<=40 for n,_ in handbook.lookup("internship exemption",100)))

    def test_questions(self):
        for query, page in [("How do I apply for leave?",26),("What CGR do I need to keep my scholarship?",12),
                            ("How do I request a bonafide certificate?",138),("Where is the re-exam form?",29)]:
            self.assertEqual(handbook.answer(query)["sources"][0]["citation"],f"/policy/{page}")
        self.assertIsNone(handbook.answer("What is the cafeteria menu?"))
        self.assertIsNone(handbook.answer("What is the CGR scholarship application deadline?"))

    def test_abstention_suite(self):
        from evaluate_hybrid import UNANSWERABLE
        for question in UNANSWERABLE:
            with self.subTest(question=question):
                self.assertIsNone(handbook.answer(question))
