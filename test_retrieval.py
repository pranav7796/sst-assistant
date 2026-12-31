import json
import unittest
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
