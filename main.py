"""Official entry point of CommNode 1.0.0.

Usage:
    python main.py

After logout from the client or admin dashboard, the authentication window is
shown again; closing the window terminates the process.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make project packages importable when launched as a script.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from GUI.Auth_GUI import AuthApp
from GUI.Components import theme


def main() -> int:
    theme.apply_appearance()
    while AuthApp().run():
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
