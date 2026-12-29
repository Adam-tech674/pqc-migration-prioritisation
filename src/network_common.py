"""
Shared wire protocol helpers for server_node.py / client_node.py.

The original client_node.py / server_node.py joined two binary values
with a b"||" delimiter and split on it. That is not safe: RSA-OAEP and
ML-KEM ciphertexts are effectively random bytes, and a ciphertext can
legitimately contain the two-byte sequence b"||" by chance, which would
corrupt the split. Framing each value with its own length prefix (as
done here) removes that risk entirely and is the standard fix.
"""

import struct


def send_msg(sock, data: bytes) -> None:
    """Send one length-prefixed message (4-byte big-endian length + body)."""
    sock.sendall(struct.pack(">I", len(data)) + data)


def recv_exact(sock, n: int) -> bytes:
    """Read exactly n bytes, or raise if the connection closes early."""
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError(
                "connection closed while expecting more data")
        buf.extend(chunk)
    return bytes(buf)


def recv_msg(sock) -> bytes:
    """Receive one length-prefixed message written by send_msg()."""
    (length,) = struct.unpack(">I", recv_exact(sock, 4))
    return recv_exact(sock, length)
