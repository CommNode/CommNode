<div align="center">

# CommNode 1.0.0

**Encrypted LAN chat with a CustomTkinter interface, role-based Argon2id authentication and a strict JSON protocol.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![GUI](https://img.shields.io/badge/GUI-CustomTkinter-3B82F6)
![Crypto](https://img.shields.io/badge/Crypto-Argon2id%20%7C%20X25519%20%7C%20AES--256--GCM-22C55E)
![Protocol](https://img.shields.io/badge/Protocol-JSON%20over%20TCP%2FUDP-blue)
![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Version](https://img.shields.io/badge/Version-1.0.0-8B5CF6)
![License](https://img.shields.io/badge/License-MIT-green)

</div>

---

## Table of Contents

- [Overview](#overview)
- [What's New in 1.0.0](#whats-new-in-100)
- [Security Model](#security-model)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Technical Specifications](#technical-specifications)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Usage](#usage)
- [Authentication and Roles](#authentication-and-roles)
- [JSON Protocol](#json-protocol)
- [Testing](#testing)
- [Upgrading from 0.0.4](#upgrading-from-004)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)

---

## Overview

CommNode is a real-time local-network chat application written in Python. A multi-threaded TCP server relays messages between authenticated clients over an **AES-256-GCM encrypted channel** negotiated with ephemeral X25519 ECDH and bound to the server's Ed25519 identity. All application data is exchanged as **JSON objects** (not JSON files), framed with a 4-byte length prefix.

The graphical interface is built with **CustomTkinter** and offers a modern dark/light design shared by three windows: login/registration, encrypted chat, and the administrator dashboard. Accounts, login attempts and security events are persisted in SQLite.

## What's New in 1.0.0

| Area | 0.0.4 | 1.0.0 |
| --- | --- | --- |
| GUI | Classic Tkinter | CustomTkinter design system, dark/light themes, chat bubbles, toasts, KPI dashboard |
| Wire format | Plaintext newline-delimited text | Strict JSON envelopes, length-prefixed frames, encrypted after handshake |
| Passwords | PBKDF2-SHA256 | Argon2id (19 MiB / 2 iterations) with transparent legacy migration |
| Transport | Unauthenticated TCP | Ed25519 server identity + X25519 ECDH + HKDF-SHA256 + AES-256-GCM |
| Sessions | None | HMAC-SHA256 signed tokens bound to the handshake transcript |
| Identity trust | None | SHA-256 fingerprint pinning or first-use confirmation (TOFU) |
| Abuse protection | None | Per-account/IP lockouts, message rate limiting, replay protection |
| Audit | Login log only | Login log + structured `audit_eventi` table |
| Discovery | UDP broadcast text | JSON UDP datagrams carrying the server fingerprint |

## Security Model

- **Password storage**: Argon2id with a unique random salt per account; legacy 0.0.x PBKDF2 hashes are upgraded transparently on the next successful login.
- **Server authentication**: the server signs its ephemeral public key and nonce with a persistent Ed25519 key. Clients verify the signature and the SHA-256 fingerprint before sending any credentials.
- **Channel encryption**: X25519 ephemeral ECDH + HKDF-SHA256 derive independent AES-256-GCM keys for each direction. Every frame is authenticated with a sequence number and handshake transcript as AAD, preventing replay and cross-channel transplant.
- **Session binding**: the login token is HMAC-signed by the server and tied to the exact ECDH transcript via a channel proof. A stolen token cannot be replayed on a different connection, and live ban status is checked on every authentication.
- **Fail-closed trust**: discovery over UDP is unauthenticated and **never** auto-pins a server; the client requires either a pinned fingerprint (`COMMNODE_SERVER_FINGERPRINT`) or an explicit user confirmation.

See [SECURITY.md](SECURITY.md) for the full threat model and [docs/PROTOCOL.md](docs/PROTOCOL.md) for the wire specification.

## Architecture

```
                     JSON UDP discovery (fingerprint advertised)
                     ┌────────────────────────────────────────────┐
                     ▼                                            │
  ┌──────────────────────┐     Signed hello + X25519/AES-GCM      │
  │  Client_GUI          │ ◄────────────────────────────────────► │  Server_GUI
  │  (CustomTkinter)     │        JSON envelopes over TCP         │  (CustomTkinter)
  └─────────┬────────────┘                                        └─────────┬────────┘
            │                                                              │
  ┌─────────▼────────────┐                                        ┌─────────▼────────┐
  │ Client/Client.py     │                                        │ Server/Server.py │
  │ trust + channel      │                                        │ threads + relay  │
  └─────────┬────────────┘                                        └─────────┬────────┘
            │                 Core/crypto.py · Core/protocol.py             │
            │                 Core/session.py · Core/config.py              │
            └──────────────────────────┬───────────────────────────────────┘
                                       ▼
                        ┌──────────────────────────────┐
                        │ DB/connection.py  (SQLite)   │
                        │ users · access logs · audit  │
                        └──────────────────────────────┘
```

## Project Structure

```text
CommNode/
├── Core/                          # Shared, UI-independent core
│   ├── config.py                  # Environment-driven configuration
│   ├── crypto.py                  # Argon2id, X25519, Ed25519, HKDF, AES-GCM
│   ├── protocol.py                # JSON envelopes, validation, framed channel
│   └── session.py                 # Server identity, signed tokens, transcript
├── DB/
│   ├── __init__.py
│   └── connection.py              # SQLite schema, migrations, auth and audit
├── Client/
│   ├── Client.py                  # Discovery, trust verification, encrypted client
│   └── Get_IP_Address.py          # Local LAN IP resolution (no external traffic)
├── Server/
│   └── Server.py                  # Threaded encrypted server + JSON discovery
├── GUI/
│   ├── Auth_GUI.py                # Login / registration window
│   ├── Client_GUI.py              # Encrypted chat window
│   ├── Server_GUI.py              # Administrator dashboard
│   └── Components/
│       ├── theme.py               # Palettes, typography, tokens
│       ├── widgets.py             # Cards, buttons, entries, bubbles, UI dispatcher
│       └── style.py               # Compatibility aliases
├── test/                          # unittest suite (93 tests)
├── docs/
│   └── PROTOCOL.md                # Wire protocol specification
├── main.py                        # Official entry point
├── pyproject.toml
├── requirements.txt
├── dockerfile
├── .dockerignore
├── CHANGELOG.md
├── README.md
├── SECURITY.md
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
└── LICENSE
```

> `DB/Dati_Accesso.sqlite` and `DB/server_identity.key` are generated on first launch and excluded from version control.

## Technical Specifications

| Aspect | Details |
| --- | --- |
| Language | Python 3.10+ |
| GUI | CustomTkinter 5.2+ (dark / light appearance) |
| Network | TCP (default `5000`) + UDP discovery (default `5001`) |
| Wire format | 4-byte big-endian length prefix + UTF-8 JSON (AES-256-GCM after handshake) |
| Password hashing | Argon2id, 19 MiB memory, 2 iterations, 1 lane, 16-byte salt |
| Key exchange | Ephemeral X25519 + HKDF-SHA256 |
| Identity | Ed25519 signature, SHA-256 colon-separated fingerprint |
| Sessions | HMAC-SHA256 signed tokens, 8-hour default TTL, channel-bound |
| Database | SQLite with WAL mode and `0600` permissions on Unix (NTFS user-profile ACLs on Windows) |
| Platforms | Windows 10/11, macOS 12+, Linux (Python 3.10+) |
| Dependencies | `argon2-cffi`, `cryptography`, `customtkinter` |

## Getting Started

### Prerequisites

- Python 3.10 or newer on **Windows 10/11**, **macOS 12+** or **Linux**
- Tkinter runtime (bundled with the official Python installer on Windows and with python.org / Homebrew builds on macOS; on Linux install `python3-tk`)
- A graphical desktop session (X11/Wayland on Linux; an active user session on Windows/macOS)

```bash
# Debian / Ubuntu
sudo apt install python3-tk

# Fedora
sudo dnf install python3-tkinter

# macOS (if Tkinter is missing)
brew install python-tk
```

### Installation

```bash
git clone https://github.com/ciprianos-oss/CommNode.git
cd CommNode

python -m venv .venv
```

Activate the virtual environment for your shell:

```bash
# macOS / Linux (bash, zsh)
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

# Windows Command Prompt
.venv\Scripts\activate.bat
```

Then install the dependencies:

```bash
pip install -r requirements.txt
```

Alternatively, install the package itself with `pip install .` and launch `commnode`.

## Configuration

All settings can be overridden through environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `COMMNODE_DATA_DIR` | OS-specific (see below) | Directory for the database and identity key |
| `COMMNODE_DB_PATH` | `<data_dir>/Dati_Accesso.sqlite` | Explicit SQLite file path |
| `COMMNODE_SERVER_KEY_PATH` | `<data_dir>/server_identity.key` | Explicit Ed25519 identity key path |
| `COMMNODE_TCP_PORT` | `5000` | TCP chat port |
| `COMMNODE_DISCOVERY_PORT` | `5001` | UDP discovery port |
| `COMMNODE_BIND_IP` | `0.0.0.0` | Server bind address |
| `COMMNODE_SERVER_FINGERPRINT` | unset | Pinned `SHA256:...` server fingerprint |
| `COMMNODE_RATE_LIMIT` | `0.5` | Minimum seconds between client messages |
| `COMMNODE_MAX_LOGIN_ATTEMPTS` | `5` | Failed logins before temporary lockout |
| `COMMNODE_LOGIN_LOCKOUT` | `900` | Lockout duration in seconds |
| `COMMNODE_SESSION_TTL` | `28800` | Session token lifetime in seconds |
| `COMMNODE_APPEARANCE` | `dark` | Initial appearance (`dark`, `light`, `system`) |

### Default data directory by platform

Persistent data (SQLite database and server identity key) is written outside the application directory on Windows and macOS so that installed or read-only locations never break first launch:

| Platform | Default `COMMNODE_DATA_DIR` |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CommNode` (e.g. `C:\Users\<you>\AppData\Local\CommNode`) |
| macOS | `~/Library/Application Support/CommNode` |
| Linux / Docker | `./DB` (or `COMMNODE_DATA_DIR` set by the container) |

Set `COMMNODE_DATA_DIR`, `COMMNODE_DB_PATH` or `COMMNODE_SERVER_KEY_PATH` to override this location (useful for backups or shared deployments). On Unix the database and identity key are created with `0600` permissions; on Windows they inherit the ACLs of the user profile directory.

## Usage

Start the application from the single entry point:

```bash
python main.py
```

1. **Register** the first administrator account (maximum two admins), or **log in** with an existing account.
2. Depending on your role, CommNode opens:
   - **Administrator dashboard** (`admin`): start/stop the encrypted server, view live events and connected clients, search/ban/unban/delete users, inspect access logs and audit events.
   - **Encrypted chat** (`client`): connect automatically via LAN discovery or enter the server IP manually, confirm the server fingerprint on first use, and exchange encrypted JSON messages.
3. Use **Esci dall'account** to log out and return to the login screen.

### Firewall notes (Windows / macOS)

The server listens on **TCP 5000** (encrypted chat) and **UDP 5001** (LAN discovery). If clients cannot discover or connect to the server:

- **Windows**: allow `python.exe` (or the packaged `CommNode.exe`) through **Windows Defender Firewall** for Private networks, or open inbound TCP 5000 and UDP 5001.
- **macOS**: in **System Settings → Network → Firewall**, allow incoming connections for the Python/CommNode application (or run behind a LAN firewall that permits those ports).
- On all platforms, set `COMMNODE_BIND_IP` / `COMMNODE_TCP_PORT` / `COMMNODE_DISCOVERY_PORT` if the defaults conflict with other services, and enter the server IP manually in the chat window if UDP broadcast is blocked by the network.

### First-run identity verification

On the administrator machine, the dashboard displays the server's short fingerprint (`Impronta: ...`). On a client's first connection, CommNode asks the user to confirm the full `SHA256:...` fingerprint. Compare it with the administrator's value before accepting. For unattended deployments, set `COMMNODE_SERVER_FINGERPRINT` to the full fingerprint on every client.

## Authentication and Roles

| Role | Access after login |
| --- | --- |
| `client` | Encrypted chat (`GUI/Client_GUI.py`) |
| `admin` | Server control and user management (`GUI/Server_GUI.py`) |

At most **two active administrators** can exist. Database triggers enforce this limit, and CommNode protects the last active administrator from being banned or deleted. Passwords must be at least 12 characters and include uppercase, lowercase, digit and symbol.

## JSON Protocol

Every message is a JSON object with `v` (protocol version `1`), `type`, `id`, `ts` and `data`. During the handshake the JSON is sent in clear for ECDH negotiation; afterwards every JSON envelope is encrypted inside an AES-256-GCM frame.

Handshake summary:

1. `hello` (server → client): version, ephemeral X25519 key, Ed25519 identity key, signature, nonce, fingerprint.
2. Client verifies signature + fingerprint (pinning/TOFU).
3. `client_hello` (client → server): version, ephemeral X25519 key, nonce.
4. Both derive directional AES keys from the canonical transcript and upgrade the channel.
5. Encrypted `auth` (client → server): username, signed session token, channel-bound HMAC proof.
6. Encrypted `auth_ok` or `error` (server → client).
7. Encrypted `chat`, `presence`, `ping`/`pong` exchange.

Full details, including discovery JSON and error codes, are in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Testing

Run the complete suite (unit + loopback integration + GUI functional + end-to-end):

```bash
python -m unittest discover -s test -p 'test_*.py' -v
```

The suite uses temporary databases and identity keys, so it never touches your real data. GUI tests instantiate real CustomTkinter widgets and therefore need an interactive desktop session on Windows/macOS, or an available `DISPLAY` (or Xvfb) on Linux.

## Upgrading from 0.0.4

1. Back up your existing SQLite database (`DB/Dati_Accesso.sqlite` on Linux, or the database in your `COMMNODE_DATA_DIR` on Windows/macOS) before starting 1.0.0.
2. Launch `python main.py`; the schema is migrated automatically to v1, adding ban state, lockout counters, audit events and metadata.
3. Existing PBKDF2 password hashes continue to work and are re-hashed with Argon2id on each user's next successful login.
4. Generate out-of-band verification of the new server fingerprint (`DB/server_identity.key`) with your users.

## Documentation

- [CHANGELOG.md](CHANGELOG.md) — release history
- [SECURITY.md](SECURITY.md) — security architecture, threat model and responsible disclosure
- [docs/PROTOCOL.md](docs/PROTOCOL.md) — JSON wire protocol and handshake specification
- [CONTRIBUTING.md](CONTRIBUTING.md) — development workflow
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and guidelines, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for the standards expected from every participant.

## Security

If you discover a vulnerability, follow the private reporting procedure in [SECURITY.md](SECURITY.md) rather than opening a public issue.

## License

Distributed under the terms described in [LICENSE](LICENSE).
