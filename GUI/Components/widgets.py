"""Reusable CustomTkinter components used across CommNode windows."""

from __future__ import annotations

import datetime as _dt
import logging
import queue
import tkinter as tk
from typing import Callable, Optional

import customtkinter as ctk

from Core import crypto
from GUI.Components import theme

logger = logging.getLogger(__name__)


class AppCard(ctk.CTkFrame):
    """Rounded surface card with a subtle border."""

    def __init__(self, master, padding: int = theme.PAD_LG, **kwargs):
        palette = theme.get_palette()
        kwargs.setdefault("corner_radius", theme.RADIUS_CARD)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("fg_color", palette["surface"])
        kwargs.setdefault("border_color", palette["border"])
        super().__init__(master, **kwargs)
        self._padding = padding


class ActionButton(ctk.CTkButton):
    """Consistent primary/secondary/danger/ghost button."""

    VARIANTS = {
        "primary": ("primary", "primary_hover", "primary_text"),
        "secondary": ("surface_alt", "surface_hover", "text"),
        "danger": ("danger", "danger_hover", "primary_text"),
        "success": ("success", "success_hover", "primary_text"),
        "ghost": ("surface", "surface_hover", "text_muted"),
    }

    def __init__(
        self,
        master,
        text: str = "",
        variant: str = "primary",
        height: int = 42,
        font_size: int = 13,
        **kwargs,
    ):
        palette = theme.get_palette()
        fg_key, hover_key, text_key = self.VARIANTS.get(variant, self.VARIANTS["primary"])
        kwargs.setdefault("fg_color", palette[fg_key])
        kwargs.setdefault("hover_color", palette[hover_key])
        kwargs.setdefault("text_color", palette[text_key])
        kwargs.setdefault("corner_radius", theme.RADIUS_BUTTON)
        kwargs.setdefault("font", theme.font(font_size, "bold"))
        kwargs.setdefault("border_width", 1 if variant == "secondary" else 0)
        if variant == "secondary":
            kwargs.setdefault("border_color", palette["border"])
        super().__init__(master, text=text, height=height, **kwargs)

    def set_variant(self, variant: str) -> None:
        """Switch the button's semantic style after construction."""
        palette = theme.get_palette()
        fg_key, hover_key, text_key = self.VARIANTS.get(variant, self.VARIANTS["primary"])
        self.configure(
            fg_color=palette[fg_key],
            hover_color=palette[hover_key],
            text_color=palette[text_key],
            border_width=1 if variant == "secondary" else 0,
            border_color=palette["border"] if variant == "secondary" else palette[fg_key],
        )


class LabeledEntry(ctk.CTkFrame):
    """Label + entry with optional secret visibility toggle."""

    def __init__(
        self,
        master,
        label: str,
        placeholder: str = "",
        secret: bool = False,
        on_change: Optional[Callable[[str], None]] = None,
        **kwargs,
    ):
        palette = theme.get_palette()
        super().__init__(master, fg_color="transparent")
        self._palette = palette
        self._secret = secret
        self._visible = False
        self._on_change = on_change

        self.label = ctk.CTkLabel(
            self, text=label, font=theme.font(12, "bold"),
            text_color=palette["text_muted"], anchor="w",
        )
        self.label.pack(fill="x", pady=(0, 6))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x")

        self.entry = ctk.CTkEntry(
            row,
            placeholder_text=placeholder,
            show="*" if secret else "",
            height=42,
            corner_radius=theme.RADIUS_INPUT,
            fg_color=palette["surface_alt"],
            border_color=palette["border"],
            text_color=palette["text"],
            placeholder_text_color=palette["text_muted"],
            font=theme.font(13),
        )
        self.entry.pack(side="left", fill="x", expand=True)

        self.toggle_btn: Optional[ctk.CTkButton] = None
        if secret:
            self.toggle_btn = ctk.CTkButton(
                row, text="Mostra", width=76, height=42,
                corner_radius=theme.RADIUS_INPUT,
                fg_color=palette["surface_alt"], hover_color=palette["surface_hover"],
                text_color=palette["text_muted"], font=theme.font(11, "bold"),
                command=self._toggle_visibility,
            )
            self.toggle_btn.pack(side="right", padx=(8, 0))

        if on_change:
            self.entry.bind("<KeyRelease>", lambda _e: on_change(self.get()))

    def _toggle_visibility(self) -> None:
        self._visible = not self._visible
        self.entry.configure(show="" if self._visible else "*")
        if self.toggle_btn:
            self.toggle_btn.configure(text="Nascondi" if self._visible else "Mostra")

    def get(self) -> str:
        return self.entry.get().strip()

    def set(self, value: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, value)

    def clear(self) -> None:
        self.entry.delete(0, "end")

    def focus(self) -> None:
        self.entry.focus_set()


