import hashlib
import hmac
import logging
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# argon2-cffi e' opzionale: se manca si usa PBKDF2 (nella libreria standard).
try:
    from argon2 import PasswordHasher
    from argon2.exceptions import VerificationError
    _argon2 = PasswordHasher()  # parametri predefiniti raccomandati dalla libreria
except ImportError:
    _argon2 = None
    VerificationError = ValueError

# Gestione sicura del percorso per script e file compilati (PyInstaller)
if getattr(sys, 'frozen', False):
    # Se avviato come eseguibile, salva il DB accanto all'eseguibile
    BASE_DIR = Path(sys.executable).parent
else:
    # Se avviato come script Python normale, usa la cartella DB del progetto
    BASE_DIR = Path(__file__).resolve().parent

# Il file si chiama sempre Dati_Accesso.sqlite. COMMNODE_DB_PATH permette di
# spostarlo (es. Docker, test) senza modificare il codice.
_percorso_env = os.getenv("COMMNODE_DB_PATH")
DB_PATH = Path(_percorso_env) if _percorso_env else BASE_DIR / "Dati_Accesso.sqlite"

RUOLI_VALIDI = ("client", "admin")
MAX_AMMINISTRATORI = 2
MSG_CREDENZIALI = "Credenziali non valide"

PBKDF2_ITERAZIONI = 600_000          # formato attuale di riserva (senza argon2)
PBKDF2_ITERAZIONI_LEGACY = 100_000   # vecchio formato 'salt:hash'

logger = logging.getLogger(__name__)


# --- SCHEMA DEL DATABASE ---
# Unica fonte dello schema: il DB viene creato da qui al primo avvio.
# DB/schema.sql non serve piu' a runtime.

SCHEMA = """
CREATE TABLE IF NOT EXISTS utente (
    id_utente INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    ruolo TEXT NOT NULL DEFAULT 'client' CHECK (ruolo IN ('client', 'admin')),
    stato_ban INTEGER NOT NULL DEFAULT 0 CHECK (stato_ban IN (0, 1)),
    ultimo_accesso TIMESTAMP
);

CREATE TABLE IF NOT EXISTS log_accessi (
    id_log_accessi INTEGER PRIMARY KEY AUTOINCREMENT,
    utente_id INTEGER,
    indirizzo_ip TEXT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    esito INTEGER NOT NULL CHECK (esito IN (0, 1)),
    FOREIGN KEY (utente_id) REFERENCES utente(id_utente)
);

CREATE INDEX IF NOT EXISTS idx_ruolo ON utente(ruolo);
CREATE INDEX IF NOT EXISTS idx_log_utente ON log_accessi(utente_id);
"""

# Garantisce a livello di database il numero massimo di amministratori.
# SQLite non ha un vincolo "al massimo N", quindi si usano due trigger:
# uno blocca l'inserimento di un nuovo admin, l'altro la promozione di un client.
# Vengono ricreati a ogni avvio, cosi' un cambio di MAX_AMMINISTRATORI e' subito attivo.
TRIGGER_LIMITE_ADMIN = f"""
DROP INDEX IF EXISTS idx_unico_admin;
DROP TRIGGER IF EXISTS trg_limite_admin_insert;
DROP TRIGGER IF EXISTS trg_limite_admin_update;

CREATE TRIGGER trg_limite_admin_insert
BEFORE INSERT ON utente
WHEN NEW.ruolo = 'admin'
 AND (SELECT COUNT(*) FROM utente WHERE ruolo = 'admin') >= {MAX_AMMINISTRATORI}
BEGIN
    SELECT RAISE(ABORT, 'Limite massimo di amministratori raggiunto');
END;

CREATE TRIGGER trg_limite_admin_update
BEFORE UPDATE OF ruolo ON utente
WHEN NEW.ruolo = 'admin' AND OLD.ruolo <> 'admin'
 AND (SELECT COUNT(*) FROM utente WHERE ruolo = 'admin') >= {MAX_AMMINISTRATORI}
BEGIN
    SELECT RAISE(ABORT, 'Limite massimo di amministratori raggiunto');
END;
"""


class _Connessione(sqlite3.Connection):
    """Connessione che si CHIUDE all'uscita dal blocco 'with'.

    Il comportamento predefinito di sqlite3 fa solo commit/rollback e lascia
    la connessione aperta: ogni chiamata ne apriva una nuova senza chiuderla.
    Cosi' 'with get_connection() as conn:' continua a funzionare ovunque
    (anche in Server_GUI) ma senza lasciare connessioni aperte.
    """

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def get_connection() -> sqlite3.Connection:
    """Restituisce una connessione al DB attivando il controllo sulle chiavi esterne."""
    conn = sqlite3.connect(DB_PATH, factory=_Connessione)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _colonne(conn: sqlite3.Connection, tabella: str) -> set:
    return {riga[1] for riga in conn.execute(f"PRAGMA table_info({tabella})")}


