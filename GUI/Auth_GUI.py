"""CustomTkinter authentication window (login and registration) for 1.0.0."""

from __future__ import annotations

from typing import Dict, Optional

import customtkinter as ctk

from Client.Get_IP_Address import get_local_ip
from Core import config, crypto
from DB import connection as db
from GUI.Components import theme, widgets


class AuthApp:
    """Single entry window handling login, registration and session issuance."""

    def __init__(self) -> None:
        self.root = ctk.CTk()
        theme.register_root(self.root)
        self.root.title(f"{theme.APP_NAME} {theme.APP_VERSION} — Accesso")
        self.root.geometry("480x640")
        self.root.minsize(440, 600)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._safe_destroy)

        self.session: Optional[Dict[str, object]] = None
        self._ip_client = get_local_ip()
        self._content: Optional[ctk.CTkFrame] = None
        self._error_label: Optional[ctk.CTkLabel] = None
        self._current_screen: str = "iniziale"
        self._closing = False

        self._center_window()
        self._build_shell()
        self.mostra_schermata_iniziale()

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

    def _safe_destroy(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._cancel_all_after()
        try:
            self.root.destroy()
        except Exception:
            pass

    def _finish_login_close(self) -> None:
        if not self._closing:
            self._safe_destroy()

    def _resize_and_center(self, w: int, h: int) -> None:
        if self._closing:
            return
        try:
            if not self.root.winfo_exists():
                return
            self.root.update_idletasks()
            x = max(0, (self.root.winfo_screenwidth() - w) // 2)
            y = max(0, (self.root.winfo_screenheight() - h) // 2)
            self.root.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    def _center_window(self) -> None:
        self._resize_and_center(480, 640)

    def _build_shell(self) -> None:
        p = theme.get_palette()
        self.root.configure(fg_color=p["bg"])

        header = ctk.CTkFrame(self.root, fg_color=p["bg"], corner_radius=0, height=64)
        header.pack(fill="x", padx=theme.PAD_LG)
        header.pack_propagate(False)

        ctk.CTkLabel(
            header, text="◈  CommNode", font=theme.font(20, "bold"),
            text_color=p["primary"], anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            header, text=f"v{theme.APP_VERSION}", font=theme.font(11),
            text_color=p["text_muted"],
        ).pack(side="left", padx=(10, 0))

        self._theme_btn = widgets.ActionButton(
            header, text="☾ Scuro" if theme.current_mode() == "dark" else "☀ Chiaro",
            variant="secondary", height=32, width=104, font_size=11,
            command=self._toggle_theme,
        )
        self._theme_btn.pack(side="right")

        self._content = ctk.CTkFrame(self.root, fg_color=p["bg"], corner_radius=0)
        self._content.pack(fill="both", expand=True, padx=theme.PAD_LG, pady=(0, theme.PAD_MD))

        ctk.CTkLabel(
            self.root,
            text="Argon2id  ·  X25519  ·  AES-256-GCM  ·  JSON",
            font=theme.font(10),
            text_color=p["text_muted"],
        ).pack(pady=(0, 14))

    def _toggle_theme(self) -> None:
        if self._closing:
            return
        new_mode = theme.toggle_appearance()
        self._theme_btn.configure(text="☾ Scuro" if new_mode == "dark" else "☀ Chiaro")
        self.root.configure(fg_color=theme.get_palette()["bg"])
        method = getattr(self, f"mostra_schermata_{self._current_screen}", self.mostra_schermata_iniziale)
        method()

    def _clear_content(self) -> None:
        if self._content is None:
            return
        for child in self._content.winfo_children():
            child.destroy()

    def _add_error_label(self, parent) -> None:
        self._error_label = ctk.CTkLabel(
            parent, text="", font=theme.font(11, "bold"),
            text_color=theme.get_palette()["danger"], anchor="w", wraplength=360,
        )

    def _set_error(self, message: str) -> None:
        if self._error_label is not None and self._error_label.winfo_exists():
            self._error_label.configure(text=message)

    # --- Screen 1: Welcome -------------------------------------------------

    def mostra_schermata_iniziale(self) -> None:
        if self._closing:
            return
        self._current_screen = "iniziale"
        self._clear_content()
        self._resize_and_center(480, 640)
        p = theme.get_palette()

        card = widgets.AppCard(self._content, padding=theme.PAD_LG)
        card.pack(fill="both", expand=True, pady=12)

        ctk.CTkLabel(
            card, text="◈", font=theme.font(54), text_color=p["primary"],
        ).pack(pady=(56, 12))
        ctk.CTkLabel(
            card, text="Comunicazione protetta", font=theme.font(22, "bold"),
            text_color=p["text"],
        ).pack()
        ctk.CTkLabel(
            card,
            text="Accedi per chattare in rete locale o gestire\nil server e gli account dal pannello amministratore.",
            font=theme.font(12), text_color=p["text_muted"],
            justify="center",
        ).pack(pady=(10, 34))

        widgets.ActionButton(
            card, text="Accedi al Sistema", command=self.mostra_schermata_login,
            height=46,
        ).pack(fill="x", padx=32, pady=6)
        widgets.ActionButton(
            card, text="Registra Nuovo Account", variant="secondary",
            command=self.mostra_schermata_registrazione, height=46,
        ).pack(fill="x", padx=32, pady=6)

        ctk.CTkLabel(
            card, text="Canale cifrato · Sessioni firmate · Audit degli accessi",
            font=theme.font(10), text_color=p["text_muted"],
        ).pack(side="bottom", pady=(0, 22))

    # --- Screen 2: Login ---------------------------------------------------

    def mostra_schermata_login(self, prefill_username: str = "") -> None:
        if self._closing:
            return
        self._current_screen = "login"
        self._clear_content()
        self._resize_and_center(480, 640)
        p = theme.get_palette()

        card = widgets.AppCard(self._content)
        card.pack(fill="both", expand=True, pady=12)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=18)

        ctk.CTkLabel(
            inner, text="Accesso Utente", font=theme.font(22, "bold"),
            text_color=p["text"], anchor="w",
        ).pack(anchor="w", pady=(6, 4))
        ctk.CTkLabel(
            inner, text="Inserisci le credenziali per continuare",
            font=theme.font(12), text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", pady=(0, 24))

        self.login_user = widgets.LabeledEntry(inner, "Username", "Il tuo username")
        self.login_user.pack(fill="x", pady=(0, 14))
        if prefill_username:
            self.login_user.set(prefill_username)

        self.login_pass = widgets.LabeledEntry(
            inner, "Password", "Inserisci la password", secret=True
        )
        self.login_pass.pack(fill="x", pady=(0, 6))
        self.login_pass.entry.bind("<Return>", lambda _e: self.esegui_login())

        self._add_error_label(inner)
        self._error_label.pack(fill="x", pady=(8, 12))

        widgets.ActionButton(
            inner, text="Accedi", command=self.esegui_login, height=46,
        ).pack(fill="x", pady=(4, 10))
        widgets.ActionButton(
            inner, text="Indietro", variant="ghost",
            command=self.mostra_schermata_iniziale, height=38,
        ).pack(fill="x")
        self.login_user.focus()

    def esegui_login(self) -> None:
        if self._closing:
            return
        username = self.login_user.get()
        password = self.login_pass.get()
        if not username or not password:
            self._set_error("Compila tutti i campi per procedere.")
            return

        self._set_error("")
        risultato = db.verifica_login(username, password, self._ip_client)
        if not risultato["successo"]:
            self._set_error(risultato["messaggio"])
            self.login_pass.clear()
            self.login_pass.focus()
            return

        self.session = {
            "username": risultato["username"],
            "role": risultato["ruolo"],
            "token": risultato["token"],
            "expires_at": risultato["expires_at"],
            "utente_id": risultato["utente_id"],
            "ip_client": self._ip_client,
        }
        widgets.Toast(
            self.root, "Accesso riuscito",
            f"Benvenuto, {risultato['username']}!",
            kind="success", duration_ms=400,
        )
        self.root.after(450, self._finish_login_close)

    # --- Screen 3: Registration --------------------------------------------

    def mostra_schermata_registrazione(self) -> None:
        if self._closing:
            return
        self._current_screen = "registrazione"
        self._clear_content()
        self._resize_and_center(500, 760)
        p = theme.get_palette()

        card = widgets.AppCard(self._content)
        card.pack(fill="both", expand=True, pady=10)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=18)

        ctk.CTkLabel(
            inner, text="Nuovo Account", font=theme.font(22, "bold"),
            text_color=p["text"], anchor="w",
        ).pack(anchor="w", pady=(0, 2))
        ctk.CTkLabel(
            inner, text=f"Minimo {config.MIN_PASSWORD_LENGTH} caratteri, maiuscola, minuscola, cifra e simbolo",
            font=theme.font(11), text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w", pady=(0, 14))

        self.reg_user = widgets.LabeledEntry(inner, "Username", "3–32 caratteri alfanumerici")
        self.reg_user.pack(fill="x", pady=(0, 8))
        self.reg_pass = widgets.LabeledEntry(
            inner, "Password", "Scegli una password robusta", secret=True,
            on_change=self._update_strength,
        )
        self.reg_pass.pack(fill="x", pady=(0, 2))
        self.strength = widgets.StrengthMeter(inner)
        self.strength.pack(fill="x", pady=(0, 8))
        self.reg_confirm = widgets.LabeledEntry(
            inner, "Conferma Password", "Ripeti la password", secret=True
        )
        self.reg_confirm.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            inner, text="Ruolo", font=theme.font(12, "bold"),
            text_color=p["text_muted"], anchor="w",
        ).pack(anchor="w")
        self.ruolo_var = ctk.StringVar(value="client")
        ctk.CTkSegmentedButton(
            inner,
            values=["Client", "Amministratore"],
            variable=self.ruolo_var,
            command=lambda _v: self._aggiorna_posti_admin(),
            font=theme.font(12, "bold"),
            fg_color=p["surface_alt"],
            selected_color=p["primary"],
            selected_hover_color=p["primary_hover"],
            unselected_color=p["surface_alt"],
            text_color=p["text"],
            height=36,
        ).pack(fill="x", pady=(6, 4))
        self.lbl_posti_admin = ctk.CTkLabel(
            inner, text="", font=theme.font(10),
            text_color=p["text_muted"], anchor="w",
        )
        self.lbl_posti_admin.pack(anchor="w")
        self._aggiorna_posti_admin()

        self._add_error_label(inner)
        self._error_label.pack(fill="x", pady=(6, 8))

        widgets.ActionButton(
            inner, text="Registrati", command=self.esegui_registrazione, height=44,
        ).pack(fill="x", pady=(2, 8))
        widgets.ActionButton(
            inner, text="Indietro", variant="ghost",
            command=self.mostra_schermata_iniziale, height=36,
        ).pack(fill="x")
        self.reg_user.focus()

    def _aggiorna_posti_admin(self) -> None:
        liberi = config.MAX_AMMINISTRATORI - db.conta_amministratori()
        self.lbl_posti_admin.configure(
            text=f"Posti amministratore disponibili: {max(0, liberi)} / {config.MAX_AMMINISTRATORI}"
        )

    def _update_strength(self, value: str) -> None:
        self.strength.update(value)

    def esegui_registrazione(self) -> None:
        if self._closing:
            return
        username = self.reg_user.get()
        password = self.reg_pass.get()
        conferma = self.reg_confirm.get()
        ruolo = "admin" if self.ruolo_var.get() == "Amministratore" else "client"

        ok, msg = crypto.validate_username(username)
        if not ok:
            self._set_error(msg)
            return
        ok, msg = crypto.validate_password_strength(password)
        if not ok:
            self._set_error(msg)
            return
        if password != conferma:
            self._set_error("Le due password non coincidono.")
            return
        if ruolo == "admin" and not db.admin_registrabile():
            self._set_error(
                f"Limite di {config.MAX_AMMINISTRATORI} amministratori raggiunto."
            )
            return

        risultato = db.registra_utente(username, password, ruolo, self._ip_client)
        if not risultato["successo"]:
            self._set_error(risultato["messaggio"])
            return

        widgets.Toast(
            self.root, "Registrazione completata", risultato["messaggio"], kind="success"
        )
        self.mostra_schermata_login(prefill_username=username)

    def run(self) -> bool:
        """Show auth and then the role-specific window; True means logout."""
        try:
            self.root.mainloop()
        finally:
            self._cancel_all_after()

        if self.session is None:
            return False
        if self.session["role"] == "admin":
            from GUI.Server_GUI import Server_GUI

            return Server_GUI(self.session).avvia_grafica()
        from GUI.Client_GUI import Client_GUI

        return Client_GUI(self.session).run()


if __name__ == "__main__":
    db.init_db()
    theme.apply_appearance()
    AuthApp().run()