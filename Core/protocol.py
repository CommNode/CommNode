"""JSON messaging protocol and length-prefixed channel framing.

CommNode 1.0.0 exchanges **JSON objects** (not JSON files) over TCP/UDP.
Every frame is a 4-byte big-endian length followed by either:
- a UTF-8 JSON document during the unauthenticated handshake, or
- an AES-256-GCM encrypted UTF-8 JSON document afterwards.

Duplicate JSON keys, oversized frames, unknown message types, protocol version
mismatches and non-finite numbers are rejected.
"""

from __future__ import annotations

import json
import socket
import struct
import time
import uuid
from typing import Any, Dict, Optional

from Core import config
from Core.crypto import CryptoError, DirectionalCipher

MESSAGE_TYPES = frozenset({
    "hello", "client_hello", "auth", "auth_ok", "error", "chat",
    "system", "presence", "ping", "pong", "discover", "discover_reply",
})
MAX_ID_LEN = 64
MAX_ERROR_LEN = 512
MAX_NAME_LEN = 64


class ProtocolError(Exception):
    """Raised when an incoming frame or JSON envelope violates the protocol."""

    def __init__(self, message: str, code: str = "protocol_error") -> None:
        super().__init__(message)
        self.code = code


def _no_duplicate_keys(pairs):
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"Chiave JSON duplicata: {key}", "bad_json")
        result[key] = value
    return result


def sanitize_chat_text(text: Any) -> str:
    """Normalize and validate chat text before putting it into a JSON envelope."""
    if not isinstance(text, str):
        raise ProtocolError("Il testo del messaggio deve essere una stringa", "bad_message")
    cleaned = "".join(ch for ch in text.replace("\r", "") if ch == "\n" or ord(ch) >= 32)
    cleaned = cleaned.strip()
    if not cleaned:
        raise ProtocolError("Il messaggio non può essere vuoto", "empty_message")
    if len(cleaned) > config.MAX_CHAT_TEXT_LEN:
        raise ProtocolError(
            f"Il messaggio supera {config.MAX_CHAT_TEXT_LEN} caratteri", "message_too_long"
        )
    return cleaned


def make_message(msg_type: str, **data: Any) -> Dict[str, Any]:
    """Build a JSON envelope with protocol version, unique id and timestamp."""
    if msg_type not in MESSAGE_TYPES:
        raise ProtocolError(f"Tipo di messaggio non consentito: {msg_type}", "bad_type")
    return validate_message({
        "v": config.PROTOCOL_VERSION,
        "type": msg_type,
        "id": uuid.uuid4().hex,
        "ts": int(time.time()),
        "data": data,
    })


