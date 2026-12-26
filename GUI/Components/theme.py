"""CustomTkinter design system for CommNode 1.0.0.

Provides a unified palette, typography and spacing tokens for both light and
dark appearance modes so every window looks like a single cohesive product.
"""

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
import weakref
from typing import Dict

import customtkinter as ctk

from Core import config

APP_NAME = config.APP_NAME
APP_VERSION = config.VERSION


def _detect_fonts() -> tuple[str, str]:
    """Pick native UI/monospace font families available on each OS."""
    if sys.platform == "win32":
        return "Segoe UI", "Consolas"
    if sys.platform == "darwin":
        return "Helvetica", "Menlo"
    return "DejaVu Sans", "DejaVu Sans Mono"


# Chosen without requiring a live Tk root at import time.
FONT_FAMILY, FONT_MONO = _detect_fonts()

_LIVE_ROOTS: "weakref.WeakSet[tk.Misc]" = weakref.WeakSet()
_DPI_CONFIGURED = False


def _is_live_root(root) -> bool:
    """Return True when ``root`` still owns a live Tk application."""
    try:
        return str(root.tk.call("winfo", "exists", ".")) == "1"
    except (AttributeError, tk.TclError):
        return False


def register_root(root) -> None:
    """Track a live Tk root so font creation survives window transitions.

    Tkinter assigns ``_default_root`` only to the first root created in a
    process and clears it when that root is destroyed. When another CTk root
    is still alive, ``CTkFont`` would otherwise fail on every platform with
    ``RuntimeError: Too early to use font: no default root window``.
    """
    if root is None or not _is_live_root(root):
        return
    _LIVE_ROOTS.add(root)
    if not _is_live_root(tk._default_root):
        tk._default_root = root


def _ensure_default_root() -> None:
    """Restore ``tkinter._default_root`` to any still-living Tk root."""
    if _is_live_root(tk._default_root):
        return
    tk._default_root = None
    for candidate in reversed(list(_LIVE_ROOTS)):
        if _is_live_root(candidate):
            tk._default_root = candidate
            return
        _LIVE_ROOTS.discard(candidate)


def _enable_windows_dpi_awareness() -> None:
    """Avoid blurry widgets and scaled geometry on high-DPI Windows displays."""
    global _DPI_CONFIGURED
    if _DPI_CONFIGURED or sys.platform != "win32":
        return
    _DPI_CONFIGURED = True
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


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
    _enable_windows_dpi_awareness()
    chosen = (mode or os.getenv("COMMNODE_APPEARANCE", "dark")).lower()
    if chosen not in ("dark", "light", "system"):
        chosen = "dark"
    ctk.set_appearance_mode(chosen)
    ctk.set_default_color_theme("blue")
    return chosen


def font(size: int = 13, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    _ensure_default_root()
    return ctk.CTkFont(family=FONT_MONO if mono else FONT_FAMILY, size=size, weight=weight)


def toggle_appearance() -> str:
    """Switch between dark and light mode and return the new mode."""
    new_mode = "light" if current_mode() == "dark" else "dark"
    ctk.set_appearance_mode(new_mode)
    return new_mode