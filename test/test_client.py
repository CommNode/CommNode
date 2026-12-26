"""Integration tests for the encrypted JSON Client against a real Server."""

import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from Client.Client import AuthenticationError, Client, FingerprintError
from Core import session as session_mod
from DB import connection as db
from Server.Server import Server


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestClient(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.key_path = Path(self._tmp.name) / "identity.key"
        env = {
            "COMMNODE_DB_PATH": str(Path(self._tmp.name) / "users.sqlite"),
            "COMMNODE_SERVER_KEY_PATH": str(self.key_path),
            "COMMNODE_SERVER_FINGERPRINT": "",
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
            ip="0.0.0.0", port=0, discovery_port=_free_udp_port(),
            identity=self.identity, session_manager=self.manager,
        )
        self.server.initialize_server()
        self.port = self.server.server.getsockname()[1]
        self.accept_thread = threading.Thread(target=self.server.client_connection, daemon=True)
        self.accept_thread.start()
        self.clients: list[Client] = []

    def tearDown(self):
        for client in self.clients:
            try:
                client.disconnect()
            except Exception:
                pass
        self.server.close_server()
        self.accept_thread.join(timeout=2)
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def _make_client(self, username="alice", token=None, **kwargs):
        params = {
            "username": username,
            "token": token or self.token_alice,
            "port": self.port,
            "discovery_port": self.server.discovery_port,
            "expected_fingerprint": self.identity.fingerprint,
        }
        params.update(kwargs)
        client = Client(**params)
        self.clients.append(client)
        return client

    def test_discovery_and_encrypted_handshake(self):
        received = []
        client = self._make_client(on_message=received.append)
        ip = client.trova_e_connetti()
        self.assertEqual(ip, "127.0.0.1")
        self.assertTrue(client.connected)
        self.assertEqual(client.server_fingerprint, self.identity.fingerprint)
        self.assertEqual(self.server.clients_count(), 1)

    def test_manual_ip_and_chat_delivery(self):
        messages_b = []
        client_a = self._make_client("alice", self.token_alice)
        client_b = self._make_client("admin1", self.token_admin, on_message=messages_b.append)
        self.assertEqual(client_a.trova_e_connetti("127.0.0.1"), "127.0.0.1")
        self.assertEqual(client_b.trova_e_connetti("127.0.0.1"), "127.0.0.1")

        self.assertTrue(client_a.send_chat("Messaggio cifrato 🔐"))
        deadline = time.time() + 3
        chats = []
        while time.time() < deadline:
            chats = [m for m in messages_b if m["type"] == "chat"]
            if chats:
                break
            time.sleep(0.05)
        self.assertTrue(chats, "Nessun messaggio chat ricevuto")
        self.assertEqual(chats[-1]["data"]["sender"], "alice")
        self.assertEqual(chats[-1]["data"]["text"], "Messaggio cifrato 🔐")

    def test_wrong_fingerprint_rejected(self):
        client = self._make_client(expected_fingerprint="SHA256:" + "00:" * 32)
        with self.assertRaises(FingerprintError):
            client.trova_e_connetti("127.0.0.1")
        self.assertFalse(client.connected)

    def test_no_trust_anchor_fails_closed(self):
        client = self._make_client(expected_fingerprint=None)
        client.on_fingerprint = None
        with self.assertRaises(FingerprintError):
            client.trova_e_connetti("127.0.0.1")

    def test_fingerprint_prompt_callback(self):
        prompted = []
        client = self._make_client(expected_fingerprint=None)
        client.on_fingerprint = lambda full, short: (prompted.append((full, short)), True)[1]
        self.assertEqual(client.trova_e_connetti("127.0.0.1"), "127.0.0.1")
        self.assertEqual(prompted[0][0], self.identity.fingerprint)
        self.assertTrue(client.connected)

    def test_invalid_token_rejected(self):
        client = self._make_client(token="invalid.token")
        with self.assertRaises(AuthenticationError):
            client.trova_e_connetti("127.0.0.1")
        self.assertFalse(client.connected)

    def test_disconnect_callback_on_server_shutdown(self):
        events = []
        client = self._make_client(on_disconnect=events.append)
        client.trova_e_connetti("127.0.0.1")
        self.server.close_server()
        deadline = time.time() + 3
        while not events and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(events)
        self.assertFalse(client.connected)


if __name__ == "__main__":
    unittest.main()