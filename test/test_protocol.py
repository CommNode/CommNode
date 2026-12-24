"""Tests for the JSON envelope codec, validation and framed channel."""

import json
import socket
import threading
import unittest

from Core import config, crypto, protocol


class TestJSONEnvelopes(unittest.TestCase):
    def test_make_and_decode(self):
        msg = protocol.make_message("chat", sender="alice", text="Ciao a tutti!")
        raw = protocol.encode_json(msg)
        decoded = protocol.decode_json(raw)
        self.assertEqual(decoded, msg)
        self.assertEqual(decoded["v"], config.PROTOCOL_VERSION)
        self.assertEqual(decoded["type"], "chat")
        self.assertIsInstance(decoded["id"], str)
        self.assertIsInstance(decoded["ts"], int)

    def test_chat_text_sanitization(self):
        msg = protocol.make_message("chat", sender="alice", text="  Ciao\r\nMondo  ")
        decoded = protocol.decode_json(protocol.encode_json(msg))
        self.assertEqual(decoded["data"]["text"], "Ciao\nMondo")

    def test_reject_duplicate_keys(self):
        raw = b'{"v":1,"v":2,"type":"ping","id":"a","ts":1,"data":{}}'
        with self.assertRaises(protocol.ProtocolError) as ctx:
            protocol.decode_json(raw)
        self.assertEqual(ctx.exception.code, "bad_json")

    def test_reject_unknown_type_and_version(self):
        for payload in [
            {"v": 1, "type": "drop_table", "id": "a", "ts": 1, "data": {}},
            {"v": 99, "type": "ping", "id": "a", "ts": 1, "data": {}},
        ]:
            with self.subTest(payload=payload):
                with self.assertRaises(protocol.ProtocolError):
                    protocol.validate_message(payload)

    def test_reject_nan_and_oversize(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.encode_json({"v": 1, "type": "ping", "id": "a", "ts": float("nan"), "data": {}})
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_json(b"x" * (config.MAX_MESSAGE_BYTES + 1))
        with self.assertRaises(protocol.ProtocolError):
            protocol.make_message("chat", sender="a", text="x" * (config.MAX_CHAT_TEXT_LEN + 1))

    def test_reject_non_object_json(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_json(b"[1, 2, 3]")


class TestJSONChannel(unittest.TestCase):
    def _pair(self):
        a, b = socket.socketpair()
        return a, b

    def test_plaintext_channel(self):
        a, b = self._pair()
        try:
            ca, cb = protocol.JSONChannel(a), protocol.JSONChannel(b)
            sent = protocol.make_message("ping")
            ca.send(sent)
            self.assertEqual(cb.recv(), sent)
        finally:
            a.close()
            b.close()

    def test_encrypted_channel(self):
        a, b = self._pair()
        try:
            key = crypto.secure_random(32)
            aad = b"SHA256:TEST"
            ca = protocol.JSONChannel(a, send_cipher=crypto.DirectionalCipher(key), aad_context=aad)
            cb = protocol.JSONChannel(b, recv_cipher=crypto.DirectionalCipher(key), aad_context=aad)
            sent = protocol.make_message("chat", sender="bob", text="Messaggio segreto 🔐")
            ca.send(sent)
            self.assertEqual(cb.recv(), sent)
        finally:
            a.close()
            b.close()

    def test_channel_rejects_tampered_frame(self):
        a, b = self._pair()
        try:
            key = crypto.secure_random(32)
            ca = protocol.JSONChannel(a, send_cipher=crypto.DirectionalCipher(key))
            cb = protocol.JSONChannel(b, recv_cipher=crypto.DirectionalCipher(key))
            ca.send(protocol.make_message("ping"))
            frame = b.recv(4)
            length = int.from_bytes(frame, "big")
            body = bytearray(b.recv(length))
            body[-1] ^= 0xFF
            b.sendall(frame + bytes(body))
            with self.assertRaises(protocol.ProtocolError):
                cb.recv()
        finally:
            a.close()
            b.close()

    def test_channel_upgrade(self):
        a, b = self._pair()
        try:
            ca, cb = protocol.JSONChannel(a), protocol.JSONChannel(b)
            ca.send(protocol.make_message("hello", nonce="abc"))
            hello = cb.recv()
            self.assertEqual(hello["data"]["nonce"], "abc")

            key_ab, key_ba = crypto.secure_random(32), crypto.secure_random(32)
            ca.upgrade(
                crypto.DirectionalCipher(key_ab), crypto.DirectionalCipher(key_ba), b"ctx"
            )
            cb.upgrade(
                crypto.DirectionalCipher(key_ba), crypto.DirectionalCipher(key_ab), b"ctx"
            )
            msg = protocol.make_message("auth", username="alice")
            ca.send(msg)
            self.assertEqual(cb.recv(), msg)
            cb.send(protocol.make_message("auth_ok", role="client"))
            self.assertEqual(ca.recv()["data"]["role"], "client")
        finally:
            a.close()
            b.close()


if __name__ == "__main__":
    unittest.main()
