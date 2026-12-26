"""Encrypted multi-threaded TCP chat server for CommNode 1.0.0.

All application data is exchanged as JSON envelopes inside AES-256-GCM frames.
Connections are established with:
1. Ed25519-signed server hello (identity + ephemeral X25519 public key),
2. client hello (ephemeral X25519 public key),
3. HKDF-SHA256 key derivation bound to the full handshake transcript,
4. encrypted JSON ``auth`` with a signed session token and HMAC channel proof.

The client verifies the server identity fingerprint before sending its hello.
"""

from __future__ import annotations

import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from Core import config, crypto, protocol, session as session_mod
from DB import connection as db

DiscoveryHandler = Callable[[str], None]
ClientUpdateHandler = Callable[[], None]


@dataclass
class ClientSession:
    sock: socket.socket
    addr: Tuple[str, int]
    username: str
    role: str
    session_id: str
    channel: protocol.JSONChannel


class Server:
    """Threaded TCP server with JSON discovery and authenticated encrypted chat."""

    def __init__(
        self,
        ip: Optional[str] = None,
        port: Optional[int] = None,
        discovery_port: Optional[int] = None,
        identity: Optional[session_mod.ServerIdentity] = None,
        session_manager: Optional[session_mod.SessionManager] = None,
        rate_limit_seconds: Optional[float] = None,
        on_log: Optional[DiscoveryHandler] = None,
        on_client_update: Optional[ClientUpdateHandler] = None,
    ) -> None:
        self.ip = config.get_bind_ip() if ip is None else ip
        self.port = config.get_tcp_port() if port is None else port
        self.discovery_port = config.get_discovery_port() if discovery_port is None else discovery_port
        self.rate_limit_seconds = (
            config.get_rate_limit_seconds() if rate_limit_seconds is None else rate_limit_seconds
        )

        self.identity = identity or session_mod.ServerIdentity.load_or_create()
        self.session_manager = session_manager or session_mod.SessionManager(self.identity)
        db.set_session_manager(self.session_manager)

        self.server: Optional[socket.socket] = None
        self.udp_sock: Optional[socket.socket] = None
        self.udp_thread: Optional[threading.Thread] = None

        self.client_connected: Dict[socket.socket, ClientSession] = {}
        self.client_last_message: Dict[socket.socket, float] = {}
        self.lock = threading.Lock()
        self._stop_event = threading.Event()
        self._closed = True

        self.on_log: Optional[DiscoveryHandler] = on_log
        self.on_client_update: Optional[ClientUpdateHandler] = on_client_update

    # --- Callbacks ---------------------------------------------------------

    def _log(self, text: str) -> None:
        if self.on_log:
            try:
                self.on_log(text)
            except Exception:
                pass

    def _client_update(self) -> None:
        if self.on_client_update:
            try:
                self.on_client_update()
            except Exception:
                pass

    def clients_count(self) -> int:
        with self.lock:
            return len(self.client_connected)

    def clients_info(self) -> List[Dict[str, str]]:
        with self.lock:
            return [
                {"username": s.username, "role": s.role, "ip": s.addr[0], "port": str(s.addr[1])}
                for s in self.client_connected.values()
            ]

    # --- Startup / shutdown ------------------------------------------------

    def initialize_server(self) -> None:
        """Initialize DB, open TCP and UDP sockets; raises OSError if a port is in use."""
        db.init_db()
        self._stop_event.clear()
        self._closed = False
        try:
            self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server.bind((self.ip, self.port))
            self.server.listen()
            self.server.settimeout(1.0)
            self.port = self.server.getsockname()[1]
            self.avvia_ricerca_udp()
        except OSError:
            self.close_server()
            raise
        self._log(
            f"Server in ascolto su TCP {self.port} / UDP {self.discovery_port} "
            f"(fingerprint {self.identity.short_fingerprint})"
        )

    def _configure_udp_socket(self, sock: socket.socket) -> None:
        """Bind the IPv4 discovery socket with OS-appropriate reuse semantics."""
        if sys.platform.startswith("linux"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", self.discovery_port))
        sock.settimeout(1.0)

    def avvia_ricerca_udp(self) -> None:
        """Answer LAN discovery probes with a JSON reply containing our fingerprint."""
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._configure_udp_socket(self.udp_sock)
        sock = self.udp_sock

        def listener() -> None:
            while not self._stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                is_discover = data == config.DISCOVER_MAGIC or (
                    len(data) >= 4 and b'"discover"' in data[:128]
                )
                if not is_discover:
                    continue
                reply = protocol.make_message(
                    "discover_reply",
                    tcp_port=self.port,
                    fingerprint=self.identity.fingerprint,
                )
                try:
                    raw = protocol.encode_json(reply)
                    sock.sendto(struct.pack(">I", len(raw)) + raw, addr)
                except (OSError, protocol.ProtocolError):
                    pass

        self.udp_thread = threading.Thread(target=listener, daemon=True)
        self.udp_thread.start()

    def client_connection(self) -> None:
        """Accept loop to be run in a dedicated background thread."""
        if self.server is None:
            return
        try:
            while not self._stop_event.is_set():
                try:
                    conn, addr = self.server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(
                    target=self.manage_client, args=(conn, addr), daemon=True
                ).start()
        except Exception as exc:
            if not self._stop_event.is_set():
                self._log(f"Errore inatteso nel server: {exc}")
        finally:
            if not self._stop_event.is_set():
                self.close_server()

    # --- Handshake ---------------------------------------------------------

    def _handshake(self, channel: protocol.JSONChannel) -> Tuple[bytes, dict]:
        """Perform signed ECDH handshake and encrypted token authentication."""
        server_priv, server_ephem = crypto.generate_x25519_keypair()
        server_nonce = crypto.secure_random(16)
        signature = self.identity.sign(server_ephem + server_nonce)

        channel.send(protocol.make_message(
            "hello",
            version=config.PROTOCOL_VERSION,
            ephemeral_key=crypto.b64encode(server_ephem),
            identity_key=crypto.b64encode(self.identity.public_raw),
            signature=crypto.b64encode(signature),
            nonce=crypto.b64encode(server_nonce),
            fingerprint=self.identity.fingerprint,
        ))

        hello = channel.recv()
        if hello["type"] != "client_hello":
            raise protocol.ProtocolError("Handshake atteso: client_hello", "bad_handshake")
        data = hello["data"]
        if data.get("version") != config.PROTOCOL_VERSION:
            raise protocol.ProtocolError("Versione client non supportata", "bad_version")
        ephem_b64 = data.get("ephemeral_key")
        nonce_b64 = data.get("nonce")
        if not isinstance(ephem_b64, str) or not isinstance(nonce_b64, str):
            raise protocol.ProtocolError("Parametri ECDH mancanti o non validi", "bad_handshake")
        client_ephem = crypto.b64decode(ephem_b64)
        client_nonce = crypto.b64decode(nonce_b64)
        if len(client_ephem) != 32 or len(client_nonce) != 16:
            raise protocol.ProtocolError("Parametri ECDH non validi", "bad_handshake")

        transcript = session_mod.build_transcript(
            server_nonce, client_nonce, server_ephem, client_ephem, self.identity.public_raw
        )
        aad = transcript + b"|" + self.identity.fingerprint.encode("ascii")
        send_cipher, recv_cipher = crypto.derive_channel_ciphers(
            server_priv, client_ephem, transcript, is_server=True
        )
        channel.upgrade(send_cipher, recv_cipher, aad)

        auth = channel.recv()
        if auth["type"] != "auth":
            raise protocol.ProtocolError("Autenticazione richiesta", "bad_handshake")
        auth_data = auth["data"]
        username = auth_data.get("username", "")
        token = auth_data.get("token", "")
        proof = auth_data.get("proof", "")
        expected = self.session_manager.channel_proof(token, transcript)
        if not isinstance(proof, str) or not crypto.constant_time_equal(proof, expected):
            raise protocol.ProtocolError("Prova di canale non valida", "auth_failed")

        utente = db.verifica_token_sessione(token)
        if utente is None or str(utente["username"]).lower() != str(username).lower():
            raise protocol.ProtocolError("Sessione non valida o scaduta", "auth_failed")
        with self.lock:
            for existing in self.client_connected.values():
                if existing.session_id == utente["jti"]:
                    raise protocol.ProtocolError("Sessione già attiva su un'altra connessione", "auth_failed")
        return transcript, utente

    # --- Per-client loop ---------------------------------------------------

    def manage_client(self, conn: socket.socket, addr: Tuple[str, int]) -> None:
        channel = protocol.JSONChannel(conn)
        client_session: Optional[ClientSession] = None
        try:
            _, utente = self._handshake(channel)
            client_session = ClientSession(
                sock=conn, addr=addr, username=str(utente["username"]),
                role=str(utente["ruolo"]), session_id=str(utente.get("jti", "")),
                channel=channel,
            )
            with self.lock:
                self.client_connected[conn] = client_session
                self.client_last_message[conn] = 0.0
                n_clienti = len(self.client_connected)

            channel.send(protocol.make_message(
                "auth_ok", username=client_session.username, role=client_session.role,
                clients_count=n_clienti,
            ))
            self._log(f"Client autenticato: {client_session.username} ({addr[0]}:{addr[1]})")
            self.broadcast(
                protocol.make_message(
                    "presence", event="join", username=client_session.username, count=n_clienti
                ),
                sender=conn,
            )
            self._client_update()

            while not self._stop_event.is_set():
                message = channel.recv()
                now = time.monotonic()
                with self.lock:
                    last = self.client_last_message.get(conn, 0.0)
                    if now - last < self.rate_limit_seconds:
                        continue  # flood protection: silently discard
                    self.client_last_message[conn] = now

                if message["type"] == "chat":
                    outgoing = protocol.make_message(
                        "chat",
                        sender=client_session.username,
                        text=message["data"]["text"],
                        msg_id=message["id"],
                    )
                    self.broadcast(outgoing, sender=conn)
                elif message["type"] == "ping":
                    channel.send(protocol.make_message("pong"))
                else:
                    raise protocol.ProtocolError("Tipo di messaggio non atteso", "bad_type")
        except protocol.ProtocolError as exc:
            if exc.code != "disconnected":
                self._log(f"Client {addr[0]}:{addr[1]} rifiutato: {exc} ({exc.code})")
                try:
                    channel.send(protocol.make_message("error", code=exc.code, message=str(exc)))
                except (OSError, protocol.ProtocolError):
                    pass
        except (OSError, crypto.CryptoError, ValueError, KeyError) as exc:
            self._log(f"Errore con il client {addr[0]}:{addr[1]}: {exc}")
        finally:
            with self.lock:
                self.client_connected.pop(conn, None)
                self.client_last_message.pop(conn, None)
                n_rimasti = len(self.client_connected)
            if client_session is not None:
                self.broadcast(
                    protocol.make_message(
                        "presence", event="leave", username=client_session.username,
                        count=n_rimasti,
                    ),
                    sender=conn,
                )
            self._log(f"Disconnessione client: {addr[0]}:{addr[1]}")
            self._client_update()
            try:
                conn.close()
            except OSError:
                pass

    def broadcast(self, message: dict, sender: Optional[socket.socket] = None) -> None:
        """Send a JSON message to every connected client except ``sender``."""
        with self.lock:
            recipients = list(self.client_connected.values())
        for client in recipients:
            if client.sock is sender:
                continue
            try:
                client.channel.send(message)
            except (OSError, protocol.ProtocolError, crypto.CryptoError):
                with self.lock:
                    self.client_connected.pop(client.sock, None)
                    self.client_last_message.pop(client.sock, None)
                try:
                    client.sock.close()
                except OSError:
                    pass

    def close_server(self) -> None:
        """Stop all threads, close sockets and clear client state."""
        if self._closed:
            return
        self._closed = True
        self._stop_event.set()

        with self.lock:
            for client in self.client_connected.values():
                try:
                    client.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    client.sock.close()
                except OSError:
                    pass
            self.client_connected.clear()
            self.client_last_message.clear()

        if self.server:
            try:
                self.server.close()
            except OSError:
                pass
            self.server = None

        if self.udp_thread and self.udp_thread is not threading.current_thread():
            self.udp_thread.join(timeout=2.0)
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except OSError:
                pass
            self.udp_sock = None
        self.udp_thread = None

        self._log("Server arrestato")
        self._client_update()