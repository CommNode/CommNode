"""Integration tests for the encrypted JSON Server (loopback sockets)."""

import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from Core import config, crypto, protocol, session as session_mod
from DB import connection as db
from Server import Server as server_module
from Server.Server import Server


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestServer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.key_path = Path(self._tmp.name) / "identity.key"
        env = {
            "COMMNODE_DB_PATH": str(Path(self._tmp.name) / "users.sqlite"),
            "COMMNODE_SERVER_KEY_PATH": str(self.key_path),
            "COMMNODE_RATE_LIMIT": "0.2",
        }
        self._env_patch = mock.patch.dict("os.environ", env)
        self._env_patch.start()
        db.init_db()
        self.identity = session_mod.ServerIdentity.load_or_create(self.key_path)
        self.manager = session_mod.SessionManager(self.identity)
        db.set_session_manager(self.manager)

        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        db.registra_utente("admin1", "V3ry$tr0ng!Pass", "admin")
        self.token_alice = db.verifica_login("alice", "V3ry$tr0ng!Pass")["token"]
        self.token_admin = db.verifica_login("admin1", "V3ry$tr0ng!Pass")["token"]

        self.server = Server(
            ip="127.0.0.1", port=0, discovery_port=_free_udp_port(),
            identity=self.identity, session_manager=self.manager,
        )
        self.server.initialize_server()
        assert self.server.server is not None
        self.port = self.server.server.getsockname()[1]
        self.accept_thread = threading.Thread(target=self.server.client_connection, daemon=True)
        self.accept_thread.start()

    def tearDown(self):
        if self.server is not None:
            try:
                self.server.close_server()
            except Exception:
                pass
        if self.accept_thread and self.accept_thread.is_alive():
            self.accept_thread.join(timeout=2)
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def _handshake(self, username: str, token: str, tamper_proof: bool = False):
        """Emulate a 1.0.0 client handshake and return the encrypted JSONChannel."""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        channel = protocol.JSONChannel(sock)
        hello = channel.recv()
        self.assertEqual(hello["type"], "hello")
        hd = hello["data"]
        identity_pub = crypto.b64decode(hd["identity_key"])
        self.assertEqual(crypto.fingerprint(identity_pub), self.identity.fingerprint)
        server_ephem = crypto.b64decode(hd["ephemeral_key"])
        server_nonce = crypto.b64decode(hd["nonce"])
        self.assertTrue(crypto.verify_signature(
            crypto.load_ed25519_public(identity_pub),
            crypto.b64decode(hd["signature"]),
            server_ephem + server_nonce,
        ))

        client_priv, client_ephem = crypto.generate_x25519_keypair()
        client_nonce = crypto.secure_random(16)
        channel.send(protocol.make_message(
            "client_hello", version=config.PROTOCOL_VERSION,
            ephemeral_key=crypto.b64encode(client_ephem),
            nonce=crypto.b64encode(client_nonce),
        ))
        transcript = session_mod.build_transcript(
            server_nonce, client_nonce, server_ephem, client_ephem, identity_pub
        )
        send_cipher, recv_cipher = crypto.derive_channel_ciphers(
            client_priv, server_ephem, transcript, is_server=False
        )
        channel.upgrade(send_cipher, recv_cipher, transcript + b"|" + self.identity.fingerprint.encode())
        proof = self.manager.channel_proof(token, transcript)
        if tamper_proof:
            proof = "AAAA" + proof[4:]
        channel.send(protocol.make_message(
            "auth", username=username, token=token, proof=proof
        ))
        answer = channel.recv()
        return sock, channel, answer

    def test_authenticated_handshake(self):
        sock, _, answer = self._handshake("alice", self.token_alice)
        try:
            self.assertEqual(answer["type"], "auth_ok")
            self.assertEqual(answer["data"]["username"], "alice")
            self.assertEqual(answer["data"]["role"], "client")
            self.assertEqual(self.server.clients_count(), 1)
        finally:
            sock.close()

    def test_tampered_channel_proof_rejected(self):
        sock, _, answer = self._handshake("alice", self.token_alice, tamper_proof=True)
        try:
            self.assertEqual(answer["type"], "error")
            self.assertEqual(answer["data"]["code"], "auth_failed")
            self.assertEqual(self.server.clients_count(), 0)
        finally:
            sock.close()

    def test_invalid_token_rejected(self):
        sock, _, answer = self._handshake("alice", "forged.token")
        try:
            self.assertEqual(answer["type"], "error")
            self.assertEqual(answer["data"]["code"], "auth_failed")
        finally:
            sock.close()

    def test_encrypted_chat_broadcast_and_rate_limit(self):
        sock_a, ch_a, ok_a = self._handshake("alice", self.token_alice)
        sock_b, ch_b, ok_b = self._handshake("admin1", self.token_admin)
        try:
            self.assertEqual(ok_a["type"], "auth_ok")
            self.assertEqual(ok_b["type"], "auth_ok")
            join = ch_a.recv()
            self.assertEqual(join["type"], "presence")
            self.assertEqual(join["data"]["event"], "join")
            self.assertEqual(join["data"]["username"], "admin1")

            ch_a.send(protocol.make_message("chat", sender="alice", text="Ciao 🔐"))
            received = ch_b.recv()
            self.assertEqual(received["type"], "chat")
            self.assertEqual(received["data"]["sender"], "alice")
            self.assertEqual(received["data"]["text"], "Ciao 🔐")

            ch_a.send(protocol.make_message("chat", sender="alice", text="troppo veloce"))
            assert ch_b.sock is not None
            ch_b.sock.settimeout(0.4)
            with self.assertRaises((socket.timeout, protocol.ProtocolError)):
                ch_b.recv()

            time.sleep(0.25)
            ch_b.sock.settimeout(3.0)
            ch_a.send(protocol.make_message("chat", sender="alice", text="ora si"))
            self.assertEqual(ch_b.recv()["data"]["text"], "ora si")

            ch_b.send(protocol.make_message("ping"))
            self.assertEqual(ch_b.recv()["type"], "pong")
        finally:
            sock_a.close()
            sock_b.close()

    def test_udp_socket_binds_ipv4_any_address(self):
        assert self.server.udp_sock is not None
        self.assertEqual(self.server.udp_sock.family, socket.AF_INET)
        self.assertEqual(self.server.udp_sock.getsockname()[0], "0.0.0.0")
        self.assertEqual(self.server.udp_sock.getsockname()[1], self.server.discovery_port)

    def test_udp_reuseaddr_only_on_linux(self):
        for platform, expected in (("linux", True), ("darwin", False), ("win32", False)):
            with self.subTest(platform=platform), \
                 mock.patch.object(server_module.sys, "platform", platform):
                sock = mock.Mock()
                self.server._configure_udp_socket(sock)
                sock.bind.assert_called_once_with(("0.0.0.0", self.server.discovery_port))
                self.assertEqual(sock.setsockopt.called, expected)

    def test_udp_discovery_returns_json_with_fingerprint(self):
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.settimeout(2)
        try:
            probe = protocol.make_message("discover")
            udp.sendto(protocol.encode_json(probe), ("127.0.0.1", self.server.discovery_port))
            raw, _ = udp.recvfrom(4096)
            length = struct.unpack(">I", raw[:4])[0]
            reply = protocol.decode_json(raw[4:4 + length])
            self.assertEqual(reply["type"], "discover_reply")
            self.assertEqual(reply["data"]["tcp_port"], self.port)
            self.assertEqual(reply["data"]["fingerprint"], self.identity.fingerprint)
        finally:
            udp.close()


if __name__ == "__main__":
    unittest.main()