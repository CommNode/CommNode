import os
import sys
import tkinter as tk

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
           direttamente all'avvio dell'ggetto
        """
        self.window_client = tk.Tk()
        self.window_client.title("Client")
        self.window_client.geometry("1000x800")

        # Bottone collecato al metodo della classe per connettersi al server
        self.button_connessione = tk.Button(
            self.window_client,
            text="Connettiti al server",
            command=self.connessione
        )
        self.button_connessione.pack(pady=20)

        # Label inizialmente vuota
        self.label_stato = tk.Label(self.window_client, text="", font=("Arial", 14))
        self.label_stato.pack(pady=10)

    # Funzione per la connessione al server da parte del client
    def connessione(self):
        try:
            self.client.initialize_client()
            self.label_stato.config(text="Connesso al server", fg="green")
            self.button_connessione.config(state="disabled")
        except:
            self.label_stato.config(text="Errore: Server non raggiungibile o spento!", fg="red")

    def avvia_grafica(self):
        self.window_client.mainloop()

if __name__ == "__main__":
    app = Client_GUI()
    app.avvia_grafica()