"""Backward-compatible style aliases for the CustomTkinter design system.

New code should import directly from ``GUI.Components.theme`` and
``GUI.Components.widgets``.
"""

from GUI.Components.theme import (  # noqa: F401
    FONT_FAMILY,
    FONT_FAMILY_MONO as FONT_MONO_FAMILY,
    PALETTE_DARK,
    PALETTE_LIGHT,
    RADIUS_CARD,
    RADIUS_BUTTON,
    apply_appearance,
    font,
    get_palette,
    toggle_appearance,
    current_mode,
)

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


def get_theme_colors(theme: str = THEME) -> dict:
    return dict(PALETTE_LIGHT if theme == "light" else PALETTE_DARK)


def set_theme(theme: str) -> None:
    if theme not in ("light", "dark"):
        raise ValueError(f"Tema non supportato: {theme}")
    apply_appearance(theme)


def configure_chat_tags(widget) -> None:
    return None
