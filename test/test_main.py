"""Tests for the cross-platform application startup / logout restart."""

import subprocess
import unittest
from pathlib import Path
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

    def test_posix_restart_uses_new_session_subprocess(self):
        with mock.patch.object(main.os, "name", "posix"), \
             mock.patch.object(main, "_cleanup_tk_default_root") as cleanup, \
             mock.patch.object(main.time, "sleep") as sleep, \
             mock.patch.object(main.subprocess, "Popen") as popen, \
             mock.patch.object(main, "_restart_args", return_value=["python", "main.py"]):
            self.assertTrue(main.restart_application())
            cleanup.assert_called_once()
            sleep.assert_called_once()
            popen.assert_called_once_with(
                ["python", "main.py"],
                close_fds=True,
                cwd=str(main.ROOT),
                start_new_session=True,
            )

    def test_windows_restart_spawns_child_in_new_process_group(self):
        with mock.patch.object(main.os, "name", "nt"), \
             mock.patch.object(main, "_cleanup_tk_default_root") as cleanup, \
             mock.patch.object(main.time, "sleep") as sleep, \
             mock.patch.object(main.subprocess, "Popen") as popen, \
             mock.patch.object(main, "_restart_args", return_value=["python", "main.py"]):
            self.assertTrue(main.restart_application())
            cleanup.assert_called_once()
            sleep.assert_called_once()
            popen.assert_called_once_with(
                ["python", "main.py"],
                close_fds=True,
                cwd=str(main.ROOT),
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )


if __name__ == "__main__":
    unittest.main()