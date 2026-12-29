"""
Network handshake client (latency / throughput measurement).

Two test modes:

  --test latency    One connection per trial. Each trial opens a new TCP
                     connection and receives the server's public key(s),
                     but the timer does NOT include either of those two
                     steps. The timer starts once the public key(s) have
                     arrived and stops when the server's ack is received.
                     The timed region is therefore:
                       client crypto (RSA encrypt, and for hybrid also
                       Kyber encapsulation and key derivation)
                       -> send ciphertext(s)
                       -> server decrypt / decapsulate and key derivation
                       -> ack received.
                     TCP connection set-up and transmission of the server
                     public key(s) are excluded. Trials alternate between
                     RSA-only (RSA_PORT) and hybrid (HYBRID_PORT) within
                     the same run, with the order swapping each trial,
                     the same fix applied to benchmark_harness.py's
                     --mode both: it removes the session-to-session drift
                     problem measured earlier in this project, because
                     both algorithms see the same network, container and
                     host conditions in the same session. Because the
                     series are strongly autocorrelated, analyse the
                     paired per-trial difference (hybrid minus RSA), not
                     the two series as independent samples.

  --test throughput  Opens many connections concurrently (one thread per
                     concurrent "client") and reports completed
                     handshakes per second. Each handshake here includes
                     TCP connect and key transmission, because the
                     throughput clock covers whole connections, not the
                     latency timing region described above. Run at
                     several concurrency levels to see how throughput
                     scales. --mode selects the algorithm:
                       rsa_only, hybrid  One algorithm per run. If you run
                                         the two separately, they are
                                         measured at different times, so
                                         slow machine drift can bias the
                                         comparison (most visible at
                                         concurrency 1).
                       both              Alternating. Within each
                                         concurrency level the duration is
                                         split into --slices short slices,
                                         and RSA and hybrid slices take
                                         turns, with the starting
                                         algorithm swapping every round.
                                         Both algorithms therefore see
                                         the same drift. Totals are
                                         summed per algorithm, so each
                                         algorithm still gets --duration
                                         seconds of measured time per
                                         level (a "both" run takes about
                                         twice as long as a single one).

Output goes to results/raw/, using the same --tag convention as
benchmark_harness.py, so it sits in the same results tree as the
in-process timings:
  results/raw/rsa_only_net_<tag>.csv           (latency, seconds, 1 col)
  results/raw/hybrid_net_<tag>.csv             (latency, seconds, 1 col)
  results/raw/throughput_rsa_only_<tag>.csv    (one row per concurrency level)
  results/raw/throughput_hybrid_<tag>.csv      (one row per concurrency level)
--mode both writes both throughput files, with identical columns to the
single mode runs, so existing analysis scripts read them unchanged.

The rsa_only_net_/hybrid_net_ files intentionally use the same
"handshake_time_seconds" column name as benchmark_harness.py's output,
so analyse_results.py-style scripts can read them by pointing at a
different RESULTS_DIR / filename prefix, without needing a new parser.
"""

import argparse
import csv
import os
import socket
import threading
import time

from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes

from rsa_handshake import rsa_encrypt
from hybrid_handshake import client_encapsulate, derive_hybrid_session_key
from network_common import send_msg, recv_msg

SERVER_HOST = os.environ.get("SERVER_HOST", "localhost")
RSA_PORT = int(os.environ.get("RSA_PORT", "5000"))
HYBRID_PORT = int(os.environ.get("HYBRID_PORT", "5001"))
RESULTS_DIR = "results/raw"


def connect_with_retry(host, port, max_attempts=15, delay_seconds=1.0):
    """Same retry behaviour as the original client_node.py: the server
    container may not be accepting connections yet when this starts."""
    attempt = 0
    while attempt < max_attempts:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, port))
            return s
        except (ConnectionRefusedError, socket.gaierror) as exc:
            attempt += 1
            print(f"Could not connect to {host}:{port} "
                  f"(attempt {attempt}/{max_attempts}): {exc}")
            if attempt >= max_attempts:
                raise
            time.sleep(delay_seconds)


def one_rsa_handshake(host, port) -> float:
    """One RSA-only handshake over the network. Returns elapsed seconds,
    timed from the moment the server's public key is received (so the
    timing is comparable to the in-process harness's per-exchange cost
    plus one real network round trip) to the moment the server's ack
    is received."""
    s = connect_with_retry(host, port)
    try:
        rsa_pub_bytes = recv_msg(s)
        start = time.perf_counter()

        rsa_pub = RSA.import_key(rsa_pub_bytes)
        secret = get_random_bytes(32)
        ct = rsa_encrypt(rsa_pub, secret)
        send_msg(s, ct)
        ack = recv_msg(s)
        elapsed = time.perf_counter() - start
        assert ack == b"OK", f"unexpected server response: {ack!r}"
        return elapsed
    finally:
        s.close()


