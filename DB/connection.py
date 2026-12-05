import sqlite3
import hashlib
import os
from pathlib import Path

# Percorso assoluto del file DB nella stessa cartella di connection.py
DB_PATH = Path(__file__).parent / "Dati_Accesso.sqlite"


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
                "INSERT INTO utenti (username, password_hash, ruolo) VALUES (?, ?, ?)",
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
            "SELECT id, password_hash, ruolo, stato_ban FROM utenti WHERE username = ?",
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
                "UPDATE utenti SET ultimo_accesso = CURRENT_TIMESTAMP WHERE id = ?",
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
            "UPDATE utenti SET stato_ban = ? WHERE username = ?",
            (stato, username)
        )
        conn.commit()
        return cursor.rowcount > 0