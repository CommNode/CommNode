import os
import sys
import threading
import socket

import tkinter as tk
from tkinter import scrolledtext, messagebox, font

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from Client.Client import Client


class Client_GUI:
    def __init__(self):
        """
        1. Inizializzazione dell'oggetto client
           come attributo della classe
        """
        self.client = Client()

        """
        2. Creazione della finestra ed i widget
           direttamente all'avvio dell'oggetto
        """
        self.window_client = tk.Tk()
        self.window_client.title("Client - CommNode")
        self.window_client.geometry("1000x800")
        self.window_client.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Frame principale
        main_frame = tk.Frame(self.window_client)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Frame informazioni connessione in alto
        conn_frame = tk.LabelFrame(main_frame, text="Informazioni Connessione", font=("Arial", 12))
        conn_frame.pack(fill=tk.X, pady=5)

        # Indirizzo IP locale
        tk.Label(conn_frame, text="IP Locale:").pack(side=tk.LEFT, padx=5)
        self.ip_label = tk.Label(conn_frame, text="..." , font=("Arial", 10))
        self.ip_label.pack(side=tk.LEFT, padx=5)

        # Stato connessione
        self.status_label = tk.Label(conn_frame, text="Disconnesso", font=("Arial", 10))
        self.status_label.pack(side=tk.RIGHT, padx=10)

        # Bottoni
        btn_frame = tk.Frame(conn_frame)
        btn_frame.pack(side=tk.RIGHT, padx=10)

        self.btn_connect = tk.Button(
            btn_frame,
            text="Connettiti al server",
            command=self.connetti,
            bg="green",
            fg="white",
            font=("Arial", 10, "bold")
        )
        self.btn_connect.pack(side=tk.LEFT, padx=5)

        self.btn_disconnect = tk.Button(
            btn_frame,
            text="Disconnetti",
            command=self.disconnetti,
            bg="red",
            fg="white",
            state="disabled",
            font=("Arial", 10, "bold")
        )
        self.btn_disconnect.pack(side=tk.LEFT, padx=5)

        # Area messaggi in centro
        msg_label = tk.Label(main_frame, text="Messaggi dal server", font=("Arial", 10))
        msg_label.pack(anchor=tk.W, pady=5)

        self.msg_area = scrolledtext.ScrolledText(main_frame, height=15, font=("Consolas", 9))
        self.msg_area.pack(fill=tk.BOTH, expand=True, pady=5)
        self.msg_area.config(state="disabled")

        # Frame invio messaggi in basso
        send_frame = tk.LabelFrame(main_frame, text="Invia messaggio", font=("Arial", 12))
        send_frame.pack(fill=tk.X, pady=5)

        self.msg_entry = tk.Entry(send_frame, font=("Arial", 10))
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=5)
        self.msg_entry.bind("<Return>", self.invia_messaggio)

        self.btn_send = tk.Button(
            send_frame,
            text="Invia",
            command=self.invia_messaggio,
            bg="blue",
            fg="white",
            font=("Arial", 10, "bold"),
            width=8
        )
        self.btn_send.pack(side=tk.RIGHT, padx=5)

        # Variabili interne
        self.reception_thread = None
        self.connected = False

    def log_msg(self, message):
        """Aggiunge un messaggio all'area messaggi in thread-safe."""
        self.msg_area.config(state="normal")
        self.msg_area.insert(tk.END, message + "\n")
        self.msg_area.see(tk.END)
        self.msg_area.config(state="disabled")

    def connetti(self):
        """Gestisci la connessione al server."""
        try:
            self.client.initialize_client()
            self.connected = True
            self.status_label.config(text="Connesso", fg="green")
            self.btn_connect.config(state="disabled")
            self.btn_disconnect.config(state="normal")
            self.ip_label.config(text=f"IP: {self.client.ip_address}")

            # Avvia thread di ascolto messaggi
            self.reception_thread = threading.Thread(
                target=self._ascolta_server,
                daemon=True
            )
            self.reception_thread.start()

            self.log_msg("Connessione stabilita con il server.\n")
        except Exception as e:
            self.status_label.config(text="Errore connessione", fg="red")
            messagebox.showerror("Errore", f"Impossibile connettersi al server:\n{e}")

    def disconnetti(self):
        """Disconnette dal server."""
        self.connected = False
        self.client.connected = False
        self.status_label.config(text="Disconnesso", fg="red")
        self.btn_connect.config(state="normal")
        self.btn_disconnect.config(state="disabled")
        self.ip_label.config(text="IP: --")
        self.log_msg("Disconnessione dal server.\n")
        try:
            self.client.client.close()
        except Exception:
            pass

    def invia_messaggio(self, event=None):
        """Invia un messaggio al server."""
        if not self.connected:
            return

        message = self.msg_entry.get().strip()
        if not message:
            return

        try:
            self.client.client.sendall(message.encode() + b"\n")
            self.log_msg(f"Tu: {message}\n")
        except Exception as e:
            self.log_msg(f"Errore invio: {e}\n")
        finally:
            self.msg_entry.delete(0, tk.END)

    def _ascolta_server(self):
        """Ascolta i messaggi dal server in un thread separato."""
        buffer = ""
        try:
            while self.connected and self.client.connected:
                data = self.client.client.recv(1024)
                if not data:
                    break

                buffer += data.decode(errors='replace')

                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    self.log_msg(f"Server: {line}\n")
        except OSError:
            pass
        finally:
            if self.connected:
                self.log_msg("\nConnessione chiusa dal server!\n")
            self.connected = False
            self.window_client.after(0, self._disconnetti_dopo_ascolto)

    def _disconnetti_dopo_ascolto(self):
        """Ripristina l'interfaccia dopo la chiusura della connessione."""
        self.disconnetti()

    def on_closing(self):
        """Chiamato quando la finestra viene chiusa."""
        self.connected = False
        self.client.connected = False
        self.window_client.destroy()

    def avvia_grafica(self):
        self.window_client.mainloop()


if __name__ == "__main__":
    app = Client_GUI()
    app.avvia_grafica()