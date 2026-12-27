# Changelog

All notable changes to CommNode are documented here. This project follows [Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-12-24

First stable release. Complete redesign of the GUI, authentication and network protocol.

### Added

- **CustomTkinter design system** (`GUI/Components/theme.py`, `widgets.py`, `style.py`): dark/light palettes, cards, action buttons, labeled entries with password visibility toggle, strength meter, status badges, chat bubbles, tooltips, toast notifications and a thread-safe `UIDispatcher`.
- **CustomTkinter authentication window** (`GUI/Auth_GUI.py`): login, registration, inline validation, live password strength, administrator slot indicator, theme switch and signed session issuance.
- **CustomTkinter encrypted chat** (`GUI/Client_GUI.py`): automatic LAN discovery or manual IP, first-use server fingerprint confirmation, status badge, scrollable chat bubbles and clean disconnect/logout.
- **CustomTkinter administrator dashboard** (`GUI/Server_GUI.py`): KPI cards, start/stop server control, real-time event log, connected client list, user search/ban/unban/delete and access log viewer.
- **Centralized configuration** (`Core/config.py`): environment overrides for paths, ports, security parameters and appearance.
- **Cryptographic core** (`Core/crypto.py`): Argon2id password hashing, legacy PBKDF2 verification, X25519 ECDH, Ed25519 signatures, HKDF-SHA256, HMAC-SHA256 and AES-256-GCM with sequence-number AAD/replay protection.
- **Strict JSON protocol** (`Core/protocol.py`): validated envelopes, duplicate-key rejection, length-prefixed frames, upgradeable `JSONChannel`.
- **Server identity and sessions** (`Core/session.py`): persistent 0600 Ed25519 identity key, SHA-256 fingerprint, signed short-lived tokens and channel-bound HMAC proofs.
- **Hardened database layer** (`DB/connection.py`): schema v1 with `audit_eventi`, WAL mode, 0600 permissions, Argon2id migration, username/password policy, per-account/IP lockouts, generic auth errors, ban/delete protections and admin-limit triggers.
- **Encrypted server** (`Server/Server.py`): signed handshake, encrypted JSON chat relay, presence events, ping/pong, rate limiting and JSON UDP discovery.
- **Encrypted client** (`Client/Client.py`): JSON UDP discovery, Ed25519 signature + fingerprint verification (pinning/TOFU), encrypted auth/chat, fail-closed trust policy and callback dispatch.
- **Comprehensive `unittest` suite** (93 tests) covering configuration, crypto, protocol, sessions, database, server, client, GUI components, auth/chat/admin windows, startup restart and full-stack end-to-end flows.
- **Documentation**: rewritten `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`; added `CHANGELOG.md`, `docs/PROTOCOL.md` and `.dockerignore`.

### Changed

- Cross-platform support for Windows and macOS: OS-specific default data directories (`%LOCALAPPDATA%\CommNode`, `~/Library/Application Support/CommNode`), platform-aware logout restart, native Tk fonts and Windows DPI awareness, BMP-safe UI symbols, explicit IPv4 discovery bind, and POSIX-only `0600` chmod calls.
- Wire format is now **JSON** instead of plaintext newline-delimited strings; all post-handshake application traffic is AES-256-GCM encrypted.
- Passwords are now stored as Argon2id PHC strings; 0.0.x PBKDF2 hashes are migrated transparently at login.
- Roles now use `client` / `admin` with at most two active administrators enforced by triggers.
- Local IP detection uses a documentation-only RFC 5737 address (`192.0.2.1`) with no external packets sent.

### Fixed

- **Auth window initialization and layout (`GUI/Auth_GUI.py`)**: initialized `_closing` before `_center_window()` to prevent startup `AttributeError`, calibrated dynamic sizing (`480x640` for welcome/login and `500x760` for registration) with inner card padding, and ensured clean teardown.
- **Cross-platform restart (`main.py`)**: switched logout restarts to isolated `subprocess.Popen` sessions across POSIX and Windows.
- **User deletion foreign key error (`DB/connection.py`)**: set `log_accessi.utente_id` to `NULL` inside the deletion transaction before removing the user row to avoid `sqlite3.IntegrityError` on existing databases.
- **Test suite alignment (`test/`)**: updated mock patching (`os.name`/`os.chmod`, `ctypes.windll`), teardown handlers, and static type narrowing assertions across the suite.

### Removed

- Obsolete broken scripts `test/Test_Client.py` and `test/Test_Server.py` (replaced by the integration and end-to-end suite).
- Tracked `__pycache__/*.pyc` artifacts.

### Security

- Server identity is verified by Ed25519 signature and SHA-256 fingerprint before any credentials are sent.
- Discovery never auto-pins a server; unauthenticated fingerprint hints require out-of-band confirmation.
- Session tokens are bound to the exact ECDH handshake transcript and rechecked against live ban status.

## [0.0.4]

- Legacy Tkinter GUI, plaintext TCP text broadcast, PBKDF2-SHA256 SQLite authentication and basic UDP discovery.
