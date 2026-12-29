"""
Network handshake server (latency / throughput measurement).

Differences from the original server_node.py:
  - Serves many connections in a loop, instead of accepting exactly
    one connection and exiting. The original design meant one process
    launch per trial; this version runs once per session and handles
    as many trials as the client sends.
  - Listens on TWO ports at once: RSA_PORT for RSA-only handshakes and
    HYBRID_PORT for hybrid handshakes, each with its own keypair,
    each in its own accept thread. This lets client_node.py alternate
    between the two algorithms within a single session (the same fix
    applied to benchmark_harness.py's --mode both), rather than
    running RSA and hybrid as two separate sessions and risking the
    session-to-session drift measured earlier in this project.
  - Each connection is handled in its own thread, so concurrent
    connections (used by client_node.py's throughput test) are
    actually served concurrently rather than queued behind a backlog
    of one.
  - Sends a real acknowledgement back to the client after deriving
    the session key, so the client can time a genuine round trip
    (connect -> exchange -> server confirms) instead of stopping its
    clock right after its own send() call returns.
  - Uses length-prefixed framing (network_common.py) instead of a
    b"||" delimiter, which could be corrupted by ciphertext bytes.

Known limitation (state this in Chapter Three): Python's GIL means
concurrent threads do not get genuine parallel CPU execution for the
RSA/ML-KEM math itself. Throughput figures measured here reflect this
threaded-server implementation's ability to interleave I/O and crypto
work, not a theoretical multi-core ceiling. That is a legitimate,
common limitation to disclose, not a reason the measurement is
invalid.

No remote shutdown protocol is implemented. Stop the server with
Ctrl+C or `docker compose down` once the client has finished its
test(s).
"""

import os
import socket
import threading

from Crypto.PublicKey import RSA

from rsa_handshake import rsa_generate_keypair, rsa_decrypt
from hybrid_handshake import (server_generate_kem_keypair,
                              server_decapsulate, derive_hybrid_session_key)
from network_common import send_msg, recv_msg

BIND_HOST = os.environ.get("BIND_HOST", "0.0.0.0")
RSA_PORT = int(os.environ.get("RSA_PORT", "5000"))
HYBRID_PORT = int(os.environ.get("HYBRID_PORT", "5001"))

ACK = b"OK"


def handle_rsa_connection(conn, rsa_priv, rsa_pub_bytes):
    try:
        send_msg(conn, rsa_pub_bytes)
        rsa_ct = recv_msg(conn)
        rsa_decrypt(rsa_priv, rsa_ct)  # server_secret recovered, unused here
        send_msg(conn, ACK)
    except (ConnectionError, OSError) as exc:
        print(f"[rsa] connection error: {exc}")
    finally:
        conn.close()


def handle_hybrid_connection(conn, rsa_priv, rsa_pub_bytes, kem, kyber_pub,
                             kem_lock):
    try:
        send_msg(conn, rsa_pub_bytes)
        send_msg(conn, kyber_pub)
        rsa_ct = recv_msg(conn)
        kyber_ct = recv_msg(conn)
        rsa_secret = rsa_decrypt(rsa_priv, rsa_ct)
        # oqs.KeyEncapsulation objects are not documented as thread-safe
        # for concurrent decap_secret() calls on the same object, so
        # concurrent connections are serialised here with a lock. The
        # operation itself is sub-millisecond, so this is not expected
        # to be the throughput bottleneck at the concurrency levels this
        # project tests; note it in Chapter Three regardless.
        with kem_lock:
            kyber_secret = server_decapsulate(kem, kyber_ct)
        derive_hybrid_session_key(rsa_secret, kyber_secret)  # sanity only
        send_msg(conn, ACK)
    except (ConnectionError, OSError) as exc:
        print(f"[hybrid] connection error: {exc}")
    finally:
        conn.close()


def serve(sock, handler, *handler_args):
    """Accept connections forever, each handled on its own thread."""
    threads = []
    try:
        while True:
            conn, addr = sock.accept()
            t = threading.Thread(target=handler, args=(conn, *handler_args),
                                 daemon=True)
            t.start()
            threads.append(t)
    except OSError:
        pass  # socket closed during shutdown
    for t in threads:
        t.join(timeout=5)


def main():
    print("Generating server RSA keypair (not timed)...")
    rsa_priv, rsa_pub = rsa_generate_keypair()
    rsa_pub_bytes = rsa_pub.export_key()

    print("Generating server Kyber keypair (not timed)...")
    kem, kyber_pub = server_generate_kem_keypair()
    kem_lock = threading.Lock()

    rsa_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    rsa_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    rsa_sock.bind((BIND_HOST, RSA_PORT))
    rsa_sock.listen(128)

    hyb_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    hyb_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    hyb_sock.bind((BIND_HOST, HYBRID_PORT))
    hyb_sock.listen(128)

    print(f"RSA-only listening on {BIND_HOST}:{RSA_PORT}")
    print(f"Hybrid   listening on {BIND_HOST}:{HYBRID_PORT}")
    print("Press Ctrl+C to stop.")

    rsa_thread = threading.Thread(
        target=serve, args=(rsa_sock, handle_rsa_connection, rsa_priv,
                            rsa_pub_bytes),
        daemon=True)
    hyb_thread = threading.Thread(
        target=serve, args=(hyb_sock, handle_hybrid_connection, rsa_priv,
                            rsa_pub_bytes, kem, kyber_pub, kem_lock),
        daemon=True)
    rsa_thread.start()
    hyb_thread.start()

    try:
        rsa_thread.join()
        hyb_thread.join()
    except KeyboardInterrupt:
        print("\nShutting down...")
        rsa_sock.close()
        hyb_sock.close()


if __name__ == "__main__":
    main()
