"""CustomTkinter administrator dashboard for CommNode 1.0.0."""

from __future__ import annotations

import threading
from tkinter import messagebox
from typing import Any, Dict, Optional

import customtkinter as ctk

from Client.Get_IP_Address import get_local_ip
from Core import config
from Core.session import ServerIdentity, SessionManager
from DB import connection as db
from GUI.Components import theme, widgets
from Server.Server import Server


class Server_GUI:
    def __init__(self, session: Dict[str, Any]) -> None:
        self.session = session
        self.username = str(session["username"])
        self.ip_client = str(session.get("ip_client") or get_local_ip())
        self.logout_richiesto = False
        self.server: Optional[Server] = None
        self.server_in_esecuzione = False
        self._closing = False

        self.identity = ServerIdentity.load_or_create()
        self.manager = SessionManager(self.identity)
        db.set_session_manager(self.manager)

        self.root = ctk.CTk()
        theme.register_root(self.root)
        self.root.title(f"{theme.APP_NAME} {theme.APP_VERSION} — Dashboard Amministratore")
        self.root.geometry("1100x760")
        self.root.minsize(940, 640)
        self.root.protocol("WM_DELETE_WINDOW", self.chiudi_finestra)
        self._center_window()

        self._dispatcher = widgets.UIDispatcher(self.root)
        self._build_ui()
        self.carica_utenti()
        self.carica_log()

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
        w, h = 1100, 760
        x = max(0, (self.root.winfo_screenwidth() - w) // 2)
        y = max(0, (self.root.winfo_screenheight() - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self) -> None:
        p = theme.get_palette()
        self.root.configure(fg_color=p["bg"])

        header = ctk.CTkFrame(self.root, fg_color=p["surface"], corner_radius=0, height=66)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(
            header, text="◈  CommNode Dashboard", font=theme.font(19, "bold"),
            text_color=p["primary"], anchor="w",
        ).pack(side="left", padx=(theme.PAD_LG, 18))
        ctk.CTkLabel(
            header, text=f"● {self.username}  ·  ADMIN", font=theme.font(12, "bold"),
            text_color=p["text"],
        ).pack(side="left")
        self.badge_server = widgets.StatusBadge(header, "Server fermo")
        self.badge_server.pack(side="right", padx=(10, 12))
        widgets.ActionButton(
            header, text="Esci dall'account", variant="secondary", height=32,
            command=self.esci_dall_account,
        ).pack(side="right", padx=(0, 8))
        self._theme_btn = widgets.ActionButton(
            header, text="☾" if theme.current_mode() == "dark" else "☀",
            variant="secondary", width=44, height=32, command=self._toggle_theme,
        )
        self._theme_btn.pack(side="right", padx=(0, 8))

        kpis = ctk.CTkFrame(self.root, fg_color=p["bg"])
        kpis.pack(fill="x", padx=theme.PAD_LG, pady=(14, 8))
        self.lbl_kpi_utenti = self._kpi_card(kpis, "Utenti registrati", "0")
        self.lbl_kpi_admin = self._kpi_card(
            kpis, "Amministratori", f"0 / {config.MAX_AMMINISTRATORI}"
        )
        self.lbl_kpi_client = self._kpi_card(kpis, "Client connessi", "0")

        self.tabs = ctk.CTkTabview(
            self.root, fg_color=p["surface"], segmented_button_fg_color=p["surface_alt"],
            segmented_button_selected_color=p["primary"],
            segmented_button_selected_hover_color=p["primary_hover"],
            segmented_button_unselected_color=p["surface_alt"],
            segmented_button_unselected_hover_color=p["surface_hover"],
            text_color=p["text"], corner_radius=theme.RADIUS_CARD,
        )
        self.tabs.pack(fill="both", expand=True, padx=theme.PAD_LG, pady=(0, theme.PAD_LG))
        for name in (" Gestione Utenti ", " Server & Eventi ", " Accessi & Audit "):
            self.tabs.add(name)
        self._build_tab_utenti(self.tabs.tab(" Gestione Utenti "))
        self._build_tab_server(self.tabs.tab(" Server & Eventi "))
        self._build_tab_log(self.tabs.tab(" Accessi & Audit "))

    def _kpi_card(self, parent, title: str, value: str) -> ctk.CTkLabel:
        p = theme.get_palette()
        card = widgets.AppCard(parent, padding=theme.PAD_MD)
        card.pack(side="left", fill="x", expand=True, padx=(0, 12))
        ctk.CTkLabel(
            card, text=title, font=theme.font(11),
            text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", padx=14, pady=(10, 0))
        lbl = ctk.CTkLabel(
            card, text=value, font=theme.font(24, "bold"),
            text_color=p["primary"], anchor="w",
        )
        lbl.pack(anchor="w", padx=14, pady=(2, 10))
        return lbl

    def _build_tab_utenti(self, parent) -> None:
        p = theme.get_palette()
        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(14, 8))
        self.search_var = ctk.StringVar()
        self.entry_search = ctk.CTkEntry(
            bar, textvariable=self.search_var, placeholder_text="Cerca username...",
            height=36, width=240, corner_radius=theme.RADIUS_INPUT,
            fg_color=p["surface_alt"], border_color=p["border"], font=theme.font(12),
        )
        self.entry_search.pack(side="left")
        self.entry_search.bind("<KeyRelease>", lambda _e: self.carica_utenti())
        widgets.ActionButton(
            bar, text="Aggiorna", variant="secondary", height=36,
            command=self.carica_utenti,
        ).pack(side="right")

        header = ctk.CTkFrame(parent, fg_color=p["surface_alt"], corner_radius=8, height=34)
        header.pack(fill="x", padx=14, pady=(0, 4))
        header.pack_propagate(False)
        for text, width in (("Username", 220), ("Ruolo", 110), ("Stato", 110), ("Ultimo accesso", 180), ("Azioni", 220)):
            ctk.CTkLabel(
                header, text=text, font=theme.font(11, "bold"),
                text_color=p["text_muted"], anchor="w", width=width,
            ).pack(side="left", padx=8)

        self.lista_utenti = ctk.CTkScrollableFrame(
            parent, fg_color="transparent", corner_radius=8,
        )
        self.lista_utenti.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def _build_tab_server(self, parent) -> None:
        p = theme.get_palette()
        control = widgets.AppCard(parent, padding=theme.PAD_MD)
        control.pack(fill="x", padx=14, pady=14)

        ctk.CTkLabel(
            control, text="Controllo Servizio Cifrato", font=theme.font(15, "bold"),
            text_color=p["text"], anchor="w",
        ).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(
            control,
            text=f"TCP {config.get_tcp_port()}  ·  UDP discovery {config.get_discovery_port()}  ·  "
                 f"Impronta: {self.identity.short_fingerprint}",
            font=theme.font(11, mono=True), text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", pady=(0, 12))

        self.btn_toggle_server = widgets.ActionButton(
            control, text="Avvia Server", variant="success", width=180, height=40,
            command=self.toggle_server,
        )
        self.btn_toggle_server.pack(side="left")
        self.lbl_server_info = ctk.CTkLabel(
            control, text="Il server non è in ascolto", font=theme.font(11),
            text_color=p["text_muted"], anchor="w",
        )
        self.lbl_server_info.pack(side="left", padx=16)

        ctk.CTkLabel(
            parent, text="Eventi in tempo reale", font=theme.font(12, "bold"),
            text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", padx=14, pady=(0, 6))
        self.txt_eventi = ctk.CTkTextbox(
            parent, height=200, font=theme.font(11, mono=True),
            fg_color=p["surface_alt"], border_color=p["border"], border_width=1,
            text_color=p["text"], corner_radius=theme.RADIUS_INPUT,
        )
        self.txt_eventi.pack(fill="x", padx=14, pady=(0, 12))
        self.txt_eventi.configure(state="disabled")

        ctk.CTkLabel(
            parent, text="Client connessi", font=theme.font(12, "bold"),
            text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", padx=14, pady=(0, 6))
        self.lista_client = ctk.CTkScrollableFrame(
            parent, height=130, fg_color=p["surface_alt"], corner_radius=theme.RADIUS_INPUT
        )
        self.lista_client.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def _build_tab_log(self, parent) -> None:
        p = theme.get_palette()
        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            bar, text="Tentativi di accesso (ultimi 50)", font=theme.font(13, "bold"),
            text_color=p["text"], anchor="w",
        ).pack(side="left")
        widgets.ActionButton(
            bar, text="Aggiorna", variant="secondary", height=34,
            command=self.carica_log,
        ).pack(side="right")
        self.lista_log = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        self.lista_log.pack(fill="both", expand=True, padx=14, pady=(0, 14))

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

    def carica_utenti(self) -> None:
        if self._closing:
            return
        for child in self.lista_utenti.winfo_children():
            child.destroy()
        p = theme.get_palette()
        filtro = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        utenti = db.ottieni_tutti_gli_utenti()
        self.lbl_kpi_utenti.configure(text=str(len(utenti)))
        self.lbl_kpi_admin.configure(text=f"{db.conta_amministratori()} / {config.MAX_AMMINISTRATORI}")

        for username, ruolo, stato_ban, ultimo_accesso in utenti:
            if filtro and filtro not in username.lower():
                continue
            row = ctk.CTkFrame(
                self.lista_utenti, fg_color=p["surface_alt"], corner_radius=8, height=48
            )
            row.pack(fill="x", pady=3)
            row.pack_propagate(False)
            ctk.CTkLabel(row, text=username, font=theme.font(12, "bold"),
                         text_color=p["text"], width=220, anchor="w").pack(side="left", padx=8)
            ctk.CTkLabel(row, text=ruolo.upper(), font=theme.font(11, "bold"),
                         text_color=p["primary"] if ruolo == "admin" else p["text_muted"],
                         width=110, anchor="w").pack(side="left", padx=8)
            ctk.CTkLabel(row, text="Bannato" if stato_ban else "Attivo",
                         font=theme.font(11, "bold"),
                         text_color=p["danger"] if stato_ban else p["success"],
                         width=110, anchor="w").pack(side="left", padx=8)
            ctk.CTkLabel(row, text=ultimo_accesso or "Mai", font=theme.font(11),
                         text_color=p["text_muted"], width=180, anchor="w").pack(side="left", padx=8)
            azioni = ctk.CTkFrame(row, fg_color="transparent")
            azioni.pack(side="left", padx=8)
            widgets.ActionButton(
                azioni, text="Sbanna" if stato_ban else "Ban",
                variant="secondary", height=28, width=72, font_size=10,
                command=lambda u=username, s=stato_ban: self.toggle_ban(u, s),
            ).pack(side="left", padx=(0, 6))
            widgets.ActionButton(
                azioni, text="Elimina", variant="danger", height=28, width=76, font_size=10,
                command=lambda u=username: self.elimina_utente(u),
            ).pack(side="left")

    def toggle_ban(self, username: str, stato_attuale: int) -> None:
        if self._closing:
            return
        nuovo = 0 if stato_attuale else 1
        if messagebox.askyesno(
            "Conferma", f"Vuoi {'sbannare' if nuovo == 0 else 'bannare'} l'utente '{username}'?"
        ):
            risultato = db.imposta_ban(username, nuovo, self.ip_client)
            kind = "success" if risultato["successo"] else "error"
            widgets.Toast(self.root, "Gestione utente", risultato["messaggio"], kind=kind)
            self.carica_utenti()
            self.carica_log()

    def elimina_utente(self, username: str) -> None:
        if self._closing:
            return
        if messagebox.askyesno("Conferma eliminazione", f"Eliminare definitivamente '{username}'?"):
            risultato = db.elimina_utente(username, self.ip_client)
            kind = "success" if risultato["successo"] else "error"
            widgets.Toast(self.root, "Gestione utente", risultato["messaggio"], kind=kind)
            self.carica_utenti()
            self.carica_log()

    def carica_log(self) -> None:
        if self._closing:
            return
        for child in self.lista_log.winfo_children():
            child.destroy()
        p = theme.get_palette()
        for log in db.ottieni_log_accessi(50):
            _id, _uid, username, ip, ts, esito, motivo = log
            row = ctk.CTkFrame(self.lista_log, fg_color=p["surface_alt"], corner_radius=8, height=36)
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)
            valori = (
                (ts or "", 160),
                (username or "Sconosciuto", 150),
                (ip or "", 150),
                ("Riuscito" if esito == 1 else "Fallito", 100),
                (motivo or "", 200),
            )
            for testo, width in valori:
                color = (
                    p["success"] if testo == "Riuscito" else
                    p["danger"] if testo == "Fallito" else p["text_muted"]
                )
                ctk.CTkLabel(
                    row, text=str(testo), font=theme.font(11),
                    text_color=color, width=width, anchor="w",
                ).pack(side="left", padx=8)

    def _ui(self, func, *args, **kwargs) -> None:
        if self._closing:
            return
        self._dispatcher.post(func, *args, **kwargs)

    def _log_server(self, testo: str) -> None:
        self._ui(self._append_evento, testo)

    def _append_evento(self, testo: str) -> None:
        if self._closing:
            return
        self.txt_eventi.configure(state="normal")
        self.txt_eventi.insert("end", testo + "\n")
        self.txt_eventi.see("end")
        self.txt_eventi.configure(state="disabled")

    def _client_update(self) -> None:
        self._ui(self._aggiorna_client)

    def _aggiorna_client(self) -> None:
        if self._closing:
            return
        n = self.server.clients_count() if self.server else 0
        self.lbl_kpi_client.configure(text=str(n))
        for child in self.lista_client.winfo_children():
            child.destroy()
        p = theme.get_palette()
        info = self.server.clients_info() if self.server else []
        if not info:
            ctk.CTkLabel(
                self.lista_client, text="Nessun client connesso",
                font=theme.font(11), text_color=p["text_muted"],
            ).pack(pady=16)
            return
        for client in info:
            ctk.CTkLabel(
                self.lista_client,
                text=f"● {client['username']}  ·  {client['ip']}:{client['port']}",
                font=theme.font(11), text_color=p["text"], anchor="w",
            ).pack(fill="x", padx=10, pady=4)

    def _run_accept_loop(self, server: Server) -> None:
        try:
            server.client_connection()
        finally:
            if not self._closing and self.server is server:
                self._ui(self._on_server_stopped_unexpectedly)

    def _on_server_stopped_unexpectedly(self) -> None:
        if self._closing or not self.server_in_esecuzione:
            return
        self.server = None
        self.server_in_esecuzione = False
        self.badge_server.set("Server fermo", theme.get_palette()["danger"])
        self.btn_toggle_server.configure(text="Avvia Server")
        self.btn_toggle_server.set_variant("success")
        self.lbl_server_info.configure(text="Il server non è in ascolto")
        self._aggiorna_client()

    def toggle_server(self) -> None:
        if self._closing:
            return
        if not self.server_in_esecuzione:
            server = Server(
                identity=self.identity, session_manager=self.manager,
                on_log=self._log_server, on_client_update=self._client_update,
            )
            try:
                server.initialize_server()
            except OSError as exc:
                widgets.Toast(
                    self.root, "Avvio fallito",
                    f"Porte TCP {config.get_tcp_port()} / UDP {config.get_discovery_port()} "
                    f"non disponibili: {exc}",
                    kind="error", duration_ms=5000,
                )
                return
            self.server = server
            self.server_in_esecuzione = True
            threading.Thread(target=self._run_accept_loop, args=(server,), daemon=True).start()
            p = theme.get_palette()
            self.badge_server.set("Server attivo", p["success"])
            self.btn_toggle_server.configure(text="Arresta Server")
            self.btn_toggle_server.set_variant("danger")
            self.lbl_server_info.configure(text=f"In ascolto su TCP {server.port}")
        else:
            if self.server:
                self.server.close_server()
                self.server = None
            self.server_in_esecuzione = False
            self.badge_server.set("Server fermo", theme.get_palette()["danger"])
            self.btn_toggle_server.configure(text="Avvia Server")
            self.btn_toggle_server.set_variant("success")
            self.lbl_server_info.configure(text="Il server non è in ascolto")
            self._aggiorna_client()

    def esci_dall_account(self) -> None:
        if self._closing:
            return
        messaggio = "Vuoi uscire dall'account e tornare alla schermata di accesso?"
        if self.server_in_esecuzione:
            messaggio += "\n\nIl server di rete in esecuzione verrà arrestato."
        if not messagebox.askyesno("Esci dall'account", messaggio, parent=self.root):
            return
        self.logout_richiesto = True
        self.chiudi_finestra()

    def chiudi_finestra(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._dispatcher.stop()
        if self.server:
            self.server.on_log = None
            self.server.on_client_update = None
            try:
                self.server.close_server()
            except Exception:
                pass
            self.server = None
        self.server_in_esecuzione = False
        self._cancel_all_after()
        try:
            if self.root.winfo_exists():
                self.root.quit()
                self.root.destroy()
        except Exception:
            pass

    def avvia_grafica(self) -> bool:
        try:
            self.root.mainloop()
        finally:
            self._cancel_all_after()
        return self.logout_richiesto