def init_db() -> None:
    """Crea Dati_Accesso.sqlite se non esiste e porta lo schema all'ultima versione."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    appena_creato = not DB_PATH.exists()

    conn = get_connection()
    try:
        conn.executescript(SCHEMA)

        # Migrazioni per database creati da versioni precedenti
        if "ultimo_accesso" not in _colonne(conn, "utente"):
            conn.execute("ALTER TABLE utente ADD COLUMN ultimo_accesso TIMESTAMP")
        if "timestamp" not in _colonne(conn, "log_accessi"):
            conn.execute("ALTER TABLE log_accessi ADD COLUMN timestamp TEXT")

        conn.executescript(TRIGGER_LIMITE_ADMIN)
        conn.commit()
    finally:
        conn.close()

    if appena_creato:
        # Il file contiene hash di password: leggibile solo dal proprietario
        # (su Windows questa chiamata ha effetto limitato).
        try:
            os.chmod(DB_PATH, 0o600)
        except OSError:
            pass
        logger.info("Creato nuovo database in %s", DB_PATH)


# --- SICUREZZA PASSWORD ---

def cifra_password(password: str) -> str:
    """Cifra la password con un salt casuale.

    Usa argon2 se installato (pacchetto argon2-cffi), altrimenti PBKDF2-HMAC-SHA256.

    Returns:
        Hash da salvare nel database, in uno di questi formati:
        - '$argon2id$...'                               (argon2)
        - 'pbkdf2_sha256$iterazioni$salt_hex$hash_hex'  (riserva)
    """
    if _argon2 is not None:
        return _argon2.hash(password)

    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ITERAZIONI)
    return f"pbkdf2_sha256${PBKDF2_ITERAZIONI}${salt.hex()}${digest.hex()}"


def verifica_password(password_inserita: str, password_salvata: str) -> bool:
    """Confronta la password inserita con l'hash salvato nel DB.

    Riconosce tre formati: argon2, 'pbkdf2_sha256$...' e il vecchio 'salt:hash'.
    """
    try:
        if password_salvata.startswith("$argon2"):
            if _argon2 is None:
                logger.warning("Hash argon2 nel DB ma argon2-cffi non e' installato.")
                return False
            try:
                return _argon2.verify(password_salvata, password_inserita)
            except (VerificationError, ValueError):
                return False

        if password_salvata.startswith("pbkdf2_sha256$"):
            _, iterazioni, salt_hex, hash_hex = password_salvata.split("$")
            iterazioni = int(iterazioni)
        else:
            salt_hex, hash_hex = password_salvata.split(":")
            iterazioni = PBKDF2_ITERAZIONI_LEGACY

        nuovo = hashlib.pbkdf2_hmac(
            'sha256', password_inserita.encode('utf-8'),
            bytes.fromhex(salt_hex), iterazioni
        )
        # Confronto a tempo costante (non '==') per evitare timing attack
        return hmac.compare_digest(nuovo.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def hash_da_aggiornare(password_salvata: str) -> bool:
    """True se l'hash salvato usa un formato o parametri piu' deboli di quelli attuali."""
    if _argon2 is not None:
        if password_salvata.startswith("$argon2"):
            return _argon2.check_needs_rehash(password_salvata)
        return True
    return "$" not in password_salvata  # vecchio formato 'salt:hash'


# Hash di comodo: serve a impiegare lo stesso tempo anche quando lo username
# non esiste, cosi' non si capisce dai tempi di risposta quali utenti ci sono.
_HASH_FITTIZIO = cifra_password(os.urandom(16).hex())


# --- OPERAZIONI PER IL SERVER ---

def _registra_log(cursor: sqlite3.Cursor, utente_id: Optional[int], ip: str, esito: int) -> None:
    """Scrive un tentativo di accesso in log_accessi, con data e ora."""
    cursor.execute(
        "INSERT INTO log_accessi (utente_id, indirizzo_ip, timestamp, esito) "
        "VALUES (?, ?, datetime('now', 'localtime'), ?)",
        (utente_id, ip, esito)
    )


def registra_utente(username: str, password: str, ruolo: str = 'client') -> bool:
    """Registra un nuovo utente.

    Returns:
        True se la registrazione ha successo, False se lo username esiste gia'
        (o se si chiede il ruolo 'admin' ma il limite MAX_AMMINISTRATORI e' raggiunto).

    Raises:
        ValueError: se il ruolo non e' 'client' o 'admin'.
    """
    if ruolo not in RUOLI_VALIDI:
        raise ValueError(f"Ruolo non valido: {ruolo!r}")

    pwd_cifrata = cifra_password(password)
    try:
        with get_connection() as conn:  # commit automatico all'uscita
            conn.execute(
                "INSERT INTO utente (username, password_hash, ruolo) VALUES (?, ?, ?)",
                (username, pwd_cifrata, ruolo)
            )
        return True
    except sqlite3.IntegrityError:
        return False


def verifica_login(username: str, password: str, ip_client: str = "Sconosciuto") -> Dict[str, Any]:
    """Verifica le credenziali e registra il tentativo in log_accessi.

    Il messaggio di errore e' lo stesso per username inesistente e password
    errata, cosi' non si puo' scoprire quali utenti sono registrati.
    Il ban viene comunicato solo a chi conosce la password corretta.

    Returns:
        Dict con chiavi: 'successo' (bool), 'messaggio' (str), 'ruolo' (str|None).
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
            verifica_password(password, _HASH_FITTIZIO)
            _registra_log(cursor, None, ip_client, 0)
            return {"successo": False, "messaggio": MSG_CREDENZIALI, "ruolo": None}

        utente_id, pwd_salvata, ruolo, stato_ban = riga

        # 2. Password
        if not verifica_password(password, pwd_salvata):
            _registra_log(cursor, utente_id, ip_client, 0)
            return {"successo": False, "messaggio": MSG_CREDENZIALI, "ruolo": None}

        # 3. Ban (controllato dopo la password)
        if stato_ban == 1:
            _registra_log(cursor, utente_id, ip_client, 0)
            return {"successo": False, "messaggio": "Account bannato dal server", "ruolo": None}

        # 4. Accesso riuscito (aggiorna l'hash se usa un formato piu' debole)
        if hash_da_aggiornare(pwd_salvata):
            cursor.execute(
                "UPDATE utente SET password_hash = ? WHERE id_utente = ?",
                (cifra_password(password), utente_id)
            )
        cursor.execute(
            "UPDATE utente SET ultimo_accesso = datetime('now', 'localtime') WHERE id_utente = ?",
            (utente_id,)
        )
        _registra_log(cursor, utente_id, ip_client, 1)
        return {"successo": True, "messaggio": "Login effettuato", "ruolo": ruolo}


def imposta_ban(username: str, stato: int) -> Dict[str, Any]:
    """Imposta stato_ban (1 = bannato, 0 = sbannato) per un utente.

    Returns:
        Dict con chiavi: 'successo' (bool), 'messaggio' (str).
    """
    if stato not in (0, 1):
        return {"successo": False, "messaggio": "Stato ban non valido (usa 0 o 1)."}

    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE utente SET stato_ban = ? WHERE username = ?",
            (stato, username)
        )
        if cursor.rowcount == 0:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}
        return {
            "successo": True,
            "messaggio": f"Stato dell'utente '{username}' aggiornato a {'Bannato' if stato == 1 else 'Sbannato'}."
        }