def one_hybrid_handshake(host, port) -> float:
    """One hybrid handshake over the network. Same timing convention
    as one_rsa_handshake()."""
    s = connect_with_retry(host, port)
    try:
        rsa_pub_bytes = recv_msg(s)
        kyber_pub = recv_msg(s)
        start = time.perf_counter()

        rsa_pub = RSA.import_key(rsa_pub_bytes)
        rsa_secret = get_random_bytes(32)
        rsa_ct = rsa_encrypt(rsa_pub, rsa_secret)
        kyber_ct, kyber_secret = client_encapsulate(kyber_pub)
        derive_hybrid_session_key(rsa_secret, kyber_secret)  # client key

        send_msg(s, rsa_ct)
        send_msg(s, kyber_ct)
        ack = recv_msg(s)
        elapsed = time.perf_counter() - start
        assert ack == b"OK", f"unexpected server response: {ack!r}"
        return elapsed
    finally:
        s.close()


def _ensure_dir(path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def save_raw(timings, path):
    _ensure_dir(path)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["trial", "handshake_time_seconds"])
        for i, t in enumerate(timings):
            writer.writerow([i, t])


def run_latency_test(host, trials, warmup, tag):
    print(f"Warm-up: {warmup} untimed round trips per algorithm...")
    for _ in range(warmup):
        one_rsa_handshake(host, RSA_PORT)
        one_hybrid_handshake(host, HYBRID_PORT)

    rsa_t, hyb_t = [], []
    print(f"Running {trials} alternating trials "
          "(order swaps each trial, as in --mode both)...")
    for i in range(trials):
        if i % 2 == 0:
            rsa_t.append(one_rsa_handshake(host, RSA_PORT))
            hyb_t.append(one_hybrid_handshake(host, HYBRID_PORT))
        else:
            hyb_t.append(one_hybrid_handshake(host, HYBRID_PORT))
            rsa_t.append(one_rsa_handshake(host, RSA_PORT))

    import statistics
    rsa_med, hyb_med = statistics.median(rsa_t), statistics.median(hyb_t)
    print(f"rsa_only median: {rsa_med * 1000:.4f} ms")
    print(f"hybrid   median: {hyb_med * 1000:.4f} ms")
    print(f"overhead: {(hyb_med - rsa_med) * 1000:.4f} ms "
          f"({(hyb_med / rsa_med - 1) * 100:.1f}%)")

    rsa_path = os.path.join(RESULTS_DIR, f"rsa_only_net_{tag}.csv")
    hyb_path = os.path.join(RESULTS_DIR, f"hybrid_net_{tag}.csv")
    save_raw(rsa_t, rsa_path)
    save_raw(hyb_t, hyb_path)
    print(f"Saved: {rsa_path}, {hyb_path}")


ALGORITHMS = {
    "rsa_only": (one_rsa_handshake, "RSA_PORT"),
    "hybrid": (one_hybrid_handshake, "HYBRID_PORT"),
}


def _algorithm(mode):
    """Return (handshake_function, port) for "rsa_only" or "hybrid".
    The port is read at call time, so it follows RSA_PORT / HYBRID_PORT."""
    fn, port_name = ALGORITHMS[mode]
    return fn, globals()[port_name]


def run_slice(host, mode, concurrency, seconds):
    """Run `concurrency` threads for `seconds`, each looping over whole
    handshakes (connect included). Returns (completed, errors, elapsed)
    for that slice."""
    handshake_fn, port = _algorithm(mode)
    counts = [0] * concurrency
    errors = [0] * concurrency
    stop_at = [0.0]  # mutable box so worker threads see the real value

    def worker(idx):
        local_count = 0
        local_errors = 0
        while time.perf_counter() < stop_at[0]:
            try:
                handshake_fn(host, port)
                local_count += 1
            except (ConnectionError, OSError, AssertionError):
                local_errors += 1
        counts[idx] = local_count
        errors[idx] = local_errors

    threads = [threading.Thread(target=worker, args=(i,))
               for i in range(concurrency)]
    start = time.perf_counter()
    stop_at[0] = start + seconds
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - start
    return sum(counts), sum(errors), elapsed


def _throughput_row(mode, concurrency, duration, completed, errors, elapsed):
    return {
        "mode": mode,
        "concurrency": concurrency,
        "duration_target_s": duration,
        "elapsed_actual_s": round(elapsed, 4),
        "completed": completed,
        "errors": errors,
        "handshakes_per_sec": round(completed / elapsed, 2),
    }