def encode_json(message: Dict[str, Any]) -> bytes:
    """Serialize a validated JSON envelope to UTF-8 bytes."""
    try:
        raw = json.dumps(
            message, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProtocolError("Impossibile serializzare il messaggio JSON", "bad_json") from exc
    if len(raw) > config.MAX_MESSAGE_BYTES:
        raise ProtocolError("Messaggio JSON troppo grande", "message_too_large")
    return raw


def validate_message(obj: Any) -> Dict[str, Any]:
    """Validate the structure and critical payload fields of a JSON envelope."""
    if not isinstance(obj, dict):
        raise ProtocolError("Il frame JSON deve essere un oggetto", "bad_json")
    if obj.get("v") != config.PROTOCOL_VERSION:
        raise ProtocolError("Versione del protocollo non supportata", "bad_version")
    msg_type = obj.get("type")
    if msg_type not in MESSAGE_TYPES:
        raise ProtocolError(f"Tipo di messaggio sconosciuto: {msg_type!r}", "bad_type")
    if not isinstance(obj.get("id"), str) or not (1 <= len(obj["id"]) <= MAX_ID_LEN):
        raise ProtocolError("Identificativo messaggio non valido", "bad_id")
    ts = obj.get("ts")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        raise ProtocolError("Timestamp non valido", "bad_timestamp")
    data = obj.get("data")
    if not isinstance(data, dict):
        raise ProtocolError("Il campo 'data' deve essere un oggetto", "bad_data")

    if msg_type == "chat":
        data["text"] = sanitize_chat_text(data.get("text"))
        sender = data.get("sender")
        if not isinstance(sender, str) or not sender.strip() or len(sender.strip()) > MAX_NAME_LEN:
            raise ProtocolError("Mittente non valido", "bad_sender")
        data["sender"] = sender.strip()
    elif msg_type == "error":
        err_msg = data.get("message")
        if not isinstance(err_msg, str) or not err_msg.strip() or len(err_msg) > MAX_ERROR_LEN:
            raise ProtocolError("Messaggio di errore non valido", "bad_error")
    return obj


def decode_json(raw: bytes) -> Dict[str, Any]:
    """Parse and strictly validate a UTF-8 JSON envelope."""
    if len(raw) > config.MAX_MESSAGE_BYTES:
        raise ProtocolError("Messaggio JSON troppo grande", "message_too_large")
    try:
        obj = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ProtocolError("JSON malformato", "bad_json") from exc
    return validate_message(obj)


def _reject_constant(value: str):
    raise ProtocolError(f"Costante JSON non consentita: {value}", "bad_json")


def recv_exact(sock: socket.socket, size: int) -> bytes:
    """Read exactly ``size`` bytes, enforcing the maximum frame size."""
    if size <= 0 or size > config.MAX_FRAME_BYTES:
        raise ProtocolError("Dimensione del frame non valida", "frame_too_large")
    chunks = []
    remaining = size
    while remaining:
        try:
            chunk = sock.recv(min(remaining, 65536))
        except socket.timeout as exc:
            raise ProtocolError("Timeout durante la lettura del frame", "timeout") from exc
        except OSError as exc:
            raise ProtocolError("Connessione interrotta", "disconnected") from exc
        if not chunk:
            raise ProtocolError("Connessione chiusa dal peer", "disconnected")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class JSONChannel:
    """Length-prefixed JSON channel with optional AES-GCM encryption."""

    def __init__(
        self,
        sock: socket.socket,
        send_cipher: Optional[DirectionalCipher] = None,
        recv_cipher: Optional[DirectionalCipher] = None,
        aad_context: bytes = b"CommNode-v1",
        timeout: Optional[float] = None,
    ) -> None:
        self.sock = sock
        self.send_cipher = send_cipher
        self.recv_cipher = recv_cipher
        self.aad_context = aad_context
        effective_timeout = config.get_channel_timeout_seconds() if timeout is None else timeout
        self.sock.settimeout(effective_timeout)

    def upgrade(self, send_cipher: DirectionalCipher, recv_cipher: DirectionalCipher, aad_context: bytes) -> None:
        """Switch the channel from plaintext handshake to encrypted JSON."""
        self.send_cipher = send_cipher
        self.recv_cipher = recv_cipher
        self.aad_context = aad_context

    def send(self, message: Dict[str, Any]) -> None:
        raw = encode_json(validate_message(message))
        if self.send_cipher is not None:
            raw = self.send_cipher.encrypt(raw, self.aad_context)
        if len(raw) > config.MAX_FRAME_BYTES:
            raise ProtocolError("Frame troppo grande", "frame_too_large")
        try:
            self.sock.sendall(struct.pack(">I", len(raw)) + raw)
        except socket.timeout as exc:
            raise ProtocolError("Timeout durante l'invio del frame", "timeout") from exc
        except OSError as exc:
            raise ProtocolError("Invio del frame fallito", "disconnected") from exc

    def recv(self) -> Dict[str, Any]:
        header = recv_exact(self.sock, 4)
        length = struct.unpack(">I", header)[0]
        raw = recv_exact(self.sock, length)
        if self.recv_cipher is not None:
            try:
                raw = self.recv_cipher.decrypt(raw, self.aad_context)
            except CryptoError as exc:
                raise ProtocolError(str(exc), "crypto_error") from exc
        return decode_json(raw)