import socket
import threading
import os
import time
from typing import Dict, List, Tuple, Optional

# Porta e porta discovery configurabili tramite variabili d'ambiente
# Sovrascrivono i valori predefiniti se impostati
TCP_PORT = int(os.getenv("COMMNODE_TCP_PORT", "5000"))
DISCOVERY_PORT = int(os.getenv("COMMNODE_DISCOVERY_PORT", "5001"))

# Rate limiting: limita la frequenza dei messaggi per client
# Impedisce attacchi di flood registrando l'ultimo invio per ciascun client
client_last_message: Dict[socket.socket, float] = {}
RATE_LIMIT_SECONDS = float(os.getenv("COMMNODE_RATE_LIMIT", "1.0"))  # Secondi tra un messaggio e l'altro


class Server:
    """Server TCP di chat con risposta automatica alla discovery UDP."""

    def __init__(
        self, ip: str = "0.0.0.0", port: int = TCP_PORT, discovery_port: int = DISCOVERY_PORT
    ) -> None:
        self.ip = ip
        self.port = port
        self.discovery_port = discovery_port

        self.server: Optional[socket.socket] = None
        self.udp_sock: Optional[socket.socket] = None
        self.udp_thread: Optional[threading.Thread] = None

        self.client_connected: Dict[socket.socket, Tuple[str, int]] = {}
        self.lock = threading.Lock()
        self._stop_event = threading.Event()  # Event per sincronizzazione thread-safe
        self._closed = True

        self.on_log: Optional[callable] = None
        self.on_client_update: Optional[callable] = None

    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    def initialize_server(self) -> None:
        """Apre le porte TCP e UDP. Solleva OSError se una porta e' occupata.
        
        Resetta l'evento di stop all'avvio per garantire uno stato pulito.
        """
        self._stop_event.clear()  # Reset event: server non e' stato fermato
        self._closed = False

        try:
            self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server.bind((self.ip, self.port))
            self.server.listen()
            self.server.settimeout(1.0)

            self.avvia_ricerca_udp()
        except OSError:
            self.close_server()
            raise

        self._log(f"Server in ascolto su TCP {self.port} e UDP {self.discovery_port}")

    def avvia_ricerca_udp(self) -> None:
        """Risponde ai client che cercano il server nella LAN.
        
        Avvia un thread in background che ascolta i pacchetti Discovery UDP
        e risponde con l'indirizzo del server.
        """
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.udp_sock.bind(("", self.discovery_port))  # errore subito visibile
        self.udp_sock.settimeout(1.0)

        sock = self.udp_sock

        def listener() -> None:
            while not self._stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if data == b"COMMNODE_DISCOVER":
                    try:
                        sock.sendto(b"COMMNODE_HERE", addr)
                    except OSError:
                        pass

        self.udp_thread = threading.Thread(target=listener, daemon=True)
        self.udp_thread.start()

    # ------------------------------------------------------------------
    def client_connection(self) -> None:
        """Loop di accept: da eseguire in un thread separato.
        
        Accetta nuove connessioni client in modo bloccante fino a quando
        l'evento di stop non viene impostato (via close_server()).
        """
        try:
            while not self._stop_event.is_set():
                try:
                    conn, addr = self.server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break  # socket chiuso

                with self.lock:
                    self.client_connected[conn] = addr

                self._log(f"Nuova connessione da {addr[0]}:{addr[1]}")
                self._client_update()

                threading.Thread(
                    target=self.manage_client, args=(conn, addr), daemon=True
                ).start()
        except Exception as e:
            if not self._stop_event.is_set():
                self._log(f"Errore inatteso nel server: {e}")
        finally:
            # Chiudi il server solo se non e' stato richiesto uno stop esplicito
            # (evita conflitti con toggle_server che gestisce la chiusura)
            if not self._stop_event.is_set():
                self.close_server()

    def manage_client(self, conn, addr) -> None:
        """Gestisce la comunicazione con un client connesso.
        
        Args:
            conn: Socket del client connesso.
            addr: Tuple (ip, porta) del client.
        """
        buffer = b""
        try:
            conn.sendall("Welcome to CommNode!\n".encode())

            while not self._stop_event.is_set():
                data = conn.recv(4096)
                if not data:
                    break
                
                # Rate limiting: controlla che siano passati abbastanza secondi
                # dall'ultimo messaggio inviato da questo client
                current_time = time.time()
                last_send = client_last_message.get(conn, 0)
                if current_time - last_send < RATE_LIMIT_SECONDS:
                    # Messaggio troppo ravvicinato, scartalo ma continua il loop
                    continue
                
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    message = line.decode(errors="replace").strip()
                    if message:
                        # Aggiorna l'ultimo tempo di invio per questo client
                        client_last_message[conn] = time.time()
                        self.broadcast(f"{addr[0]}:{addr[1]} > {message}\n", conn)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            self._log(f"Perdita di connessione con il client {addr[0]}:{addr[1]}")
        except OSError:
            pass
        except Exception as e:
            self._log(f"Errore con il client {addr[0]}:{addr[1]}: {e}")
        finally:
            with self.lock:
                self.client_connected.pop(conn, None)

            self._log(f"Disconnessione client: {addr[0]}:{addr[1]}")
            self._client_update()

            try:
                conn.close()
            except OSError:
                pass

    def broadcast(self, message: str, sender: socket.socket) -> None:
        """Invia un messaggio a tutti i client connessi eccetto il mittente.
        
        Rimuove automaticamente i client con socket chiusi per prevenire
        la crescita illimitata della lista client_connected.
        
        Args:
            message: Testo del messaggio da diffondere.
            sender: Socket del client mittente (viene escluso dalla ricezione).
        """
        with self.lock:
            recipients = list(self.client_connected.keys())

        for client in recipients:
            if client is sender:
                continue
            try:
                client.sendall(message.encode())
            except OSError:
                with self.lock:
                    self.client_connected.pop(client, None)
                # Rimozione socket morto evita growth illimitata dict e crash successivi

    # ------------------------------------------------------------------
    def close_server(self) -> None:
        """Chiude il server e tutti i client connessi in modo sicuro.
        
        Imposta l'evento di stop per segnalare a tutti i thread di terminare,
        chiude gli socket e pulisce le risorse.
        """
        if self._closed:
            return
        self._closed = True
        self._stop_event.set()  # Segnala a tutti i thread di fermarsi

        with self.lock:
            for client in list(self.client_connected.keys()):
                try:
                    client.close()
                except OSError:
                    pass
            self.client_connected.clear()

        if self.server:
            try:
                self.server.close()
            except OSError:
                pass
            self.server = None

        # Attende la fine del thread UDP, cosi' il riavvio trova la porta libera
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