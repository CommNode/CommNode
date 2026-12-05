import sqlite3
import hashlib
import os
import sys
from pathlib import Path

# Gestione sicura del percorso per script e file compilati (PyInstaller)
if getattr(sys, 'frozen', False):
    # Se avviato come eseguibile, salva il DB accanto all'eseguibile
    BASE_DIR = Path(sys.executable).parent
else:
    # Se avviato come script Python normale, usa la cartella del progetto
    BASE_DIR = Path(__file__).parent

DB_PATH = BASE_DIR / "Dati_Accesso.sqlite"


def get_connection():
    """Restituisce una connessione al DB attivando il controllo sulle chiavi esterne."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


# --- SICUREZZA PASSWORD ---

def cifra_password(password: str) -> str:
    """Genera un salt casuale e cifra la password usando PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16)
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return f"{salt.hex()}:{pwd_hash.hex()}"


def verifica_password(password_inserita: str, password_salvata: str) -> bool:
    """Confronta la password inserita con l'hash salvato nel DB."""
    try:
        salt_hex, hash_hex = password_salvata.split(':')
        salt = bytes.fromhex(salt_hex)
        nuovo_hash = hashlib.pbkdf2_hmac('sha256', password_inserita.encode('utf-8'), salt, 100000)
        return nuovo_hash.hex() == hash_hex
    except ValueError:
        return False


# --- OPERAZIONI PER IL SERVER ---

def registra_utente(username: str, password: str, ruolo: str = 'client') -> bool:
    """Registra un nuovo utente. Restituisce False se lo username esiste già."""
    pwd_cifrata = cifra_password(password)
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO utente (username, password_hash, ruolo) VALUES (?, ?, ?)",
                (username, pwd_cifrata, ruolo)
            )
            conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def verifica_login(username: str, password: str, ip_client: str = "Sconosciuto") -> dict:
    """
    Verifica le credenziali, registra il tentativo in log_accessi e restituisce:
    {"successo": bool, "messaggio": str, "ruolo": str | None}
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id_utente, password_hash, ruolo, stato_ban FROM utente WHERE username = ?",
            (username,)
        )
        riga = cursor.fetchone()

        # 1. Utente non trovato
        if riga is None:
            cursor.execute(
                "INSERT INTO log_accessi (utente_id, indirizzo_ip, esito) VALUES (?, ?, ?)",
                (None, ip_client, 0)
            )
            conn.commit()
            return {"successo": False, "messaggio": "Utente non trovato", "ruolo": None}

        utente_id, pwd_salvata, ruolo, stato_ban = riga

        # 2. Controllo Ban
        if stato_ban == 1:
            cursor.execute(
                "INSERT INTO log_accessi (utente_id, indirizzo_ip, esito) VALUES (?, ?, ?)",
                (utente_id, ip_client, 0)
            )
            conn.commit()
            return {"successo": False, "messaggio": "Account bannato dal server", "ruolo": None}

        # 3. Controllo Password
        if verifica_password(password, pwd_salvata):
            cursor.execute(
                "UPDATE utente SET ultimo_accesso = CURRENT_TIMESTAMP WHERE id_utente = ?",
                (utente_id,)
            )
            cursor.execute(
                "INSERT INTO log_accessi (utente_id, indirizzo_ip, esito) VALUES (?, ?, ?)",
                (utente_id, ip_client, 1)
            )
            conn.commit()
            return {"successo": True, "messaggio": "Login effettuato", "ruolo": ruolo}
        else:
            cursor.execute(
                "INSERT INTO log_accessi (utente_id, indirizzo_ip, esito) VALUES (?, ?, ?)",
                (utente_id, ip_client, 0)
            )
            conn.commit()
            return {"successo": False, "messaggio": "Password errata", "ruolo": None}


def imposta_ban(username: str, stato: int) -> bool:
    """Imposta stato_ban (1 = bannato, 0 = sbannato) per un utente."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE utente SET stato_ban = ? WHERE username = ?",
            (stato, username)
        )
        conn.commit()
        return cursor.rowcount > 0


def esiste_amministratore() -> bool:
    """Verifica se nel database esiste già almeno un utente con ruolo 'admin'."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'")
        risultato = cursor.fetchone()
        return risultato[0] > 0

def elimina_utente(username_da_eliminare: str) -> dict:
    """
    Elimina un utente (client o admin) dal database in base allo username.
    Impedisce la cancellazione se è l'ultimo amministratore rimasto.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # 1. Recupera ID e ruolo dell'utente
        cursor.execute("SELECT id_utente, ruolo FROM utente WHERE username = ?", (username_da_eliminare,))
        riga = cursor.fetchone()
        
        if not riga:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}
            
        utente_id, ruolo = riga
        
        # 2. Controllo di sicurezza: se è admin, verifica che non sia l'ultimo rimasto
        if ruolo == 'admin':
            cursor.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'")
            num_admin = cursor.fetchone()[0]
            if num_admin <= 1:
                return {"successo": False, "messaggio": "Impossibile eliminare l'unico amministratore del sistema!"}

        # 3. Elimina i log associati (chiave esterna) e poi l'utente
        cursor.execute("DELETE FROM log_accessi WHERE utente_id = ?", (utente_id,))
        cursor.execute("DELETE FROM utente WHERE id_utente = ?", (utente_id,))
        conn.commit()
        
        return {"successo": True, "messaggio": f"Utente '{username_da_eliminare}' eliminato con successo."}


def ottieni_tutti_gli_utenti() -> list:
    """Restituisce la lista di tutti gli utenti registrati nel database."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT username, ruolo, stato_ban, ultimo_accesso FROM utente")
        return cursor.fetchall()