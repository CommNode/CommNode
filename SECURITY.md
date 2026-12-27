# Security Policy & Architecture — CommNode 1.0.0

## Supported Versions

| Version | Supported |
| --- | --- |
| 1.0.x | :white_check_mark: |
| < 1.0 (0.0.x) | :x: |

Versions prior to 1.0.0 used plaintext TCP framing and PBKDF2-only password hashing. They are **not** supported and must not be exposed to untrusted networks.

## Security Architecture

### Password hashing and registration

- Passwords are hashed with **Argon2id** (`argon2-cffi`), 19 MiB memory, 2 iterations, 1 lane, 32-byte output and a unique 16-byte CSPRNG salt per account (`Core/crypto.py`).
- Registration enforces a 3–32 character username (alphanumeric, `.`, `_`, `-`, case-insensitive unique) and a 12–256 character password containing uppercase, lowercase, digit and symbol.
- Legacy 0.0.x `pbkdf2_sha256$100000$salt$hash` records are verified with a constant-time comparison and transparently re-hashed with Argon2id on successful login.
- Database files are created with `0600` permissions on Unix (SQLite WAL mode). On Windows, where `os.chmod` only controls the read-only flag, the database and identity key inherit the ACLs of the per-user data directory (`%LOCALAPPDATA%\CommNode`); on macOS they live in `~/Library/Application Support/CommNode` with `0600` permissions.

### Login, lockouts and audit

- Failed logins produce a single generic message (`Credenziali non valide`) for unknown users, wrong passwords and banned accounts to prevent user enumeration.
- After `COMMNODE_MAX_LOGIN_ATTEMPTS` (default 5) failures, both the account and the source IP are temporarily locked for `COMMNODE_LOGIN_LOCKOUT` (default 900 s).
- Every login attempt is recorded in `log_accessi` with timestamp, username, IP, outcome and reason; security-relevant actions (registration, ban, deletion, hash migration) are recorded in `audit_eventi`. Deleting a user clears `log_accessi.utente_id` within the same transaction while preserving the historical log entries.
- Successful login issues a compact HMAC-SHA256 signed **session token** carrying user id, username, role, `jti`, issued-at and expiry (`Core/session.py`). The signing key lives only in `server_identity.key` inside the active data directory (`0600` on Unix, user-profile ACLs on Windows) together with the server Ed25519 identity.

### Server identity and channel establishment

```
Server                                                    Client
  │  Ed25519 key (persistent)                               │
  │  X25519 ephemeral key + 16-byte nonce                   │
  ├──────────────── hello (JSON, signed) ──────────────────►│
  │                                                         │ verify signature
  │                                                         │ verify SHA-256 fingerprint
  │◄────────────── client_hello (JSON) ─────────────────────┤ X25519 ephemeral + nonce
  │                                                         │
  │  HKDF-SHA256(salt=transcript, info=context)             │
  │  → directional AES-256-GCM keys                         │
  │◄────────────── encrypted auth (token + proof) ──────────┤
  │  verify proof                                           │
  │  verify token                                           │
  ├────────────── encrypted auth_ok / error ───────────────►│
```

- The server's Ed25519 identity key is generated once in the active data directory (`server_identity.key`; `DB/` on Linux, `%LOCALAPPDATA%\CommNode` on Windows, `~/Library/Application Support/CommNode` on macOS). The `hello` message signs `ephemeral_key || nonce` with this key.
- The client computes `SHA256(identity_public_key)` as a colon-separated `SHA256:...` fingerprint and **must** trust it before proceeding:
  - pinned via `COMMNODE_SERVER_FINGERPRINT` (recommended for production), or
  - explicitly confirmed by the user via the TOFU modal dialog in `Client_GUI`.
- **UDP discovery is unauthenticated and never auto-pins a server.** It advertises the TCP port and fingerprint so the user/admin can compare them out of band; the TCP handshake signature is still verified independently.
- The HKDF salt is the 32-byte transcript digest (`SHA-256` of the canonical JSON containing both nonces, both ephemeral public keys and the server identity key). Two independent AES-256-GCM keys are derived (client→server and server→client).
- Every encrypted frame uses `transcript || fingerprint` as Additional Authenticated Data and a monotonically increasing 64-bit sequence number, preventing replay, reordering and cross-connection frame injection.

