import time
import csv
import os
import gc
import json
import platform
import statistics
import argparse
import datetime
from functools import partial

import oqs
from Crypto.Random import get_random_bytes

from rsa_handshake import (run_rsa_handshake, rsa_generate_keypair,
                           rsa_encrypt, rsa_decrypt)
from hybrid_handshake import (run_hybrid_handshake,
                              server_generate_kem_keypair, KEM_ALG,
                              derive_hybrid_session_key)


def time_once(handshake_fn) -> float:
    start = time.perf_counter()
    handshake_fn()
    return time.perf_counter() - start


def warm_up(handshake_fns, warmup: int):
    """Run each handshake `warmup` times, interleaved, and discard results.
    Lets imports, caches, allocator and CPU frequency settle before timing."""
    for _ in range(warmup):
        for fn in handshake_fns:
            fn()


def time_handshake(handshake_fn, trials: int = 100) -> list[float]:
    """Single-algorithm timing (original behaviour)."""
    return [time_once(handshake_fn) for _ in range(trials)]


def time_alternating(rsa_fn, hybrid_fn, trials: int = 100):
    """Time both algorithms in the same process, alternating every trial.

    The algorithm that goes first is swapped each trial (RSA first on even
    trials, hybrid first on odd trials) so neither is systematically run
    second. Any slow drift (thermal, frequency, background load) then hits
    both algorithms equally.

    Returns (rsa_timings, hybrid_timings, first) where first[i] is the
    algorithm that ran first on trial i.
    """
    rsa_t, hyb_t, first = [], [], []
    for i in range(trials):
        if i % 2 == 0:
            rsa_t.append(time_once(rsa_fn))
            hyb_t.append(time_once(hybrid_fn))
            first.append("rsa_only")
        else:
            hyb_t.append(time_once(hybrid_fn))
            rsa_t.append(time_once(rsa_fn))
            first.append("hybrid")
    return rsa_t, hyb_t, first


def summarise(timings: list[float]) -> dict:
    ms = sorted(t * 1000 for t in timings)
    n = len(ms)
    return {
        "n": n,
        "median_ms": statistics.median(ms),
        "mean_ms": statistics.mean(ms),
        "stdev_ms": statistics.stdev(ms) if n > 1 else 0.0,
        "p95_ms": ms[min(n - 1, int(0.95 * n))],
        "min_ms": ms[0],
        "max_ms": ms[-1],
    }


def _ensure_dir(path: str):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def save_raw(timings: list[float], path: str):
    """Same format as before: trial, handshake_time_seconds."""
    _ensure_dir(path)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["trial", "handshake_time_seconds"])
        for i, t in enumerate(timings):
            writer.writerow([i, t])


def save_paired(rsa_t, hyb_t, first, path: str):
    """Paired file for 'both' mode: one row per trial with both timings."""
    _ensure_dir(path)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["trial", "first_algorithm",
                         "rsa_only_seconds", "hybrid_seconds"])
        for i, (r, h, fst) in enumerate(zip(rsa_t, hyb_t, first)):
            writer.writerow([i, fst, r, h])


BREAKDOWN_COMPONENTS = [
    "random_32b",         # client: fresh 32-byte RSA secret
    "rsa_encrypt",        # client: RSA-OAEP encrypt to server public key
    "kem_object_create",  # client: oqs.KeyEncapsulation(...) construction
    "kem_encap",          # client: ML-KEM-768 encapsulation
    "hkdf_client",        # client: HKDF-SHA384 hybrid key derivation
    "rsa_decrypt",        # server: RSA-OAEP decrypt (private key op)
    "kem_decap",          # server: ML-KEM-768 decapsulation
    "hkdf_server",        # server: HKDF-SHA384 hybrid key derivation
    "kem_object_free",    # client KEM object released
]
# Components that exist only in the hybrid handshake (not in RSA-only)
PQ_ONLY_COMPONENTS = ["kem_object_create", "kem_encap", "kem_decap",
                      "kem_object_free", "hkdf_client", "hkdf_server"]


