"""Tests for server identity persistence, session tokens and channel binding."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from Core import config, crypto, session


class TestServerIdentity(unittest.TestCase):
    def test_load_or_create_persists_same_key_and_restricts_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "identity.key"
            ident = session.ServerIdentity.load_or_create(path)
            again = session.ServerIdentity.load_or_create(path)
            self.assertEqual(ident.public_raw, again.public_raw)
            self.assertEqual(ident.fingerprint, again.fingerprint)
            if hasattr(os, "getuid") and os.getuid() != 0:
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_chmod_is_skipped_on_windows(self):
        fake_os = mock.Mock(wraps=os)
        fake_os.name = "nt"
        for flag in ("O_WRONLY", "O_CREAT", "O_EXCL"):
            setattr(fake_os, flag, getattr(os, flag))
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(session, "os", fake_os):
            session.ServerIdentity.load_or_create(Path(tmp) / "identity.key")
            fake_os.chmod.assert_not_called()

    def test_corrupted_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "identity.key"
            path.write_bytes(b"short")
            with self.assertRaises(session.IdentityError):
                session.ServerIdentity.load_or_create(path)

    def test_signatures_verify_with_public_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            ident = session.ServerIdentity.load_or_create(Path(tmp) / "identity.key")
            sig = ident.sign(b"hello")
            pub = crypto.load_ed25519_public(ident.public_raw)
            self.assertTrue(crypto.verify_signature(pub, sig, b"hello"))
            self.assertFalse(crypto.verify_signature(pub, sig, b"bye"))


class TestSessionManager(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ident = session.ServerIdentity.load_or_create(Path(self._tmp.name) / "identity.key")
        self.manager = session.SessionManager(self.ident, ttl_seconds=60)

    def tearDown(self):
        self._tmp.cleanup()

    def test_issue_and_verify(self):
        issued = self.manager.issue(7, "alice", "client")
        payload = self.manager.verify(issued["token"])
        self.assertEqual(payload["uid"], 7)
        self.assertEqual(payload["u"], "alice")
        self.assertEqual(payload["r"], "client")
        self.assertGreater(payload["exp"], int(time.time()))

    def test_tampered_token_rejected(self):
        token = self.manager.issue(7, "alice", "client")["token"]
        body, sig = token.split(".")
        self.assertIsNone(self.manager.verify(body[:-1] + "x" + "." + sig))
        self.assertIsNone(self.manager.verify("garbage"))
        self.assertIsNone(self.manager.verify(""))

    def test_expired_token_rejected(self):
        expired = session.SessionManager(self.ident, ttl_seconds=-10).issue(7, "alice", "client")
        self.assertIsNone(self.manager.verify(expired["token"]))

    def test_revocation(self):
        token = self.manager.issue(7, "alice", "client")["token"]
        self.manager.revoke(token)
        self.assertIsNone(self.manager.verify(token))

    def test_channel_proof_binds_transcript(self):
        token = self.manager.issue(7, "alice", "client")["token"]
        t1 = b"transcript-one"
        t2 = b"transcript-two"
        p1 = self.manager.channel_proof(token, t1)
        self.assertEqual(p1, self.manager.channel_proof(token, t1))
        self.assertNotEqual(p1, self.manager.channel_proof(token, t2))

    def test_build_transcript_is_canonical(self):
        args = (b"sn", b"cn", b"se", b"ce", b"id")
        self.assertEqual(session.build_transcript(*args), session.build_transcript(*args))
        self.assertNotEqual(session.build_transcript(*args), session.build_transcript(b"X", *args[1:]))


if __name__ == "__main__":
    unittest.main()
