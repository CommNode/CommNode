import tkinter as tk
from tkinter import messagebox, ttk
import sys
import os

# Importa le funzioni dal database
from DB.connection import ottieni_tutti_gli_utenti, elimina_utente
from GUI.Components.style import FONT_TITLE, FONT_NORMAL, FONT_BOLD, COLOR_SUCCESS, COLOR_ERROR, COLOR_INFO

class Server_GUI:
    def __init__(self):
        self.root = None

    def avvia_grafica(self):
        self.root = tk.Tk()
        self.root.title("CommNode - Pannello di Amministrazione (Server)")
        self.root.geometry("700x500")
        self.root.resizable(False, False)

        # Intestazione
        header_frame = tk.Frame(self.root, padx=20, pady=15, bg="#1565c0")
        header_frame.pack(fill=tk.X)

        lbl_title = tk.Label(header_frame, text="Dashboard Server & Gestione Utenti", font=FONT_TITLE, fg="white", bg="#1565c0")
        lbl_title.pack(anchor=tk.W)

        # Contenitore Principale
        main_frame = tk.Frame(self.root, padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(main_frame, text="Elenco Utenti Registrati (Client e Amministratori):", font=FONT_BOLD).pack(anchor=tk.W, pady=(0, 10))

        # Tabella (Treeview) per mostrare gli utenti
        columns = ("Username", "Ruolo", "Stato Ban", "Ultimo Accesso")
        self.tree = ttk.Treeview(main_frame, columns=columns, show="headings", height=10)
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=150, anchor=tk.CENTER)

        self.tree.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        # Pulsanti di gestione
        btn_frame = tk.Frame(main_frame)
        btn_frame.pack(fill=tk.X)

        btn_aggiorna = tk.Button(btn_frame, text="Aggiorna Lista", command=self.carica_utenti, bg=COLOR_INFO, fg="white", font=FONT_BOLD)
        btn_aggiorna.pack(side=tk.LEFT, padx=5)

        btn_elimina = tk.Button(btn_frame, text="Elimina Utente Selezionato", command=self.elimina_selezionato, bg=COLOR_ERROR, fg="white", font=FONT_BOLD)
        btn_elimina.pack(side=tk.RIGHT, padx=5)

        # Carica i dati iniziali nella tabella
        self.carica_utenti()

        self.root.mainloop()

    def carica_utenti(self):
        """Pulisce la tabella e ricarica tutti gli utenti dal database."""
        for row in self.tree.get_children():
            self.tree.delete(row)

        utenti = ottieni_tutti_gli_utenti()
        for utente in utenti:
            username, ruolo, stato_ban, ultimo_accesso = utente
            stato_testo = "Bannato" if stato_ban == 1 else "Attivo"
            ultimo_accesso_str = ultimo_accesso if ultimo_accesso else "Mai"
            
            self.tree.insert("", tk.END, values=(username, ruolo.upper(), stato_testo, ultimo_accesso_str))

    def elimina_selezionato(self):
        """Gestisce l'eliminazione dell'utente selezionato nella tabella con conferma."""
        selected_item = self.tree.selection()
        if not selected_item:
            messagebox.showwarning("Selezione Mancante", "Seleziona un utente dalla lista prima di procedere.")
            return

        # Estrae lo username dalla riga selezionata
        item_data = self.tree.item(selected_item)
        username = item_data['values'][0]
        ruolo = item_data['values'][1]

        # Richiesta di conferma esplicita
        conferma = messagebox.askyesno(
            "Conferma Eliminazione", 
            f"Sei sicuro di voler eliminare definitivamente l'utente '{username}' ({ruolo})?\nQuesta operazione è irreversibile."
        )

        if conferma:
            risultato = elimina_utente(username)
            if risultato["successo"]:
                messagebox.showinfo("Successo", risultato["messaggio"])
                self.carica_utenti()  # Ricarica la tabella
            else:
                messagebox.showerror("Errore di Sicurezza", risultato["messaggio"])


if __name__ == "__main__":
    app = Server_GUI()
    app.avvia_grafica()