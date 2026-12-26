"""Cryptographic primitives for CommNode 1.0.0.

Algorithms (all constant-time where comparison is involved):
- Password hashing: Argon2id (PHC string), PBKDF2-HMAC-SHA256 only for
  verifying/migrating legacy 0.0.x hashes.
- Key agreement: X25519 ephemeral ECDH per TCP connection.
- Server identity: Ed25519 signatures over the ephemeral public key.
- Key derivation: HKDF-SHA256 with a transcript binding both peers.
- Data encryption: AES-256-GCM with per-direction sequence numbers as
  additional authenticated data (AAD) for replay/order protection.
- Tokens: HMAC-SHA256 signatures using a key derived from the server key.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import struct
import threading
from typing import Tuple

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from Core import config

_HASH_PARAMS = dict(
    time_cost=config.ARGON2_TIME_COST,
    memory_cost=config.ARGON2_MEMORY_COST,
    parallelism=config.ARGON2_PARALLELISM,
    hash_len=config.ARGON2_HASH_LEN,
    salt_len=config.ARGON2_SALT_LEN,
    type=Type.ID,
)
_HASHER = PasswordHasher(**_HASH_PARAMS)

_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_.-]*[A-Za-z0-9])?$")
_WEAK_SUBSTRINGS = (
    "password", "passw0rd", "123456", "qwerty", "admin123", "letmein", "commnode",
)
_HKDF_CONTEXT = b"CommNode-v1-json-protocol"


class CryptoError(Exception):
    """Raised on cryptographic verification, key loading or decryption failure."""


# --- Encoding helpers ------------------------------------------------------

def b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64decode(text: str) -> bytes:
    if not isinstance(text, str):
        raise CryptoError("Input Base64 non valido")
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (UnicodeEncodeError, ValueError) as exc:
        raise CryptoError("Decodifica Base64 fallita") from exc


def constant_time_equal(left: str | bytes, right: str | bytes) -> bool:
    return hmac.compare_digest(
        left.encode() if isinstance(left, str) else left,
        right.encode() if isinstance(right, str) else right,
    )


def secure_random(nbytes: int = 32) -> bytes:
    """Return cryptographically secure random bytes."""
    if nbytes <= 0:
        raise CryptoError("Numero di byte casuali non valido")
    return os.urandom(nbytes)


# --- Input validation ------------------------------------------------------

def normalize_username(username: str) -> str:
    return username.strip()


def validate_username(username: str) -> Tuple[bool, str]:
    """Validate a username before registration or login."""
    if not isinstance(username, str):
        return False, "Username non valido."
    cleaned = normalize_username(username)
    if not (config.USERNAME_MIN_LENGTH <= len(cleaned) <= config.USERNAME_MAX_LENGTH):
        return (
            False,
            f"Lo username deve contenere tra {config.USERNAME_MIN_LENGTH} e "
            f"{config.USERNAME_MAX_LENGTH} caratteri.",
        )
    if not _USERNAME_RE.fullmatch(cleaned):
        return False, "Usa solo lettere, cifre, punti, trattini e underscore (inizia e finisce con lettera o cifra)."
    return True, ""


def validate_password_strength(password: str) -> Tuple[bool, str]:
    """Enforce a modern password policy; messages are user-facing (Italian)."""
    if not isinstance(password, str):
        return False, "Password non valida."
    if len(password) < config.MIN_PASSWORD_LENGTH:
        return False, f"La password deve contenere almeno {config.MIN_PASSWORD_LENGTH} caratteri."
    if len(password) > config.MAX_PASSWORD_LENGTH:
        return False, f"La password non può superare {config.MAX_PASSWORD_LENGTH} caratteri."
    if not any(c.islower() for c in password):
        return False, "Inserisci almeno una lettera minuscola."
    if not any(c.isupper() for c in password):
        return False, "Inserisci almeno una lettera maiuscola."
    if not any(c.isdigit() for c in password):
        return False, "Inserisci almeno una cifra."
    if not any(not c.isalnum() for c in password):
        return False, "Inserisci almeno un carattere speciale (es. ! @ # $)."
    lowered = password.lower()
    if any(weak in lowered for weak in _WEAK_SUBSTRINGS):
        return False, "La password contiene una sequenza troppo comune."
    if len(set(password)) < 6:
        return False, "La password ha troppi caratteri ripetuti."
    return True, ""


def password_score(password: str) -> int:
    """Return a 0..4 strength indicator for the registration UI."""
    if not password:
        return 0
    score = 0
    if len(password) >= config.MIN_PASSWORD_LENGTH:
        score += 1
    if len(password) >= 16:
        score += 1
    if any(c.isupper() for c in password) and any(c.islower() for c in password):
        score += 1
    if any(c.isdigit() for c in password) and any(not c.isalnum() for c in password):
        score += 1
    ok, _ = validate_password_strength(password)
    return score if ok else min(score, 2)


# --- Password hashing ------------------------------------------------------

def hash_password(password: str) -> str:
    """Hash a password with Argon2id and a fresh 128-bit random salt."""
    return _HASHER.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against an Argon2id PHC hash in constant time."""
    try:
        return _HASHER.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, ValueError, TypeError):
        return False


