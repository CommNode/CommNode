"""CustomTkinter design system for CommNode 1.0.0.

Provides a unified palette, typography and spacing tokens for both light and
dark appearance modes so every window looks like a single cohesive product.
"""

from __future__ import annotations

import os
from typing import Dict

import customtkinter as ctk

from Core import config

APP_NAME = config.APP_NAME
APP_VERSION = config.VERSION

# Chosen without requiring a live Tk root at import time.
FONT_FAMILY = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
FONT_MONO = "Consolas" if os.name == "nt" else "DejaVu Sans Mono"

RADIUS_CARD = 16
RADIUS_INPUT = 10
RADIUS_BUTTON = 10
RADIUS_PILL = 14

PAD_XS = 6
PAD_SM = 10
PAD_MD = 16
PAD_LG = 24

PALETTE_DARK: Dict[str, str] = {
    "bg": "#0F1420",
    "surface": "#18202F",
    "surface_alt": "#202B3D",
    "surface_hover": "#26334A",
    "border": "#2E3B52",
    "text": "#EAF0FA",
    "text_muted": "#93A5C0",
    "primary": "#3B82F6",
    "primary_hover": "#2563EB",
    "primary_text": "#FFFFFF",
    "success": "#22C55E",
    "success_hover": "#16A34A",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "danger_hover": "#DC2626",
    "info": "#38BDF8",
    "accent": "#8B5CF6",
    "chat_own": "#1D4ED8",
    "chat_other": "#243149",
    "chat_system": "#1A2334",
    "tooltip_bg": "#1E293B",
}

PALETTE_LIGHT: Dict[str, str] = {
    "bg": "#F1F5F9",
    "surface": "#FFFFFF",
    "surface_alt": "#F8FAFC",
    "surface_hover": "#E2E8F0",
    "border": "#CBD5E1",
    "text": "#0F172A",
    "text_muted": "#64748B",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_text": "#FFFFFF",
    "success": "#16A34A",
    "success_hover": "#15803D",
    "warning": "#D97706",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "info": "#0284C7",
    "accent": "#7C3AED",
    "chat_own": "#2563EB",
    "chat_other": "#E2E8F0",
    "chat_system": "#E8EEF6",
    "tooltip_bg": "#1E293B",
}


def current_mode() -> str:
    """Return 'dark' or 'light' (never 'system')."""
    mode = ctk.get_appearance_mode().lower()
    return "light" if mode == "light" else "dark"


def get_palette(mode: str | None = None) -> Dict[str, str]:
    if mode is None:
        mode = current_mode()
    return dict(PALETTE_LIGHT if mode == "light" else PALETTE_DARK)


def apply_appearance(mode: str | None = None) -> str:
    """Configure CustomTkinter appearance once at application startup."""
    chosen = (mode or os.getenv("COMMNODE_APPEARANCE", "dark")).lower()
    if chosen not in ("dark", "light", "system"):
        chosen = "dark"
    ctk.set_appearance_mode(chosen)
    ctk.set_default_color_theme("blue")
    return chosen


def font(size: int = 13, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_MONO if mono else FONT_FAMILY, size=size, weight=weight)


def toggle_appearance() -> str:
    """Switch between dark and light mode and return the new mode."""
    new_mode = "light" if current_mode() == "dark" else "dark"
    ctk.set_appearance_mode(new_mode)
    return new_mode
