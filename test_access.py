import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.auth.exceptions import TransportError

import app
import identity


class AccessTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.roster = Path(folder) / "roster.json"
        self.enterContext(patch.object(identity, "ROSTER", self.roster))
        self.enterContext(patch.object(identity, "_sessions", {}))
        self.client = self.enterContext(TestClient(app.app))
        self.verify = self.enterContext(patch.object(identity.id_token, "verify_oauth2_token"))
        self.verify.return_value = dict(email="test@sst.scaler.com", email_verified=True,
                                        hd="sst.scaler.com", sub="123", exp=time.time()+7200)
        self.enroll()

    def enroll(self, expiry="2099-12-31"):
        self.roster.write_text(json.dumps({"test@sst.scaler.com": expiry}))

    def login(self):
        return self.client.post("/session", headers={"Authorization": "Bearer test.token.example"})

    def test_protected_routes(self):
        with patch.object(app, "model") as model:
            self.assertEqual(self.client.get("/search?q=test").status_code, 401)
            self.assertEqual(self.client.post("/ask", json={"question":"test"}).status_code, 401)
            model.assert_not_called()
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.verify.call_args.kwargs["audience"], identity.CLIENT_ID)
        with patch.object(app, "search", return_value=[]):
            self.assertEqual(self.client.post("/ask", json={"question":"test"}).status_code, 200)

    def test_rejected_credential(self):
        self.assertEqual(self.client.post("/session", json=self.verify.return_value).status_code, 401)
        self.verify.assert_not_called()
        self.verify.side_effect = ValueError()
        self.assertEqual(self.login().status_code, 401)
        self.verify.side_effect = TransportError()
        self.assertEqual(self.login().status_code, 503)
        self.assertFalse(self.client.cookies)

    def test_missing_expired_and_invalid_roster(self):
        self.roster.write_text("{}")
        self.assertEqual(self.login().status_code, 403)
        self.enroll("2000-01-01")
        self.assertEqual(self.login().status_code, 403)
        self.roster.write_text("bad")
        self.assertEqual(self.login().status_code, 503)
        self.assertFalse(self.client.cookies)

    def test_revocation(self):
        self.assertEqual(self.login().status_code, 200)
        self.roster.write_text("{}")
        self.assertEqual(self.client.get("/search?q=test").status_code, 403)
        self.enroll()
        self.assertEqual(self.client.get("/session").status_code, 401)

    def test_session_lifetime(self):
        self.assertEqual(self.login().status_code, 200)
        with patch("identity.time.time", return_value=time.time()+3601):
            self.assertEqual(self.client.get("/session").status_code, 401)

    def test_logout_invalidates_session(self):
        response = self.login()
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("SameSite=strict", response.headers["set-cookie"])
        key = self.client.cookies[identity.COOKIE]
        self.assertEqual(self.client.get("/session").status_code, 200)
        self.assertEqual(self.client.delete("/session").status_code, 200)
        self.client.cookies.set(identity.COOKIE, key)
        self.assertEqual(self.client.get("/session").status_code, 401)