def verify_legacy_pbkdf2(password: str, stored_hash: str) -> bool:
    """Verify a 0.0.x 'salt:hash' or 'pbkdf2_sha256$...' hash for migration."""
    try:
        if stored_hash.startswith("pbkdf2_sha256$"):
            _, iterations, salt_hex, hash_hex = stored_hash.split("$")
            iterations = int(iterations)
        else:
            salt_hex, hash_hex = stored_hash.split(":")
            iterations = config.PBKDF2_ITERAZIONI_LEGACY
        derived = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), iterations
        )
        return constant_time_equal(derived.hex(), hash_hex)
    except (ValueError, TypeError, AttributeError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    """True when a stored hash is not an up-to-date Argon2id PHC string."""
    try:
        return _HASHER.check_needs_rehash(stored_hash)
    except (InvalidHashError, ValueError, TypeError):
        return True


# --- Asymmetric keys, signatures and key agreement -------------------------

def generate_ed25519_keypair() -> Tuple[ed25519.Ed25519PrivateKey, bytes]:
    private = ed25519.Ed25519PrivateKey.generate()
    return private, serialize_ed25519_public(private.public_key())


def serialize_ed25519_private(private: ed25519.Ed25519PrivateKey) -> bytes:
    return private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )


def load_ed25519_private(raw: bytes) -> ed25519.Ed25519PrivateKey:
    try:
        return ed25519.Ed25519PrivateKey.from_private_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise CryptoError("Chiave privata Ed25519 non valida") from exc


def serialize_ed25519_public(public: ed25519.Ed25519PublicKey) -> bytes:
    return public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def load_ed25519_public(raw: bytes) -> ed25519.Ed25519PublicKey:
    try:
        return ed25519.Ed25519PublicKey.from_public_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise CryptoError("Chiave pubblica Ed25519 non valida") from exc


def sign(private: ed25519.Ed25519PrivateKey, data: bytes) -> bytes:
    return private.sign(data)


def verify_signature(public: ed25519.Ed25519PublicKey, signature: bytes, data: bytes) -> bool:
    try:
        public.verify(signature, data)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def generate_x25519_keypair() -> Tuple[x25519.X25519PrivateKey, bytes]:
    private = x25519.X25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return private, public


def load_x25519_public(raw: bytes) -> x25519.X25519PublicKey:
    try:
        return x25519.X25519PublicKey.from_public_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise CryptoError("Chiave pubblica X25519 non valida") from exc


def derive_directional_keys(
    private: x25519.X25519PrivateKey,
    peer_public_raw: bytes,
    transcript: bytes,
) -> Tuple[bytes, bytes]:
    """Derive independent 256-bit AES keys for the two directions."""
    try:
        shared = private.exchange(load_x25519_public(peer_public_raw))
    except (ValueError, TypeError) as exc:
        raise CryptoError("Scambio chiavi X25519 fallito") from exc
    hkdf = HKDF(
        algorithm=SHA256(), length=64, salt=transcript, info=_HKDF_CONTEXT
    )
    material = hkdf.derive(shared)
    return material[:32], material[32:]


