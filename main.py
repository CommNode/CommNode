"""Official entry point of CommNode 1.0.0.

Usage:
    python main.py

After logout from the client or admin dashboard, the authentication window is
shown again; closing the window terminates the process.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path

# Make project packages importable when launched as a script.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.Auth_GUI import AuthApp
from GUI.Components import theme


def _restart_args() -> list[str]:
    """Build the command line for relaunching CommNode after logout."""
    if getattr(sys, "frozen", False):
        # In a packaged executable sys.argv[0] is the executable itself.
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, *sys.argv]


def restart_application() -> None:
    """Relaunch the process on Windows, macOS and Linux.

    On POSIX ``os.execv`` replaces the current process so no orphan parent
    remains. On Windows ``os.execv`` spawns a child and terminates the parent
    asynchronously, so ``subprocess.Popen`` followed by a normal exit is used.
    """
    args = _restart_args()
    if os.name == "nt":
        subprocess.Popen(args, close_fds=True)
    else:
        os.execv(sys.executable, args)


def main() -> int:
    theme.apply_appearance()

    try:
        should_restart = AuthApp().run()
    except tk.TclError:
        should_restart = False

    if should_restart:
        # Riavvia il processo da zero al logout per evitare residui di Tcl/CustomTkinter
        restart_application()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())