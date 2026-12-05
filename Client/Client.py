import socket
import threading
from .Get_IP_Address import get_local_ip

"""
Main class for client management
"""
class Client:
    # Initializing the Client class
    def __init__(self):
        self.port = None
        self.ip_address = None
        self.client = None
        self.connected = False

    # Function to create the client and connect it to the server
    def initialize_client(self):
        self.port = 5000
        self.ip_address = get_local_ip()
        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client.connect((self.ip_address, self.port))
        self.connected = True

    """
    2. Function that starts receiving messages from the server
    """
    def reception_message(self, callback_msg):
        thread = threading.Thread(target=self._listen_server, args=(callback_msg,), daemon=True)
        thread.start()

    """
    Function executed by the receiving thread:
        Accumulate data into a buffer and handle line by line
    """
    def _listen_server(self, callback_msg):
        buffer = ""

        try:
            while self.connected:
                data = self.client.recv(1024)

                if not data:
                    break

                buffer += data.decode(errors='replace')

                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.strip():
                        callback_msg(line)
        except OSError:
            pass
        finally:
            if self.connected:
                callback_msg("Connessione chiusa dal server!")
            self.connected = False

    """
    3. Function for reading user message to be sent to the server
    """
    def send_message(self, message_to_send):
        if not self.connected:
            return False

        if not message_to_send.strip():
            return False

        try:
            self.client.sendall(message_to_send.encode() + b"\n")
            return True
        except OSError:
            return False

    def disconnect(self):
        self.connected = False
        try:
            self.client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.client.close()
        except OSError:
            pass