"""CustomTkinter encrypted chat window for CommNode 1.0.0."""

from __future__ import annotations

import os
import threading
from tkinter import messagebox
from typing import Any, Dict, Optional

import customtkinter as ctk

from Client.Client import Client
from GUI.Components import theme, widgets


class Client_GUI:
    def __init__(self, session: Dict[str, Any]) -> None:
        self.session = session
        self.username = str(session["username"])
        self.token = str(session["token"])
        self.logout_richiesto = False
        self.pinned_fingerprint: Optional[str] = os.getenv("COMMNODE_SERVER_FINGERPRINT") or None
        self._closing = False
        self._manual_disconnect = False

        self.root = ctk.CTk()
        theme.register_root(self.root)
        self.root.title(f"{theme.APP_NAME} {theme.APP_VERSION} — Chat cifrato")
        self.root.geometry("900x680")
        self.root.minsize(760, 560)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self._center_window()

        self.client = Client(
            username=self.username,
            token=self.token,
            expected_fingerprint=self.pinned_fingerprint,
            on_message=self._on_message,
            on_disconnect=self._on_disconnect,
            on_fingerprint=self._confirm_fingerprint,
            on_status=self._on_status,
        )
        self._dispatcher = widgets.UIDispatcher(self.root)
        self._theme_btn: Optional[widgets.ActionButton] = None
        self._build_ui()
        self._set_connected(False)

    def _cancel_all_after(self) -> None:
        try:
            if not self.root.winfo_exists():
                return
            for after_id in self.root.tk.call("after", "info"):
                try:
                    self.root.after_cancel(after_id)
                except Exception:
                    pass
        except Exception:
            pass

    def _center_window(self) -> None:
        self.root.update_idletasks()
        w, h = 900, 680
        x = max(0, (self.root.winfo_screenwidth() - w) // 2)
        y = max(0, (self.root.winfo_screenheight() - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self) -> None:
        p = theme.get_palette()
        self.root.configure(fg_color=p["bg"])

        header = ctk.CTkFrame(self.root, fg_color=p["surface"], corner_radius=0, height=64)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header, text="◈  CommNode Chat", font=theme.font(18, "bold"),
            text_color=p["primary"], anchor="w",
        ).pack(side="left", padx=(theme.PAD_LG, 16))

        ctk.CTkLabel(
            header, text=f"● {self.username}", font=theme.font(12, "bold"),
            text_color=p["text"],
        ).pack(side="left", padx=(0, 14))

        self.badge = widgets.StatusBadge(header, "Non connesso")
        self.badge.pack(side="right", padx=(10, 12))

        self._theme_btn = widgets.ActionButton(
            header, text="☾" if theme.current_mode() == "dark" else "☀",
            variant="secondary", width=44, height=32,
            command=self._toggle_theme,
        )
        self._theme_btn.pack(side="right")

        bar = widgets.AppCard(self.root, padding=theme.PAD_MD)
        bar.pack(fill="x", padx=theme.PAD_LG, pady=(theme.PAD_MD, 8))

        ctk.CTkLabel(
            bar, text="IP server", font=theme.font(11, "bold"),
            text_color=p["text_muted"], anchor="w",
        ).pack(side="left", padx=(0, 8))
        self.entry_ip = ctk.CTkEntry(
            bar, placeholder_text="Automatico (discovery LAN) oppure 192.168.x.x",
            height=38, width=300, corner_radius=theme.RADIUS_INPUT,
            fg_color=p["surface_alt"], border_color=p["border"],
            text_color=p["text"], placeholder_text_color=p["text_muted"],
            font=theme.font(12),
        )
        self.entry_ip.pack(side="left", fill="x", expand=True, padx=(0, 10))
        widgets.ToolTip(
            self.entry_ip,
            "Lascia vuoto per scoprire automaticamente il server nella LAN; "
            "l'impronta del server verrà verificata prima di connettersi.",
        )

        self.btn_connect = widgets.ActionButton(
            bar, text="Connetti", width=130, height=38, command=self.connessione_automatica
        )
        self.btn_connect.pack(side="left", padx=(0, 8))
        self.btn_disconnect = widgets.ActionButton(
            bar, text="Disconnetti", variant="danger", width=130, height=38,
            command=self.disconnetti_manuale,
        )
        self.btn_disconnect.pack(side="left")

        chat_card = widgets.AppCard(self.root, padding=theme.PAD_SM)
        chat_card.pack(fill="both", expand=True, padx=theme.PAD_LG, pady=8)

        self.chat_area = ctk.CTkScrollableFrame(
            chat_card, fg_color=p["surface_alt"], corner_radius=theme.RADIUS_INPUT,
            border_width=1, border_color=p["border"],
        )
        self.chat_area.pack(fill="both", expand=True, padx=6, pady=6)

        input_bar = ctk.CTkFrame(self.root, fg_color=p["bg"], height=60)
        input_bar.pack(fill="x", padx=theme.PAD_LG, pady=(0, 6))
        input_bar.pack_propagate(False)
        self.entry_msg = ctk.CTkEntry(
            input_bar, placeholder_text="Scrivi un messaggio cifrato...",
            height=44, corner_radius=theme.RADIUS_INPUT,
            fg_color=p["surface"], border_color=p["border"],
            text_color=p["text"], placeholder_text_color=p["text_muted"],
            font=theme.font(13),
        )
        self.entry_msg.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.entry_msg.bind("<Return>", lambda _e: self.send_message())
        self.btn_send = widgets.ActionButton(
            input_bar, text="Invia  →", width=120, height=44,
            command=self.send_message,
        )
        self.btn_send.pack(side="right")

        footer = ctk.CTkFrame(self.root, fg_color=p["bg"], height=44)
        footer.pack(fill="x", padx=theme.PAD_LG, pady=(0, 12))
        footer.pack_propagate(False)
        self.lbl_fingerprint = ctk.CTkLabel(
            footer, text="", font=theme.font(10), text_color=p["text_muted"], anchor="w",
        )
        self.lbl_fingerprint.pack(side="left")
        widgets.ActionButton(
            footer, text="Esci dall'account", variant="ghost", height=32,
            command=self.esci_dall_account,
        ).pack(side="right", padx=(8, 0))
        widgets.ActionButton(
            footer, text="Chiudi", variant="secondary", height=32,
            command=self.on_closing,
        ).pack(side="right")

    def _toggle_theme(self) -> None:
        if self._closing:
            return
        mode = theme.toggle_appearance()
        self._theme_btn.configure(text="☾" if mode == "dark" else "☀")
        self.root.configure(fg_color=theme.get_palette()["bg"])
        widgets.Toast(
            self.root, "Tema aggiornato",
            "Il tema sarà applicato a tutte le finestre al prossimo avvio.",
            kind="info", duration_ms=2200,
        )

    def _ui(self, func, *args, **kwargs) -> None:
        if self._closing:
            return
        self._dispatcher.post(func, *args, **kwargs)

    def _append_bubble(
        self, text: str, side: str = "other", sender: str = "", timestamp: Optional[int] = None
    ) -> None:
        if self._closing:
            return
        widgets.ChatBubble(
            self.chat_area, text=text, side=side, sender=sender, timestamp=timestamp
        ).pack(
            anchor="e" if side == "own" else ("center" if side == "system" else "w"),
            fill="x" if side != "system" else None,
            padx=8, pady=(4, 8),
        )
        self.chat_area.update_idletasks()
        self.chat_area._parent_canvas.yview_moveto(1.0)

    def _set_connected(self, connected: bool, fingerprint: Optional[str] = None) -> None:
        if self._closing:
            return
        p = theme.get_palette()
        self.badge.set(
            "Connesso · cifrato" if connected else "Non connesso",
            p["success"] if connected else p["danger"],
        )
        self.btn_connect.configure(state="disabled" if connected else "normal")
        self.btn_disconnect.configure(state="normal" if connected else "disabled")
        self.btn_send.configure(state="normal" if connected else "disabled")
        self.entry_msg.configure(state="normal" if connected else "disabled")
        self.entry_ip.configure(state="disabled" if connected else "normal")
        if connected:
            self.entry_msg.focus_set()
        if fingerprint:
            self.lbl_fingerprint.configure(text=f"Identità server: {fingerprint}")

    def _confirm_fingerprint(self, full: str, short: str) -> bool:
        if self._closing:
            return False
        done = threading.Event()
        answer = {"ok": False}

        def prompt():
            if self._closing:
                done.set()
                return
            msg = (
                f"È la prima connessione a questo server.\n\n"
                f"Impronta di sicurezza (SHA-256):\n{full}\n\n"
                "Verifica questa impronta con l'amministratore prima di procedere.\n"
                "Confermi di fidarti di questo server?"
            )
            answer["ok"] = messagebox.askyesno("Verifica identità server", msg, parent=self.root)
            if answer["ok"] and not self._closing:
                self.pinned_fingerprint = full
                self.client.expected_fingerprint = full
                self._ui(self.lbl_fingerprint.configure, text=f"Identità server: {short}")
            done.set()

        self._ui(prompt)
        while not done.is_set() and not self._closing:
            done.wait(timeout=0.2)
        return answer["ok"] if not self._closing else False

    def connessione_automatica(self) -> None:
        if self._closing:
            return
        ip_manuale = self.entry_ip.get().strip() or None
        self._manual_disconnect = False
        self.btn_connect.configure(text="Connessione...", state="disabled")
        threading.Thread(
            target=self._connetti_thread, args=(ip_manuale,), daemon=True
        ).start()

    def _connetti_thread(self, ip_manuale: Optional[str]) -> None:
        try:
            ip = self.client.trova_e_connetti(ip_manuale)
        except Exception as exc:
            self._ui(self._connessione_fallita, str(exc))
            return
        if ip is None:
            self._ui(self._connessione_fallita, "Nessun server CommNode trovato nella rete.")
            return
        self._ui(self._connessione_riuscita, ip)

    def _connessione_fallita(self, errore: str) -> None:
        if self._closing:
            return
        self.btn_connect.configure(text="Connetti")
        self._set_connected(False)
        widgets.Toast(self.root, "Connessione non riuscita", errore, kind="error", duration_ms=5000)

    def _connessione_riuscita(self, ip: str) -> None:
        if self._closing:
            return
        self.btn_connect.configure(text="Connetti")
        self._set_connected(True, self.client.server_fingerprint)
        self._append_bubble(f"Connessione cifrata stabilita con {ip}", side="system")

    def _on_status(self, text: str) -> None:
        if text == "Non connesso":
            self._ui(self._set_connected, False)

    def disconnetti_manuale(self) -> None:
        self._manual_disconnect = True
        self.client.disconnect("Disconnesso dal server")
        self._set_connected(False)
        self._append_bubble("Disconnesso dal server", side="system")

    def _on_disconnect(self, reason: str) -> None:
        if self._manual_disconnect:
            self._manual_disconnect = False
            return
        self._ui(self._set_connected, False)
        self._ui(self._append_bubble, f"{reason}", side="system")

    def _on_message(self, envelope: Dict[str, Any]) -> None:
        msg_type = envelope.get("type")
        data = envelope.get("data", {})
        if msg_type == "chat":
            if data.get("sender") != self.username:
                self._ui(
                    self._append_bubble,
                    data.get("text", ""),
                    "other",
                    data.get("sender", "Sconosciuto"),
                    envelope.get("ts"),
                )
        elif msg_type == "presence":
            event = data.get("event")
            who = data.get("username", "Un utente")
            if event == "join":
                self._ui(self._append_bubble, f"{who} si è connesso alla chat", side="system")
            elif event == "leave":
                self._ui(self._append_bubble, f"{who} ha lasciato la chat", side="system")
        elif msg_type == "error":
            self._ui(self._append_bubble, f"Errore server: {data.get('message', '')}", side="system")

    def send_message(self) -> None:
        text = self.entry_msg.get().strip()
        if not text:
            return
        if self.client.send_chat(text):
            self._append_bubble(text, side="own", sender=self.username)
            self.entry_msg.delete(0, "end")
        else:
            widgets.Toast(self.root, "Invio fallito", "Connessione persa.", kind="error")

    def esci_dall_account(self) -> None:
        self.logout_richiesto = True
        self.on_closing()

    def on_closing(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._dispatcher.stop()
        try:
            self.client.disconnect()
        except Exception:
            pass
        self._cancel_all_after()
        try:
            if self.root.winfo_exists():
                self.root.quit()
                self.root.destroy()
        except Exception:
            pass

    def run(self) -> bool:
        try:
            self.root.mainloop()
        finally:
            self._cancel_all_after()
        return self.logout_richiesto