import tkinter as tk
from tkinter import messagebox, scrolledtext
import threading
import sys
import os
import colorsys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from Client.Client import Client

from GUI.Components.style import (
    THEME, get_theme_colors, FONT_NORMAL, FONT_BOLD, FONT_CHAT
)

# Palette colori basata sul tema corrente
theme_colors = get_theme_colors(THEME)
COL_PRIMARY = theme_colors["primary"]
COL_SUCCESS = theme_colors["success"]
COL_DANGER = theme_colors["error"]
COL_NEUTRAL = theme_colors["muted"]
COL_BG = theme_colors["bg"]
COL_CARD = theme_colors["card"]
COL_OWN_BG = theme_colors["card"]  # Stesso del card per coerenza
COL_OTHER_BG = theme_colors["bg"]
COL_DISABLED_BG = theme_colors["muted"]

# Titolo dell'header di questa finestra (piu' grande di FONT_TITLE dello style).
# Nome diverso per non ridefinire una costante importata.
FONT_HEADER = ("Arial", 15, "bold")


# Tooltips e testi di help per i componenti GUI
# Questi messaggi vengono mostrati quando l'utente passa il mouse su un widget
TOOLTIPS = {
    "entry_ip": "Indirizzo IP del server (opzionale). Lascia vuoto per la scoperta automatica nella LAN.",
    "btn_connect": "Connetti al server. Cerca automaticamente nella rete o usa un indirizzo manuale.",
    "btn_disconnect": "Disconnetti dal server corrente.",
    "entry_msg": "Inserisci il tuo messaggio qui. Premi Invio per inviare.",
    "btn_send": "Invia il messaggio selezionato.",
    "btn_close": "Chiudi la finestra corrente.",
    "btn_logout": "Esci dall'account e torna alla schermata di accesso.",
}

# Typing alias per maggiore leggibilita'
Color = str


def _darker(hex_color: Color, factor: float = 0.85) -> Color:
    """Restituisce una versione piu' scura del colore (per l'hover).

    Usa HSV: riduce solo la luminosita' (V), mantenendo tinta e saturazione.
    Garantisce almeno il 20% di luminosita' per non finire in un nero illeggibile.

    Args:
        hex_color: Colore in formato esadecimale (es. '#1565c0').
        factor: Fattore di oscuramento (0.0 = nero, 1.0 = colore originale).
    """
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    # NB: colorsys.rgb_to_hsv restituisce (h, s, v), in questo ordine.
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    new_v = max(v * factor, 0.2)
    new_r, new_g, new_b = colorsys.hsv_to_rgb(h, s, new_v)
    return "#%02x%02x%02x" % (int(new_r * 255), int(new_g * 255), int(new_b * 255))


class ToolTip:
    """Tooltip generico per qualsiasi widget tkinter.

    I bind usano add="+" cosi' non sovrascrivono gli altri eventi
    <Enter>/<Leave> gia' associati al widget (es. l'hover dei pulsanti).
    """

    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self._window = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _show(self, _event=None):
        if self._window or not self.text.strip():
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

        win = tk.Toplevel(self.widget)
        win.wm_overrideredirect(True)  # Niente bordi ne' barra del titolo
        win.wm_geometry(f"+{x}+{y}")
        tk.Label(
            win, text=self.text, bg="#fffff0", fg="#000000",
            relief=tk.SOLID, bd=1, font=("Arial", 8, "normal")
        ).pack(ipadx=5, ipady=3)
        self._window = win

    def _hide(self, _event=None):
        if self._window:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


class FlatButton(tk.Button):
    """Pulsante piatto con effetto hover, stato disabilitato leggibile e tooltip."""

    def __init__(self, parent, text, command, color, tooltip_text: str = "", **kwargs):
        super().__init__(
            parent, text=text, command=command,
            bg=color, fg="white",
            activebackground=_darker(color), activeforeground="white",
            disabledforeground="#eceff1",
            relief=tk.FLAT, bd=0, cursor="hand2",
            font=kwargs.pop("font", FONT_BOLD),
            padx=kwargs.pop("padx", 14), pady=kwargs.pop("pady", 6),
            **kwargs
        )
        self._color = color
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

        if tooltip_text:
            ToolTip(self, tooltip_text)

    def _on_enter(self, _):
        if str(self["state"]) == "normal":
            self.config(bg=_darker(self._color))

    def _on_leave(self, _):
        self._apply_color()

    def _apply_color(self):
        if str(self["state"]) == "disabled":
            self.config(bg=COL_DISABLED_BG, cursor="arrow")
        else:
            self.config(bg=self._color, cursor="hand2")

    def set_enabled(self, enabled):
        self.config(state="normal" if enabled else "disabled")
        self._apply_color()


