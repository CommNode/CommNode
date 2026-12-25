"""Tests for the cross-platform application startup / logout restart."""

import unittest
from unittest import mock

import main


class TestRestart(unittest.TestCase):
    def test_restart_args_include_interpreter_and_script(self):
        with mock.patch.object(main.sys, "frozen", False, create=True), \
             mock.patch.object(main.sys, "argv", ["main.py", "--flag"]):
            self.assertEqual(main._restart_args(), [main.sys.executable, "main.py", "--flag"])

    def test_restart_args_in_frozen_build(self):
        with mock.patch.object(main.sys, "frozen", True, create=True), \
             mock.patch.object(main.sys, "executable", "C:/Program Files/CommNode/CommNode.exe"), \
             mock.patch.object(main.sys, "argv", ["C:/Program Files/CommNode/CommNode.exe"]):
            self.assertEqual(main._restart_args(), ["C:/Program Files/CommNode/CommNode.exe"])

    def test_posix_restart_replaces_process(self):
        with mock.patch.object(main.os, "name", "posix"), \
             mock.patch.object(main.os, "execv") as execv, \
             mock.patch.object(main.subprocess, "Popen") as popen, \
             mock.patch.object(main, "_restart_args", return_value=["python", "main.py"]):
            main.restart_application()
            execv.assert_called_once_with(main.sys.executable, ["python", "main.py"])
            popen.assert_not_called()

    def test_windows_restart_spawns_child(self):
        with mock.patch.object(main.os, "name", "nt"), \
             mock.patch.object(main.os, "execv") as execv, \
             mock.patch.object(main.subprocess, "Popen") as popen, \
             mock.patch.object(main, "_restart_args", return_value=["python", "main.py"]):
            main.restart_application()
            popen.assert_called_once_with(["python", "main.py"], close_fds=True)
            execv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