def _timed(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return time.perf_counter() - start, result


def time_breakdown(rsa_fn, hybrid_fn, rsa_priv, rsa_pub, kem, kyber_pub,
                   trials: int = 100) -> list[dict]:
    """Per trial: time the full RSA and hybrid handshakes AND each step of
    the hybrid handshake individually (mirroring run_hybrid_handshake).

    The full-handshake timings are kept alongside so the sum of the
    components can be checked against the end-to-end figure.
    """
    rows = []
    for _ in range(trials):
        row = {}
        row["rsa_handshake_total"] = time_once(rsa_fn)
        row["hybrid_handshake_total"] = time_once(hybrid_fn)

        row["random_32b"], secret = _timed(get_random_bytes, 32)
        row["rsa_encrypt"], rsa_ct = _timed(rsa_encrypt, rsa_pub, secret)
        row["kem_object_create"], client_kem = _timed(
            oqs.KeyEncapsulation, KEM_ALG)
        row["kem_encap"], (kem_ct, kem_secret_c) = _timed(
            client_kem.encap_secret, kyber_pub)
        row["hkdf_client"], key_c = _timed(
            derive_hybrid_session_key, secret, kem_secret_c)
        row["rsa_decrypt"], srv_secret = _timed(rsa_decrypt, rsa_priv, rsa_ct)
        row["kem_decap"], kem_secret_s = _timed(kem.decap_secret, kem_ct)
        row["hkdf_server"], key_s = _timed(
            derive_hybrid_session_key, srv_secret, kem_secret_s)

        start = time.perf_counter()
        del client_kem
        row["kem_object_free"] = time.perf_counter() - start

        assert key_c == key_s, "Hybrid handshake mismatch!"
        rows.append(row)
    return rows


def summarise_breakdown(rows: list[dict]) -> dict:
    med = lambda k: statistics.median(r[k] for r in rows) * 1000
    out = {"components_median_ms": {k: med(k) for k in BREAKDOWN_COMPONENTS}}
    hyb, rsa = med("hybrid_handshake_total"), med("rsa_handshake_total")
    comp_sum = sum(out["components_median_ms"].values())
    pq = sum(out["components_median_ms"][k] for k in PQ_ONLY_COMPONENTS)
    out.update({
        "rsa_handshake_total_median_ms": rsa,
        "hybrid_handshake_total_median_ms": hyb,
        "sum_of_components_median_ms": comp_sum,
        "unaccounted_median_ms": hyb - comp_sum,
        "pq_only_components_median_ms": pq,
        "measured_overhead_hybrid_minus_rsa_median_ms": hyb - rsa,
    })
    return out


def print_breakdown(summary: dict):
    hyb = summary["hybrid_handshake_total_median_ms"]
    print(f"\n{'component':<20}{'median ms':>10}{'% of hybrid':>13}")
    for k, v in summary["components_median_ms"].items():
        tag = "  (PQ only)" if k in PQ_ONLY_COMPONENTS else ""
        print(f"{k:<20}{v:>10.4f}{v / hyb * 100:>12.1f}%{tag}")
    print("-" * 43)
    print(f"{'sum of components':<20}"
          f"{summary['sum_of_components_median_ms']:>10.4f}")
    print(f"{'hybrid end-to-end':<20}{hyb:>10.4f}")
    print(f"{'unaccounted':<20}{summary['unaccounted_median_ms']:>10.4f}"
          "  (call overhead, cipher setup, assert)")
    print(f"{'rsa end-to-end':<20}"
          f"{summary['rsa_handshake_total_median_ms']:>10.4f}")
    print(f"\nPQ-only components : "
          f"{summary['pq_only_components_median_ms']:.4f} ms")
    print(f"hybrid - rsa       : "
          f"{summary['measured_overhead_hybrid_minus_rsa_median_ms']:.4f} ms")


def save_breakdown(rows: list[dict], path: str):
    _ensure_dir(path)
    cols = ["rsa_handshake_total", "hybrid_handshake_total"] \
        + BREAKDOWN_COMPONENTS
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["trial"] + [c + "_seconds" for c in cols])
        for i, r in enumerate(rows):
            writer.writerow([i] + [r[c] for c in cols])


