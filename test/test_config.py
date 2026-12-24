"""Tests for centralized configuration and environment overrides."""

import unittest
from unittest import mock

from Core import config


class TestConfig(unittest.TestCase):
    def test_release_version(self):
        self.assertEqual(config.VERSION, "1.0.0")
        self.assertEqual(config.PROTOCOL_VERSION, 1)

    def test_default_paths_are_inside_data_dir(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(config.get_data_dir(), config.BASE_DIR / "DB")
            self.assertEqual(config.get_db_path(), config.get_data_dir() / "Dati_Accesso.sqlite")
            self.assertEqual(
                config.get_server_key_path(), config.get_data_dir() / "server_identity.key"
            )

    def test_env_overrides(self):
        env = {
            "COMMNODE_DATA_DIR": "/tmp/opencode/data",
            "COMMNODE_DB_PATH": "/tmp/opencode/custom.sqlite",
            "COMMNODE_SERVER_KEY_PATH": "/tmp/opencode/identity.key",
        }
        with mock.patch.dict("os.environ", env, clear=False):
            from pathlib import Path

            self.assertEqual(config.get_data_dir(), Path("/tmp/opencode/data"))
            self.assertEqual(config.get_db_path(), Path("/tmp/opencode/custom.sqlite"))
            self.assertEqual(
                config.get_server_key_path(), Path("/tmp/opencode/identity.key")
            )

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
