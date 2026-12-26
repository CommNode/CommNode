"""Smoke tests for the CustomTkinter design system and reusable widgets."""

import threading
import time
import tkinter as tk
import unittest
from unittest import mock

import customtkinter as ctk

from GUI.Components import theme, widgets


@unittest.skipUnless(theme is not None, "customtkinter required")
class TestDesignSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        theme.apply_appearance("dark")

    def test_native_fonts_per_platform(self):
        with mock.patch.object(theme.sys, "platform", "win32"):
            self.assertEqual(theme._detect_fonts(), ("Segoe UI", "Consolas"))
        with mock.patch.object(theme.sys, "platform", "darwin"):
            self.assertEqual(theme._detect_fonts(), ("Helvetica", "Menlo"))
        with mock.patch.object(theme.sys, "platform", "linux"):
            self.assertEqual(theme._detect_fonts(), ("DejaVu Sans", "DejaVu Sans Mono"))

    def test_font_works_after_first_root_is_destroyed(self):
        first, second = ctk.CTk(), ctk.CTk()
        try:
            theme.register_root(first)
            theme.register_root(second)
            first.destroy()
            self.assertIsNotNone(theme.font(11))
        finally:
            try:
                second.destroy()
            except tk.TclError:
                pass
            theme._ensure_default_root()

    def test_windows_dpi_helper_is_noop_on_other_platforms(self):
        with mock.patch.object(theme.sys, "platform", "linux"), \
             mock.patch.object(theme, "ctypes") as ctypes_mod:
            theme._enable_windows_dpi_awareness()
            ctypes_mod.windll.shcore.SetProcessDpiAwareness.assert_not_called()

    def test_palettes_are_complete_and_distinct(self):
        keys = set(theme.PALETTE_DARK)
        self.assertEqual(keys, set(theme.PALETTE_LIGHT))
        self.assertGreaterEqual(len(keys), 15)
        self.assertNotEqual(theme.PALETTE_DARK["bg"], theme.PALETTE_LIGHT["bg"])

    def test_appearance_toggle(self):
        theme.apply_appearance("dark")
        self.assertEqual(theme.toggle_appearance(), "light")
        self.assertEqual(theme.current_mode(), "light")
        self.assertEqual(theme.toggle_appearance(), "dark")

    def test_widgets_render_and_update(self):
        root = ctk.CTk()
        try:
            card = widgets.AppCard(root)
            card.pack()

            btn = widgets.ActionButton(card, text="Connetti", variant="primary")
            btn.pack()
            self.assertEqual(btn.cget("text"), "Connetti")

            entry = widgets.LabeledEntry(card, "Password", secret=True)
            entry.pack()
            entry.set("Segreto!")
            self.assertEqual(entry.get(), "Segreto!")
            entry._toggle_visibility()
            self.assertEqual(entry.entry.cget("show"), "")
            entry._toggle_visibility()
            self.assertEqual(entry.entry.cget("show"), "*")

            badge = widgets.StatusBadge(card, "Non connesso")
            badge.pack()
            badge.set("Connesso", theme.get_palette()["success"])
            self.assertEqual(badge.label.cget("text"), "Connesso")

            meter = widgets.StrengthMeter(card)
            meter.pack()
            meter.update("V3ry$tr0ng!Passphrase")
            self.assertIn("Molto forte", meter.label.cget("text"))

            for side in ("own", "other", "system"):
                bubble = widgets.ChatBubble(card, "Ciao", side=side, sender="alice")
                bubble.pack()
            root.update_idletasks()
        finally:
            root.destroy()

    def test_ui_dispatcher_from_worker_thread(self):
        root = ctk.CTk()
        dispatcher = widgets.UIDispatcher(root, interval_ms=10)
        received = []
        try:
            worker = threading.Thread(
                target=lambda: dispatcher.post(lambda value: received.append(value), "dal thread")
            )
            worker.start()
            worker.join()
            deadline = time.time() + 2
            while not received and time.time() < deadline:
                root.update()
                time.sleep(0.01)
            self.assertEqual(received, ["dal thread"])
        finally:
            dispatcher.stop()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
