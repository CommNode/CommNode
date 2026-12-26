"""Encrypted JSON client for CommNode 1.0.0.

The client performs LAN discovery over JSON UDP datagrams, verifies the
server's Ed25519 identity fingerprint (TOFU / pinned), establishes an
ephemeral X25519 + AES-256-GCM channel and authenticates with the signed
session token obtained at login.
"""

from __future__ import annotations

import logging
import os
import socket
import struct
import threading
from typing import Any, Callable, Dict, Optional, Tuple

from Client import Get_IP_Address
from Core import config, crypto, protocol, session as session_mod

logger = logging.getLogger(__name__)

StatusHandler = Callable[[str], None]
MessageHandler = Callable[[Dict[str, Any]], None]
DisconnectHandler = Callable[[str], None]
FingerprintHandler = Callable[[str, str], bool]


class FingerprintError(Exception):
    """Raised when the server identity cannot be trusted."""


class AuthenticationError(Exception):
    """Raised when the server rejects the session token or channel proof."""


class Client:
    def __init__(
        self,
        username: str = "",
        token: str = "",
        port: Optional[int] = None,
        discovery_port: Optional[int] = None,
        expected_fingerprint: Optional[str] = None,
        on_fingerprint: Optional[FingerprintHandler] = None,
        on_message: Optional[MessageHandler] = None,
        on_disconnect: Optional[DisconnectHandler] = None,
        on_status: Optional[StatusHandler] = None,
    ) -> None:
        self.username = username
        self.token = token
        self.port = config.get_tcp_port() if port is None else port
        self.discovery_port = config.get_discovery_port() if discovery_port is None else discovery_port
        self.expected_fingerprint = expected_fingerprint
        self.on_fingerprint = on_fingerprint
        self.on_message = on_message
        self.on_disconnect = on_disconnect
        self.on_status = on_status

        self.ip_address: Optional[str] = None
        self.server_fingerprint: Optional[str] = None
        self.discovered_fingerprint: Optional[str] = None
        self.client: Optional[socket.socket] = None
        self.channel: Optional[protocol.JSONChannel] = None
        self.connected = False
        self._lock = threading.Lock()
        self._disconnect_notified = False
        self._listen_thread: Optional[threading.Thread] = None

    # --- Callbacks ---------------------------------------------------------

    def _status(self, text: str) -> None:
        if self.on_status:
            try:
                self.on_status(text)
            except Exception:
                pass

    # --- Discovery ---------------------------------------------------------

    def _cerca_server(self) -> Optional[Tuple[str, str]]:
        """Discover a server on the LAN via JSON UDP; return (ip, fingerprint)."""
        targets = [("127.0.0.1", self.discovery_port), ("255.255.255.255", self.discovery_port)]
        ip = Get_IP_Address.get_local_ip()
        if ip and ip.count(".") == 3:
            targets.append((ip.rsplit(".", 1)[0] + ".255", self.discovery_port))

        probe = protocol.encode_json(protocol.make_message("discover"))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(0.8)
            for _ in range(3):
                for target in targets:
                    try:
                        sock.sendto(probe, target)
                    except OSError:
                        continue
                try:
                    data, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    if len(data) < 4:
                        continue
                    length = struct.unpack(">I", data[:4])[0]
                    if length <= 0 or len(data) < 4 + length:
                        continue
                    reply = protocol.decode_json(data[4:4 + length])
                    if reply["type"] != "discover_reply":
                        continue
                    fp = reply["data"].get("fingerprint")
                    if isinstance(fp, str) and fp.startswith("SHA256:"):
                        return addr[0], fp
                except (protocol.ProtocolError, struct.error):
                    continue
        return None

    # --- Trust verification ------------------------------------------------

    def _verify_fingerprint(self, identity_pub: bytes, learned_fp: str) -> None:
        pinned = self.expected_fingerprint or os.getenv("COMMNODE_SERVER_FINGERPRINT")
        if pinned:
            if not crypto.verify_fingerprint(identity_pub, pinned):
                raise FingerprintError(
                    "L'impronta del server non corrisponde a quella verificata "
                    "(possibile attacco man-in-the-middle)."
                )
            return
        short_fp = crypto.short_fingerprint(identity_pub)
        if self.on_fingerprint is not None:
            if not self.on_fingerprint(learned_fp, short_fp):
                raise FingerprintError("Identità del server non confermata dall'utente.")
            return
        raise FingerprintError(
            f"Identità del server non verificata: {short_fp}. "
            "Conferma l'impronta o imposta COMMNODE_SERVER_FINGERPRINT."
        )

    # --- Handshake ---------------------------------------------------------

    def _handshake(self, sock: socket.socket) -> None:
        channel = protocol.JSONChannel(sock)
        self._status("Verifica identità del server...")
        hello = channel.recv()
        if hello["type"] != "hello" or hello["data"].get("version") != config.PROTOCOL_VERSION:
            raise protocol.ProtocolError("Handshake iniziale non valido", "bad_handshake")

        hd = hello["data"]
        identity_pub = crypto.b64decode(hd["identity_key"])
        server_ephem = crypto.b64decode(hd["ephemeral_key"])
        server_nonce = crypto.b64decode(hd["nonce"])
        signature = crypto.b64decode(hd["signature"])
        if len(identity_pub) != 32 or len(server_ephem) != 32 or len(server_nonce) != 16:
            raise protocol.ProtocolError("Parametri handshake non validi", "bad_handshake")
        if not crypto.verify_signature(
            crypto.load_ed25519_public(identity_pub), signature, server_ephem + server_nonce
        ):
            raise FingerprintError("Firma del server non valida: connessione interrotta.")

        learned_fp = crypto.fingerprint(identity_pub)
        if learned_fp != hd.get("fingerprint"):
            raise FingerprintError("Impronta dichiarata non coerente con la chiave del server.")
        self._verify_fingerprint(identity_pub, learned_fp)
        self.server_fingerprint = learned_fp

        client_priv, client_ephem = crypto.generate_x25519_keypair()
        client_nonce = crypto.secure_random(16)
        channel.send(protocol.make_message(
            "client_hello",
            version=config.PROTOCOL_VERSION,
            ephemeral_key=crypto.b64encode(client_ephem),
            nonce=crypto.b64encode(client_nonce),
        ))
        transcript = session_mod.build_transcript(
            server_nonce, client_nonce, server_ephem, client_ephem, identity_pub
        )
        send_cipher, recv_cipher = crypto.derive_channel_ciphers(
            client_priv, server_ephem, transcript, is_server=False
        )
        aad = transcript + b"|" + learned_fp.encode("ascii")
        channel.upgrade(send_cipher, recv_cipher, aad)

        self._status("Autenticazione della sessione...")
        proof = session_mod.SessionManager.channel_proof(self.token, transcript)
        channel.send(protocol.make_message(
            "auth", username=self.username, token=self.token, proof=proof
        ))
        answer = channel.recv()
        if answer["type"] == "error":
            raise AuthenticationError(answer["data"]["message"])
        if answer["type"] != "auth_ok":
            raise AuthenticationError("Risposta di autenticazione inattesa dal server")
        self.channel = channel

    # --- Connection lifecycle ----------------------------------------------

    def trova_e_connetti(self, ip_manuale: Optional[str] = None) -> Optional[str]:
        """Discover (or use manual IP), verify identity and open the encrypted channel."""
        if ip_manuale and ip_manuale.strip():
            server_ip = ip_manuale.strip()
        else:
            self._status("Ricerca del server...")
            discovered = self._cerca_server()
            if not discovered:
                self._status("Server non trovato")
                return None
            server_ip, self.discovered_fingerprint = discovered

        self._status(f"Connessione a {server_ip}:{self.port}...")
        sock = socket.create_connection((server_ip, self.port), timeout=5)
        try:
            self._handshake(sock)
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise

        with self._lock:
            self.client = sock
            self.ip_address = server_ip
            self.connected = True
            self._disconnect_notified = False
            channel = self.channel

        self._status("Connesso")
        self._listen_thread = threading.Thread(
            target=self._listen_server, args=(channel,), daemon=True
        )
        self._listen_thread.start()
        return server_ip

    def _listen_server(self, channel: protocol.JSONChannel) -> None:
        try:
            while self.connected:
                envelope = channel.recv()
                if self.on_message:
                    try:
                        self.on_message(envelope)
                    except Exception as exc:
                        logger.warning("Errore nella callback del messaggio: %s", exc)
        except protocol.ProtocolError as exc:
            if self.connected:
                logger.info("Connessione terminata: %s", exc)
        except (OSError, crypto.CryptoError):
            pass
        finally:
            self.disconnect("Connessione chiusa dal server")

    def send_chat(self, text: str) -> bool:
        with self._lock:
            if not self.connected or self.channel is None:
                logger.warning("Tentativo di invio senza connessione attiva")
                return False
            channel = self.channel
        try:
            channel.send(
                protocol.make_message("chat", sender=self.username, text=text)
            )
            return True
        except (OSError, protocol.ProtocolError, crypto.CryptoError) as exc:
            logger.error("Invio messaggio fallito: %s", exc)
            return False

    def disconnect(self, reason: str = "Disconnesso") -> None:
        with self._lock:
            was_connected = self.connected
            self.connected = False
            old_sock, self.client = self.client, None
            self.channel = None
            should_notify = was_connected and not self._disconnect_notified
            if should_notify:
                self._disconnect_notified = True

        if old_sock is not None:
            try:
                old_sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                old_sock.close()
            except OSError:
                pass
        self._status("Non connesso")
        if should_notify and self.on_disconnect:
            try:
                self.on_disconnect(reason)
            except Exception:
                pass