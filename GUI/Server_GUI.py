import sys
import os
import sqlite3
import threading
import tkinter as tk
from tkinter import messagebox, ttk, scrolledtext

# Aggiunge la radice del progetto al path di Python per consentire gli import
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from DB.connection import ottieni_tutti_gli_utenti, elimina_utente, get_connection
from GUI.Components.style import FONT_TITLE, FONT_NORMAL, FONT_BOLD, COLOR_SUCCESS, COLOR_ERROR, COLOR_INFO
from Server.Server import Server


class Server_GUI:
    def __init__(self):
        self.root = None
        self.server = None
        self.server_in_esecuzione = False
        self.logout_richiesto = False
        self.tree_utenti = None
        self.tree_log = None
        self.txt_eventi = None
        self.lbl_stato_server = None
        self.lbl_client = None
        self.btn_toggle_server = None

    def avvia_grafica(self) -> bool:
        """Mostra la dashboard e resta in esecuzione fino alla chiusura.

        Returns:
            True se l'utente ha scelto di uscire dall'account (si deve tornare
            alla schermata di accesso), False se ha chiuso la finestra.
        """
        self.root = tk.Tk()
        self.root.title("CommNode - Pannello di Amministrazione Globale")
        self.root.geometry("850x680")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.chiudi_finestra)

        header_frame = tk.Frame(self.root, padx=20, pady=12, bg="#1565c0")
        header_frame.pack(fill=tk.X)

        lbl_title = tk.Label(header_frame, text="CommNode - Dashboard Amministratore", font=FONT_TITLE, fg="white", bg="#1565c0")
        lbl_title.pack(side=tk.LEFT)

        tk.Button(
            header_frame, text="Esci dall'account", command=self.esci_dall_account,
            bg="white", fg="#1565c0", font=FONT_BOLD, relief=tk.FLAT, cursor="hand2", padx=10
        ).pack(side=tk.RIGHT)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        tab_utenti = ttk.Frame(notebook)
        notebook.add(tab_utenti, text=" Gestione Utenti & Admin ")
        self.crea_tab_utenti(tab_utenti)

        tab_server = ttk.Frame(notebook)
        notebook.add(tab_server, text=" Controllo Server & Log ")
        self.crea_tab_server(tab_server)

        self.root.mainloop()
        return self.logout_richiesto

    def chiudi_finestra(self):
        if self.server:
            self.server.on_log = None
            self.server.on_client_update = None
            self.server.close_server()
            self.server = None
        self.root.destroy()

    def esci_dall_account(self):
        """Esce dall'account e riporta alla schermata di accesso."""
        messaggio = "Vuoi uscire dall'account e tornare alla schermata di accesso?"
        if self.server_in_esecuzione:
            messaggio += "\n\nIl server di rete in esecuzione verrà arrestato."
        if not messagebox.askyesno("Esci dall'account", messaggio):
            return
        self.logout_richiesto = True
        self.chiudi_finestra()

    # ------------------------------------------------------------------
    def crea_tab_utenti(self, parent):
        frame = tk.Frame(parent, padx=15, pady=15)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(frame, text="Elenco Utenti Registrati nel Database (Client e Amministratori):", font=FONT_BOLD).pack(anchor=tk.W, pady=(0, 10))

        columns = ("Username", "Ruolo", "Stato Ban", "Ultimo Accesso")
        self.tree_utenti = ttk.Treeview(frame, columns=columns, show="headings", height=12)

        for col in columns:
            self.tree_utenti.heading(col, text=col)
            self.tree_utenti.column(col, width=160, anchor=tk.CENTER)

        self.tree_utenti.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        btn_frame = tk.Frame(frame)
        btn_frame.pack(fill=tk.X)

        tk.Button(btn_frame, text="Aggiorna Lista", command=self.carica_utenti, bg=COLOR_INFO, fg="white", font=FONT_BOLD).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="Elimina Utente Selezionato", command=self.elimina_selezionato, bg=COLOR_ERROR, fg="white", font=FONT_BOLD).pack(side=tk.RIGHT, padx=5)

        self.carica_utenti()

    def crea_tab_server(self, parent):
        frame = tk.Frame(parent, padx=15, pady=15)
        frame.pack(fill=tk.BOTH, expand=True)

        control_frame = tk.LabelFrame(frame, text=" Controllo Servizio Socket Server ", font=FONT_BOLD, padx=15, pady=10)
        control_frame.pack(fill=tk.X, pady=(0, 10))

        self.lbl_stato_server = tk.Label(control_frame, text="Stato Server: FERMO", font=FONT_BOLD, fg=COLOR_ERROR)
        self.lbl_stato_server.pack(side=tk.LEFT, padx=5)

        self.lbl_client = tk.Label(control_frame, text="Client connessi: 0", font=FONT_NORMAL)
        self.lbl_client.pack(side=tk.LEFT, padx=20)

        self.btn_toggle_server = tk.Button(control_frame, text="Avvia Server di Rete", command=self.toggle_server, bg=COLOR_SUCCESS, fg="white", font=FONT_BOLD)
        self.btn_toggle_server.pack(side=tk.RIGHT, padx=5)

        # Eventi in tempo reale del server
        tk.Label(frame, text="Eventi del server:", font=FONT_BOLD).pack(anchor=tk.W, pady=(0, 3))
        self.txt_eventi = scrolledtext.ScrolledText(frame, height=7, state='disabled', wrap=tk.WORD, font=("Consolas", 9))
        self.txt_eventi.pack(fill=tk.X, pady=(0, 10))

        # Storico accessi dal database
        tk.Label(frame, text="Storico Tentativi di Accesso al Sistema:", font=FONT_BOLD).pack(anchor=tk.W, pady=(0, 3))

        columns_log = ("ID Log", "ID Utente", "Indirizzo IP", "Data e Ora", "Esito")
        self.tree_log = ttk.Treeview(frame, columns=columns_log, show="headings", height=6)

        for col in columns_log:
            self.tree_log.heading(col, text=col)
            self.tree_log.column(col, width=130, anchor=tk.CENTER)

        self.tree_log.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        tk.Button(frame, text="Aggiorna Log", command=self.carica_log, bg=COLOR_INFO, fg="white", font=FONT_NORMAL).pack(anchor=tk.E)

        self.carica_log()

    # ------------------------------------------------------------------
    def carica_utenti(self):
        for row in self.tree_utenti.get_children():
            self.tree_utenti.delete(row)

        for utente in ottieni_tutti_gli_utenti():
            username, ruolo, stato_ban, ultimo_accesso = utente
            stato_testo = "Bannato" if stato_ban == 1 else "Attivo"
            ultimo_accesso_str = ultimo_accesso if ultimo_accesso else "Mai"
            self.tree_utenti.insert("", tk.END, values=(username, ruolo.upper(), stato_testo, ultimo_accesso_str))

    def elimina_selezionato(self):
        selected = self.tree_utenti.selection()
        if not selected:
            messagebox.showwarning("Attenzione", "Seleziona un utente dalla lista.")
            return

        item = self.tree_utenti.item(selected)
        username = item['values'][0]
        ruolo = item['values'][1]

        if messagebox.askyesno("Conferma Eliminazione", f"Vuoi davvero eliminare l'utente '{username}' ({ruolo})?"):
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
                try:
                    cursor.execute("SELECT id_log_accessi, utente_id, indirizzo_ip, timestamp, esito FROM log_accessi ORDER BY id_log_accessi DESC LIMIT 50")
                except sqlite3.OperationalError:
                    cursor.execute("SELECT id_log_accessi, utente_id, indirizzo_ip, data_ora, esito FROM log_accessi ORDER BY id_log_accessi DESC LIMIT 50")

                for log in cursor.fetchall():
                    id_log, utente_id, ip, data_ora, esito = log
                    esito_testo = "Riuscito (1)" if esito == 1 else "Fallito (0)"
                    utente_str = utente_id if utente_id else "Sconosciuto"
                    self.tree_log.insert("", tk.END, values=(id_log, utente_str, ip, data_ora, esito_testo))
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