def _print_throughput_row(row):
    print(f"  {row['mode']:<9} concurrency={row['concurrency']:>3}  "
          f"completed={row['completed']:>5}  errors={row['errors']:>3}  "
          f"elapsed={row['elapsed_actual_s']:.2f}s  "
          f"throughput={row['handshakes_per_sec']:.1f} handshakes/sec")


def _save_throughput(rows, mode, tag):
    path = os.path.join(RESULTS_DIR, f"throughput_{mode}_{tag}.csv")
    _ensure_dir(path)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved: {path}")


def run_throughput_test(host, mode, concurrency_levels, duration, tag):
    """One algorithm per run (original behaviour)."""
    handshake_fn, port = _algorithm(mode)

    print(f"Warm-up: 5 untimed round trips ({mode})...")
    for _ in range(5):
        handshake_fn(host, port)

    rows = []
    for concurrency in concurrency_levels:
        completed, errors, elapsed = run_slice(host, mode, concurrency,
                                               duration)
        row = _throughput_row(mode, concurrency, duration,
                              completed, errors, elapsed)
        _print_throughput_row(row)
        rows.append(row)

    _save_throughput(rows, mode, tag)


def run_throughput_alternating(host, concurrency_levels, duration, slices,
                               tag):
    """Both algorithms in one run. At each concurrency level the duration
    is divided into `slices` short slices per algorithm. RSA and hybrid
    slices take turns, and the algorithm that goes first swaps every
    round, so slow drift in the machine affects both equally. Completed
    handshakes and elapsed time are summed per algorithm before the rate
    is computed."""
    slice_seconds = duration / slices

    print("Warm-up: 5 untimed round trips per algorithm...")
    for mode in ("rsa_only", "hybrid"):
        fn, port = _algorithm(mode)
        for _ in range(5):
            fn(host, port)

    rows = {"rsa_only": [], "hybrid": []}
    for level_index, concurrency in enumerate(concurrency_levels):
        totals = {m: [0, 0, 0.0] for m in rows}  # completed, errors, elapsed
        for round_index in range(slices):
            first_is_rsa = (round_index + level_index) % 2 == 0
            order = (("rsa_only", "hybrid") if first_is_rsa
                     else ("hybrid", "rsa_only"))
            for mode in order:
                completed, errors, elapsed = run_slice(
                    host, mode, concurrency, slice_seconds)
                totals[mode][0] += completed
                totals[mode][1] += errors
                totals[mode][2] += elapsed

        for mode in ("rsa_only", "hybrid"):
            completed, errors, elapsed = totals[mode]
            row = _throughput_row(mode, concurrency, duration,
                                  completed, errors, elapsed)
            _print_throughput_row(row)
            rows[mode].append(row)
        ratio = (rows["hybrid"][-1]["handshakes_per_sec"]
                 / rows["rsa_only"][-1]["handshakes_per_sec"])
        print(f"  hybrid / rsa_only = {ratio:.3f}")

    for mode in ("rsa_only", "hybrid"):
        _save_throughput(rows[mode], mode, tag)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", choices=["latency", "throughput"],
                        required=True)
    parser.add_argument("--tag", type=str, required=True,
                        help="session label used in output filenames, "
                             "e.g. session1")
    # latency test
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    # throughput test
    parser.add_argument("--mode", choices=["rsa_only", "hybrid", "both"],
                        help="required for --test throughput. 'both' "
                             "alternates RSA and hybrid slices within "
                             "the same run")
    parser.add_argument("--slices", type=int, default=5,
                        help="with --mode both: number of alternating "
                             "slices per algorithm at each concurrency "
                             "level (default 5)")
    parser.add_argument("--concurrency-levels", type=str, default="1,5,10,20",
                        help="comma-separated concurrent client counts, "
                             "e.g. 1,5,10,20")
    parser.add_argument("--duration", type=float, default=10.0,
                        help="seconds to run at each concurrency level")
    args = parser.parse_args()

    if args.test == "throughput" and not args.mode:
        parser.error("--mode is required with --test throughput")

    if args.test == "latency":
        run_latency_test(SERVER_HOST, args.trials, args.warmup, args.tag)
    else:
        levels = [int(x) for x in args.concurrency_levels.split(",")]
        if args.mode == "both":
            if args.slices < 1:
                parser.error("--slices must be at least 1")
            run_throughput_alternating(SERVER_HOST, levels, args.duration,
                                       args.slices, args.tag)
        else:
            run_throughput_test(SERVER_HOST, args.mode, levels,
                                args.duration, args.tag)
