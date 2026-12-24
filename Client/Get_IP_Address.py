import socket

def get_local_ip() -> str:
    """Resolve the local LAN IP without sending any packet.

    A UDP connect to a documentation-only address (RFC 5737 TEST-NET-1) makes
    the OS consult its routing table to pick the outgoing interface, without
    contacting any external host or leaking traffic.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
        except OSError:
            pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"