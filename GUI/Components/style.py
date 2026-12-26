"""Backward-compatible style aliases for the CustomTkinter design system.

New code should import directly from ``GUI.Components.theme`` and
``GUI.Components.widgets``.
"""

from typing import Optional

from GUI.Components.theme import (  # noqa: F401
    FONT_FAMILY,
    FONT_MONO as FONT_MONO_FAMILY,
    PALETTE_DARK,
    PALETTE_LIGHT,
    RADIUS_CARD,
    RADIUS_BUTTON,
    apply_appearance,
    current_mode,
    font,
    get_palette,
    toggle_appearance,
)
from GUI.Components.widgets import configure_chat_tags  # noqa: F401

_colors = get_palette()
FONT_TITLE = font(20, "bold")
FONT_NORMAL = font(13)
FONT_BOLD = font(13, "bold")
FONT_MONO = font(12, mono=True)
FONT_CHAT = font(13)
COLOR_SUCCESS = _colors["success"]
COLOR_ERROR = _colors["danger"]
COLOR_INFO = _colors["info"]
COLOR_WARNING = _colors["warning"]
THEME = current_mode()
THEME_LIGHT = PALETTE_LIGHT
THEME_DARK = PALETTE_DARK


def get_theme_colors(theme: Optional[str] = None) -> dict:
    active = current_mode() if theme is None else theme
    if active not in ("light", "dark"):
        raise ValueError(f"Tema non supportato: {active}")
    return dict(PALETTE_LIGHT if active == "light" else PALETTE_DARK)


def set_theme(theme: str) -> None:
    global THEME
    if theme not in ("light", "dark"):
        raise ValueError(f"Tema non supportato: {theme}")
    apply_appearance(theme)
    THEME = current_mode()