import os
import sys
import threading
import tkinter as tk

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from Server.Server import Server

class Server_GUI:
    def __init__(self):
        """
        1. Inizializzazione dell'oggetto server come
           attributo della classe
        """
        self.server = Server()

        """
        2. Creazione della finestra ed i widget
           direttamente all'avvio dell'ggetto
        """
        self.window_server = tk.Tk()
        self.window_server.title("Server")
        self.window_server.geometry("1000x800")

        # Bottone collegato al metodo della classe per avviare il server
        self.button = tk.Button(
            self.window_server,
            text="Avvia server",
            command=self.avvia_e_aggiorna
        )
        self.button.pack(pady=20)

        # Label inizialmente vuote
        self.label_stato = tk.Label(self.window_server, text="", font=("Arial", 14))
        self.label_stato.pack(pady=10)

        self.label_avvio = tk.Label(self.window_server, text="", font=("Arial", 14))
        self.label_avvio.pack(pady=15)

    def avvia_e_aggiorna(self):
        self.label_stato.config(text="Server avviato!", fg="green")
        self.label_avvio.config(text="Server in ascolto!", fg="green")
        self.button.config(state="disabled")

        """
        3. Avvio del server in un thread separato per non congelare
           la GUI
        """
        thread_server = threading.Thread(target=self.server.initialize_server, daemon=True)
        thread_server.start()

    def avvia_grafica(self):
        self.window_server.mainloop()

if __name__ == "__main__":
    app = Server_GUI()
    app.avvia_grafica()