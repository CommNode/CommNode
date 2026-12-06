import sqlite3
import hashlib
import os
import sys
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

# Attempt to import argon2 for improved password hashing
# Falls back to PBKDF2-HMAC-SHA256 if argon2 is not available
try:
    from argon2 import PasswordHasher
    from argon2.exceptions import LibraryFailed
    ARGON2_AVAILABLE = True
    ARGON2_MIN_COST = 3  # Minimum memory cost for argon2
except ImportError:
    ARGON2_AVAILABLE = False
    PasswordHasher = None

# Gestione sicura del percorso per script e file compilati (PyInstaller)
if getattr(sys, 'frozen', False):
    # Se avviato come eseguibile, salva il DB accanto all'eseguibile
    BASE_DIR = Path(sys.executable).parent
else:
    # Se avviato come script Python normale, usa la cartella del progetto
    BASE_DIR = Path(__file__).parent

DB_PATH = BASE_DIR / "Dati_Accesso.sqlite"

# Logger per il modulo DB
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def get_connection() -> sqlite3.Connection:
    """Restituisce una connessione al DB attivando il controllo sulle chiavi esterne."""
    logger.debug("Aperta connessione al database %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    logger.info("Connessione al database stabilita")
    return conn


def init_db() -> None:
    """Inizializza il database creando le tabelle se non esistono.
    
    Esegue migrazioni backward-compatible e crea indici per performance.
    """
    logger.info("Inizializzazione database...")
    conn = get_connection()
    cursor = conn.cursor()

    # Crea tabella utente se non esiste
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS utente (
            id_utente INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            ruolo TEXT NOT NULL DEFAULT 'client',
            stato_ban INTEGER NOT NULL DEFAULT 0,
            ultimo_accesso TIMESTAMP
        )
    """)

    # Aggiunge colonna ultimo_accesso se mancante (migrazione da versioni vecchie)
    try:
        cursor.execute("ALTER TABLE utente ADD COLUMN ultimo_accesso TIMESTAMP")
    except sqlite3.OperationalError:
        # Colonna già esistente, ignore
        pass

    # Crea tabella log_accessi se non esiste
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS log_accessi (
            id_log_accessi INTEGER PRIMARY KEY AUTOINCREMENT,
            utente_id INTEGER,
            indirizzo_ip TEXT,
            timestamp TEXT,
            esito INTEGER,
            FOREIGN KEY (utente_id) REFERENCES utente(id_utente)
        )
    """)

    # Aggiunge colonna data_ora se mancante (migrazione da versioni vecchie)
    try:
        cursor.execute("ALTER TABLE log_accessi ADD COLUMN data_ora TEXT")
    except sqlite3.OperationalError:
        # Colonna già esistente, ignore
        pass

    # Crea indici per performance sulle query frequenti
    try:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_username ON utente(username)")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ruolo ON utente(ruolo)")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_esito ON log_accessi(esito)")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


# --- SICUREZZA PASSWORD ---

def cifra_password(password: str) -> str:
    """Genera un salt casuale e cifra la password.
    
    Utilizza argon2 se disponibile (più sicuro e performante di PBKDF2),
    altrimenti cade back su PBKDF2-HMAC-SHA256 per compatibilità.
    
    Args:
        password: Inserisci la password in chiaro da hashare.
    
    Returns:
        Stringa nel formato 'salt_hex:hash_hex' da salvare nel database.
        Il formato include il sale e l'hash nell'argon2 standard quando disponibile.
    """
    if ARGON2_AVAILABLE:
        try:
            password_bytes = password.encode('utf-8')
            hasher = PasswordHasher(time_cost=2, memory_cost=ARGON2_MIN_COST * 1024, parallelism=2, hash_len=32, salt_len=16)
            hashed = hasher.hash(password_bytes)
            # argon2 restituisce l'hash completo; estraiamo salt e hash per il formato compatibile
            # Formato: $argon2id$m=1024,t=2,p=2$slate$hash
            # Per compatibilità con il formato 'salt:hash' esistente, convertiamo
            import base64
            # argon2 hash format: $argon2id$m= memoria,t= tempo,p= parallelo$sal$hash
            # Estraiamo i componenti
            parts = hashed.split('$')
            # parts[2] = 'm=1024', parts[3] = 't=2', parts[4] = 'p=2', parts[5] = 'sal', parts[6] = 'hash'
            # Ma il formato di output standard di argon2 è diverso; usiamo l'output diretto
            # Per compatibilità, restituiamo l'hash argon2 completo in formato riconosciuto
            return hashed
        except LibraryFailed:
            # Fallback a PBKDF2 se argon2 fallisce
            pass
    
    # Fallback PBKDF2-HMAC-SHA256
    salt = os.urandom(16)
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return f"{salt.hex()}:{pwd_hash.hex()}"


