"""Centralized configuration for CommNode 1.0.0.

All runtime settings can be overridden with environment variables so that the
same build works for local development, LAN deployment and automated tests.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

VERSION = "1.0.0"
PROTOCOL_VERSION = 1

APP_NAME = "CommNode"
DATA_DIRNAME = "CommNode"
DISCOVER_MAGIC = b"COMMNODE_DISCOVER_V1"

# --- Directories and files -------------------------------------------------

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent


def get_default_data_dir() -> Path:
    """Return the OS-appropriate default directory for persistent data.

    - Windows: ``%LOCALAPPDATA%\\CommNode`` (or ``~/AppData/Local/CommNode``)
    - macOS: ``~/Library/Application Support/CommNode``
    - Linux / other Unix: ``BASE_DIR/DB`` (preserves 0.0.x/1.0.0 layouts and
      Docker deployments that set ``COMMNODE_DATA_DIR`` explicitly)
    """
    if sys.platform == "win32":
        local_appdata = os.getenv("LOCALAPPDATA")
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / DATA_DIRNAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / DATA_DIRNAME
    return BASE_DIR / "DB"


def get_data_dir() -> Path:
    """Directory containing persistent application data (DB, identity key)."""
    override = os.getenv("COMMNODE_DATA_DIR")
    return Path(override).expanduser() if override else get_default_data_dir()


def get_db_path() -> Path:
    """Path of the SQLite user database."""
    override = os.getenv("COMMNODE_DB_PATH")
    return Path(override).expanduser() if override else get_data_dir() / "Dati_Accesso.sqlite"


def get_server_key_path() -> Path:
    """Path of the server Ed25519 identity key (created on first use)."""
    override = os.getenv("COMMNODE_SERVER_KEY_PATH")
    return Path(override).expanduser() if override else get_data_dir() / "server_identity.key"


# --- Network ---------------------------------------------------------------


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def get_tcp_port() -> int:
    return _env_int("COMMNODE_TCP_PORT", 5000, 1, 65535)


def get_discovery_port() -> int:
    return _env_int("COMMNODE_DISCOVERY_PORT", 5001, 1, 65535)


def get_bind_ip() -> str:
    return os.getenv("COMMNODE_BIND_IP", "0.0.0.0")


def get_rate_limit_seconds() -> float:
    return _env_float("COMMNODE_RATE_LIMIT", 0.5, 0.0, 60.0)


def get_channel_timeout_seconds() -> float:
    return _env_float("COMMNODE_CHANNEL_TIMEOUT", 10.0, 0.1, 300.0)


TCP_PORT = get_tcp_port()
DISCOVERY_PORT = get_discovery_port()
SERVER_BIND_IP = get_bind_ip()

MAX_FRAME_BYTES = 64 * 1024       # Maximum size of one encrypted frame on the wire
MAX_MESSAGE_BYTES = 16 * 1024     # Maximum size of one serialized JSON envelope
MAX_CHAT_TEXT_LEN = 4096          # Maximum length of a chat message body
RATE_LIMIT_SECONDS = get_rate_limit_seconds()
CHANNEL_TIMEOUT_SECONDS = get_channel_timeout_seconds()

# --- Authentication and sessions ------------------------------------------

MAX_AMMINISTRATORI = 2
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 32


def get_max_login_attempts() -> int:
    return _env_int("COMMNODE_MAX_LOGIN_ATTEMPTS", 5, 1, 100)


def get_login_lockout_seconds() -> int:
    return _env_int("COMMNODE_LOGIN_LOCKOUT", 900, 10, 86400)


def get_session_ttl_seconds() -> int:
    return _env_int("COMMNODE_SESSION_TTL", 8 * 3600, 60, 7 * 24 * 3600)


MAX_LOGIN_ATTEMPTS = get_max_login_attempts()
LOGIN_LOCKOUT_SECONDS = get_login_lockout_seconds()
SESSION_TTL_SECONDS = get_session_ttl_seconds()

# Argon2id parameters (OWASP recommended baseline: 19 MiB, 2 iterations, 1 lane).
ARGON2_TIME_COST = 2
ARGON2_MEMORY_COST = 19456  # KiB
ARGON2_PARALLELISM = 1
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

# Compatibility constants for migrating legacy 0.0.x accounts.
PBKDF2_ITERAZIONI_LEGACY = 100_000
RUOLI_VALIDI = ("client", "admin")
MSG_CREDENZIALI = "Credenziali non valide"