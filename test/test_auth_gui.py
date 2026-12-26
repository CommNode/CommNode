"""Functional tests for the CustomTkinter authentication screens."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Core import session as session_mod
from DB import connection as db
from GUI.Auth_GUI import AuthApp
from GUI.Components import theme


class TestAuthApp(unittest.TestCase):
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
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        self.app = AuthApp()

    def tearDown(self):
        try:
            self.app._safe_destroy()
        except Exception:
            pass
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_initial_and_navigation_screens(self):
        self.assertEqual(self.app._current_screen, "iniziale")
        self.app.mostra_schermata_login()
        self.assertEqual(self.app._current_screen, "login")
        self.app.mostra_schermata_registrazione()
        self.assertEqual(self.app._current_screen, "registrazione")
        self.assertIn("1 / 2", self.app.lbl_posti_admin.cget("text"))
        self.app.mostra_schermata_iniziale()
        self.assertEqual(self.app._current_screen, "iniziale")

    def test_login_success_creates_session(self):
        self.app.mostra_schermata_login()
        self.app.login_user.set("alice")
        self.app.login_pass.set("V3ry$tr0ng!Pass")
        self.app.esegui_login()
        self.assertIsNotNone(self.app.session)
        self.assertEqual(self.app.session["username"], "alice")
        self.assertEqual(self.app.session["role"], "client")
        self.assertTrue(self.app.session["token"])
        self.assertEqual(
            db.verifica_token_sessione(self.app.session["token"])["username"], "alice"
        )

    def test_login_failure_shows_inline_error(self):
        self.app.mostra_schermata_login()
        self.app.login_user.set("alice")
        self.app.login_pass.set("Srong!WrongPass2026")
        self.app.esegui_login()
        self.assertIsNone(self.app.session)
        self.assertIn("non valide", self.app._error_label.cget("text").lower())
        self.assertEqual(self.app.login_pass.get(), "")

    def test_registration_validation_and_success(self):
        self.app.mostra_schermata_registrazione()
        self.app.reg_user.set("bob")
        self.app.reg_pass.set("weak")
        self.app.reg_confirm.set("weak")
        self.app.esegui_registrazione()
        self.assertIn("almeno 12", self.app._error_label.cget("text").lower())

        self.app.reg_pass.set("An0ther$tr0ng!Pass")
        self.app.reg_confirm.set("different")
        self.app.esegui_registrazione()
        self.assertIn("non coincidono", self.app._error_label.cget("text").lower())

        self.app.reg_confirm.set("An0ther$tr0ng!Pass")
        self.app.esegui_registrazione()
        self.assertIn("disponibili: 1 / 2", self.app.lbl_posti_admin.cget("text"))
        utenti = {u[0]: u[1] for u in db.ottieni_tutti_gli_utenti()}
        self.assertEqual(utenti["bob"], "client")

    def test_admin_slot_limit_in_registration(self):
        db.registra_utente("admin2", "V3ry$tr0ng!Pass", "admin")
        self.app.mostra_schermata_registrazione()
        self.app.ruolo_var.set("Amministratore")
        self.app.reg_user.set("admin3")
        self.app.reg_pass.set("An0ther$tr0ng!Pass")
        self.app.reg_confirm.set("An0ther$tr0ng!Pass")
        self.app.esegui_registrazione()
        self.assertIn("limite", self.app._error_label.cget("text").lower())

    def test_theme_toggle_refreshes_screen(self):
        self.app.mostra_schermata_login()
        before = theme.current_mode()
        self.app._toggle_theme()
        self.assertNotEqual(theme.current_mode(), before)
        self.assertEqual(self.app._current_screen, "login")
        theme.apply_appearance("dark")


if __name__ == "__main__":
    unittest.main()