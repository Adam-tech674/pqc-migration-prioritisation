"""
Multi process version of server_node.py, for the throughput ceiling diagnosis.

The key pairs are generated once in the parent process (not timed). The
parent then starts WORKERS child processes. Each child opens its own
listening sockets on the same ports using SO_REUSEPORT, so the operating
system spreads new connections across the workers, and each child serves
its connections with the same handler functions and the same thread per
connection design as server_node.py. Nothing in the handlers is changed.

If throughput rises with the number of workers, the ceiling in the original
server was caused by the Python global interpreter lock (one process can run
Python code on one core at a time) and not by RSA, ML-KEM or the network.

Environment variables
  WORKERS          number of server processes (default 4)
  RSA_PORT         default 5200 here, so it can run beside the real server
  HYBRID_PORT      default 5201
  SWITCH_INTERVAL  optional, seconds, sets sys.setswitchinterval()
"""
import multiprocessing as mp
import os
import socket
import sys
import threading

os.environ.setdefault("RSA_PORT", "5200")
os.environ.setdefault("HYBRID_PORT", "5201")

import server_node as sn  # noqa: E402  (reads the ports above)
from rsa_handshake import rsa_generate_keypair  # noqa: E402
from hybrid_handshake import server_generate_kem_keypair  # noqa: E402

WORKERS = int(os.environ.get("WORKERS", "4"))
if os.environ.get("SWITCH_INTERVAL"):
    sys.setswitchinterval(float(os.environ["SWITCH_INTERVAL"]))


def listener(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind((sn.BIND_HOST, port))
    s.listen(128)
    return s


def worker(rsa_priv, rsa_pub_bytes, kem, kyber_pub):
    kem_lock = threading.Lock()
    r, h = listener(sn.RSA_PORT), listener(sn.HYBRID_PORT)
    t1 = threading.Thread(target=sn.serve, args=(
        r, sn.handle_rsa_connection, rsa_priv, rsa_pub_bytes), daemon=True)
    t2 = threading.Thread(target=sn.serve, args=(
        h, sn.handle_hybrid_connection, rsa_priv, rsa_pub_bytes, kem,
        kyber_pub, kem_lock), daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()


def main():
    print("Generating server RSA keypair (not timed)...")
    rsa_priv, rsa_pub = rsa_generate_keypair()
    rsa_pub_bytes = rsa_pub.export_key()
    print("Generating server Kyber keypair (not timed)...")
    kem, kyber_pub = server_generate_kem_keypair()
    ctx = mp.get_context("fork")
    procs = [ctx.Process(target=worker, args=(rsa_priv, rsa_pub_bytes, kem, kyber_pub),
                         daemon=True) for _ in range(WORKERS)]
    for p in procs:
        p.start()
    print(f"{WORKERS} worker processes: RSA on {sn.RSA_PORT}, hybrid on {sn.HYBRID_PORT}. Ctrl+C to stop.")
    try:
        for p in procs:
            p.join()
    except KeyboardInterrupt:
        print("\nStopping workers...")
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
