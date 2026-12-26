"""SQLite persistence and hardened authentication for CommNode 1.0.0.

Security highlights:
- Argon2id password hashing (with transparent migration of 0.0.x hashes).
- Strict username/password validation and case-insensitive unique usernames.
- Generic error messages against user enumeration + dummy hash verification.
- Per-account and per-IP brute-force lockouts with audit logging.
- Database-level enforcement of the maximum number of administrators.
- HMAC-signed session tokens bound to the encrypted network handshake.
- Connections always close at the end of ``with get_connection() as conn``.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from Core import config, crypto
from Core.session import ServerIdentity, SessionManager

logger = logging.getLogger(__name__)

# Backward-compatible aliases used by older modules.
DB_PATH = config.get_db_path()
MAX_AMMINISTRATORI = config.MAX_AMMINISTRATORI
MSG_CREDENZIALI = config.MSG_CREDENZIALI
RUOLI_VALIDI = config.RUOLI_VALIDI

_SCHEMA_VERSION = "1.0.0"

SCHEMA = """
CREATE TABLE IF NOT EXISTS utente (
    id_utente INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    ruolo TEXT NOT NULL DEFAULT 'client' CHECK (ruolo IN ('client', 'admin')),
    stato_ban INTEGER NOT NULL DEFAULT 0 CHECK (stato_ban IN (0, 1)),
    ultimo_accesso TEXT,
    creato_il TEXT NOT NULL,
    tentativi_falliti INTEGER NOT NULL DEFAULT 0 CHECK (tentativi_falliti >= 0),
    bloccato_fino_a TEXT
);

