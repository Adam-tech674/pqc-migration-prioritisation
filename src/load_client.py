"""
Load generator for the throughput ceiling diagnosis.

It runs whole connections (connect, exchange, acknowledgement) in a loop
from several client processes, each with several threads, and reports the
total number of completed connections per second. This lets you check
whether the single process, thread based client in client_node.py limits
the result.

  --target null    talk to null_server.py (no cryptography at all)
  --target real    talk to a real server (server_node.py or
                   server_node_mp.py), using the same handshake functions as
                   client_node.py

  --configs 1x1,1x20,4x5   a list of PROCESSESxTHREADS. 1x20 is one process
                   with 20 threads, which is what client_node.py does. 4x5 is
                   four processes with five threads each (also 20 clients).

Rows are appended to results/raw/ceiling_<tag>.csv.
"""
import argparse
import csv
import multiprocessing as mp
import os
import socket
import sys
import threading
import time

from network_common import send_msg, recv_msg

if os.environ.get("SWITCH_INTERVAL"):
    sys.setswitchinterval(float(os.environ["SWITCH_INTERVAL"]))

SIZES = {"rsa_ct": 256, "kyber_ct": 1088}


def null_handshake(host, port, algo):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.connect((host, port))
        recv_msg(s)
        if algo == "hybrid":
            recv_msg(s)
        send_msg(s, b"c" * SIZES["rsa_ct"])
        if algo == "hybrid":
            send_msg(s, b"d" * SIZES["kyber_ct"])
        ack = recv_msg(s)
        assert ack == b"OK"
    finally:
        s.close()


def get_fn(target, algo, host, port):
    if target == "null":
        return lambda: null_handshake(host, port, algo)
    import client_node as cn  # imports the crypto libraries only when needed
    fn = cn.one_rsa_handshake if algo == "rsa_only" else cn.one_hybrid_handshake
    return lambda: fn(host, port)


def proc_main(target, algo, host, port, threads, start_at, stop_at, q):
    fn = get_fn(target, algo, host, port)
    done = [0] * threads
    errs = [0] * threads
    kinds = [dict() for _ in range(threads)]   # error type counts per thread

    def worker(i):
        while time.time() < start_at:
            time.sleep(0.001)
        while time.time() < stop_at:
            try:
                fn()
                done[i] += 1
            except (ConnectionError, OSError, AssertionError) as exc:
                errs[i] += 1
                key = type(exc).__name__ + (f" errno {exc.errno}" if getattr(exc, "errno", None) else "")
                kinds[i][key] = kinds[i].get(key, 0) + 1

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    merged = {}
    for k in kinds:
        for name, n in k.items():
            merged[name] = merged.get(name, 0) + n
    q.put((sum(done), sum(errs), merged))


def run_config(target, algo, host, port, procs, threads, duration):
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    start_at = time.time() + 1.0 + 0.05 * procs
    stop_at = start_at + duration
    ps = [ctx.Process(target=proc_main, args=(target, algo, host, port, threads, start_at, stop_at, q))
          for _ in range(procs)]
    for p in ps:
        p.start()
    results = [q.get() for _ in ps]
    for p in ps:
        p.join()
    completed = sum(r[0] for r in results)
    errors = sum(r[1] for r in results)
    kinds = {}
    for r in results:
        for name, n in r[2].items():
            kinds[name] = kinds.get(name, 0) + n
    return completed, errors, duration, kinds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["null", "real"], required=True)
    ap.add_argument("--algo", choices=["rsa_only", "hybrid"], required=True)
    ap.add_argument("--host", default=os.environ.get("SERVER_HOST", "localhost"))
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--configs", default="1x1,1x5,1x20")
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--pause", type=float, default=0.0,
                    help="seconds to wait between configurations (use 65 for the null server, so that "
                         "sockets left in TIME_WAIT by one configuration are gone before the next)")
    ap.add_argument("--label", default="", help="short note, e.g. original_server or mp4_server")
    ap.add_argument("--tag", required=True)
    a = ap.parse_args()

    # warm up
    fn = get_fn(a.target, a.algo, a.host, a.port)
    for _ in range(5):
        fn()

    path = os.path.join("results", "raw", f"ceiling_{a.tag}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["label", "target", "algo", "port", "procs", "threads", "clients",
                        "duration_s", "completed", "errors", "per_second", "error_types"])
        for cfg in a.configs.split(","):
            p, t = (int(x) for x in cfg.lower().split("x"))
            completed, errors, dur, kinds = run_config(a.target, a.algo, a.host, a.port, p, t, a.duration)
            rate = completed / dur
            print(f"{a.label or a.target:<16} {a.algo:<9} {p}x{t:<3} clients={p*t:<3} "
                  f"completed={completed:<6} errors={errors:<3} {rate:8.1f} per second")
            if kinds:
                print("    error types:", ", ".join(f"{k} x{n}" for k, n in sorted(kinds.items())))
            w.writerow([a.label, a.target, a.algo, a.port, p, t, p * t, dur, completed, errors, round(rate, 2),
                        "; ".join(f"{k} x{n}" for k, n in sorted(kinds.items()))])
            if a.pause and cfg != a.configs.split(",")[-1]:
                time.sleep(a.pause)
    print("Saved:", path)


if __name__ == "__main__":
    main()
