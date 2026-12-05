import os
import sys
import threading
import socket
import tkinter as tk
from tkinter import scrolledtext, messagebox

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from Server.Server import Server


class Server_GUI:
    def __init__(self):
        # 1. Inizializzazione dell'oggetto server e collegamento dei callback GUI
        self.server = Server()
        self.server.on_log = lambda msg: self.window_server.after(0, lambda: self.log(msg))
        self.server.on_client_update = lambda: self.window_server.after(0, self.update_client_list)

        # 2. Creazione della finestra ed i widget
        self.window_server = tk.Tk()
        self.window_server.title("Server - CommNode")
        self.window_server.geometry("1000x800")
        self.window_server.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Frame principale
        main_frame = tk.Frame(self.window_server)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Pannello di controllo in alto
        control_frame = tk.LabelFrame(main_frame, text="Controllo Server", font=("Arial", 12))
        control_frame.pack(fill=tk.X, pady=5)

        # Porta
        tk.Label(control_frame, text="Porta:").pack(side=tk.LEFT, padx=5)
        self.port_var = tk.StringVar(value="5000")
        self.port_entry = tk.Entry(control_frame, textvariable=self.port_var, width=8)
        self.port_entry.pack(side=tk.LEFT, padx=5)

        # Bottoni Start/Stop
        self.btn_start = tk.Button(
            control_frame,
            text="Avvia server",
            command=self.avvia_server,
            bg="green",
            fg="white",
            font=("Arial", 10, "bold")
        )
        self.btn_start.pack(side=tk.LEFT, padx=15)

        self.btn_stop = tk.Button(
            control_frame,
            text="Ferma server",
            command=self.fermati_server,
            bg="red",
            fg="white",
            state="disabled",
            font=("Arial", 10, "bold")
        )
        self.btn_stop.pack(side=tk.LEFT, padx=5)

        # Label stato
        self.label_stato = tk.Label(control_frame, text="Spento", fg="red", font=("Arial", 10, "bold"))
        self.label_stato.pack(side=tk.RIGHT, padx=20)

        # Area log messaggi
        log_label = tk.Label(main_frame, text="Log server", font=("Arial", 10))
        log_label.pack(anchor=tk.W, pady=5)

        self.log_area = scrolledtext.ScrolledText(main_frame, height=15, font=("Consolas", 9))
        self.log_area.pack(fill=tk.BOTH, expand=True, pady=5)
        self.log_area.config(state="disabled")

        # Frame client connessi
        client_frame = tk.LabelFrame(main_frame, text="Client connessi", font=("Arial", 12))
        client_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.client_list_label = tk.Label(client_frame, text="Nessun client connesso", font=("Arial", 10, "bold"))
        self.client_list_label.pack(anchor=tk.W, padx=5, pady=5)

        self.client_list_area = scrolledtext.ScrolledText(client_frame, height=6, font=("Consolas", 9))
        self.client_list_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.client_list_area.config(state="disabled")

        # Variabili interne
        self.server_thread = None
        self.running = False

    def log(self, message):
        """Aggiunge un messaggio all'area log senza righe vuote superflue."""
        self.log_area.config(state="normal")
        self.log_area.insert(tk.END, message.strip() + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state="disabled")

    def update_client_list(self):
        """Aggiorna la lista dei client connessi e il contatore in alto."""
        self.client_list_area.config(state="normal")
        self.client_list_area.delete(1.0, tk.END)

        with self.server.lock:
            count = len(self.server.client_connected)
            if count > 0:
                self.client_list_label.config(text=f"Client attualmente connessi: {count}", fg="green")
                for addr in self.server.client_connected.values():
                    self.client_list_area.insert(tk.END, f"• {addr[0]}:{addr[1]}\n")
            else:
                self.client_list_label.config(text="Nessun client connesso", fg="black")
                self.client_list_area.insert(tk.END, "In attesa di connessioni...")

        self.client_list_area.config(state="disabled")

    def avvia_server(self):
        """Avvia il server in un thread separato."""
        try:
            port = int(self.port_var.get())
        except ValueError:
            messagebox.showerror("Errore", "Porta non valida. Inserisci un numero intero.")
            return

        self.running = True
        self.server.port = port
        self.server.ip = "0.0.0.0"

        with self.server.lock:
            self.server.client_connected.clear()

        self.server.in_execution = True
        self.server.server = None

        self.btn_start.config(state="disabled", bg="gray")
        self.btn_stop.config(state="normal", bg="red")
        self.label_stato.config(text="In ascolto", fg="green")
        
        self.log_area.config(state="normal")
        self.log_area.delete(1.0, tk.END)
        self.log_area.config(state="disabled")
        self.update_client_list()

        self.server_thread = threading.Thread(
            target=self._run_server_thread,
            daemon=True
        )
        self.server_thread.start()

    def _run_server_thread(self):
        """Esegue il ciclo di accettazione connessioni in un thread."""
        try:
            self.server.initialize_server()
            self.window_server.after(0, lambda: self.log("Server socket creato e configurato."))
            while self.running:
                try:
                    conn, addr = self.server.server.accept()
                    self.window_server.after(0, lambda a=addr: self.log(f"Nuova connessione da {a[0]}:{a[1]}"))
                    with self.server.lock:
                        self.server.client_connected[conn] = addr
                    self.window_server.after(0, self.update_client_list)

                    client_thread = threading.Thread(
                        target=self.server.manage_client,
                        args=(conn, addr),
                        daemon=True
                    )
                    client_thread.start()
                except socket.timeout:
                    continue
                except OSError:
                    break
                except Exception as e:
                    if self.running:
                        self.window_server.after(0, lambda err=e: self.log(f"Errore accettazione: {err}"))
                    break
        except Exception as e:
            self.window_server.after(0, lambda err=e: self.log(f"Errore avvio server: {err}"))
        finally:
            self.finalize_server()

    def finalize_server(self):
        """Ripristina l'interfaccia dopo la chiusura del server."""
        self.window_server.after(0, self._after_server_stop)

    def _after_server_stop(self):
        self.running = False
        self.btn_start.config(state="normal", bg="green")
        self.btn_stop.config(state="disabled", bg="gray")
        self.label_stato.config(text="Spento", fg="red")
        self.log("Server fermato.")
        self.update_client_list()

    def fermati_server(self):
        """Ferma il server chiudendo il socket e i client attivi."""
        self.fermata_server()

    def on_closing(self):
        """Chiamato quando la finestra viene chiusa."""
        self.fermata_server()
        self.window_server.destroy()

    def fermata_server(self):
        """Metodo sicuro per interrompere il server."""
        self.running = False
        self.server.close_server()

    def avvia_grafica(self):
        self.window_server.mainloop()


if __name__ == "__main__":
    app = Server_GUI()
    app.avvia_grafica()