class StatusBadge(ctk.CTkFrame):
    """Pill with a colored status dot and a short label."""

    def __init__(self, master, text: str = "Non connesso", color: Optional[str] = None):
        palette = theme.get_palette()
        super().__init__(
            master,
            fg_color=palette["surface_alt"],
            corner_radius=theme.RADIUS_PILL,
            height=28,
        )
        self._palette = palette
        self.dot = ctk.CTkLabel(
            self, text="●", font=theme.font(11),
            text_color=color or palette["danger"], width=16,
        )
        self.dot.pack(side="left", padx=(10, 2))
        self.label = ctk.CTkLabel(
            self, text=text, font=theme.font(11, "bold"),
            text_color=palette["text"],
        )
        self.label.pack(side="left", padx=(0, 12))

    def set(self, text: str, color: str) -> None:
        self.dot.configure(text_color=color)
        self.label.configure(text=text)


class StrengthMeter(ctk.CTkFrame):
    """Live password strength indicator for registration."""

    COLORS = ("#EF4444", "#F97316", "#F59E0B", "#22C55E", "#16A34A")

    def __init__(self, master):
        palette = theme.get_palette()
        super().__init__(master, fg_color="transparent")
        self.label = ctk.CTkLabel(
            self, text="Sicurezza password: —", font=theme.font(11),
            text_color=palette["text_muted"], anchor="w",
        )
        self.label.pack(fill="x", pady=(6, 4))
        self.bar = ctk.CTkProgressBar(
            self, height=6, corner_radius=3,
            fg_color=palette["surface_alt"], progress_color=self.COLORS[0],
        )
        self.bar.set(0)
        self.bar.pack(fill="x")

    def update(self, password: str) -> None:
        score = crypto.password_score(password)
        self.bar.set(score / 4)
        self.bar.configure(progress_color=self.COLORS[score])
        labels = ("—", "Debole", "Sufficiente", "Forte", "Molto forte")
        self.label.configure(text=f"Sicurezza password: {labels[score]}")


class ChatBubble(ctk.CTkFrame):
    """Chat message bubble rendered inside a scrollable frame."""

    def __init__(
        self,
        master,
        text: str,
        side: str = "other",
        sender: str = "",
        timestamp: Optional[int] = None,
    ):
        palette = theme.get_palette()
        is_own = side == "own"
        is_system = side == "system"
        bg = (
            palette["chat_system"] if is_system else
            palette["chat_own"] if is_own else palette["chat_other"]
        )
        fg = palette["text_muted"] if is_system else (
            "#FFFFFF" if is_own and theme.current_mode() == "dark" else palette["text"]
        )
        super().__init__(
            master,
            fg_color=bg,
            corner_radius=14,
            border_width=0 if is_system else 1,
            border_color=palette["border"] if not is_own else bg,
        )
        self._palette = palette

        if is_system:
            ctk.CTkLabel(
                self, text=text, font=theme.font(11), text_color=fg,
                wraplength=460, justify="center",
            ).pack(padx=14, pady=5)
            return

        ts_val = timestamp if timestamp is not None else _dt.datetime.now().timestamp()
        header = f"{sender}  ·  {_dt.datetime.fromtimestamp(ts_val).strftime('%H:%M')}"
        ctk.CTkLabel(
            self, text=header, font=theme.font(10, "bold"),
            text_color=palette["info"] if is_own else palette["text_muted"],
            anchor="w",
        ).pack(anchor="w", padx=14, pady=(8, 2))
        ctk.CTkLabel(
            self, text=text, font=theme.font(13), text_color=fg,
            wraplength=440, justify="left", anchor="w",
        ).pack(anchor="w", padx=14, pady=(0, 8))


