import sys
import os
import tkinter as tk
from tkinter import messagebox

# Aggiunge le directory del progetto al path di Python per consentire gli import
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from DB.connection import (
    verifica_login, registra_utente, admin_registrabile, MAX_AMMINISTRATORI
)
from GUI.Components.style import (
    FONT_TITLE, FONT_NORMAL, FONT_BOLD, COLOR_SUCCESS, COLOR_INFO
)

# Carica configurazione da variabili d'ambiente con valori di default
# Questo permette di personalizzare la porta, l'host e altre impostazioni
# senza dover modificare il codice sorgente, utile per il deployment.
DB_PATH = os.getenv("COMMNODE_DB_PATH", None)
SERVER_TCP_PORT = int(os.getenv("COMMNODE_TCP_PORT", "5000"))
SERVER_DISCOVERY_PORT = int(os.getenv("COMMNODE_DISCOVERY_PORT", "5001"))
SERVER_BIND_IP = os.getenv("COMMNODE_BIND_IP", "0.0.0.0")


class CommNodeApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CommNode - Accesso e Autenticazione")
        self.root.geometry("420x380")
        self.root.resizable(False, False)

        self.ruolo_autenticato = None
        self.session_token = None
        self.username_autenticato = None

        # Widget creati nelle varie schermate: inizializzati qui per evitare
        # il warning "attributo definito fuori da __init__".
        self.entry_login_user = None
        self.entry_login_pass = None
        self.entry_reg_user = None
        self.entry_reg_pass = None
        self.ruolo_var = None

        self.mostra_schermata_iniziale()

    def pulisci_finestra(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    # ==========================================
    # 1. SCHERMATA INIZIALE
    # ==========================================
    def mostra_schermata_iniziale(self):
        self.pulisci_finestra()

        main_frame = tk.Frame(self.root, padx=30, pady=30)
        main_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            main_frame, text="CommNode", font=("Arial", 18, "bold"), fg=COLOR_INFO
        ).pack(pady=(10, 5))
        tk.Label(
            main_frame, text="Sistema di Comunicazione Protetto",
            font=FONT_NORMAL, fg="#666666"
        ).pack(pady=(0, 30))

        tk.Button(
            main_frame, text="Accedi al Sistema", command=self.mostra_schermata_login,
            bg=COLOR_SUCCESS, fg="white", font=FONT_BOLD, height=2, width=25
        ).pack(pady=10)

        tk.Button(
            main_frame, text="Registra Nuovo Account", command=self.mostra_schermata_registrazione,
            bg=COLOR_INFO, fg="white", font=FONT_BOLD, height=2, width=25
        ).pack(pady=10)

    # ==========================================
    # 2. LOGIN
    # ==========================================
    def mostra_schermata_login(self):
        self.pulisci_finestra()

        main_frame = tk.Frame(self.root, padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            main_frame, text="Accesso Utente", font=FONT_TITLE, fg=COLOR_SUCCESS
        ).pack(pady=(0, 15))

        tk.Label(main_frame, text="Username:", font=FONT_BOLD).pack(anchor=tk.W)
        self.entry_login_user = tk.Entry(main_frame, font=FONT_NORMAL, width=30)
        self.entry_login_user.pack(fill=tk.X, pady=(2, 10))
        self.entry_login_user.focus()

        tk.Label(main_frame, text="Password:", font=FONT_BOLD).pack(anchor=tk.W)
        self.entry_login_pass = tk.Entry(main_frame, font=FONT_NORMAL, width=30, show="*")
        self.entry_login_pass.pack(fill=tk.X, pady=(2, 20))
        self.entry_login_pass.bind("<Return>", lambda e: self.esegui_login())

        tk.Button(
            main_frame, text="Login", command=self.esegui_login,
            bg=COLOR_SUCCESS, fg="white", font=FONT_BOLD, height=2
        ).pack(fill=tk.X, pady=5)

        tk.Button(
            main_frame, text="Indietro", command=self.mostra_schermata_iniziale,
            bg="#666666", fg="white", font=FONT_NORMAL
        ).pack(fill=tk.X, pady=5)

    def esegui_login(self):
        username = self.entry_login_user.get().strip()
        password = self.entry_login_pass.get().strip()

        if not username or not password:
            messagebox.showwarning("Campi Vuoti", "Compila tutti i campi per procedere.")
            return

        risultato = verifica_login(username, password)

        if not risultato["successo"]:
            messagebox.showerror("Errore di Accesso", risultato["messaggio"])
            self.entry_login_pass.delete(0, tk.END)
            return

        ruolo = risultato["ruolo"]
        messagebox.showinfo("Successo", f"Benvenuto, {username}!\nRuolo rilevato: {ruolo.upper()}")

        # Salva il ruolo e il token di sessione, poi chiude la finestra di login.
        self.ruolo_autenticato = ruolo.lower()
        self.session_token = risultato["token"]
        self.username_autenticato = risultato["username"]
        self.root.destroy()

    # ==========================================
    # 3. REGISTRAZIONE
    # ==========================================
    def mostra_schermata_registrazione(self):
        self.pulisci_finestra()

        main_frame = tk.Frame(self.root, padx=20, pady=15)
        main_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            main_frame, text="Registrazione Nuovo Account", font=FONT_TITLE, fg=COLOR_INFO
        ).pack(pady=(0, 10))

        tk.Label(main_frame, text="Username:", font=FONT_BOLD).pack(anchor=tk.W)
        self.entry_reg_user = tk.Entry(main_frame, font=FONT_NORMAL, width=30)
        self.entry_reg_user.pack(fill=tk.X, pady=(2, 8))
        self.entry_reg_user.focus()

        tk.Label(main_frame, text="Password:", font=FONT_BOLD).pack(anchor=tk.W)
        self.entry_reg_pass = tk.Entry(main_frame, font=FONT_NORMAL, width=30, show="*")
        self.entry_reg_pass.pack(fill=tk.X, pady=(2, 8))

        tk.Label(main_frame, text="Seleziona Ruolo:", font=FONT_BOLD).pack(anchor=tk.W, pady=(5, 2))

        self.ruolo_var = tk.StringVar(value="client")

        frame_radio = tk.Frame(main_frame)
        frame_radio.pack(anchor=tk.W, pady=2)

        tk.Radiobutton(
            frame_radio, text="Client Standard", variable=self.ruolo_var,
            value="client", font=FONT_NORMAL
        ).pack(side=tk.LEFT, padx=10)
        tk.Radiobutton(
            frame_radio, text="Amministratore", variable=self.ruolo_var,
            value="admin", font=FONT_NORMAL
        ).pack(side=tk.LEFT, padx=10)

        tk.Button(
            main_frame, text="Registrati", command=self.esegui_registrazione,
            bg=COLOR_INFO, fg="white", font=FONT_BOLD, height=2
        ).pack(fill=tk.X, pady=(15, 5))

        tk.Button(
            main_frame, text="Indietro", command=self.mostra_schermata_iniziale,
            bg="#666666", fg="white", font=FONT_NORMAL
        ).pack(fill=tk.X, pady=2)

    def esegui_registrazione(self):
        username = self.entry_reg_user.get().strip()
        password = self.entry_reg_pass.get().strip()
        ruolo_scelto = self.ruolo_var.get()

        if not username or not password:
            messagebox.showwarning("Campi Vuoti", "Inserisci username e password validi.")
            return

        if ruolo_scelto == "admin" and not admin_registrabile():
            messagebox.showerror(
                "Registrazione Negata",
                f"Sono già registrati {MAX_AMMINISTRATORI} Amministratori nel sistema!\n"
                "Un amministratore deve prima eliminarne uno dalla gestione utenti."
            )
            return

        registrato = registra_utente(username, password, ruolo=ruolo_scelto)

        if not registrato["successo"]:
            messagebox.showerror("Registrazione Negata", registrato["messaggio"])
            return

        messagebox.showinfo(
            "Registrazione Completata",
            f"Account '{username}' registrato con successo come {ruolo_scelto.upper()}!"
        )
        self.mostra_schermata_login()

    # ==========================================
    # 4. SCHERMATE POST-LOGIN
    # ==========================================
    def show_admin_dashboard(self) -> bool:
        from GUI.Server_GUI import Server_GUI
        return Server_GUI().avvia_grafica()

    def show_client_gui(self) -> bool:
        from GUI.Client_GUI import Client_GUI
        root = tk.Tk()
        gui = Client_GUI(root)
        root.mainloop()
        return gui.logout_richiesto

    def run(self) -> bool:
        """Mostra il login e, dopo l'accesso, la schermata del ruolo.

        Returns:
            True se l'utente e' uscito dall'account e va riproposta la
            schermata di accesso, False se ha chiuso l'applicazione.
        """
        self.root.mainloop()

        # Il login e' terminato: apre la schermata in base al ruolo
        if self.ruolo_autenticato == "admin":
            return self.show_admin_dashboard()
        if self.ruolo_autenticato:
            return self.show_client_gui()
        return False


if __name__ == "__main__":
    # Dopo ogni "Esci dall'account" riparte la schermata di accesso
    while CommNodeApp().run():
        pass