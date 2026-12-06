import socket
import threading

TCP_PORT = 5000
DISCOVERY_PORT = 5001


class Server:
    """Server TCP di chat con risposta automatica alla discovery UDP."""

    def __init__(self, ip="0.0.0.0", port=TCP_PORT, discovery_port=DISCOVERY_PORT):
        self.ip = ip
        self.port = port
        self.discovery_port = discovery_port

        self.server = None
        self.udp_sock = None
        self.udp_thread = None

        self.client_connected = {}
        self.lock = threading.Lock()
        self._stop_event = threading.Event()  # Event per sincronizzazione thread-safe
        self._closed = True

        self.on_log = None
        self.on_client_update = None

    # ------------------------------------------------------------------
    def _log(self, text):
        if self.on_log:
            try:
                self.on_log(text)
            except Exception:
                pass

    def _client_update(self):
        if self.on_client_update:
            try:
                self.on_client_update()
            except Exception:
                pass

    def clients_count(self):
        with self.lock:
            return len(self.client_connected)

    # ------------------------------------------------------------------
    def initialize_server(self):
        """Apre le porte TCP e UDP. Solleva OSError se una porta e' occupata."""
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

    def avvia_ricerca_udp(self):
        """Risponde ai client che cercano il server nella LAN."""
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.udp_sock.bind(("", self.discovery_port))  # errore subito visibile
        self.udp_sock.settimeout(1.0)

        sock = self.udp_sock

        def listener():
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
    def client_connection(self):
        """Loop di accept: da eseguire in un thread separato."""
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

    def manage_client(self, conn, addr):
        buffer = b""
        try:
            conn.sendall("Welcome to CommNode!\n".encode())

            while not self._stop_event.is_set():
                data = conn.recv(4096)
                if not data:
                    break

                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    message = line.decode(errors="replace").strip()
                    if message:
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

    def broadcast(self, message, sender):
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
    def close_server(self):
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