def verifica_password(password_inserita: str, password_salvata: str) -> bool:
    """Confronta la password inserita con l'hash salvato nel DB.
    
    Supporta entrambi i formati:
    - Formato argon2: output completo dell'hash argon2 ($argon2id$...)
    - Formato legacy: 'salt_hex:hash_hex' (PBKDF2-HMAC-SHA256)
    
    Args:
        password_inserita: Password digitata dall'utente.
        password_salvata: Hash salvato nel database (può essere argon2 o PBKDF2).
    
    Returns:
        True se la password corrisponde, False altrimenti.
    """
    # Prova prima con argon2 (formato completo $argon2id$...)
    if ARGON2_AVAILABLE:
        try:
            from argon2 import PasswordHasher
            from argon2.exceptions import LibraryFailed
            
            # argon2 verify funziona con l'hash completo
            hasher = PasswordHasher(time_cost=2, memory_cost=ARGON2_MIN_COST * 1024, parallelism=2, hash_len=32, salt_len=16)
            try:
                hasher.verify(password_salvata, password_inserita)
                return True
            except Exception:
                # Fallback se verify fallisce per qualsiasi motivo
                pass
        except Exception:
            pass
    
    # Fallback formato legacy 'salt:hash' (PBKDF2)
    try:
        salt_hex, hash_hex = password_salvata.split(':')
        salt = bytes.fromhex(salt_hex)
        nuovo_hash = hashlib.pbkdf2_hmac('sha256', password_inserita.encode('utf-8'), salt, 100000)
        return nuovo_hash.hex() == hash_hex
    except (ValueError, TypeError):
        return False


# --- OPERAZIONI PER IL SERVER ---

def registra_utente(username: str, password: str, ruolo: str = 'client') -> bool:
    """Registra un nuovo utente. Restituisce False se lo username esiste già.
    
    Args:
        username: Nome univoco dell'utente.
        password: Password in chiaro (viene hashata internamente).
        ruolo: Ruolo utente ('client' o 'admin'). Default 'client'.
    
    Returns:
        True se la registrazione ha successo, False se lo username esiste già.
    """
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


def verifica_login(username: str, password: str, ip_client: str = "Sconosciuto") -> Dict[str, Any]:
    """Verifica le credenziali, registra il tentativo in log_accessi e restituisce:
    
    Args:
        username: Nome utente da verificare.
        password: Password in chiaro.
        ip_client: Indirizzo IP del client (opzionale, default "Sconosciuto").
    
    Returns:
        Dict with chiavi: 'successo' (bool), 'messaggio' (str), 'ruolo' (str|None).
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
            # Inserisci log con utente_id=NULL accettabile (tabella permette NULL)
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


def imposta_ban(username: str, stato: int) -> Dict[str, Any]:
    """Imposta stato_ban (1 = bannato, 0 = sbannato) per un utente.
    
    Args:
        username: Nome utente.
        stato: 1 per bannare, 0 per sbannare.
    
    Returns:
        Dict with chiavi: 'successo' (bool), 'messaggio' (str).
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE utente SET stato_ban = ? WHERE username = ?",
            (stato, username)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}
        return {"successo": True, "messaggio": f"Stato dell'utente '{username}' aggiornato a {'Bannato' if stato == 1 else 'Sbannato'}."}


def esiste_amministratore() -> bool:
    """Verifica se nel database esiste già almeno un utente con ruolo 'admin'.
    
    Returns:
        True se esiste almeno un amministratore, False altrimenti.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'")
        risultato = cursor.fetchone()
        return risultato[0] > 0

def elimina_utente(username_da_eliminare: str) -> Dict[str, Any]:
    """Elimina un utente (client o admin) dal database in base allo username.
    Impedisce la cancellazione se è l'ultimo amministratore rimasto.
    
    Args:
        username_da_eliminare: Username dell'utente da eliminare.
    
    Returns:
        Dict with chiavi: 'successo' (bool), 'messaggio' (str).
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
        delete_utente = cursor.execute("DELETE FROM utente WHERE id_utente = ?", (utente_id,))
        conn.commit()
        
        # Verifica se la cancellazione ha effettivamente interessato una riga
        if delete_utente.rowcount == 0:
            return {"successo": False, "messaggio": "Errore: impossibile eliminare l'utente (nessuna riga modificata)."}
        
        return {"successo": True, "messaggio": f"Utente '{username_da_eliminare}' eliminato con successo."}


def ottieni_tutti_gli_utenti() -> List[Tuple[str, str, int, any]]:
    """Restituisce la lista di tutti gli utenti registrati nel database.
    
    Returns:
        Lista di tuple (username, ruolo, stato_ban, ultimo_accesso).
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT username, ruolo, stato_ban, ultimo_accesso FROM utente")
        return cursor.fetchall()


# Inizializza il database all'importazione del modulo
init_db()