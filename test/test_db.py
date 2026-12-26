"""Tests for the hardened SQLite authentication layer and 0.0.x migration."""

import hashlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Core import config, crypto, session
from DB import connection as db


class DBTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "Dati_Accesso.sqlite"
        self.key_path = Path(self._tmp.name) / "server_identity.key"
        env = {
            "COMMNODE_DB_PATH": str(self.db_path),
            "COMMNODE_SERVER_KEY_PATH": str(self.key_path),
        }
        self._env_patch = mock.patch.dict("os.environ", env)
        self._env_patch.start()
        db.set_session_manager(session.SessionManager(session.ServerIdentity.load_or_create(self.key_path)))
        db.init_db()

    def tearDown(self):
        db.set_session_manager(None)
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_init_creates_schema_and_restricts_permissions(self):
        self.assertTrue(self.db_path.exists())
        with db.get_connection() as conn:
            version = conn.execute("SELECT valore FROM meta WHERE chiave = 'schema_version'").fetchone()[0]
            self.assertEqual(version, "1.0.0")
        if hasattr(os, "getuid") and os.getuid() != 0:
            self.assertEqual(os.stat(self.db_path).st_mode & 0o777, 0o600)

    def test_chmod_is_skipped_on_windows(self):
        with mock.patch("os.name", "nt"), mock.patch("os.chmod") as mocked_chmod:
            db.init_db()
            mocked_chmod.assert_not_called()

    def test_registration_policy_and_duplicates(self):
        self.assertTrue(db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")["successo"])
        self.assertFalse(db.registra_utente("ALICE", "V3ry$tr0ng!Pass", "client")["successo"])
        self.assertFalse(db.registra_utente("bob", "weak", "client")["successo"])
        self.assertFalse(db.registra_utente("bad user", "V3ry$tr0ng!Pass", "client")["successo"])
        self.assertFalse(db.registra_utente("bob", "V3ry$tr0ng!Pass", "superadmin")["successo"])
        with db.get_connection() as conn:
            hashed = conn.execute("SELECT password_hash FROM utente WHERE username = 'alice'").fetchone()[0]
        self.assertTrue(hashed.startswith("$argon2id$"))

    def test_login_success_issues_verifiable_token(self):
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        result = db.verifica_login("alice", "V3ry$tr0ng!Pass", "127.0.0.1")
        self.assertTrue(result["successo"])
        self.assertEqual(result["ruolo"], "client")
        manager = db.get_session_manager()
        self.assertIsNotNone(manager)
        assert manager is not None
        payload = manager.verify(result["token"])
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload["u"], "alice")
        session_info = db.verifica_token_sessione(result["token"])
        self.assertIsNotNone(session_info)
        assert session_info is not None
        self.assertEqual(session_info["username"], "alice")
        logs = db.ottieni_log_accessi()
        self.assertEqual(logs[0][5], 1)

    def test_generic_error_for_unknown_user_and_wrong_password(self):
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        unknown = db.verifica_login("nonexistent", "V3ry$tr0ng!Pass")
        wrong = db.verifica_login("alice", "Wrong!Passphrase2026")
        self.assertEqual(unknown["messaggio"], config.MSG_CREDENZIALI)
        self.assertEqual(wrong["messaggio"], config.MSG_CREDENZIALI)
        self.assertIsNone(unknown["token"])
        self.assertIsNone(wrong["token"])

    def test_brute_force_lockout(self):
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        for _ in range(config.MAX_LOGIN_ATTEMPTS):
            res = db.verifica_login("alice", "Wrong!Passphrase2026", "10.0.0.5")
            self.assertFalse(res["successo"])
        locked = db.verifica_login("alice", "V3ry$tr0ng!Pass", "10.0.0.6")
        self.assertFalse(locked["successo"])
        self.assertIn("bloccato", locked["messaggio"].lower())

    def test_admin_limit_enforced_by_trigger(self):
        self.assertTrue(db.registra_utente("admin1", "V3ry$tr0ng!Pass", "admin")["successo"])
        self.assertTrue(db.registra_utente("admin2", "V3ry$tr0ng!Pass", "admin")["successo"])
        self.assertTrue(db.admin_registrabile() is False)
        self.assertFalse(db.registra_utente("admin3", "V3ry$tr0ng!Pass", "admin")["successo"])

    def test_ban_and_unban(self):
        db.registra_utente("alice", "V3ry$tr0ng!Pass", "client")
        db.registra_utente("admin1", "V3ry$tr0ng!Pass", "admin")
        db.registra_utente("admin2", "V3ry$tr0ng!Pass", "admin")

        self.assertTrue(db.imposta_ban("alice", 1)["successo"])
        self.assertIn("bannato", db.verifica_login("alice", "V3ry$tr0ng!Pass")["messaggio"].lower())
        self.assertTrue(db.imposta_ban("alice", 0)["successo"])
        self.assertTrue(db.verifica_login("alice", "V3ry$tr0ng!Pass")["successo"])

        self.assertTrue(db.imposta_ban("admin1", 1)["successo"])
        # Cannot ban the sole remaining active admin.
        self.assertFalse(db.imposta_ban("admin2", 1)["successo"])
        self.assertTrue(db.imposta_ban("admin1", 0)["successo"])
        self.assertTrue(db.imposta_ban("admin2", 1)["successo"])

    def test_delete_protects_last_admin(self):
        db.registra_utente("admin1", "V3ry$tr0ng!Pass", "admin")
        db.registra_utente("admin2", "V3ry$tr0ng!Pass", "admin")
        self.assertTrue(db.elimina_utente("admin1")["successo"])
        self.assertFalse(db.elimina_utente("admin2")["successo"])
        self.assertEqual(db.conta_amministratori(), 1)

    def test_legacy_0_0_4_database_migration(self):
        # Build a real 0.0.4 schema and insert a PBKDF2 legacy account.
        self.db_path.unlink()
        for suffix in ("-wal", "-shm"):
            extra = Path(str(self.db_path) + suffix)
            if extra.exists():
                extra.unlink()
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE utente (
                id_utente INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                ruolo TEXT NOT NULL DEFAULT 'client',
                stato_ban INTEGER NOT NULL DEFAULT 0,
                ultimo_accesso TIMESTAMP
            );
            CREATE TABLE log_accessi (
                id_log_accessi INTEGER PRIMARY KEY AUTOINCREMENT,
                utente_id INTEGER,
                indirizzo_ip TEXT,
                data_ora TEXT,
                esito INTEGER NOT NULL
            );
        """)
        salt = b"\xaa" * 16
        digest = hashlib.pbkdf2_hmac("sha256", b"LegacyPass123!", salt, 100_000).hex()
        conn.execute(
            "INSERT INTO utente (username, password_hash, ruolo) VALUES (?, ?, 'client')",
            ("legacy_user", salt.hex() + ":" + digest),
        )
        conn.commit()
        conn.close()

        db.init_db()
        result = db.verifica_login("legacy_user", "LegacyPass123!")
        self.assertTrue(result["successo"])
        with db.get_connection() as conn:
            hashed = conn.execute(
                "SELECT password_hash FROM utente WHERE username = 'legacy_user'"
            ).fetchone()[0]
            self.assertTrue(hashed.startswith("$argon2id$"))
            self.assertTrue(crypto.verify_password("LegacyPass123!", hashed))


if __name__ == "__main__":
    unittest.main()