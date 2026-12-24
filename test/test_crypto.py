"""Tests for the 1.0.0 cryptographic primitives."""

import unittest

from Core import crypto


class TestPasswordHashing(unittest.TestCase):
    def test_argon2id_hash_and_verify(self):
        hashed = crypto.hash_password("Strong!Passphrase2026")
        self.assertTrue(hashed.startswith("$argon2id$"))
        self.assertTrue(crypto.verify_password("Strong!Passphrase2026", hashed))
        self.assertFalse(crypto.verify_password("Wrong!Passphrase2026", hashed))
        self.assertFalse(crypto.needs_rehash(hashed))

    def test_salts_are_unique(self):
        a = crypto.hash_password("Strong!Passphrase2026")
        b = crypto.hash_password("Strong!Passphrase2026")
        self.assertNotEqual(a, b)

    def test_legacy_pbkdf2_migration(self):
        salt = b"\x11" * 16
        derived = __import__("hashlib").pbkdf2_hmac(
            "sha256", b"LegacyPass123!", salt, 100_000
        ).hex()
        legacy = salt.hex() + ":" + derived
        self.assertTrue(crypto.verify_legacy_pbkdf2("LegacyPass123!", legacy))
        self.assertFalse(crypto.verify_legacy_pbkdf2("wrong", legacy))
        self.assertTrue(crypto.needs_rehash(legacy))

    def test_invalid_hash_does_not_crash(self):
        self.assertFalse(crypto.verify_password("x", "not-a-hash"))
        self.assertTrue(crypto.needs_rehash("not-a-hash"))


class TestValidation(unittest.TestCase):
    def test_password_policy(self):
        ok, msg = crypto.validate_password_strength("V3ry$tr0ng!Passphrase")
        self.assertTrue(ok, msg)
        for weak in ["short", "alllowercase123!", "ALLUPPERCASE123!", "NoDigitsHere!!", "NoSymbols1234", "password1234!A"]:
            with self.subTest(password=weak):
                ok, msg = crypto.validate_password_strength(weak)
                self.assertFalse(ok, msg)
                self.assertTrue(msg)
        self.assertEqual(crypto.password_score("V3ry$tr0ng!Passphrase"), 4)
        self.assertEqual(crypto.password_score(""), 0)

    def test_username_policy(self):
        for name in ["alice", "a_b-1.2", "User9"]:
            with self.subTest(username=name):
                self.assertTrue(crypto.validate_username(name)[0])
        for name in ["ab", ".alice", "alice-", "a" * 33, "user name", "user;drop", ""]:
            with self.subTest(username=name):
                self.assertFalse(crypto.validate_username(name)[0])


class TestKeyAgreementAndSignatures(unittest.TestCase):
    def test_ed25519_sign_and_verify(self):
        private, public = crypto.generate_ed25519_keypair()
        raw_private = crypto.serialize_ed25519_private(private)
        self.assertEqual(len(raw_private), 32)
        restored = crypto.load_ed25519_private(raw_private)
        signature = crypto.sign(restored, b"handshake-data")
        self.assertTrue(crypto.verify_signature(crypto.load_ed25519_public(public), signature, b"handshake-data"))
        self.assertFalse(crypto.verify_signature(crypto.load_ed25519_public(public), signature, b"tampered"))

    def test_x25519_directional_keys(self):
        priv_a, pub_a = crypto.generate_x25519_keypair()
        priv_b, pub_b = crypto.generate_x25519_keypair()
        transcript = pub_a + pub_b + b"nonces"
        a2s, s2a = crypto.derive_directional_keys(priv_a, pub_b, transcript)
        b2s, s2b = crypto.derive_directional_keys(priv_b, pub_a, transcript)
        self.assertEqual(a2s, b2s)
        self.assertEqual(s2a, s2b)
        self.assertNotEqual(a2s, s2a)

        send_a, recv_a = crypto.derive_channel_ciphers(priv_a, pub_b, transcript, is_server=False)
        send_b, recv_b = crypto.derive_channel_ciphers(priv_b, pub_a, transcript, is_server=True)
        aad = b"ctx"
        self.assertEqual(recv_b.decrypt(send_a.encrypt(b"from client", aad), aad), b"from client")
        self.assertEqual(recv_a.decrypt(send_b.encrypt(b"from server", aad), aad), b"from server")

    def test_fingerprints(self):
        _, public = crypto.generate_ed25519_keypair()
        fp = crypto.fingerprint(public)
        self.assertTrue(fp.startswith("SHA256:"))
        self.assertEqual(len(fp), len("SHA256:") + 95)
        self.assertTrue(crypto.verify_fingerprint(public, fp.lower()))
        self.assertFalse(crypto.verify_fingerprint(public, crypto.fingerprint(b"other")))
        self.assertEqual(len(crypto.short_fingerprint(public).split(":")), 8)


class TestDirectionalCipher(unittest.TestCase):
    def setUp(self):
        self.key = crypto.secure_random(32)
        self.sender = crypto.DirectionalCipher(self.key)
        self.receiver = crypto.DirectionalCipher(self.key)

    def test_round_trip_and_unique_nonces(self):
        c1 = self.sender.encrypt(b'{"type":"chat"}', b"ctx")
        c2 = self.sender.encrypt(b'{"type":"chat"}', b"ctx")
        self.assertNotEqual(c1[:12], c2[:12])
        self.assertEqual(self.receiver.decrypt(c1, b"ctx"), b'{"type":"chat"}')
        self.assertEqual(self.receiver.decrypt(c2, b"ctx"), b'{"type":"chat"}')
        self.assertEqual(self.receiver.recv_seq, 2)

    def test_tampering_is_rejected(self):
        frame = bytearray(self.sender.encrypt(b"secret"))
        frame[-1] ^= 0x01
        with self.assertRaises(crypto.CryptoError):
            self.receiver.decrypt(bytes(frame))

    def test_wrong_aad_is_rejected(self):
        frame = self.sender.encrypt(b"secret", b"a")
        with self.assertRaises(crypto.CryptoError):
            self.receiver.decrypt(frame, b"b")

    def test_replay_is_rejected(self):
        frame = self.sender.encrypt(b"secret")
        self.receiver.decrypt(frame)
        with self.assertRaises(crypto.CryptoError):
            self.receiver.decrypt(frame)

    def test_hmac_sign_and_verify(self):
        master = crypto.secure_random(32)
        key = crypto.derive_hmac_key(master, b"session")
        sig = crypto.hmac_sign(key, b"transcript")
        self.assertTrue(crypto.hmac_verify(key, b"transcript", sig))
        self.assertFalse(crypto.hmac_verify(key, b"other", sig))


if __name__ == "__main__":
    unittest.main()