def derive_channel_ciphers(
    private: x25519.X25519PrivateKey,
    peer_public_raw: bytes,
    transcript: bytes,
    is_server: bool,
) -> Tuple[DirectionalCipher, DirectionalCipher]:
    """Return ``(send_cipher, recv_cipher)`` for one endpoint of the channel."""
    c2s_key, s2c_key = derive_directional_keys(private, peer_public_raw, transcript)
    if is_server:
        return DirectionalCipher(s2c_key), DirectionalCipher(c2s_key)
    return DirectionalCipher(c2s_key), DirectionalCipher(s2c_key)


def derive_hmac_key(master: bytes, info: bytes) -> bytes:
    """Derive a domain-separated 256-bit HMAC key from a master secret."""
    if not master:
        raise CryptoError("Chiave master vuota")
    return HKDF(algorithm=SHA256(), length=32, salt=None, info=_HKDF_CONTEXT + info).derive(master)


def hmac_sign(key: bytes, data: bytes) -> str:
    return b64encode(hmac.new(key, data, hashlib.sha256).digest())


def hmac_verify(key: bytes, data: bytes, signature: str) -> bool:
    try:
        return constant_time_equal(hmac_sign(key, data), signature)
    except (ValueError, TypeError, CryptoError):
        return False


def fingerprint(public_raw: bytes) -> str:
    """Human-readable SHA-256 fingerprint, e.g. 'SHA256:7A:1F:...'."""
    digest = hashlib.sha256(public_raw).hexdigest().upper()
    pairs = ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))
    return f"SHA256:{pairs}"


def short_fingerprint(public_raw: bytes) -> str:
    """Compact 8-group fingerprint for display in the UI."""
    digest = hashlib.sha256(public_raw).hexdigest().upper()
    return ":".join(digest[i:i + 4] for i in range(0, 32, 4))


def verify_fingerprint(public_raw: bytes, expected: str) -> bool:
    if not isinstance(expected, str):
        return False
    return constant_time_equal(fingerprint(public_raw), expected.strip().upper())


# --- Authenticated encryption with replay protection ----------------------

class DirectionalCipher:
    """AES-256-GCM channel with deterministic unique nonces and replay defense.

    Each message is framed as ``nonce (12 bytes) || ciphertext || tag (16 bytes)``.
    The message sequence number is included in the AAD, and a receiver refuses
    any sequence number smaller than the last accepted one.
    """

    MAX_SEQUENCE = 1 << 48

    def __init__(self, key: bytes, aad_context: bytes = b"CommNode-v1") -> None:
        if len(key) != 32:
            raise CryptoError("AES-256-GCM richiede una chiave di 32 byte")
        self._aead = AESGCM(key)
        self._context = aad_context
        self._lock = threading.Lock()
        self.send_seq = 0
        self.recv_seq = 0

    def _aad(self, seq: int, extra_aad: bytes) -> bytes:
        return self._context + b"|" + struct.pack(">Q", seq) + b"|" + extra_aad

    def encrypt(self, plaintext: bytes, extra_aad: bytes = b"") -> bytes:
        with self._lock:
            if self.send_seq >= self.MAX_SEQUENCE:
                raise CryptoError("Limite di messaggi della sessione raggiunto")
            seq = self.send_seq
            nonce = struct.pack(">Q", seq) + b"\x00\x00\x00\x00"
            ciphertext = self._aead.encrypt(nonce, plaintext, self._aad(seq, extra_aad))
            self.send_seq += 1
            return nonce + ciphertext

    def decrypt(self, frame: bytes, extra_aad: bytes = b"") -> bytes:
        if len(frame) < 12 + 16:
            raise CryptoError("Frame cifrato troppo corto")
        nonce, ciphertext = frame[:12], frame[12:]
        seq = struct.unpack(">Q", nonce[:8])[0]
        if nonce[8:] != b"\x00\x00\x00\x00":
            raise CryptoError("Formato nonce non valido")
        with self._lock:
            if seq < self.recv_seq:
                raise CryptoError("Nonce ripetuto o fuori ordine (possibile replay)")
            try:
                plaintext = self._aead.decrypt(nonce, ciphertext, self._aad(seq, extra_aad))
            except InvalidTag as exc:
                raise CryptoError("Autenticazione del frame fallita") from exc
            self.recv_seq = seq + 1
            return plaintext