### Session-to-channel binding

- `SessionManager.channel_proof(token, transcript)` computes `HMAC-SHA256(key=token, "CommNode-channel-binding|" || transcript)`.
- The server verifies the proof in constant time and resolves the token against the live user database, checking signature, expiry, role and current ban status.
- A token captured from one connection cannot be reused on a different handshake. A session id already active on another socket is rejected.

### Abuse protection

- Per-client message rate limiting (`COMMNODE_RATE_LIMIT`, default 0.5 s).
- Strict frame/message size limits: 64 KiB encrypted frame, 16 KiB JSON envelope, 4096-character chat text.
- Strict JSON parsing: duplicate keys, unknown types, malformed fields and non-finite numbers are rejected.
- Admin-limit SQLite triggers prevent creating more than two administrators, and application logic protects the last active admin from ban/deletion.
- GUI callbacks from network threads are dispatched through a thread-safe queue (`GUI.Components.widgets.UIDispatcher`) so Tk is only touched from the main thread.

## Threat Model and Limitations

CommNode 1.0.0 is designed for **trusted local-area networks** (office, home, lab) with a mutually verified server identity.

| Threat | Mitigation |
| --- | --- |
| Passive eavesdropping on LAN | AES-256-GCM on all post-handshake application traffic |
| Active MitM substituting the server | Ed25519 signature + pinned/confirmed SHA-256 fingerprint + transcript-bound HKDF |
| Credential stuffing / brute force | Argon2id, lockouts, generic errors, audit log |
| Token theft / replay | Short-lived signed tokens, channel binding, live ban check |
| Message replay / reordering | Per-direction sequence numbers in AEAD AAD |
| Flooding / oversized payloads | Rate limiting and strict frame/JSON size caps |

**Known limitations:**

- Discovery datagrams are unauthenticated by design; they only provide candidate IP/port/fingerprint and cannot be trusted as proof of identity.
- Encryption terminates at the server: the server relay sees chat plaintext in memory. This is **transport encryption, not end-to-end client-to-client encryption**.
- The server's identity key is stored on disk; anyone with read access to `server_identity.key` can impersonate that server and issue valid tokens. Protect the host and file/directory permissions.
- No perfect forward secrecy across server restarts for past captured sessions if the identity key is later compromised; ephemeral X25519 keys protect individual connections against passive collection.
- There is no per-IP global connection cap or TLS certificate PKI; for internet exposure, place CommNode behind an authenticated tunnel/VPN.

## Secure Deployment Checklist

1. Set `COMMNODE_DATA_DIR` to a protected directory and back up the SQLite DB and identity key together.
2. Distribute the server's `SHA256:...` fingerprint to users out of band and set `COMMNODE_SERVER_FINGERPRINT` on managed clients.
3. Keep the default ports bound to the LAN interface, or firewall TCP 5000 / UDP 5001.
4. Register at most two administrators and use long, unique passwords.
5. Review `log_accessi` and `audit_eventi` regularly through the dashboard or SQLite.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities.

1. Report privately to: **cipriano.salvatore@outlook.com** (or via a private GitHub security advisory).
2. Include reproduction steps, affected version, environment and potential impact.
3. Do not disclose the issue publicly until a fix has been released.

### Response Timeline

- **Initial response**: within 48 hours
- **Triage**: within 7 days
- **Fix**: within 30 days for critical issues, 90 days for medium/low severity

### Severity Classification

- **Critical**: remote code execution, server identity key compromise, complete system compromise
- **Medium**: authentication bypass, session forgery, data exposure, privilege escalation
- **Low**: information disclosure, denial of service, log spoofing

## Acknowledgments

Security researchers who report vulnerabilities responsibly will be credited in the release notes unless they prefer to remain anonymous.

## Secure Development

- Cryptographic primitives come from the maintained `cryptography` and `argon2-cffi` libraries; no custom cipher or hash constructions.
- All incoming JSON and binary frames are strictly validated before processing.
- The test suite (`python -m unittest discover -s test -p 'test_*.py' -v`) covers crypto primitives, protocol validation, session binding, DB policies and full encrypted client-server/GUI flows.
