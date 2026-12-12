import socket
import struct
from contextlib import contextmanager

from django.conf import settings


@contextmanager
def connect():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(45)
        client.connect(settings.CLAMD_SOCKET)
        yield client


def reply(client):
    data = bytearray()
    while len(data) < 4096:
        chunk = client.recv(1024)
        if not chunk:
            break
        data.extend(chunk)
        if data.endswith(b"\0"):
            return data[:-1].decode("utf-8")
    raise OSError("Incomplete clamd response")


def version():
    with connect() as client:
        client.sendall(b"zVERSION\0")
        result = reply(client)
        if not result.startswith("ClamAV ") or "/" not in result:
            raise OSError("No ClamAV signature version")
        return result[:180]


def infected(path):
    with connect() as client, path.open("rb") as source:
        client.sendall(b"zINSTREAM\0")
        for chunk in iter(lambda: source.read(65536), b""):
            client.sendall(struct.pack("!I", len(chunk)) + chunk)
        client.sendall(struct.pack("!I", 0))
        result = reply(client)
        if result == "stream: OK":
            return False
        if result.endswith(" FOUND"):
            return True
        raise OSError("ClamAV did not complete the scan")
