import sys
import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk, scrolledtext

# Aggiunge le directory del progetto al path di Python per consentire gli import
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from DB.connection import verifica_login, registra_utente, esiste_amministratore, ottieni_tutti_gli_utenti, elimina_utente, get_connection
from GUI.Client_GUI import Client_GUI
from GUI.Components.style import FONT_TITLE, FONT_NORMAL, FONT_BOLD, COLOR_SUCCESS, COLOR_ERROR, COLOR_INFO
from Server.Server import Server


class Server_GUI:
    def __init__(self):
        self.root = None
        self.server = None
        self.server_in_esecuzione = False

    def avvia_grafica(self):
        self.root = tk.Tk()
        self.root.title("CommNode - Pannello di Amministrazione Globale")
        self.root.geometry("850x680")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.chiudi_finestra)

        header_frame = tk.Frame(self.root, padx=20, pady=12, bg="#1565c0")
        header_frame.pack(fill=tk.X)

        tk.Label(
            header_frame, text="CommNode - Dashboard Amministratore",
            font=FONT_TITLE, fg="white", bg="#1565c0"
        ).pack(anchor=tk.W)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        tab_utenti = ttk.Frame(notebook)
        notebook.add(tab_utenti, text=" Gestione Utenti & Admin ")
        self.crea_tab_utenti(tab_utenti)

        tab_server = ttk.Frame(notebook)
        notebook.add(tab_server, text=" Controllo Server & Log ")
        self.crea_tab_server(tab_server)

        self.root.mainloop()

    def chiudi_finestra(self):
        if self.server:
            self.server.on_log = None
            self.server.on_client_update = None
            self.server.close_server()
            self.server = None
        self.root.destroy()

    # ------------------------------------------------------------------
    def crea_tab_utenti(self, parent):
        frame = tk.Frame(parent, padx=15, pady=15)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame, text="Elenco Utenti Registrati nel Database (Client e Amministratori):",
            font=FONT_BOLD
        ).pack(anchor=tk.W, pady=(0, 10))

        columns = ("Username", "Ruolo", "Stato Ban", "Ultimo Accesso")
        self.tree_utenti = ttk.Treeview(frame, columns=columns, show="headings", height=12)

        for col in columns:
            self.tree_utenti.heading(col, text=col)
            self.tree_utenti.column(col, width=160, anchor=tk.CENTER)

        self.tree_utenti.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        btn_frame = tk.Frame(frame)
        btn_frame.pack(fill=tk.X)

        tk.Button(
            btn_frame, text="Aggiorna Lista", command=self.carica_utenti,
            bg=COLOR_INFO, fg="white", font=FONT_BOLD
        ).pack(side=tk.LEFT, padx=5)
        tk.Button(
            btn_frame, text="Elimina Utente Selezionato", command=self.elimina_selezionato,
            bg=COLOR_ERROR, fg="white", font=FONT_BOLD
        ).pack(side=tk.RIGHT, padx=5)

        self.carica_utenti()

    def crea_tab_server(self, parent):
        frame = tk.Frame(parent, padx=15, pady=15)
        frame.pack(fill=tk.BOTH, expand=True)

        control_frame = tk.LabelFrame(
            frame, text=" Controllo Servizio Socket Server ",
            font=FONT_BOLD, padx=15, pady=10
        )
        control_frame.pack(fill=tk.X, pady=(0, 10))

        self.lbl_stato_server = tk.Label(
            control_frame, text="Stato Server: FERMO", font=FONT_BOLD, fg=COLOR_ERROR
        )
        self.lbl_stato_server.pack(side=tk.LEFT, padx=5)

        self.lbl_client = tk.Label(control_frame, text="Client connessi: 0", font=FONT_NORMAL)
        self.lbl_client.pack(side=tk.LEFT, padx=20)

        self.btn_toggle_server = tk.Button(
            control_frame, text="Avvia Server di Rete", command=self.toggle_server,
            bg=COLOR_SUCCESS, fg="white", font=FONT_BOLD
        )
        self.btn_toggle_server.pack(side=tk.RIGHT, padx=5)

        # Eventi in tempo reale del server
        tk.Label(frame, text="Eventi del server:", font=FONT_BOLD).pack(anchor=tk.W, pady=(0, 3))
        self.txt_eventi = scrolledtext.ScrolledText(
            frame, height=7, state='disabled', wrap=tk.WORD, font=("Consolas", 9)
        )
        self.txt_eventi.pack(fill=tk.X, pady=(0, 10))

        # Storico accessi dal database
        tk.Label(
            frame, text="Storico Tentativi di Accesso al Sistema:", font=FONT_BOLD
        ).pack(anchor=tk.W, pady=(0, 3))

        columns_log = ("ID Log", "ID Utente", "Indirizzo IP", "Data e Ora", "Esito")
        self.tree_log = ttk.Treeview(frame, columns=columns_log, show="headings", height=6)

        for col in columns_log:
            self.tree_log.heading(col, text=col)
            self.tree_log.column(col, width=130, anchor=tk.CENTER)

        self.tree_log.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        tk.Button(
            frame, text="Aggiorna Log", command=self.carica_log,
            bg=COLOR_INFO, fg="white", font=FONT_NORMAL
        ).pack(anchor=tk.E)

        self.carica_log()

    # ------------------------------------------------------------------
    def carica_utenti(self):
        for row in self.tree_utenti.get_children():
            self.tree_utenti.delete(row)

        for utente in ottieni_tutti_gli_utenti():
            username, ruolo, stato_ban, ultimo_accesso = utente
            stato_testo = "Bannato" if stato_ban == 1 else "Attivo"
            ultimo_accesso_str = ultimo_accesso if ultimo_accesso else "Mai"
            self.tree_utenti.insert(
                "", tk.END,
                values=(username, ruolo.upper(), stato_testo, ultimo_accesso_str)
            )

    def elimina_selezionato(self):
        selected = self.tree_utenti.selection()
        if not selected:
            messagebox.showwarning("Attenzione", "Seleziona un utente dalla lista.")
            return

        item = self.tree_utenti.item(selected)
        username = item['values'][0]
        ruolo = item['values'][1]

        if messagebox.askyesno(
            "Conferma Eliminazione",
            f"Vuoi davvero eliminare l'utente '{username}' ({ruolo})?"
        ):
            ris = elimina_utente(username)
            if ris["successo"]:
                messagebox.showinfo("Successo", ris["messaggio"])
                self.carica_utenti()
            else:
                messagebox.showerror("Errore di Sicurezza", ris["messaggio"])

    def carica_log(self):
        for row in self.tree_log.get_children():
            self.tree_log.delete(row)

        try:
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("PRAGMA table_info(log_accessi)")
                colonne = [r[1] for r in cursor.fetchall()]

                if not colonne:
                    print("Tabella log_accessi non trovata")
                    return

                def scegli(candidati):
                    for c in candidati:
                        if c in colonne:
                            return c
                    return None

                col_id = scegli(["id_log_accessi", "id_log", "id"]) or colonne[0]
                col_utente = scegli(["utente_id", "id_utente", "username", "utente"])
                col_ip = scegli(["indirizzo_ip", "ip", "ip_address"])
                col_data = scegli(["timestamp", "data_ora", "data_accesso", "data", "created_at", "orario"])
                col_esito = scegli(["esito", "successo", "stato"])

                def sel(col):
                    return col if col else "NULL"

                cursor.execute(
                    f"SELECT {sel(col_id)}, {sel(col_utente)}, {sel(col_ip)}, "
                    f"{sel(col_data)}, {sel(col_esito)} "
                    f"FROM log_accessi ORDER BY {col_id} DESC LIMIT 50"
                )

                for id_log, utente_id, ip, data_ora, esito in cursor.fetchall():
                    esito_testo = "Riuscito (1)" if esito == 1 else "Fallito (0)"
                    self.tree_log.insert(
                        "", tk.END,
                        values=(id_log, utente_id if utente_id else "Sconosciuto",
                                ip or "-", data_ora or "-", esito_testo)
                    )
        except Exception as e:
            print(f"Errore caricamento log: {e}")

    # ------------------------------------------------------------------
    # Callback del server (arrivano da altri thread -> si passa da root.after)
    def _ui(self, func, *args):
        try:
            self.root.after(0, func, *args)
        except (tk.TclError, RuntimeError):
            pass

    def _log_server(self, testo):
        self._ui(self._append_evento, testo)

    def _append_evento(self, testo):
        self.txt_eventi.config(state='normal')
        self.txt_eventi.insert(tk.END, testo + "\n")
        self.txt_eventi.see(tk.END)
        self.txt_eventi.config(state='disabled')

    def _aggiorna_client(self):
        self._ui(self._set_client_count)

    def _set_client_count(self):
        n = self.server.clients_count() if self.server else 0
        self.lbl_client.config(text=f"Client connessi: {n}")

    # ------------------------------------------------------------------
    def toggle_server(self):
        if not self.server_in_esecuzione:
            server = Server()
            server.on_log = self._log_server
            server.on_client_update = self._aggiorna_client

            try:
                server.initialize_server()
            except OSError as e:
                messagebox.showerror(
                    "Errore",
                    f"Impossibile avviare il server:\n{e}\n\n"
                    "Controlla che le porte TCP 5000 e UDP 5001 non siano gia' in uso."
                )
                return

            self.server = server
            threading.Thread(target=server.client_connection, daemon=True).start()

            self.server_in_esecuzione = True
            self.lbl_stato_server.config(text="Stato Server: IN ESECUZIONE", fg=COLOR_SUCCESS)
            self.btn_toggle_server.config(text="Arresta Server", bg=COLOR_ERROR)
        else:
            self.server.close_server()
            self.server = None
            self.server_in_esecuzione = False
            self.lbl_stato_server.config(text="Stato Server: FERMO", fg=COLOR_ERROR)
            self.btn_toggle_server.config(text="Avvia Server di Rete", bg=COLOR_SUCCESS)
            self.lbl_client.config(text="Client connessi: 0")


class CommNodeApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CommNode - Accesso e Autenticazione")
        self.root.geometry("420x380")
        self.root.resizable(False, False)

        self.ruolo_autenticato = None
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

        # Salva il ruolo e chiude la finestra di login: la schermata successiva
        # viene aperta in run(), dopo che questo mainloop e' terminato.
        self.ruolo_autenticato = ruolo.lower()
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

        if ruolo_scelto == "admin" and esiste_amministratore():
            messagebox.showerror(
                "Registrazione Negata",
                "Esiste già un Amministratore registrato nel sistema!\n"
                "Non è possibile registrare un altro account admin."
            )
            return

        registrato = registra_utente(username, password, ruolo=ruolo_scelto)

        if not registrato:
            messagebox.showerror("Errore", "Lo username scelto esiste già. Scegline un altro.")
            return

        messagebox.showinfo(
            "Registrazione Completata",
            f"Account '{username}' registrato con successo come {ruolo_scelto.upper()}!"
        )
        self.mostra_schermata_login()

    # ==========================================
    def run(self):
        self.root.mainloop()

        # Il login e' terminato: apre la schermata in base al ruolo
        if self.ruolo_autenticato == "admin":
            Server_GUI().avvia_grafica()
        elif self.ruolo_autenticato:
            root = tk.Tk()
            Client_GUI(root)
            root.mainloop()


if __name__ == "__main__":
    app = CommNodeApp()
    app.run()