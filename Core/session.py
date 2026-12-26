"""Server identity keys, HMAC-signed session tokens and handshake binding."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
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
            except crypto.CryptoError as exc:
                raise IdentityError(f"Chiave di identità corrotta: {path}") from exc

        private, public = crypto.generate_ed25519_keypair()
        raw = crypto.serialize_ed25519_private(private)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return cls.load_or_create(path)
        try:
            os.write(fd, raw)
        finally:
            os.close(fd)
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

    def __init__(self, identity: ServerIdentity, ttl_seconds: Optional[int] = None) -> None:
        self._key = identity.hmac_key(b"session-token-v1")
        self.ttl_seconds = config.get_session_ttl_seconds() if ttl_seconds is None else ttl_seconds
        self._lock = threading.Lock()
        self._revoked: Dict[str, int] = {}  # jti -> exp timestamp

    def _purge_expired_revocations(self, now: int) -> None:
        expired = [jti for jti, exp in self._revoked.items() if exp < now]
        for jti in expired:
            del self._revoked[jti]

    def issue(self, user_id: int, username: str, role: str) -> Dict[str, object]:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValueError("user_id non valido")
        if not isinstance(username, str) or not username.strip():
            raise ValueError("username non valido")
        if role not in config.RUOLI_VALIDI:
            raise ValueError("ruolo non valido")

        now = int(time.time())
        payload = {
            "uid": user_id,
            "u": username.strip(),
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

        now = int(time.time())
        jti = payload.get("jti")
        exp = payload.get("exp")
        uid = payload.get("uid")
        user = payload.get("u")
        role = payload.get("r")

        if not isinstance(jti, str) or not jti:
            return None
        if isinstance(exp, bool) or not isinstance(exp, int) or exp < now:
            return None
        if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
            return None
        if not isinstance(user, str) or not user.strip():
            return None
        if role not in config.RUOLI_VALIDI:
            return None

        with self._lock:
            self._purge_expired_revocations(now)
            if jti in self._revoked:
                return None

        return payload

    def revoke(self, token: str) -> None:
        payload = self.verify(token)
        if payload:
            jti = payload.get("jti")
            exp = payload.get("exp")
            if isinstance(jti, str) and isinstance(exp, int):
                with self._lock:
                    self._revoked[jti] = exp

    @staticmethod
    def channel_proof(token: str, transcript: bytes) -> str:
        """Bind a session token to one encrypted handshake (computable by both peers)."""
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