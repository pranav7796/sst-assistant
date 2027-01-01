import json
import os
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import app
import hybrid
import streaming


class HybridTests(unittest.TestCase):
    def test_agreement_and_duplicates(self):
        self.assertEqual(hybrid.fuse([["a", "a", "b"], ["c", "b"]]), ["b", "a", "c"])
        self.assertEqual(hybrid.fuse([[], ["z", "x"]]), ["z", "x"])

    def test_cache_scope_and_fallback(self):
        cache = Mock()
        cache.get.return_value = None
        with patch.object(hybrid, "RedisError", OSError), patch.object(hybrid, "redis_client", return_value=cache), \
                patch.object(hybrid, "lexical", return_value=["x"]) as lexical, \
                patch.object(hybrid, "semantic", return_value=["y"]) as semantic:
            filters = {"revision": "r", "audience": "student"}
            for scope in [filters, dict(filters, revision="s"), dict(filters, audience="editor")]:
                self.assertEqual(hybrid.ranked_ids("test", scope, None, 0.4), ["x", "y"])
            self.assertEqual(len({c.args[0] for c in cache.get.call_args_list}), 3)
            cache.setex.reset_mock()
            lexical.side_effect = RuntimeError()
            self.assertEqual(hybrid.ranked_ids("test", filters, None, 0.4), ["y"])
            cache.setex.assert_not_called()
            semantic.side_effect = RuntimeError()
            with self.assertRaises(RuntimeError):
                hybrid.ranked_ids("test", filters, None, 0.4)
            lexical.side_effect = semantic.side_effect = None
            self.assertEqual(hybrid.ranked_ids("test", filters, None, 0.4), ["x", "y"])

    def test_split_id_and_unknown_source(self):
        rows = [{"passage": str(i)} for i in range(1, 13)]
        with patch("streaming.urlopen") as send:
            send.return_value.__enter__.return_value = [
                json.dumps(dict(done=False, message=dict(content=part))) for part in ["[1", "2,", "12,", "99]"]]
            results = streaming.evidence("test", rows)
            self.assertEqual(next(results)["text"], "12")
            with self.assertRaises(ValueError):
                next(results)

    def test_sse_authorization(self):
        with TestClient(app.app) as client, patch("app.search") as search:
            self.assertEqual(client.post("/ask/stream", json={"question": "test"}).status_code, 401)
            search.assert_not_called()

    def test_concurrent_misses_share_only_inflight_ranking(self):
        joined = Event()

        class ObservedFuture(Future):
            def result(self, timeout=None):
                joined.set()
                return super().result(timeout)

        def keyword(question, filters):
            if not joined.wait(3):
                raise AssertionError("Second request never joined")
            return ["a"]

        with patch.object(hybrid, "RedisError", None), patch.object(hybrid, "Future", ObservedFuture), \
                patch.object(hybrid, "lexical", side_effect=keyword) as lexical, \
                patch.object(hybrid, "semantic", return_value=["b"]) as semantic, \
                ThreadPoolExecutor(max_workers=2) as clients:
            args = ("leave", {"revision": "r", "audience": "student"}, None, 0.4)
            requests = [clients.submit(hybrid.ranked_ids, *args) for _ in range(2)]
            self.assertEqual([r.result(timeout=5) for r in requests], [["a", "b"], ["a", "b"]])
            lexical.assert_called_once()
            semantic.assert_called_once()
            hybrid.ranked_ids(*args)
            self.assertEqual(lexical.call_count, 2)


class HybridAnswerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ANTHROPIC_API_KEY="test-only", SST_RETRIEVAL="hybrid"))
        self.enterContext(patch.object(app, "HOSTED", False))
        self.enterContext(patch("handbook.answer", return_value=None))
        self.enterContext(patch("handbook.pages", return_value={1: {"text": "Grades depend on credits."}}))
        self.search = self.enterContext(patch("app.search", return_value=[
            dict(citation="/policy/1", heading="Grades", passage="Grades depend on credits.", links=[])]))
        self.generate = self.enterContext(patch("assistant_ai.generate"))

    def both(self, question, external=True):
        request = app.Question(question=question, ai=True, external=external)
        result = app.ask(request)
        self.assertEqual(list(app.stream_answer(request))[-1], streaming.event("done", result))
        return result

    def test_missing_deadline_is_not_a_grade(self):
        self.assertEqual(self.both("What is the scholarship deadline?"), app.insufficient())
        self.generate.assert_not_called()

    def test_no_consent_skips_search_and_generation(self):
        self.assertEqual(self.both("How do grades work?", external=False), app.insufficient())
        self.search.assert_not_called()
        self.generate.assert_not_called()

    def test_validate_model_citations_before_answering(self):
        for pages in ([True], ["1"], [99], []):
            self.generate.return_value = dict(answer="Grades depend on credits.", pages=pages)
            self.assertEqual(self.both("How do grades work?"), app.insufficient())
        self.generate.return_value = dict(answer="Grades depend on credits.", pages=[1])
        self.assertEqual(self.both("How do grades work?")["sources"][0]["citation"], "/policy/1")
        self.generate.side_effect = TimeoutError()
        self.assertEqual(self.both("How do grades work?"), app.insufficient())

    def test_personal_status_stops_before_retrieval(self):
        for question in ("Did my internship exemption get approved yesterday?",
                         "What is the status of my bonafide certificate request?",
                         "What is my current hostel room number?"):
            self.assertEqual(self.both(question)["status"], "insufficient_evidence")
        self.search.assert_not_called()
        self.generate.assert_not_called()


class TelemetryTests(unittest.TestCase):
    def test_query_and_passage_ids_stay_out_of_metrics(self):
        cache = Mock()
        cache.get.side_effect = [None, '["private-id"]']
        with patch.object(hybrid, "RedisError", OSError), patch.object(hybrid, "redis_client", return_value=cache), \
                patch.object(hybrid, "lexical", return_value=["private-id"]), \
                patch.object(hybrid, "semantic", return_value=[]), self.assertLogs(hybrid.METRICS) as logs:
            for _ in range(2):
                hybrid.ranked_ids("private-question", {}, None, 0.4)
        output = " ".join(logs.output)
        for label in ("cache=miss", "cache=hit", "branch=BM25", "branch=vector", "elapsed_ms="):
            self.assertIn(label, output)
        self.assertNotIn("private", output)
