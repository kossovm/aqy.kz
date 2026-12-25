import os
import socket
import sys

s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(3)
try:
    s.connect(os.environ.get("WORKER_SOCKET", "/run/aqy/worker.sock"))
    s.sendall(b"GET /health HTTP/1.0\r\nHost: worker\r\n\r\n")
    sys.exit(0 if b"200" in s.recv(64) else 1)
except OSError:
    sys.exit(1)
