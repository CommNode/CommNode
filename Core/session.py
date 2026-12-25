"""Server identity keys, HMAC-signed session tokens and handshake binding."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Dict, Optional

from cryptography.hazmat.primitives.asymmetric import ed25519

from Core import config, crypto


class IdentityError(Exception):
    """Raised when the server identity key is missing or corrupted."""


class ServerIdentity:
    """Persistent Ed25519 identity of the server (private raw key, 0600)."""

    def __init__(self, private: ed25519.Ed25519PrivateKey) -> None:
        self.private = private
        self.public_raw = crypto.serialize_ed25519_public(private.public_key())
        self.fingerprint = crypto.fingerprint(self.public_raw)
        self.short_fingerprint = crypto.short_fingerprint(self.public_raw)

    @classmethod
    def load_or_create(cls, path: Optional[Path] = None) -> "ServerIdentity":
        path = Path(path) if path is not None else config.get_server_key_path()
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            raw = path.read_bytes()
            if len(raw) != 32:
                raise IdentityError(f"Chiave di identità non valida: {path}")
            try:
                return cls(crypto.load_ed25519_private(raw))
            except ValueError as exc:
                raise IdentityError(f"Chiave di identità corrotta: {path}") from exc

        private, public = crypto.generate_ed25519_keypair()
        raw = crypto.serialize_ed25519_private(private)
        # O_EXCL + 0600 prevents a concurrent process from loading a half-written key.
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return cls.load_or_create(path)
        try:
            os.write(fd, raw)
        finally:
            os.close(fd)
        # POSIX enforces owner-only access; Windows relies on the user profile's
        # NTFS ACLs because os.chmod only toggles the read-only flag there.
        if os.name != "nt":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        identity = cls(crypto.load_ed25519_private(raw))
        assert identity.public_raw == public
        return identity

    def sign(self, data: bytes) -> bytes:
        return crypto.sign(self.private, data)

    def hmac_key(self, info: bytes) -> bytes:
        """Derive a signing key bound to this server's identity."""
        return crypto.derive_hmac_key(crypto.serialize_ed25519_private(self.private), info)


class SessionManager:
    """Issue, verify and revoke stateless HMAC-SHA256 signed session tokens."""

    def __init__(self, identity: ServerIdentity, ttl_seconds: int = config.SESSION_TTL_SECONDS) -> None:
        self._key = identity.hmac_key(b"session-token-v1")
        self.ttl_seconds = ttl_seconds
        self._revoked: set[str] = set()

    def issue(self, user_id: int, username: str, role: str) -> Dict[str, object]:
        now = int(time.time())
        payload = {
            "uid": int(user_id),
            "u": username,
            "r": role,
            "iat": now,
            "exp": now + self.ttl_seconds,
            "jti": uuid.uuid4().hex,
        }
        body = base64.urlsafe_b64encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        ).rstrip(b"=").decode("ascii")
        sig = crypto.hmac_sign(self._key, body.encode("ascii"))
        return {"token": f"{body}.{sig}", "expires_at": payload["exp"], "jti": payload["jti"]}

    def verify(self, token: str) -> Optional[Dict[str, object]]:
        if not isinstance(token, str) or token.count(".") != 1:
            return None
        body, sig = token.split(".", 1)
        if not crypto.hmac_verify(self._key, body.encode("ascii"), sig):
            return None
        try:
            raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, TypeError, UnicodeDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        if payload.get("jti") in self._revoked:
            return None
        exp = payload.get("exp")
        if not isinstance(exp, int) or exp < int(time.time()):
            return None
        if payload.get("r") not in config.RUOLI_VALIDI:
            return None
        return payload

    def revoke(self, token: str) -> None:
        payload = self.verify(token)
        if payload and isinstance(payload.get("jti"), str):
            self._revoked.add(payload["jti"])

    @staticmethod
    def channel_proof(token: str, transcript: bytes) -> str:
        """Bind a session token to one encrypted handshake (computable by both peers).

        HMAC-SHA256 uses the token itself as the key and the canonical handshake
        transcript as the message, so a token cannot be transplanted onto a
        different ECDH channel without breaking the proof.
        """
        if not isinstance(token, str) or not token:
            return ""
        return crypto.hmac_sign(
            token.encode("ascii"), b"CommNode-channel-binding|" + transcript
        )


def build_transcript(
    server_nonce: bytes,
    client_nonce: bytes,
    server_ephemeral: bytes,
    client_ephemeral: bytes,
    server_identity: bytes,
) -> bytes:
    """Canonical SHA-256 digest binding all handshake parameters."""
    data = json.dumps(
        {
            "v": config.PROTOCOL_VERSION,
            "sn": crypto.b64encode(server_nonce),
            "cn": crypto.b64encode(client_nonce),
            "se": crypto.b64encode(server_ephemeral),
            "ce": crypto.b64encode(client_ephemeral),
            "id": crypto.b64encode(server_identity),
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")
    return hashlib.sha256(data).digest()
