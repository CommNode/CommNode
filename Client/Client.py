import socket
import threading
from typing import Optional, Tuple


def _ip_locale():
    """IP della macchina nella LAN (nessun pacchetto viene davvero inviato)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


class Client:
    def __init__(self) -> None:
        self.port = TCP_PORT
        self.ip_address: Optional[str] = None
        self.client: Optional[socket.socket] = None
        self.connected = False
        self.on_disconnect: Optional[callable] = None  # chiamata se il server chiude la connessione

    # ------------------------------------------------------------------
    def _cerca_server(self) -> Optional[str]:
        """Discovery UDP: ritorna l'IP del server oppure None.
        
        Returns:
            Indirizzo IP del server rilevato, o None se non trovato.
        """
        targets = [("255.255.255.255", DISCOVERY_PORT), ("127.0.0.1", DISCOVERY_PORT)]

        ip = _ip_locale()
        if ip and ip.count(".") == 3:
            targets.append((ip.rsplit(".", 1)[0] + ".255", DISCOVERY_PORT))  # broadcast /24

        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        udp_sock.settimeout(1.0)

        try:
            for _ in range(3):
                for target in targets:
                    try:
                        udp_sock.sendto(b"COMMNODE_DISCOVER", target)
                    except OSError:
                        continue
                try:
                    data, addr = udp_sock.recvfrom(1024)
                except socket.timeout:
                    continue
                if data == b"COMMNODE_HERE":
                    return addr[0]
        finally:
            udp_sock.close()
        return None

    def trova_e_connetti(self, ip_manuale: Optional[str] = None) -> Optional[str]:
        """Trova il server (o usa l'IP manuale) e si connette. Ritorna l'IP.
        
        Args:
            ip_manuale: Indirizzo IP del server da utilizzare in modo esplicito.
                        Se None, viene effettuata la scoperta automatica nella LAN.
        
        Returns:
            Indirizzo IP del server a cui ci si è connesso, o None in caso di errore.
        """
        server_ip = ip_manuale or self._cerca_server()

        if not server_ip:
            return None

        try:
            sock = socket.create_connection((server_ip, self.port), timeout=5)
        except OSError as e:
            logger.error("Connessione a %s:%s fallita: %s", server_ip, self.port, e)
            return None

        # Impostiamo un timeout ragionevole (2s) per permettere al thread di checkout
        # lo stato self.connected e prevenire blocchi indefiniti in caso di disconnessione
        sock.settimeout(2.0)
        self.client = sock
        self.ip_address = server_ip
        self.connected = True
        return server_ip

    # ------------------------------------------------------------------
    def reception_message(self, callback_msg):
        threading.Thread(
            target=self._listen_server, args=(self.client, callback_msg), daemon=True
        ).start()

    def _listen_server(self, sock, callback_msg) -> None:
        """Ascolta i messaggi in arrivo dal server in un thread separato.
        
        Args:
            sock: Socket connesso al server.
            callback_msg: Callback da chiamare quando arriva un messaggio.
        """
        buffer = ""
        MAX_BUFFER = 65536  # Limite 64KB per prevenire memory exhaustion
        try:
            while self.connected:
                try:
                    data = sock.recv(4096)
                except socket.timeout:
                    # Timeout: controllo lo stato di connessione e riprovo
                    if not self.connected:
                        break
                    continue
                if not data:
                    break

                buffer += data.decode(errors="replace")
                # Protezione: se il buffer supera la dimensione massima, lo svuotiamo
                if len(buffer) > MAX_BUFFER:
                    buffer = ""  # Reset per evitare memory exhaustion

                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.strip():
                        callback_msg(line)
        except OSError:
            pass
        finally:
            if self.connected:  # chiusura non voluta
                self.connected = False
                callback_msg("Connessione chiusa dal server!")
                if self.on_disconnect:
                    self.on_disconnect()

    def send_message(self, message_to_send: str) -> bool:
        """Invia un messaggio al server.
        
        Args:
            message_to_send: Messaggio da inviare (viene aggiunto newline automaticamente).
        
        Returns:
            True se il messaggio è stato inviato con successo, False altrimenti.
        """
        sock = self.client
        if not self.connected or sock is None:
            logger.warning("Tentativo di invio messaggio mentre non connesso")
            return False

        if not message_to_send.strip():
            logger.warning("Messaggio vuoto tentativo di invio")
            return False

        try:
            sock.sendall(message_to_send.strip().encode() + b"\n")
            return True
        except OSError as e:
            logger.error("Errore invio messaggio: %s", e)
            return False

    def disconnect(self) -> None:
        """Chiude la connessione con il server in modo sicuro.
        
        Imposta self.connected su False, chiude lo socket e chiama la callback
        on_disconnect se registrata.
        """
        self.connected = False
        old_sock, self.client = self.client, None
        if old_sock is not None:
            try:
                old_sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                old_sock.close()
            except OSError:
                pass
            logger.info("Connessione con il server chiusa")