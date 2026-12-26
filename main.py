"""Official entry point of CommNode 1.0.0.

Usage:
    python main.py

After logout from the client or admin dashboard, the authentication window is
shown again; closing the window terminates the process.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path

# Make project packages importable when launched as a script.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from DB import connection as db
from GUI.Auth_GUI import AuthApp
from GUI.Components import theme

logger = logging.getLogger(__name__)


def _restart_args() -> list[str]:
    """Build the command line for relaunching CommNode after logout."""
    if getattr(sys, "frozen", False):
        # In a packaged executable sys.argv[0] is the executable itself.
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, *sys.argv]


def _cleanup_tk_default_root() -> None:
    """Clear stale tkinter default root reference before exiting or restarting."""
    root = getattr(tk, "_default_root", None)
    if root is not None:
        try:
            if root.winfo_exists():
                root.destroy()
        except Exception:
            pass
        finally:
            tk._default_root = None


def restart_application() -> bool:
    """Relaunch the process in a clean new session on all platforms."""
    _cleanup_tk_default_root()
    time.sleep(0.15)

    args = _restart_args()
    popen_kwargs: dict[str, object] = {
        "close_fds": True,
        "cwd": str(ROOT),
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    try:
        subprocess.Popen(args, **popen_kwargs)
        return True
    except OSError as exc:
        logger.error("Riavvio dell'applicazione fallito: %s", exc)
        return False


def main() -> int:
    db.init_db()
    theme.apply_appearance()

    try:
        should_restart = AuthApp().run()
    except tk.TclError:
        should_restart = False
    finally:
        _cleanup_tk_default_root()

    if should_restart:
        # Riavvia il processo da zero al logout per evitare residui di Tcl/CustomTkinter
        restart_application()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())