def esiste_amministratore() -> bool:
    """True se nel database esiste gia' almeno un utente con ruolo 'admin'."""
    with get_connection() as conn:
        riga = conn.execute(
            "SELECT EXISTS(SELECT 1 FROM utente WHERE ruolo = 'admin')"
        ).fetchone()
        return bool(riga[0])


def conta_amministratori() -> int:
    """Restituisce il numero di amministratori registrati."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'"
        ).fetchone()[0]


def admin_registrabile() -> bool:
    """True se c'e' ancora posto per un nuovo amministratore (limite MAX_AMMINISTRATORI)."""
    return conta_amministratori() < MAX_AMMINISTRATORI


def elimina_utente(username_da_eliminare: str) -> Dict[str, Any]:
    """Elimina un utente (client o admin) in base allo username.

    Impedisce la cancellazione se e' l'ultimo amministratore rimasto.

    Returns:
        Dict con chiavi: 'successo' (bool), 'messaggio' (str).
    """
    with get_connection() as conn:
        cursor = conn.cursor()

        # 1. Recupera ID e ruolo dell'utente
        cursor.execute(
            "SELECT id_utente, ruolo FROM utente WHERE username = ?",
            (username_da_eliminare,)
        )
        riga = cursor.fetchone()
        if not riga:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}

        utente_id, ruolo = riga

        # 2. Se e' admin, verifica che non sia l'ultimo rimasto
        if ruolo == 'admin':
            cursor.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'")
            if cursor.fetchone()[0] <= 1:
                return {"successo": False, "messaggio": "Impossibile eliminare l'unico amministratore del sistema!"}

        # 3. Elimina i log associati (chiave esterna) e poi l'utente
        cursor.execute("DELETE FROM log_accessi WHERE utente_id = ?", (utente_id,))
        cursor.execute("DELETE FROM utente WHERE id_utente = ?", (utente_id,))

        if cursor.rowcount == 0:
            return {"successo": False, "messaggio": "Errore: impossibile eliminare l'utente (nessuna riga modificata)."}

        return {"successo": True, "messaggio": f"Utente '{username_da_eliminare}' eliminato con successo."}


def ottieni_tutti_gli_utenti() -> List[Tuple[str, str, int, Optional[str]]]:
    """Restituisce tutti gli utenti come tuple (username, ruolo, stato_ban, ultimo_accesso)."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT username, ruolo, stato_ban, ultimo_accesso FROM utente"
        ).fetchall()


# Crea il database (se manca) all'importazione del modulo
init_db()