import unittest

from fastapi import HTTPException

from identity import institutional_email


class IdentityTests(unittest.TestCase):
    claims = dict(sub="123", email="Student@sst.scaler.com", email_verified=True,
                  hd="sst.scaler.com")

    def test_verified_sst_identity(self):
        self.assertEqual(institutional_email(self.claims), "student@sst.scaler.com")

    def test_rejects_unverified_or_wrong_domain(self):
        for change in [dict(email_verified=False), dict(email_verified="true"),
                       dict(hd=None), dict(hd="scaler.com"), dict(sub=None),
                       dict(email="student@sst.scaler.com.example.org"),
                       dict(email="student@other.com")]:
            with self.subTest(change=change), self.assertRaises(HTTPException) as error:
                institutional_email(self.claims | change)
            self.assertEqual(error.exception.status_code, 403)
