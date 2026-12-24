# CommNode 1.0.0 — JSON Wire Protocol

CommNode exchanges **JSON objects** (never JSON files) over TCP and UDP. Every TCP frame has a 4-byte big-endian unsigned length prefix followed by the payload:

```
+--------------------+-----------------------------------------+
| length (4 bytes)   | payload (length bytes)                   |
+--------------------+-----------------------------------------+
```

| Phase | Payload |
| --- | --- |
| Handshake (before key upgrade) | UTF-8 serialized JSON envelope |
| Authenticated channel | AES-256-GCM ciphertext of the UTF-8 JSON envelope (12-byte nonce + ciphertext + 16-byte tag) |

Limits: `MAX_FRAME_BYTES = 65536`, `MAX_MESSAGE_BYTES = 16384`, `MAX_CHAT_TEXT_LEN = 4096`.

## Envelope Format

```json
{
  "v": 1,
  "type": "chat",
  "id": "32-hex-uuid",
  "ts": 1798108606,
  "data": { "sender": "alice", "text": "Ciao 🔐" }
}
```

- `v`: protocol version (must be `1`)
- `type`: one of the message types below
- `id`: unique message identifier (1–64 characters)
- `ts`: numeric timestamp
- `data`: JSON object with type-specific fields

`Core.protocol.decode_json` rejects duplicate JSON keys, non-object documents, missing/invalid fields, unknown types and non-finite numbers (`NaN`, `Infinity`).

## Message Types

| Type | Direction | Phase | Data fields |
| --- | --- | --- | --- |
| `discover` | Client → UDP | Discovery | `{}` |
| `discover_reply` | Server → UDP | Discovery | `tcp_port`, `fingerprint` |
| `hello` | Server → Client | Handshake | `version`, `ephemeral_key`, `identity_key`, `signature`, `nonce`, `fingerprint` |
| `client_hello` | Client → Server | Handshake | `version`, `ephemeral_key`, `nonce` |
| `auth` | Client → Server | Encrypted | `username`, `token`, `proof` |
| `auth_ok` | Server → Client | Encrypted | `username`, `role`, `clients_count` |
| `error` | Server → Client | Encrypted (or plaintext during handshake) | `code`, `message` |
| `chat` | Client → Server → Clients | Encrypted | `sender`, `text`, `msg_id` (server relay adds `msg_id`) |
| `presence` | Server → Clients | Encrypted | `event` (`join`/`leave`), `username`, `count` |
| `ping` / `pong` | Client ↔ Server | Encrypted | `{}` |

All binary fields (`ephemeral_key`, `identity_key`, `signature`, `nonce`) are Base64-encoded.

## Handshake Sequence

```
Client                                                       Server
  │                                                           │
  │                      hello (JSON, signed)                 │
  │◄──────────────────────────────────────────────────────────┤
  │ verify Ed25519 signature over ephemeral_key || nonce      │
  │ verify SHA-256 fingerprint (pin or TOFU prompt)           │
  │                                                           │
  ├──────────────────── client_hello ────────────────────────►│
  │                                                           │
  │ transcript = SHA-256(canonical JSON of all handshake      │
  │   parameters: v, sn, cn, se, ce, id)                      │
  │ (c2s_key, s2c_key) = HKDF-SHA256(X25519(shared),          │
  │   salt=transcript, info="CommNode-v1-json-protocol")      │
  │ aad = transcript || "|" || fingerprint                   │
  │ upgrade JSONChannel(send_cipher, recv_cipher, aad)        │
  │                                                           │
  ├──────── encrypted auth (token, channel proof) ───────────►│
  │                                             verify proof │
  │                                          verify token   │
  │◄─────────────────── encrypted auth_ok ────────────────────┤
  │◄────────────────── encrypted presence (join) ─────────────┤
```

### Transcript canonicalization

`Core.session.build_transcript` computes `SHA-256` over the compact, key-sorted JSON object containing `v` (protocol version), `sn` (server nonce), `cn` (client nonce), `se` (server ephemeral public key), `ce` (client ephemeral public key) and `id` (server Ed25519 public key), all binary fields Base64-encoded. Both endpoints derive identical directional keys and AAD from this 32-byte digest.

### Channel proof

```
proof = Base64(HMAC-SHA256(
    key = UTF8(session_token),
    message = b"CommNode-channel-binding|" || transcript
))
```

The server verifies `proof` with `hmac.compare_digest` before accepting the token. A token from another channel (or a tampered transcript) fails.

### AEAD frame construction

`Core.protocol.JSONChannel` encrypts each JSON payload with `AESGCM` using a deterministic unique 12-byte nonce per direction (`uint64_be(seq) || 0x00000000`) and the sequence number encoded into AAD:

```
aad = channel_context || "|" || uint64_be(seq) || "|" || extra_aad
wire = nonce (12) || AES-256-GCM(key, nonce, plaintext_json, aad)
```

`channel_context` is `transcript || "|" || fingerprint`, and `extra_aad` is the same context passed by `JSONChannel`. `DirectionalCipher` refuses any sequence number smaller than the last accepted one, blocking replay and out-of-order delivery.

## Discovery (UDP)

The client broadcasts `{"v":1,"type":"discover","id":"...","ts":...}` (UTF-8 JSON, no length prefix) to `127.0.0.1`, the LAN broadcast address and the subnet broadcast on `COMMNODE_DISCOVERY_PORT` (default 5001). A server replies with a **4-byte length-prefixed** JSON `discover_reply` containing `tcp_port` and `fingerprint`.

Discovery is unauthenticated; the fingerprint is used strictly as a hint to compare against the signed TCP `hello`.

## Error Codes

| Code | Meaning |
| --- | --- |
| `bad_json` | Malformed or duplicate-key JSON |
| `bad_version` | Unsupported protocol version |
| `bad_type` | Unknown or unexpected message type |
| `bad_id`, `bad_timestamp`, `bad_data` | Invalid envelope fields |
| `bad_sender`, `bad_message`, `empty_message`, `message_too_long` | Invalid chat payload |
| `bad_handshake` | Handshake sequence/parameters invalid |
| `auth_failed` | Bad token, proof, banned user or duplicate session |
| `crypto_error` | AEAD tag failure, repeated or out-of-order sequence number |
| `timeout` | Frame read timed out |
| `frame_too_large`, `message_too_large` | Size limit exceeded |
| `disconnected` | Peer closed the connection |

## Security Properties

- **Confidentiality and integrity** of all application JSON after the handshake (AES-256-GCM).
- **Server identity authentication** (Ed25519 signature + SHA-256 fingerprint pinning/TOFU).
- **Forward secrecy per connection** (ephemeral X25519 keys).
- **Key separation** (independent directional keys via HKDF-SHA256).
- **Replay and transplant resistance** (transcript-bound keys/AAD, sequence numbers, channel-bound token proof).
