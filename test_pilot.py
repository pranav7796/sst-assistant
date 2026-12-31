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
            with patch.object(app,"model",side_effect=AssertionError):
                for question,expected in [("How do I apply for leave?","answered"),
                                          ("What is the cafeteria menu?","insufficient_evidence")]:
                    self.assertEqual(client.post("/ask",json={"question":question}).json()["status"],expected)
            os.environ["SST_ENROLLMENT"]="{}"
            self.assertEqual(client.get("/policy/43").status_code,403)
            self.assertGreater(verify.call_count,1)
