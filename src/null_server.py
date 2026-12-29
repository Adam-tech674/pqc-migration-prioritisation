"""
Null server for the throughput ceiling diagnosis.

It behaves like server_node.py as far as the network is concerned: same
thread per connection design, same length prefixed framing, same number
and size of messages, same acknowledgement. The only difference is that
it performs NO cryptography. It sends dummy bytes of the right size and
reads and discards what the client sends.

If this server also tops out near 90 connections per second, the ceiling
comes from the test setup (Python threads, TCP connection set up, Docker
networking, the client) and not from RSA or ML-KEM.

Ports default to 5100 (RSA shaped) and 5101 (hybrid shaped) so that it can
run beside the real server without clashing.
"""
import errno
import os
import socket
import sys
import threading
import time

from network_common import send_msg, recv_msg

BIND_HOST = os.environ.get("BIND_HOST", "0.0.0.0")
RSA_PORT = int(os.environ.get("NULL_RSA_PORT", "5100"))
HYBRID_PORT = int(os.environ.get("NULL_HYBRID_PORT", "5101"))
if os.environ.get("SWITCH_INTERVAL"):
    sys.setswitchinterval(float(os.environ["SWITCH_INTERVAL"]))

RSA_PUB = b"p" * 451        # size of a PEM encoded RSA-2048 public key
KYBER_PUB = b"k" * 1184     # ML-KEM-768 public key
ACK = b"OK"


def handle_rsa(conn):
    try:
        send_msg(conn, RSA_PUB)
        recv_msg(conn)
        send_msg(conn, ACK)
    except (ConnectionError, OSError):
        pass
    finally:
        conn.close()


def handle_hybrid(conn):
    try:
        send_msg(conn, RSA_PUB)
        send_msg(conn, KYBER_PUB)
        recv_msg(conn)
        recv_msg(conn)
        send_msg(conn, ACK)
    except (ConnectionError, OSError):
        pass
    finally:
        conn.close()


def serve(sock, handler):
    while True:
        try:
            conn, _ = sock.accept()
        except OSError as exc:
            # A temporary problem (too many open files, a connection reset while
            # waiting) must not end the accept loop, or the server would silently
            # stop accepting. Only a closed socket ends it.
            if getattr(exc, "errno", None) in (errno.EMFILE, errno.ENFILE, errno.ENOBUFS,
                                                errno.ENOMEM, errno.ECONNABORTED):
                time.sleep(0.01)
                continue
            return
        threading.Thread(target=handler, args=(conn,), daemon=True).start()


def listener(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((BIND_HOST, port))
    s.listen(128)
    return s


def main():
    r, h = listener(RSA_PORT), listener(HYBRID_PORT)
    print(f"Null server: RSA shaped on {RSA_PORT}, hybrid shaped on {HYBRID_PORT}. Ctrl+C to stop.")
    threading.Thread(target=serve, args=(r, handle_rsa), daemon=True).start()
    threading.Thread(target=serve, args=(h, handle_hybrid), daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
