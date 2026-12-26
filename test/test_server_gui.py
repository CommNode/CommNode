"""Functional tests for the CustomTkinter administrator dashboard."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Core import session as session_mod
from DB import connection as db
from GUI.Components import theme
from GUI.Server_GUI import Server_GUI


class TestServerGUI(unittest.TestCase):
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
        db.set_session_manager(
            session_mod.SessionManager(session_mod.ServerIdentity.load_or_create(self.key_path))
        )
        db.registra_utente("admin1", "V3ry$tr0ng!Pass", "admin")
        self.session_admin = db.verifica_login("admin1", "V3ry$tr0ng!Pass")
        self.gui = Server_GUI(self.session_admin)

    def tearDown(self):
        try:
            self.gui.chiudi_finestra()
        except Exception:
            pass
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_dashboard_initial_data(self):
        self.assertEqual(self.gui.lbl_kpi_utenti.cget("text"), "1")
        self.assertEqual(self.gui.lbl_kpi_admin.cget("text"), "1 / 2")
        self.assertEqual(self.gui.badge_server.label.cget("text"), "Server fermo")
        self.assertEqual(str(self.gui.btn_toggle_server.cget("text")), "Avvia Server")
        self.assertEqual(len(self.gui.identity.short_fingerprint.split(":")), 8)
        self.assertEqual(len(self.gui.identity.short_fingerprint.replace(":", "")), 32)

    def test_user_search_and_ban(self):
        db.registra_utente("bob", "V3ry$tr0ng!Pass", "client")
        self.gui.search_var.set("bob")
        self.gui.carica_utenti()
        rows = self.gui.lista_utenti.winfo_children()
        self.assertEqual(len(rows), 1)
        with mock.patch("GUI.Server_GUI.messagebox.askyesno", return_value=True):
            self.gui.toggle_ban("bob", 0)
        utenti_map = {u[0]: u[2] for u in db.ottieni_tutti_gli_utenti()}
        self.assertEqual(utenti_map["bob"], 1)
        self.gui.search_var.set("")
        self.gui.carica_utenti()
        self.assertEqual(len(self.gui.lista_utenti.winfo_children()), 2)

    def test_delete_protects_last_admin(self):
        with mock.patch("GUI.Server_GUI.messagebox.askyesno", return_value=True):
            self.gui.elimina_utente("admin1")
        self.assertEqual(len(db.ottieni_tutti_gli_utenti()), 1)
        self.assertEqual(self.gui.lbl_kpi_utenti.cget("text"), "1")

    def test_log_view_loads(self):
        db.verifica_login("admin1", "V3ry$tr0ng!Pass")
        self.gui.carica_log()
        self.assertGreaterEqual(len(self.gui.lista_log.winfo_children()), 2)

    def test_admin_limit_enforced_in_dashboard(self):
        db.registra_utente("admin2", "V3ry$tr0ng!Pass", "admin")
        self.gui.carica_utenti()
        self.assertEqual(self.gui.lbl_kpi_admin.cget("text"), "2 / 2")
        with mock.patch("GUI.Server_GUI.messagebox.askyesno", return_value=True):
            self.gui.toggle_ban("admin2", 0)
        self.assertFalse(db.imposta_ban("admin2", 1, "127.0.0.1")["successo"])

    def test_logout_requires_confirmation(self):
        with mock.patch("GUI.Server_GUI.messagebox.askyesno", return_value=False):
            self.gui.esci_dall_account()
        self.assertFalse(self.gui.logout_richiesto)
        with mock.patch("GUI.Server_GUI.messagebox.askyesno", return_value=True):
            self.gui.esci_dall_account()
        self.assertTrue(self.gui.logout_richiesto)


if __name__ == "__main__":
    unittest.main()