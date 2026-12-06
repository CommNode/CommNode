# Configurazione centralizzata degli stili per CommNode

# --- Fonts ---
FONT_FAMILY = "Arial"
FONT_FAMILY_MONO = "Consolas"

FONT_TITLE = (FONT_FAMILY, 12, "bold")
FONT_NORMAL = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_MONO = (FONT_FAMILY_MONO, 10)
FONT_MONO_BOLD = (FONT_FAMILY_MONO, 10, "bold")
FONT_CHAT = ("Arial", 11)

# --- Temi UI ---
# Temi disponibili: "light" (predefinito), "dark"
# Quando si usa il tema dark, i colori sono ottimizzati per sfondi scuri

THEME = "light"  # Impostazione predefinita

# Colori tema Light (originali)
THEME_LIGHT = {
    "bg": "#eceff1",           # Grigio chiaro sfondo
    "fg": "#000000",           # Testo nero
    "primary": "#1565c0",      # Blu principale
    "success": "#2e7d32",      # Verde successo
    "error": "#c62828",        # Errore rosso
    "info": "#1565c0",         # Info blu
    "muted": "#424242",        # Testo secondario muted
    "card": "#ffffff",         # Card/container bianco
    "accent": "#80deea",       # Accento chiaro
}

# Colori tema Dark (ottimizzati per sfondi scuri)
THEME_DARK = {
    "bg": "#2b2b2b",           # Grigio scuro sfondo
    "fg": "#e0e0e0",           # Testo chiaro
    "primary": "#90caf9",      # Blu principale chiaro
    "success": "#4caf50",      # Verde successo più visibile
    "error": "#ef5350",        # Errore rosso più visibile
    "info": "#2196f3",         # Info blu più visibile
    "muted": "#757575",        # Testo secondario muted
    "card": "#37474f",         # Card/container scuro
    "accent": "#00acc1",       # Accento chiaro
}


def get_theme_colors(theme: str = THEME) -> dict:
    """Restituisce i colori appropriati per il tema specificato.

    Args:
        theme: "light" o "dark". Default imposta THEME corrente.

    Returns:
        Dict con tutte le colori del tema richiesto.
    """
    if theme == "dark":
        return THEME_DARK
    return THEME_LIGHT


def set_theme(theme: str) -> None:
    """Imposta il tema corrente dell'applicazione.

    Args:
        theme: "light" o "dark".
    """
    global THEME
    if theme in ("light", "dark"):
        THEME = theme
    else:
        raise ValueError(f"Tema non supportato: {theme}. Usa 'light' o 'dark'.")

_colors = get_theme_colors(THEME)
COLOR_SUCCESS = _colors["success"]
COLOR_ERROR = _colors["error"]
COLOR_INFO = _colors["info"]