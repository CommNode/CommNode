import tkinter as tk
from tkinter import scrolledtext
from .style import FONT_MONO, configure_chat_tags

class ChatScrolledText(scrolledtext.ScrolledText):
    """Area di testo scorrevole per log server o chat client, thread-safe e formattata."""
    def __init__(self, parent, height=15, **kwargs):
        super().__init__(parent, height=height, font=FONT_MONO, padx=8, pady=8, **kwargs)
        self.config(state="disabled")
        configure_chat_tags(self)

    def append_message(self, message, tag=None):
        """Aggiunge un messaggio in fondo all'area di testo in modo sicuro."""
        self.config(state="normal")
        if tag:
            self.insert(tk.END, message, tag)
        else:
            self.insert(tk.END, message)
        self.see(tk.END)
        self.config(state="disabled")

    def clear(self):
        """Pulisce completamente il widget di testo."""
        self.config(state="normal")
        self.delete(1.0, tk.END)
        self.config(state="disabled")


class ClientListArea(scrolledtext.ScrolledText):
    """Area dedicata alla visualizzazione della lista degli IP dei client connessi."""
    def __init__(self, parent, height=6, **kwargs):
        super().__init__(parent, height=height, font=FONT_MONO, padx=5, pady=5, **kwargs)
        self.config(state="disabled")

    def update_clients(self, client_connected_dict):
        """Aggiorna la lista dei client attivi passandogli il dizionario dal server."""
        self.config(state="normal")
        self.delete(1.0, tk.END)
        
        if client_connected_dict:
            for addr in client_connected_dict.values():
                self.insert(tk.END, f"• {addr[0]}:{addr[1]}\n")
        else:
            self.insert(tk.END, "In attesa di connessioni...")
            
        self.config(state="disabled")