class ToolTip:
    """Lightweight rounded tooltip for CustomTkinter widgets."""

    def __init__(self, widget, text: str, delay_ms: int = 450):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._window = None
        self._after_id = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        try:
            self._after_id = self.widget.after(self.delay_ms, self._show)
        except tk.TclError:
            self._after_id = None

    def _show(self):
        self._after_id = None
        if self._window or not self.text.strip():
            return
        try:
            if not self.widget.winfo_exists():
                return
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            win = ctk.CTkToplevel(self.widget)
            win.wm_overrideredirect(True)
            win.wm_geometry(f"+{x}+{y}")
            palette = theme.get_palette()
            ctk.CTkLabel(
                win, text=self.text, font=theme.font(11),
                fg_color=palette["tooltip_bg"], text_color="#F8FAFC",
                corner_radius=8, padx=10, pady=6,
            ).pack()
            self._window = win
        except tk.TclError:
            self._window = None

    def _cancel(self, _event=None):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._window:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None

    def _on_destroy(self, _event=None):
        self._cancel()


class Toast(ctk.CTkToplevel):
    """Temporary corner notification that does not block the UI."""

    def __init__(self, parent, title: str, message: str, kind: str = "info", duration_ms: int = 3500):
        super().__init__(parent)
        palette = theme.get_palette()
        accent = {
            "success": palette["success"],
            "error": palette["danger"],
            "warning": palette["warning"],
        }.get(kind, palette["info"])
        self.wm_overrideredirect(True)
        try:
            self.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        self.configure(fg_color=palette["surface"])

        frame = ctk.CTkFrame(
            self, fg_color=palette["surface"], border_width=1,
            border_color=palette["border"], corner_radius=theme.RADIUS_CARD,
        )
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        ctk.CTkLabel(
            frame, text=title, font=theme.font(12, "bold"),
            text_color=accent, anchor="w",
        ).pack(fill="x", padx=(14, 14), pady=(12, 2))
        ctk.CTkLabel(
            frame, text=message, font=theme.font(12),
            text_color=palette["text"], wraplength=300, anchor="w", justify="left",
        ).pack(fill="x", padx=14, pady=(0, 12))

        self.update_idletasks()
        w, h = 340, self.winfo_reqheight()
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        pos_x = max(24, screen_w - w - 24)
        pos_y = max(24, screen_h - h - 24)
        self.geometry(f"{w}x{h}+{pos_x}+{pos_y}")
        self.after(duration_ms, self._safe_destroy)

    def _safe_destroy(self) -> None:
        try:
            if self.winfo_exists():
                self.destroy()
        except tk.TclError:
            pass


class UIDispatcher:
    """Thread-safe dispatch of background-thread callbacks onto the Tk main thread.

    Calling ``widget.after()`` directly from a socket worker thread is not safe
    in Tkinter and can corrupt event processing. Workers enqueue callables here;
    a polling ``after`` timer registered on the main thread drains the queue.
    """

    def __init__(self, root, interval_ms: int = 40) -> None:
        self._root = root
        self._interval_ms = interval_ms
        self._queue: "queue.Queue[tuple]" = queue.Queue()
        self._running = True
        self._after_id = None
        self._poll()

    def post(self, func: Callable, *args, **kwargs) -> None:
        if self._running:
            self._queue.put((func, args, kwargs))

    def _poll(self) -> None:
        self._after_id = None
        if not self._running:
            return
        while True:
            try:
                func, args, kwargs = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                func(*args, **kwargs)
            except Exception as exc:
                logger.warning("Errore nella callback UI: %s", exc)
        try:
            if self._running and self._root.winfo_exists():
                self._after_id = self._root.after(self._interval_ms, self._poll)
        except tk.TclError:
            self._running = False

    def stop(self) -> None:
        self._running = False
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None


# Backward-compatible helper (kept for older widgets importing style.py).
def configure_chat_tags(widget) -> None:
    """No-op compatibility hook; CustomTkinter bubbles do not use text tags."""
    return None