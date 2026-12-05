import sys
import os
import tkinter as tk
from tkinter import messagebox

# Aggiunge le directory del progetto al path di Python per facilitare gli import
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from GUI.Server_GUI import Server_GUI
from GUI.Client_GUI import Client_GUI


class MainLauncher:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CommNode - Seleziona Modalità")
        self.root.geometry("400x250")
        self.root.resizable(False, False)

        # Titolo
        title_label = tk.Label(
            self.root, 
            text="Benvenuto in CommNode", 
            font=("Arial", 14, "bold")
        )
        title_label.pack(pady=20)

        subtitle_label = tk.Label(
            self.root, 
            text="Seleziona la modalità di avvio:", 
            font=("Arial", 10)
        )
        subtitle_label.pack(pady=5)

        # Bottoni di scelta
        btn_server = tk.Button(
            self.root, 
            text="Avvia Server GUI", 
            command=self.avvia_server, 
            bg="#1565c0", 
            fg="white", 
            font=("Arial", 11, "bold"),
            width=22,
            height=2
        )
        btn_server.pack(pady=10)

        btn_client = tk.Button(
            self.root, 
            text="Avvia Client GUI", 
            command=self.avvia_client, 
            bg="#2e7d32", 
            fg="white", 
            font=("Arial", 11, "bold"),
            width=22,
            height=2
        )
        btn_client.pack(pady=5)

    def avvia_server(self):
        """Chiude il selettore e lancia l'interfaccia del Server."""
        self.root.destroy()
        server_app = Server_GUI()
        server_app.avvia_grafica()

    def avvia_client(self):
        """Chiude il selettore e lancia l'interfaccia del Client."""
        self.root.destroy()
        client_app = Client_GUI()
        client_app.avvia_grafica()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = MainLauncher()
    app.run()