CREATE TABLE IF NOT EXISTS log_accessi (
    id_log_accessi INTEGER PRIMARY KEY AUTOINCREMENT,
    utente_id INTEGER,
    username TEXT,
    indirizzo_ip TEXT,
    timestamp TEXT NOT NULL,
    esito INTEGER NOT NULL CHECK (esito IN (0, 1)),
    motivo TEXT,
    FOREIGN KEY (utente_id) REFERENCES utente(id_utente) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS audit_eventi (
    id_evento INTEGER PRIMARY KEY AUTOINCREMENT,
    evento TEXT NOT NULL,
    username TEXT,
    indirizzo_ip TEXT,
    dettagli TEXT,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    chiave TEXT PRIMARY KEY,
    valore TEXT NOT NULL
);
"""

INDICI = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_username_nocase
    ON utente(username COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_ruolo ON utente(ruolo);
CREATE INDEX IF NOT EXISTS idx_log_utente ON log_accessi(utente_id);
CREATE INDEX IF NOT EXISTS idx_log_ip_data ON log_accessi(indirizzo_ip, timestamp);
CREATE INDEX IF NOT EXISTS idx_audit_data ON audit_eventi(timestamp);
"""

_session_manager: Optional[SessionManager] = None
_hash_fittizio_cache: Optional[str] = None


def _get_hash_fittizio() -> str:
    global _hash_fittizio_cache
    if _hash_fittizio_cache is None:
        _hash_fittizio_cache = crypto.hash_password(crypto.secure_random(32).hex())
    return _hash_fittizio_cache


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _build_trigger_limite_admin(max_admin: int) -> str:
    safe_max = max(1, int(max_admin))
    return f"""
DROP TRIGGER IF EXISTS trg_limite_admin_insert;
DROP TRIGGER IF EXISTS trg_limite_admin_update;

CREATE TRIGGER trg_limite_admin_insert
BEFORE INSERT ON utente
WHEN NEW.ruolo = 'admin'
 AND (SELECT COUNT(*) FROM utente WHERE ruolo = 'admin') >= {safe_max}
BEGIN
    SELECT RAISE(ABORT, 'Limite massimo di amministratori raggiunto');
END;

CREATE TRIGGER trg_limite_admin_update
BEFORE UPDATE OF ruolo ON utente
WHEN NEW.ruolo = 'admin' AND OLD.ruolo <> 'admin'
 AND (SELECT COUNT(*) FROM utente WHERE ruolo = 'admin') >= {safe_max}
BEGIN
    SELECT RAISE(ABORT, 'Limite massimo di amministratori raggiunto');
END;
"""


class _Connessione(sqlite3.Connection):
    """Connection that closes itself when leaving the ``with`` block."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def get_connection(immediate: bool = False) -> sqlite3.Connection:
    """Open a connection to the active DB with FK enforcement and busy timeout."""
    path = config.get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    timeout = config.get_channel_timeout_seconds() if hasattr(config, "get_channel_timeout_seconds") else 5.0
    conn = sqlite3.connect(
        path,
        factory=_Connessione,
        timeout=min(max(timeout, 5.0), 30.0),
        isolation_level=None if immediate else "",
    )
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if immediate:
        conn.execute("BEGIN IMMEDIATE;")
    return conn


def _colonne(conn: sqlite3.Connection, tabella: str) -> set[str]:
    return {riga[1] for riga in conn.execute(f"PRAGMA table_info({tabella})")}


def _migra_schema(conn: sqlite3.Connection) -> None:
    """Upgrade a 0.0.x database to the 1.0.0 schema without losing accounts."""
    now = _now_str()
    colonne_utente = _colonne(conn, "utente")
    if "creato_il" not in colonne_utente:
        conn.execute("ALTER TABLE utente ADD COLUMN creato_il TEXT")
        conn.execute("UPDATE utente SET creato_il = ? WHERE creato_il IS NULL", (now,))
    if "tentativi_falliti" not in colonne_utente:
        conn.execute("ALTER TABLE utente ADD COLUMN tentativi_falliti INTEGER NOT NULL DEFAULT 0")
    if "bloccato_fino_a" not in colonne_utente:
        conn.execute("ALTER TABLE utente ADD COLUMN bloccato_fino_a TEXT")

    colonne_log = _colonne(conn, "log_accessi")
    if "data_ora" in colonne_log and "timestamp" not in colonne_log:
        conn.execute("ALTER TABLE log_accessi ADD COLUMN timestamp TEXT")
        conn.execute("UPDATE log_accessi SET timestamp = data_ora WHERE timestamp IS NULL")
        colonne_log.add("timestamp")
    if "timestamp" not in colonne_log:
        conn.execute("ALTER TABLE log_accessi ADD COLUMN timestamp TEXT")
        conn.execute("UPDATE log_accessi SET timestamp = ? WHERE timestamp IS NULL", (now,))
    if "username" not in colonne_log:
        conn.execute("ALTER TABLE log_accessi ADD COLUMN username TEXT")
    if "motivo" not in colonne_log:
        conn.execute("ALTER TABLE log_accessi ADD COLUMN motivo TEXT")


def init_db() -> None:
    """Create/migrate the SQLite database and enforce restrictive permissions."""
    path = config.get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    appena_creato = not path.exists()

    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(SCHEMA)
        _migra_schema(conn)
        conn.executescript(INDICI)
        conn.executescript(_build_trigger_limite_admin(config.MAX_AMMINISTRATORI))
        conn.execute(
            "INSERT INTO meta (chiave, valore) VALUES ('schema_version', ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (_SCHEMA_VERSION,),
        )
        conn.commit()
    finally:
        conn.close()

    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
            for suffix in ("-wal", "-shm"):
                extra = path.with_name(path.name + suffix)
                if extra.exists():
                    os.chmod(extra, 0o600)
        except OSError:
            pass
    if appena_creato:
        logger.info("Creato database 1.0.0 in %s", path)


def set_session_manager(manager: Optional[SessionManager]) -> None:
    """Inject a SessionManager (used by the server and by tests)."""
    global _session_manager
    _session_manager = manager


def get_session_manager() -> SessionManager:
    """Return the active SessionManager, creating the identity key lazily."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager(ServerIdentity.load_or_create())
    return _session_manager


# --- Helpers ---------------------------------------------------------------

def _registra_log(
    cursor: sqlite3.Cursor,
    utente_id: Optional[int],
    username: Optional[str],
    ip: str,
    esito: int,
    motivo: Optional[str] = None,
) -> None:
    cursor.execute(
        "INSERT INTO log_accessi (utente_id, username, indirizzo_ip, timestamp, esito, motivo) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (utente_id, username, ip, _now_str(), esito, motivo),
    )


def registra_evento(
    evento: str,
    username: Optional[str] = None,
    ip: str = "Sconosciuto",
    dettagli: str = "",
    conn: Optional[sqlite3.Connection] = None,
) -> None:
    """Append a structured security audit event (optionally in an open transaction)."""
    if conn is None:
        with get_connection() as own_conn:
            registra_evento(evento, username, ip, dettagli, conn=own_conn)
        return
    conn.execute(
        "INSERT INTO audit_eventi (evento, username, indirizzo_ip, dettagli, timestamp) "
        "VALUES (?, ?, ?, ?, ?)",
        (evento, username, ip, dettagli, _now_str()),
    )


def _parse_timestamp(valore: Optional[str]) -> Optional[datetime]:
    if not valore:
        return None
    try:
        return datetime.strptime(valore, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        try:
            return datetime.fromisoformat(valore)
        except ValueError:
            return None


def _ip_temporaneamente_bloccato(conn: sqlite3.Connection, ip: str) -> bool:
    """Block an IP after too many failed logins across different usernames."""
    soglia = config.get_max_login_attempts() * 4
    finestra = (datetime.now() - timedelta(seconds=config.get_login_lockout_seconds())).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    fallimenti = conn.execute(
        "SELECT COUNT(*) FROM log_accessi "
        "WHERE indirizzo_ip = ? AND esito = 0 AND timestamp >= ?",
        (ip, finestra),
    ).fetchone()[0]
    return fallimenti >= soglia


# --- Public API ------------------------------------------------------------

def registra_utente(
    username: str, password: str, ruolo: str = "client", ip_client: str = "Sconosciuto"
) -> Dict[str, Any]:
    """Register a new user with Argon2id hashing and strict validation."""
    ok, msg = crypto.validate_username(username)
    if not ok:
        return {"successo": False, "messaggio": msg}
    pulito = crypto.normalize_username(username)
    ok, msg = crypto.validate_password_strength(password)
    if not ok:
        return {"successo": False, "messaggio": msg}
    if ruolo not in config.RUOLI_VALIDI:
        return {"successo": False, "messaggio": "Ruolo non valido."}

    pwd_cifrata = crypto.hash_password(password)
    try:
        with get_connection(immediate=True) as conn:
            cursor = conn.execute(
                "INSERT INTO utente (username, password_hash, ruolo, creato_il) VALUES (?, ?, ?, ?)",
                (pulito, pwd_cifrata, ruolo, _now_str()),
            )
            utente_id = cursor.lastrowid
            registra_evento("registrazione", pulito, ip_client, f"ruolo={ruolo}", conn=conn)
        return {
            "successo": True,
            "messaggio": f"Account '{pulito}' registrato come {ruolo.upper()}.",
            "utente_id": utente_id,
        }
    except sqlite3.IntegrityError:
        return {"successo": False, "messaggio": "Lo username scelto esiste già o limite raggiunto."}


def verifica_login(
    username: str, password: str, ip_client: str = "Sconosciuto"
) -> Dict[str, Any]:
    """Verify credentials, apply lockouts and issue an HMAC-signed session token."""
    username_valid = crypto.validate_username(username)[0]
    lookup = crypto.normalize_username(username) if username_valid else "__invalid__"

    with get_connection(immediate=True) as conn:
        cursor = conn.cursor()

        if _ip_temporaneamente_bloccato(conn, ip_client):
            crypto.verify_password(password, _get_hash_fittizio())
            _registra_log(cursor, None, lookup if username_valid else None, ip_client, 0, "ip_bloccato")
            return {
                "successo": False,
                "messaggio": "Troppi tentativi falliti da questo indirizzo. Riprova più tardi.",
                "ruolo": None,
                "token": None,
            }

        cursor.execute(
            "SELECT id_utente, username, password_hash, ruolo, stato_ban, "
            "tentativi_falliti, bloccato_fino_a FROM utente WHERE username = ? COLLATE NOCASE",
            (lookup,),
        )
        riga = cursor.fetchone()

        if riga is None:
            crypto.verify_password(password, _get_hash_fittizio())
            _registra_log(cursor, None, lookup if username_valid else None, ip_client, 0, "utente_inesistente")
            return {
                "successo": False, "messaggio": config.MSG_CREDENZIALI,
                "ruolo": None, "token": None,
            }

        (
            utente_id, nome_reale, pwd_salvata, ruolo, stato_ban,
            tentativi_falliti, bloccato_fino_a,
        ) = riga

        valida = crypto.verify_password(password, pwd_salvata)
        if not valida and (pwd_salvata.startswith("pbkdf2_sha256$") or ":" in pwd_salvata):
            valida = crypto.verify_legacy_pbkdf2(password, pwd_salvata)

        if not valida:
            tentativi_falliti += 1
            bloccato_fino = None
            motivo = "password_errata"
            max_tentativi = config.get_max_login_attempts()
            lockout_sec = config.get_login_lockout_seconds()
            if tentativi_falliti >= max_tentativi:
                bloccato_fino = (datetime.now() + timedelta(seconds=lockout_sec)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                tentativi_falliti = 0
                motivo = "account_bloccato"
            cursor.execute(
                "UPDATE utente SET tentativi_falliti = ?, bloccato_fino_a = ? WHERE id_utente = ?",
                (tentativi_falliti, bloccato_fino, utente_id),
            )
            _registra_log(cursor, utente_id, nome_reale, ip_client, 0, motivo)
            if motivo == "account_bloccato":
                return {
                    "successo": False,
                    "messaggio": (
                        f"Troppi tentativi falliti: account bloccato per "
                        f"{lockout_sec // 60} minuti."
                    ),
                    "ruolo": None,
                    "token": None,
                }
            return {
                "successo": False, "messaggio": config.MSG_CREDENZIALI,
                "ruolo": None, "token": None,
            }

        scadenza = _parse_timestamp(bloccato_fino_a)
        if scadenza and scadenza > datetime.now():
            _registra_log(cursor, utente_id, nome_reale, ip_client, 0, "account_bloccato")
            secondi = max(1, int((scadenza - datetime.now()).total_seconds()))
            return {
                "successo": False,
                "messaggio": f"Account temporaneamente bloccato ({secondi} secondi rimanenti).",
                "ruolo": None,
                "token": None,
            }

        if stato_ban == 1:
            _registra_log(cursor, utente_id, nome_reale, ip_client, 0, "bannato")
            return {
                "successo": False, "messaggio": "Account bannato dal server.",
                "ruolo": None, "token": None,
            }

        if crypto.needs_rehash(pwd_salvata):
            cursor.execute(
                "UPDATE utente SET password_hash = ? WHERE id_utente = ?",
                (crypto.hash_password(password), utente_id),
            )
            registra_evento("migrazione_hash", nome_reale, ip_client, "argon2id", conn=conn)

        cursor.execute(
            "UPDATE utente SET tentativi_falliti = 0, bloccato_fino_a = NULL, "
            "ultimo_accesso = ? WHERE id_utente = ?",
            (_now_str(), utente_id),
        )
        _registra_log(cursor, utente_id, nome_reale, ip_client, 1, "ok")

    sessione = get_session_manager().issue(utente_id, nome_reale, ruolo)
    registra_evento("login", nome_reale, ip_client, f"session={sessione['jti']}")
    return {
        "successo": True,
        "messaggio": "Login effettuato",
        "ruolo": ruolo,
        "utente_id": utente_id,
        "username": nome_reale,
        "token": sessione["token"],
        "expires_at": sessione["expires_at"],
    }


def utente_attivo(username: str) -> Optional[Dict[str, Any]]:
    """Return user record if present and not banned, else None."""
    if not isinstance(username, str) or not username.strip():
        return None
    pulito = crypto.normalize_username(username)
    with get_connection() as conn:
        riga = conn.execute(
            "SELECT id_utente, username, ruolo, stato_ban FROM utente WHERE username = ? COLLATE NOCASE",
            (pulito,),
        ).fetchone()
    if not riga or riga[3] == 1:
        return None
    return {"id_utente": riga[0], "username": riga[1], "ruolo": riga[2]}


def verifica_token_sessione(token: str) -> Optional[Dict[str, Any]]:
    """Validate a signed session token against the live user database."""
    payload = get_session_manager().verify(token)
    if payload is None:
        return None
    utente = utente_attivo(str(payload["u"]))
    if utente is None or utente["ruolo"] != payload["r"]:
        return None
    return {**utente, "jti": payload["jti"], "exp": payload["exp"]}


def imposta_ban(
    username: str, stato: int, ip_client: str = "Sconosciuto"
) -> Dict[str, Any]:
    """Ban/unban a user; never allow banning the sole remaining administrator."""
    if stato not in (0, 1):
        return {"successo": False, "messaggio": "Stato ban non valido (usa 0 o 1)."}
    if not isinstance(username, str) or not username.strip():
        return {"successo": False, "messaggio": "Utente non trovato nel database."}
    pulito = crypto.normalize_username(username)

    with get_connection(immediate=True) as conn:
        riga = conn.execute(
            "SELECT id_utente, ruolo FROM utente WHERE username = ? COLLATE NOCASE",
            (pulito,),
        ).fetchone()
        if not riga:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}
        utente_id, ruolo = riga
        if stato == 1 and ruolo == "admin":
            n_admin = conn.execute(
                "SELECT COUNT(*) FROM utente WHERE ruolo = 'admin' AND stato_ban = 0"
            ).fetchone()[0]
            if n_admin <= 1:
                return {
                    "successo": False,
                    "messaggio": "Impossibile bannare l'unico amministratore attivo.",
                }
        conn.execute(
            "UPDATE utente SET stato_ban = ?, tentativi_falliti = 0, bloccato_fino_a = NULL "
            "WHERE id_utente = ?",
            (stato, utente_id),
        )
    registra_evento("ban" if stato == 1 else "unban", pulito, ip_client)
    return {
        "successo": True,
        "messaggio": f"Stato dell'utente '{pulito}' aggiornato a "
        f"{'Bannato' if stato == 1 else 'Sbannato'}.",
    }


def conta_amministratori() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'").fetchone()[0]


def esiste_amministratore() -> bool:
    return conta_amministratori() > 0


def admin_registrabile() -> bool:
    return conta_amministratori() < config.MAX_AMMINISTRATORI


def elimina_utente(
    username_da_eliminare: str, ip_client: str = "Sconosciuto"
) -> Dict[str, Any]:
    """Delete a user, protecting the last remaining administrator."""
    if not isinstance(username_da_eliminare, str) or not username_da_eliminare.strip():
        return {"successo": False, "messaggio": "Utente non trovato nel database."}
    pulito = crypto.normalize_username(username_da_eliminare)

    with get_connection(immediate=True) as conn:
        riga = conn.execute(
            "SELECT id_utente, ruolo FROM utente WHERE username = ? COLLATE NOCASE",
            (pulito,),
        ).fetchone()
        if not riga:
            return {"successo": False, "messaggio": "Utente non trovato nel database."}
        utente_id, ruolo = riga
        if ruolo == "admin":
            if conn.execute("SELECT COUNT(*) FROM utente WHERE ruolo = 'admin'").fetchone()[0] <= 1:
                return {
                    "successo": False,
                    "messaggio": "Impossibile eliminare l'unico amministratore del sistema!",
                }
        conn.execute("UPDATE log_accessi SET utente_id = NULL WHERE utente_id = ?", (utente_id,))
        cursor = conn.execute("DELETE FROM utente WHERE id_utente = ?", (utente_id,))
        if cursor.rowcount == 0:
            return {"successo": False, "messaggio": "Eliminazione non riuscita."}
    registra_evento("eliminazione_utente", pulito, ip_client, f"ruolo={ruolo}")
    return {
        "successo": True,
        "messaggio": f"Utente '{pulito}' eliminato con successo.",
    }


def ottieni_tutti_gli_utenti() -> List[Tuple[str, str, int, Optional[str]]]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT username, ruolo, stato_ban, ultimo_accesso FROM utente ORDER BY ruolo, username"
        ).fetchall()


def ottieni_log_accessi(limite: int = 50) -> List[Tuple[Any, ...]]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT id_log_accessi, utente_id, username, indirizzo_ip, timestamp, esito, motivo "
            "FROM log_accessi ORDER BY id_log_accessi DESC LIMIT ?",
            (max(1, min(int(limite), 500)),),
        ).fetchall()