def save_metadata(path: str, args, summaries: dict):
    """Record run settings and environment next to the results."""
    meta = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "mode": args.mode,
        "trials": args.trials,
        "warmup": args.warmup,
        "gc_disabled_during_timing": not args.keep_gc,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "summary": summaries,
    }
    _ensure_dir(path)
    with open(path, "w") as f:
        json.dump(meta, f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["rsa_only", "hybrid", "both", "breakdown"],
                        required=True)
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=20,
                        help="untimed warm-up handshakes per algorithm "
                             "(discarded, not written to CSV)")
    parser.add_argument("--out", type=str,
                        help="output CSV (rsa_only / hybrid modes)")
    parser.add_argument("--outdir", type=str, default="results/raw",
                        help="output folder (both / breakdown modes)")
    parser.add_argument("--tag", type=str,
                        help="session label used in filenames (both / breakdown), "
                             "e.g. session7")
    parser.add_argument("--keep-gc", action="store_true",
                        help="leave Python garbage collection enabled "
                             "during timing (default: disabled while timing)")
    args = parser.parse_args()

    if args.mode in ("both", "breakdown"):
        if not args.tag:
            parser.error("--tag is required with --mode both / breakdown")
    elif not args.out:
        parser.error("--out is required with --mode rsa_only / hybrid")

    # Keypairs are generated ONCE, before timing begins, so trials measure
    # only the handshake exchange, not key generation. A real server reuses
    # one long-lived keypair across many connections.
    if args.mode == "rsa_only":
        print("Generating server RSA keypair (not timed)...")
        server_priv, server_pub = rsa_generate_keypair()
        rsa_fn = partial(run_rsa_handshake, server_priv, server_pub)
        fns = [rsa_fn]

    elif args.mode == "hybrid":
        print("Generating server RSA and Kyber keypairs (not timed)...")
        server_rsa_priv, server_rsa_pub = rsa_generate_keypair()
        kem, server_kyber_pub = server_generate_kem_keypair()
        hybrid_fn = partial(run_hybrid_handshake, server_rsa_priv,
                            server_rsa_pub, kem, server_kyber_pub)
        fns = [hybrid_fn]

    else:  # both / breakdown: share ONE RSA keypair so key differences
        # can't bias results
        print("Generating server RSA and Kyber keypairs (not timed)...")
        server_rsa_priv, server_rsa_pub = rsa_generate_keypair()
        kem, server_kyber_pub = server_generate_kem_keypair()
        rsa_fn = partial(run_rsa_handshake, server_rsa_priv, server_rsa_pub)
        hybrid_fn = partial(run_hybrid_handshake, server_rsa_priv,
                            server_rsa_pub, kem, server_kyber_pub)
        fns = [rsa_fn, hybrid_fn]

    print(f"Warm-up: {args.warmup} untimed handshakes per algorithm...")
    warm_up(fns, args.warmup)

    # Collect garbage now, then keep it off during timing so a collection
    # cycle cannot land inside a single measurement (as timeit does).
    gc.collect()
    if not args.keep_gc:
        gc.disable()
    try:
        if args.mode == "rsa_only":
            timings = time_handshake(rsa_fn, trials=args.trials)
        elif args.mode == "hybrid":
            timings = time_handshake(hybrid_fn, trials=args.trials)
        elif args.mode == "both":
            rsa_t, hyb_t, first = time_alternating(
                rsa_fn, hybrid_fn, trials=args.trials)
        else:  # breakdown
            rows = time_breakdown(rsa_fn, hybrid_fn, server_rsa_priv,
                                  server_rsa_pub, kem, server_kyber_pub,
                                  trials=args.trials)
    finally:
        gc.enable()

    if args.mode == "both":
        rsa_path = os.path.join(args.outdir, f"rsa_only_{args.tag}.csv")
        hyb_path = os.path.join(args.outdir, f"hybrid_{args.tag}.csv")
        pair_path = os.path.join(args.outdir, f"paired_{args.tag}.csv")
        meta_path = os.path.join(args.outdir, f"meta_{args.tag}.json")

        summaries = {"rsa_only": summarise(rsa_t), "hybrid": summarise(hyb_t)}
        ratio = (summaries["hybrid"]["median_ms"]
                 / summaries["rsa_only"]["median_ms"])
        print("rsa_only summary:", summaries["rsa_only"])
        print("hybrid summary:  ", summaries["hybrid"])
        print(f"median overhead ratio (hybrid/rsa): {ratio:.3f} "
              f"({(ratio - 1) * 100:.1f}%)")

        save_raw(rsa_t, rsa_path)   # same format as the single-mode files
        save_raw(hyb_t, hyb_path)
        save_paired(rsa_t, hyb_t, first, pair_path)
        save_metadata(meta_path, args, summaries)
        print(f"Saved: {rsa_path}, {hyb_path}, {pair_path}, {meta_path}")
    elif args.mode == "breakdown":
        summary = summarise_breakdown(rows)
        print_breakdown(summary)
        bd_path = os.path.join(args.outdir, f"breakdown_{args.tag}.csv")
        meta_path = os.path.join(args.outdir, f"meta_breakdown_{args.tag}.json")
        save_breakdown(rows, bd_path)
        save_metadata(meta_path, args, summary)
        print(f"Saved: {bd_path}, {meta_path}")
    else:
        summaries = {args.mode: summarise(timings)}
        print(f"{args.mode} summary:", summaries[args.mode])
        save_raw(timings, args.out)
        save_metadata(os.path.splitext(args.out)[0] + ".meta.json",
                      args, summaries)
