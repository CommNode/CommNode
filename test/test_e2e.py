"""End-to-end integration tests spanning DB, encrypted Server/Client and GUIs."""

import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from Client.Client import AuthenticationError, Client
from Core import config, session as session_mod
from DB import connection as db
from GUI.Auth_GUI import AuthApp
from GUI.Client_GUI import Client_GUI
from GUI.Components import theme
from GUI.Server_GUI import Server_GUI
from Server.Server import Server


def _free_port(kind: int = socket.SOCK_STREAM) -> int:
    with socket.socket(socket.AF_INET, kind) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until(predicate, timeout: float = 4.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        theme.apply_appearance("dark")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.key_path = Path(self._tmp.name) / "identity.key"
        self.env = {
            "COMMNODE_DB_PATH": str(Path(self._tmp.name) / "users.sqlite"),
            "COMMNODE_SERVER_KEY_PATH": str(self.key_path),
            "COMMNODE_SERVER_FINGERPRINT": "",
        }
        self._env_patch = mock.patch.dict("os.environ", self.env)
        self._env_patch.start()
        db.init_db()
        self.identity = session_mod.ServerIdentity.load_or_create(self.key_path)
        self.manager = session_mod.SessionManager(self.identity)
        db.set_session_manager(self.manager)

        self.password = "V3ry$tr0ng!Pass"
        for username, role in (("admin1", "admin"), ("alice", "client"), ("bob", "client")):
            self.assertTrue(db.registra_utente(username, self.password, role)["successo"])
        self.tokens = {
            u: db.verifica_login(u, self.password)["token"]
            for u in ("admin1", "alice", "bob")
        }

        self.server = Server(
            ip="0.0.0.0", port=0, discovery_port=_free_port(socket.SOCK_DGRAM),
            identity=self.identity, session_manager=self.manager,
        )
        self.server.initialize_server()
        self.port = self.server.server.getsockname()[1]
        self.accept_thread = threading.Thread(target=self.server.client_connection, daemon=True)
        self.accept_thread.start()
        self.gui_roots: list = []
        self.clients: list[Client] = []

    def tearDown(self):
        for client in self.clients:
            client.disconnect()
        for root in self.gui_roots:
            try:
                root.destroy()
            except Exception:
                pass
        self.server.close_server()
        if self.accept_thread and self.accept_thread.is_alive():
            self.accept_thread.join(timeout=2)
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def _client(self, username: str, on_message=None):
        client = Client(
            username=username, token=self.tokens[username],
            port=self.port, discovery_port=self.server.discovery_port,
            expected_fingerprint=self.identity.fingerprint,
            on_message=on_message,
        )
        self.clients.append(client)
        return client

    def test_full_secure_lifecycle(self):
        received = {"alice": [], "bob": []}
        alice = self._client("alice", lambda m: received["alice"].append(m))
        bob = self._client("bob", lambda m: received["bob"].append(m))

        self.assertEqual(alice.trova_e_connetti("127.0.0.1"), "127.0.0.1")
        self.assertEqual(bob.trova_e_connetti("127.0.0.1"), "127.0.0.1")
        self.assertEqual(self.server.clients_count(), 2)
        self.assertTrue(_wait_until(lambda: any(
            m["type"] == "presence" and m["data"].get("event") == "join"
            for m in received["alice"]
        )))

        self.assertTrue(alice.send_chat("Ciao Bob 🔐"))
        self.assertTrue(_wait_until(lambda: any(
            m["type"] == "chat" and m["data"]["text"] == "Ciao Bob 🔐"
            for m in received["bob"]
        )))
        self.assertTrue(bob.send_chat("Ciao Alice, canale sicuro!"))
        self.assertTrue(_wait_until(lambda: any(
            m["type"] == "chat" and m["data"]["text"] == "Ciao Alice, canale sicuro!"
            for m in received["alice"]
        )))

        # A newly banned user cannot establish a new encrypted session.
        self.assertTrue(db.imposta_ban("bob", 1, "127.0.0.1")["successo"])
        revoked = self._client("bob")
        with self.assertRaises(AuthenticationError):
            revoked.trova_e_connetti("127.0.0.1")
        self.assertFalse(revoked.connected)

        with db.get_connection() as conn:
            eventi = {r[0] for r in conn.execute("SELECT evento FROM audit_eventi")}
        self.assertTrue({"registrazione", "login", "ban"}.issubset(eventi))

    def test_gui_stack_from_auth_to_chat_and_dashboard(self):
        # Authenticate through the real AuthApp login screen.
        auth = AuthApp()
        self.gui_roots.append(auth.root)
        auth.mostra_schermata_login()
        auth.login_user.set("alice")
        auth.login_pass.set(self.password)
        # AuthApp schedules a delayed root.destroy() after login; postpone it so
        # pumping Tk events for the other windows does not clear _default_root.
        original_destroy = auth.root.destroy
        auth.root.destroy = lambda: None
        auth.esegui_login()
        auth.root.destroy = original_destroy
        session_alice = auth.session
        self.assertIsNotNone(session_alice)
        self.assertEqual(session_alice["role"], "client")

        admin_session = db.verifica_login("admin1", self.password)
        dashboard = Server_GUI(admin_session)
        self.gui_roots.append(dashboard.root)

        # Bind the GUI-managed server to ephemeral ports so tests never collide.
        with mock.patch.object(config, "TCP_PORT", self.port), \
             mock.patch.object(config, "DISCOVERY_PORT", self.server.discovery_port):
            # Stop the fixture server first so the dashboard can take the ports.
            self.server.close_server()
            self.accept_thread.join(timeout=2)
            self.accept_thread = None
            # Point the fixture object to the dashboard's live server.
            dashboard.toggle_server()
            self.assertTrue(dashboard.server_in_esecuzione)
            self.server = dashboard.server

            gui_alice = Client_GUI(session_alice)
            gui_bob = Client_GUI(db.verifica_login("bob", self.password))
            self.gui_roots.extend([gui_alice.root, gui_bob.root])
            # Pumping auth.root would execute its delayed auto-destroy and clear
            # Tkinter's default root while other CTk windows are still alive.
            roots = (dashboard.root, gui_alice.root, gui_bob.root)
            for gui in (gui_alice, gui_bob):
                gui.client.expected_fingerprint = self.identity.fingerprint
                gui._connetti_thread("127.0.0.1")
                self.assertTrue(self._pump(
                    roots, lambda g=gui: g.badge.label.cget("text") == "Connesso · cifrato"
                ))

            dashboard._aggiorna_client()
            self.assertEqual(dashboard.lbl_kpi_client.cget("text"), "2")

            gui_alice.entry_msg.insert(0, "Messaggio end-to-end 🔐")
            gui_alice.send_message()
            self.assertTrue(self._pump(
                roots, lambda: "Messaggio end-to-end" in self._all_texts(gui_bob.chat_area)
            ))

            dashboard.toggle_server()
            self.assertFalse(dashboard.server_in_esecuzione)
            self.assertTrue(self._pump(roots, lambda: not gui_alice.client.connected))
            self.assertEqual(str(gui_alice.btn_send.cget("state")), "disabled")

        gui_alice.esci_dall_account()
        self.assertTrue(gui_alice.logout_richiesto)

    @staticmethod
    def _pump(roots, predicate, timeout: float = 4.0) -> bool:
        """Run scheduled Tk callbacks on the main thread until ``predicate`` holds."""
        import tkinter as tk

        deadline = time.time() + timeout
        while time.time() < deadline:
            for root in roots:
                try:
                    root.update()
                except tk.TclError:
                    pass
            if predicate():
                return True
            time.sleep(0.03)
        return False

    @staticmethod
    def _all_texts(widget) -> str:
        parts = []
        for child in widget.winfo_children():
            try:
                parts.append(str(child.cget("text")))
            except Exception:
                pass
            parts.append(TestEndToEnd._all_texts(child))
        return " ".join(parts)


if __name__ == "__main__":
    unittest.main()
