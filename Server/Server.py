import socket
import threading

"""
Main class for server management
"""
class Server:
    # Initializing the Server class
    def __init__(self):
        self.server = None
        self.client_connected = {}
        self.lock = threading.Lock()
        self.in_execution = True
        self.ip = "0.0.0.0"
        self.port = 5000
        # Callback opzionali per aggiornare la GUI
        self.on_log = None
        self.on_client_update = None

    """
    1. Function to be able to create and listen
       the server by creating the socket
    """
    def initialize_server(self):
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((self.ip, self.port))
        self.server.listen()
        self.server.settimeout(1.0)

    """
    2. Function that accepts N client connections:
           For each new client connection,
           I create a dedicated thread
    """
    def client_connection(self):
        try:
            while self.in_execution:
                try:
                    conn, addr = self.server.accept()
                except socket.timeout:
                    continue

                # I register the client in the shared structure
                with self.lock:
                    self.client_connected[conn] = addr

                # Notifica il log e aggiorna la GUI dei client connessi
                if self.on_log:
                    self.on_log(f"Nuova connessione da {addr[0]}:{addr[1]}")
                if self.on_client_update:
                    self.on_client_update()

                thread = threading.Thread(
                    target=self.manage_client,
                    args=(conn, addr),
                    daemon=True
                )
                thread.start()
        except KeyboardInterrupt:
            print("\nUser-interrupted server!")
        except Exception as e:
            print(f"Unexpected error in server: {e}")
        finally:
            self.close_server()

    """
    3. Function executed by a thread for each client:
           Manages messages from that particular
           client connected to the server.
    """
    def manage_client(self, conn, addr):
        try:
            """
            Initial welcome message and instruction
            on how to log out of the server
            """
            conn.sendall(
                "Welcome to CommNode!\n"
                "Write exit to log out of the server!\n".encode()
            )

            while True:
                message = conn.recv(1024).decode().strip()

                # Client disconnected abruptly or empty string
                if not message:
                    break

                # Voluntary client disconnection from the server
                if message.lower() == "exit":
                    if self.on_log:
                        self.on_log(f"Il client con IP {addr[0]}:{addr[1]} si è disconnesso.")
                    break

                # I forward the message to other clients
                self.broadcast(f"{addr[0]}:{addr[1]} > {message}\n", conn)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            if self.on_log:
                self.on_log(f"Perdita di connessione con il client {addr[0]}:{addr[1]}")
        except Exception as e:
            if self.on_log:
                self.on_log(f"Errore con il client {addr[0]}:{addr[1]}: {e}")
        finally:
            # Removing the client from the shared structure
            with self.lock:
                self.client_connected.pop(conn, None)

            if self.on_log:
                self.on_log(f"Disconnessione client: {addr[0]}:{addr[1]}")
            if self.on_client_update:
                self.on_client_update()

            try:
                conn.close()
            except Exception:
                pass

    """
    4. Function that sends a message to everyone
       connected clients except the sender
    """
    def broadcast(self, message, sender):
        with self.lock:
            recipients = list(self.client_connected.keys())

        for client in recipients:
            if client is sender:
                continue
            try:
                client.sendall(message.encode())
            except OSError:
                pass

    """
    5. Function for orderly server closure
    """
    def close_server(self):
        self.in_execution = False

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
            except Exception:
                pass
        
        if self.on_client_update:
            self.on_client_update()