class Client_GUI:
    def __init__(self, root):
        self.root = root
        self.root.title("CommNode - Chat")
        self.root.geometry("560x640")
        self.root.minsize(460, 520)
        self.root.configure(bg=COL_BG)

        self.client = Client()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Widget creati nei metodi _build_*: dichiarati qui per evitare
        # il warning "attributo definito fuori da __init__".
        self.status_dot = None
        self._dot = None
        self.lbl_status = None
        self.entry_ip = None
        self.btn_connect = None
        self.btn_disconnect = None
        self.btn_close = None
        self.btn_logout = None

        # True se l'utente ha scelto "Esci dall'account": main.py in questo
        # caso riporta alla schermata di accesso.
        self.logout_richiesto = False
        self.entry_msg = None
        self.btn_send = None
        self.chat_area = None

        self._build_header()
        self._build_connection_bar()
        self._build_footer()      # impacchettato prima della chat: resta sempre visibile
        self._build_input_bar()
        self._build_chat_area()

        self._set_stato_connesso(False)

    # ------------------------------------------------------------------
    # COSTRUZIONE INTERFACCIA
    # ------------------------------------------------------------------
    def _build_header(self):
        header = tk.Frame(self.root, bg=COL_PRIMARY, padx=18, pady=12)
        header.pack(fill=tk.X)

        tk.Label(
            header, text="CommNode - Chat", font=FONT_HEADER,
            fg="white", bg=COL_PRIMARY
        ).pack(side=tk.LEFT)

        status_frame = tk.Frame(header, bg=COL_PRIMARY)
        status_frame.pack(side=tk.RIGHT)

        self.status_dot = tk.Canvas(
            status_frame, width=14, height=14, bg=COL_PRIMARY, highlightthickness=0
        )
        self.status_dot.pack(side=tk.LEFT, padx=(0, 6))
        self._dot = self.status_dot.create_oval(2, 2, 12, 12, fill=COL_DANGER, outline="white")

        self.lbl_status = tk.Label(
            status_frame, text="Non connesso", font=FONT_BOLD, fg="white", bg=COL_PRIMARY
        )
        self.lbl_status.pack(side=tk.LEFT)

    def _build_connection_bar(self):
        bar = tk.Frame(self.root, bg=COL_BG, padx=15, pady=12)
        bar.pack(fill=tk.X)

        row_ip = tk.Frame(bar, bg=COL_BG)
        row_ip.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            row_ip, text="IP server (opzionale):", font=FONT_NORMAL, bg=COL_BG
        ).pack(side=tk.LEFT)

        # tk.Entry non accetta "tooltip_text": il tooltip si aggiunge con ToolTip
        self.entry_ip = tk.Entry(
            row_ip, font=FONT_NORMAL, relief=tk.SOLID, bd=1, highlightthickness=0
        )
        self.entry_ip.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0), ipady=3)
        ToolTip(self.entry_ip, TOOLTIPS["entry_ip"])

        row_btn = tk.Frame(bar, bg=COL_BG)
        row_btn.pack(fill=tk.X)
        row_btn.columnconfigure(0, weight=1, uniform="b")
        row_btn.columnconfigure(1, weight=1, uniform="b")

        self.btn_connect = FlatButton(
            row_btn, "Connetti", self.connessione_automatica, COL_SUCCESS,
            tooltip_text=TOOLTIPS["btn_connect"],
            font=("Arial", 11, "bold"), pady=8
        )
        self.btn_connect.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.btn_disconnect = FlatButton(
            row_btn, "Disconnetti", self.disconnetti_manuale, COL_DANGER,
            tooltip_text=TOOLTIPS["btn_disconnect"],
            font=("Arial", 11, "bold"), pady=8
        )
        self.btn_disconnect.grid(row=0, column=1, sticky="ew", padx=(5, 0))

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=COL_BG, padx=15)
        footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 12))

        self.btn_close = FlatButton(
            footer, "Chiudi", self.on_closing, COL_NEUTRAL,
            tooltip_text=TOOLTIPS["btn_close"], padx=22
        )
        self.btn_close.pack(side=tk.RIGHT)

        # Nome diverso da "Disconnetti", che riguarda solo la connessione al server
        self.btn_logout = FlatButton(
            footer, "Esci dall'account", self.esci_dall_account, COL_PRIMARY,
            tooltip_text=TOOLTIPS["btn_logout"], padx=22
        )
        self.btn_logout.pack(side=tk.LEFT)

    def _build_input_bar(self):
        bar = tk.Frame(self.root, bg=COL_BG, padx=15, pady=8)
        bar.pack(side=tk.BOTTOM, fill=tk.X)

        self.entry_msg = tk.Entry(
            bar, font=("Arial", 11), relief=tk.SOLID, bd=1, highlightthickness=0
        )
        self.entry_msg.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10), ipady=6)
        self.entry_msg.bind("<Return>", lambda event: self.send_message())
        ToolTip(self.entry_msg, TOOLTIPS["entry_msg"])

        self.btn_send = FlatButton(
            bar, "Invia", self.send_message, COL_PRIMARY,
            tooltip_text=TOOLTIPS["btn_send"], padx=20, pady=7
        )
        self.btn_send.pack(side=tk.RIGHT)

    def _build_chat_area(self):
        card = tk.Frame(self.root, bg=COL_CARD, bd=1, relief=tk.SOLID)
        card.pack(fill=tk.BOTH, expand=True, padx=15, pady=(4, 0))

        self.chat_area = scrolledtext.ScrolledText(
            card, state='disabled', wrap=tk.WORD, font=FONT_CHAT,
            bg=COL_CARD, relief=tk.FLAT, bd=0, padx=10, pady=8,
            spacing1=2, spacing3=4, cursor="arrow"
        )
        self.chat_area.pack(fill=tk.BOTH, expand=True)

        self.chat_area.tag_configure(
            "own", justify="right", background=COL_OWN_BG,
            foreground="#0d2f5c", lmargin1=70, lmargin2=70, rmargin=8,
            spacing1=4, spacing3=4
        )
        self.chat_area.tag_configure(
            "other", justify="left", background=COL_OTHER_BG,
            foreground="#263238", lmargin1=8, lmargin2=8, rmargin=70,
            spacing1=4, spacing3=4
        )
        self.chat_area.tag_configure(
            "system", justify="center", foreground="#78909c",
            font=("Arial", 9, "italic"), spacing1=6, spacing3=6
        )

    # ------------------------------------------------------------------
    # UTILITA'
    # ------------------------------------------------------------------
    def _ui(self, func, *args):
        """Esegue func nel thread della GUI (sicuro da altri thread)."""
        try:
            self.root.after(0, func, *args)
        except (tk.TclError, RuntimeError):
            pass

    def _set_stato_connesso(self, connesso, ip=None):
        """Aggiorna tutti i widget in base allo stato della connessione."""
        if connesso:
            self.status_dot.itemconfig(self._dot, fill="#66bb6a")
            self.lbl_status.config(text=f"Connesso a {ip}" if ip else "Connesso")
        else:
            self.status_dot.itemconfig(self._dot, fill=COL_DANGER)
            self.lbl_status.config(text="Non connesso")

        self.btn_connect.set_enabled(not connesso)
        self.btn_disconnect.set_enabled(connesso)
        self.btn_send.set_enabled(connesso)
        self.entry_ip.config(state='disabled' if connesso else 'normal')
        self.entry_msg.config(state='normal' if connesso else 'disabled')
        if connesso:
            self.entry_msg.focus()

    # ------------------------------------------------------------------
    # CONNESSIONE / DISCONNESSIONE
    # ------------------------------------------------------------------
    def connessione_automatica(self):
        ip_manuale = self.entry_ip.get().strip() or None
        self.btn_connect.config(text="Ricerca in corso...")
        self.btn_connect.set_enabled(False)
        threading.Thread(target=self._connetti_thread, args=(ip_manuale,), daemon=True).start()

    def _connetti_thread(self, ip_manuale):
        try:
            ip = self.client.trova_e_connetti(ip_manuale)
        except Exception as e:
            self._ui(self._connessione_fallita, str(e))
            return
        self._ui(self._connessione_riuscita, ip)

    def _connessione_fallita(self, errore):
        self.btn_connect.config(text="Connetti")
        self._set_stato_connesso(False)
        messagebox.showerror("Impossibile connettersi", errore)

    def _connessione_riuscita(self, ip):
        self.client.on_disconnect = lambda: self._ui(self._connessione_persa)
        self.client.reception_message(self.display_message)

        self.btn_connect.config(text="Connetti")
        self._set_stato_connesso(True, ip)
        self.display_message(f"--- Connesso con successo al server {ip} ---")

    def _connessione_persa(self):
        """Il server ha chiuso la connessione."""
        self.client.disconnect()
        self._set_stato_connesso(False)

    def disconnetti_manuale(self):
        """Disconnessione richiesta dall'utente."""
        self.client.disconnect()
        self._set_stato_connesso(False)
        self.display_message("--- Disconnesso dal server ---")

    # ------------------------------------------------------------------
    # MESSAGGI
    # ------------------------------------------------------------------
    def send_message(self):
        msg = self.entry_msg.get().strip()
        if not msg:
            return

        if self.client.send_message(msg):
            self._ui(self._append_text, msg, "own")
            self.entry_msg.delete(0, tk.END)
        else:
            messagebox.showerror("Errore", "Invio fallito. Connessione persa.")

    def display_message(self, message):
        """Callback per i messaggi in arrivo (anche da altri thread).

        Si usa sempre il tag "other": distinguere i messaggi di sistema dal
        contenuto (es. testo che inizia con "---") sarebbe fragile, perche'
        un utente potrebbe digitarlo di proposito.
        """
        self._ui(self._append_text, message, "other")

    def _append_text(self, message, tag):
        self.chat_area.config(state='normal')
        self.chat_area.insert(tk.END, message + "\n", tag)
        self.chat_area.see(tk.END)
        self.chat_area.config(state='disabled')

    # ------------------------------------------------------------------
    def esci_dall_account(self):
        """Esce dall'account: disconnette dal server e riporta alla schermata di accesso."""
        self.logout_richiesto = True
        self.on_closing()

    def on_closing(self):
        self.client.disconnect()
        self.root.destroy()