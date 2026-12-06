import socket

for port in (443, 9000):
    with socket.create_connection(("127.0.0.1", port), timeout=2):
        pass
