"""Functional tests for the CustomTkinter encrypted chat window."""

import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from Core import protocol, session as session_mod
from DB import connection as db
from GUI.Client_GUI import Client_GUI
from GUI.Components import theme
from Server.Server import Server


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestClientGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        theme.apply_appearance("dark")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.key_path = Path(self._tmp.name) / "identity.key"
        env = {
            "COMMNODE_DB_PATH": str(Path(self._tmp.name) / "users.sqlite"),
            "COMMNODE_SERVER_KEY_PATH": str(self.key_path),
        }
        self._env_patch = mock.patch.dict("os.environ", env)
        self._env_patch.start()
        db.init_db()
        self.identity = session_mod.ServerIdentity.load_or_create(self.key_path)
        self.manager = session_mod.SessionManager(self.identity)
        db.set_session_manager(self.manager)
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        db.registra_utente("bob", "V3ry$tr0ng!Pass", "client")
        self.session_alice = db.verifica_login("alice", "V3ry$tr0ng!Pass")
        self.session_bob = db.verifica_login("bob", "V3ry$tr0ng!Pass")

        self.server = Server(
            ip="0.0.0.0", port=0, discovery_port=_free_udp_port(),
            identity=self.identity, session_manager=self.manager,
        )
        self.server.initialize_server()
        self.port = self.server.server.getsockname()[1]
        self.accept_thread = threading.Thread(target=self.server.client_connection, daemon=True)
        self.accept_thread.start()
        self.gui = Client_GUI(self.session_alice)

    def tearDown(self):
        try:
            self.gui.root.destroy()
        except Exception:
            pass
        self.server.close_server()
        self.accept_thread.join(timeout=2)
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_initial_state(self):
        self.assertFalse(self.gui.logout_richiesto)
        self.assertEqual(self.gui.badge.label.cget("text"), "Non connesso")
        self.assertEqual(str(self.gui.btn_send.cget("state")), "disabled")
        self.assertEqual(str(self.gui.btn_disconnect.cget("state")), "disabled")
        self.assertEqual(str(self.gui.btn_connect.cget("state")), "normal")

    def test_connect_send_and_receive(self):
        self.gui.client.port = self.port
        self.gui.client.expected_fingerprint = self.identity.fingerprint
        self.assertEqual(self.gui.client.trova_e_connetti("127.0.0.1"), "127.0.0.1")
        self.gui._connessione_riuscita("127.0.0.1")
        self.assertEqual(self.gui.badge.label.cget("text"), "Connesso · cifrato")
        self.assertEqual(str(self.gui.btn_send.cget("state")), "normal")
        self.assertIn("SHA256", self.gui.lbl_fingerprint.cget("text"))

        self.gui.entry_msg.insert(0, "Ciao dalla GUI 🔐")
        self.gui.send_message()
        self.assertEqual(self.gui.entry_msg.get(), "")

        incoming = protocol.make_message("chat", sender="bob", text="Risposta cifrata")
        self.gui._on_message(incoming)
        self.gui.root.update()

        def collect_texts(widget):
            out = []
            for child in widget.winfo_children():
                try:
                    out.append(str(child.cget("text")))
                except Exception:
                    pass
                out.extend(collect_texts(child))
            return out

        flat = " ".join(collect_texts(self.gui.chat_area))
        self.assertIn("Ciao dalla GUI", flat)
        self.assertIn("Risposta cifrata", flat)

    def test_fingerprint_confirmation_prompt(self):
        with mock.patch("GUI.Client_GUI.messagebox.askyesno", return_value=True):
            # No mainloop in unit tests: execute scheduled UI callbacks inline.
            self.gui._ui = lambda func, *args, **kwargs: func(*args, **kwargs)
            full = self.identity.fingerprint
            self.assertTrue(self.gui._confirm_fingerprint(full, self.identity.short_fingerprint))
            self.assertEqual(self.gui.pinned_fingerprint, full)

    def test_logout_flag(self):
        self.gui.esci_dall_account()
        self.assertTrue(self.gui.logout_richiesto)


if __name__ == "__main__":
    unittest.main()
