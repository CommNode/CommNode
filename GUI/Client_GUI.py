import os
import sys
import tkinter as tk
from tkinter import messagebox

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from Client.Client import Client
from GUI.Components.style import (
    FONT_TITLE,
    FONT_NORMAL,
    FONT_BOLD,
    FONT_FAMILY,
    COLOR_SUCCESS,
    COLOR_ERROR,
    COLOR_INFO
)
from GUI.Components.widgets import ChatScrolledText


class Client_GUI:
    def __init__(self):
        # 1. Inizializzazione dell'oggetto client
        self.client = Client()

        # 2. Creazione della finestra ed i widget
        self.window_client = tk.Tk()
        self.window_client.title("Client - CommNode")
        self.window_client.geometry("1000x800")
        self.window_client.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Frame principale
        main_frame = tk.Frame(self.window_client)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Frame informazioni connessione in alto
        conn_frame = tk.LabelFrame(main_frame, text="Informazioni Connessione", font=FONT_TITLE)
        conn_frame.pack(fill=tk.X, pady=5)

        # Indirizzo IP locale
        tk.Label(conn_frame, text="IP Locale:", font=FONT_NORMAL).pack(side=tk.LEFT, padx=5)
        self.ip_label = tk.Label(conn_frame, text="--", font=FONT_BOLD)
        self.ip_label.pack(side=tk.LEFT, padx=5)

        # Stato connessione
        self.status_label = tk.Label(conn_frame, text="Disconnesso", fg=COLOR_ERROR, font=FONT_BOLD)
        self.status_label.pack(side=tk.RIGHT, padx=10)

        # Bottoni
        btn_frame = tk.Frame(conn_frame)
        btn_frame.pack(side=tk.RIGHT, padx=10)

        self.btn_connect = tk.Button(
            btn_frame,
            text="Connettiti al server",
            command=self.connetti,
            bg=COLOR_SUCCESS,
            fg="white",
            font=FONT_BOLD
        )
        self.btn_connect.pack(side=tk.LEFT, padx=5)

        self.btn_disconnect = tk.Button(
            btn_frame,
            text="Disconnetti",
            command=self.disconnetti,
            bg="gray",
            fg="white",
            state="disabled",
            font=FONT_BOLD
        )
        self.btn_disconnect.pack(side=tk.LEFT, padx=5)

        # Area messaggi in centro (usa ChatScrolledText con tag preconfigurati)
        msg_label = tk.Label(main_frame, text="Chat & Messaggi dal server", font=FONT_NORMAL)
        msg_label.pack(anchor=tk.W, pady=5)

        self.msg_area = ChatScrolledText(main_frame, height=15)
        self.msg_area.pack(fill=tk.BOTH, expand=True, pady=5)

        # Frame invio messaggi in basso
        send_frame = tk.LabelFrame(main_frame, text="Invia messaggio", font=FONT_TITLE)
        send_frame.pack(fill=tk.X, pady=5)

        self.msg_entry = tk.Entry(send_frame, font=(FONT_FAMILY, 11))
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=5)
        self.msg_entry.bind("<Return>", self.invia_messaggio)

        self.btn_send = tk.Button(
            send_frame,
            text="Invia",
            command=self.invia_messaggio,
            bg=COLOR_INFO,
            fg="white",
            font=FONT_BOLD,
            width=10
        )
        self.btn_send.pack(side=tk.RIGHT, padx=5)

        self.connected = False

    def formatta_e_mostra_msg(self, raw_message):
        """Formatta visivamente i messaggi in ingresso distinguendo sistema e utenti."""
        clean_msg = raw_message.strip()
        if not clean_msg:
            return

        # Se il server chiude la connessione, aggiorna l'interfaccia
        if clean_msg == "Connessione chiusa dal server!":
            self.msg_area.append_message(f"[Sistema] {clean_msg}\n", "errore")
            if self.connected:
                self.disconnetti(da_server=True)
            return

        # Messaggio da un altro client (formato "IP:PORTA > testo")
        if " > " in clean_msg:
            mittente, corpo = clean_msg.split(" > ", 1)
            self.msg_area.append_message(f"[{mittente}]: ", "mittente")
            self.msg_area.append_message(f"{corpo}\n", "testo")
        else:
            # Messaggio informativo del server (es. Welcome, istruzioni)
            self.msg_area.append_message(f"[Server] {clean_msg}\n", "sistema")

    def connetti(self):
        """Gestisce la connessione al server."""
        try:
            self.client.initialize_client()
            self.connected = True
            self.status_label.config(text="Connesso", fg=COLOR_SUCCESS)
            self.btn_connect.config(state="disabled", bg="gray")
            self.btn_disconnect.config(state="normal", bg=COLOR_ERROR)
            self.ip_label.config(text=f"{self.client.ip_address}")

            self.msg_area.append_message("[Info] Connessione stabilita con il server.\n", "sistema")

            # Avvia l'ascolto passando il callback thread-safe alla GUI
            self.client.reception_message(
                lambda msg: self.window_client.after(0, lambda m=msg: self.formatta_e_mostra_msg(m))
            )
            self.msg_entry.focus()
        except Exception as e:
            self.status_label.config(text="Errore connessione", fg=COLOR_ERROR)
            messagebox.showerror("Errore", f"Impossibile connettersi al server:\n{e}")

    def disconnetti(self, da_server=False):
        """Disconnette dal server e ripristina i controlli."""
        if not self.connected and not da_server:
            return

        self.connected = False
        self.client.disconnect()
        self.status_label.config(text="Disconnesso", fg=COLOR_ERROR)
        self.btn_connect.config(state="normal", bg=COLOR_SUCCESS)
        self.btn_disconnect.config(state="disabled", bg="gray")
        self.ip_label.config(text="--")

        if not da_server:
            self.msg_area.append_message("[Info] Disconnessione dal server.\n", "sistema")

    def invia_messaggio(self, event=None):
        """Invia un messaggio al server."""
        if not self.connected:
            return

        message = self.msg_entry.get().strip()
        if not message:
            return

        if self.client.send_message(message):
            self.msg_area.append_message("Tu: ", "tu")
            self.msg_area.append_message(f"{message}\n", "testo")
            self.msg_entry.delete(0, tk.END)

            # Se l'utente digita 'exit', chiude pulitamente anche lato GUI
            if message.lower() == "exit":
                self.disconnetti()
        else:
            self.msg_area.append_message("[Errore] Impossibile inviare il messaggio.\n", "errore")

    def on_closing(self):
        """Chiamato quando la finestra viene chiusa."""
        self.connected = False
        self.client.disconnect()
        self.window_client.destroy()

    def avvia_grafica(self):
        self.window_client.mainloop()


if __name__ == "__main__":
    app = Client_GUI()
    app.avvia_grafica()