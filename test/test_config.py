"""Tests for centralized configuration and environment overrides."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Core import config


class TestConfig(unittest.TestCase):
    def test_release_version(self):
        self.assertEqual(config.VERSION, "1.0.0")
        self.assertEqual(config.PROTOCOL_VERSION, 1)

    def test_default_paths_are_inside_data_dir(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(config.get_data_dir(), config.get_default_data_dir())
            self.assertEqual(config.get_db_path(), config.get_data_dir() / "Dati_Accesso.sqlite")
            self.assertEqual(
                config.get_server_key_path(), config.get_data_dir() / "server_identity.key"
            )

    def test_default_data_dir_is_platform_specific(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with mock.patch.object(config.sys, "platform", "win32"), \
                 mock.patch.object(config.Path, "home", return_value=Path("C:/Users/Test")):
                self.assertEqual(
                    config.get_default_data_dir(),
                    Path("C:/Users/Test/AppData/Local/CommNode"),
                )
            with mock.patch.dict("os.environ", {"LOCALAPPDATA": "D:/AppData/Local"}, clear=True), \
                 mock.patch.object(config.sys, "platform", "win32"):
                self.assertEqual(
                    config.get_default_data_dir(), Path("D:/AppData/Local/CommNode")
                )
            with mock.patch.object(config.sys, "platform", "darwin"), \
                 mock.patch.object(config.Path, "home", return_value=Path("/Users/test")):
                self.assertEqual(
                    config.get_default_data_dir(),
                    Path("/Users/test/Library/Application Support/CommNode"),
                )
            with mock.patch.object(config.sys, "platform", "linux"):
                self.assertEqual(config.get_default_data_dir(), config.BASE_DIR / "DB")

    def test_env_overrides(self):
        base = Path(tempfile.gettempdir())
        env = {
            "COMMNODE_DATA_DIR": str(base / "commnode_data"),
            "COMMNODE_DB_PATH": str(base / "custom.sqlite"),
            "COMMNODE_SERVER_KEY_PATH": str(base / "identity.key"),
        }
        with mock.patch.dict("os.environ", env, clear=False):
            self.assertEqual(config.get_data_dir(), base / "commnode_data")
            self.assertEqual(config.get_db_path(), base / "custom.sqlite")
            self.assertEqual(config.get_server_key_path(), base / "identity.key")

    def test_port_bounds(self):
        with mock.patch.dict("os.environ", {"COMMNODE_TCP_PORT": "99999"}, clear=False):
            self.assertEqual(config._env_int("COMMNODE_TCP_PORT", 5000, 1, 65535), 65535)
        with mock.patch.dict("os.environ", {"COMMNODE_TCP_PORT": "abc"}, clear=False):
            self.assertEqual(config._env_int("COMMNODE_TCP_PORT", 5000, 1, 65535), 5000)

    def test_security_defaults(self):
        self.assertGreaterEqual(config.MIN_PASSWORD_LENGTH, 12)
        self.assertEqual(config.MAX_AMMINISTRATORI, 2)
        self.assertGreaterEqual(config.ARGON2_MEMORY_COST, 19456)
        self.assertGreaterEqual(config.MAX_LOGIN_ATTEMPTS, 3)


if __name__ == "__main__":
    unittest.main()
