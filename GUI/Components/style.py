# Configurazione centralizzata degli stili per CommNode

# --- Fonts ---
FONT_FAMILY = "Arial"
FONT_FAMILY_MONO = "Consolas"

FONT_TITLE = (FONT_FAMILY, 12, "bold")
FONT_NORMAL = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_MONO = (FONT_FAMILY_MONO, 10)
FONT_MONO_BOLD = (FONT_FAMILY_MONO, 10, "bold")

# --- Colori UI ---
COLOR_SUCCESS = "#2e7d32"  # Verde
COLOR_ERROR = "#c62828"    # Rosso
COLOR_INFO = "#1565c0"     # Blu
COLOR_TEXT_MAIN = "#000000"
COLOR_MUTED = "#424242"
COLOR_SYSTEM = "#2e7d32"

# --- Configurazione dei tag per le Chat/ScrolledText ---
def configure_chat_tags(scrolled_text_widget):
    """Applica i tag di formattazione specifici per la visualizzazione pulita dei messaggi."""
    # Sostituito "italic" con "" (tondo/normale) ed eliminato l'effetto spaziotura
    scrolled_text_widget.tag_config("sistema", foreground=COLOR_SYSTEM, font=(FONT_FAMILY_MONO, 10, ""))
    scrolled_text_widget.tag_config("tu", foreground=COLOR_INFO, font=(FONT_FAMILY_MONO, 10, "bold"))
    scrolled_text_widget.tag_config("mittente", foreground=COLOR_MUTED, font=(FONT_FAMILY_MONO, 10, "bold"))
    scrolled_text_widget.tag_config("testo", foreground=COLOR_TEXT_MAIN, font=(FONT_FAMILY_MONO, 10))
    scrolled_text_widget.tag_config("errore", foreground=COLOR_ERROR, font=(FONT_FAMILY_MONO, 10, "bold"))