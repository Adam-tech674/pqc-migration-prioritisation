"""
Network latency and throughput analysis (supplementary to
analyse_results.py and analyse_breakdown.py).

Loads every session produced by client_node.py:
    --test latency     -> results/raw/rsa_only_net_<tag>.csv,
                           results/raw/hybrid_net_<tag>.csv
    --test throughput  -> results/raw/throughput_rsa_only_<tag>.csv,
                           results/raw/throughput_hybrid_<tag>.csv

This covers the two metrics (latency, throughput) that the in-process
benchmark_harness.py cannot measure, since it never touches a socket.
It does NOT replace analyse_results.py (handshake time, in-process) or
analyse_breakdown.py (component cost breakdown). All three are read
together for Chapter Four: handshake time, latency, and throughput are
reported as three separate, clearly-labelled measurements, not merged
into one number.

As with the rest of this project's analysis: median is used, not mean
(skewed distributions), sessions are reported individually alongside
a cross-session consistency check, and nothing is pooled into a single
headline figure without first showing whether the sessions agree.

Tags are discovered automatically from whatever files exist in
results/raw/, since session tags are free-form (session1, session2_5,
etc.), not a hardcoded range.
"""

import argparse
import glob
import os
import re
import statistics

import pandas as pd
import matplotlib.pyplot as plt

RESULTS_DIR = "results/raw"
FIGURES_DIR = "results/figures"
CONSISTENCY_THRESHOLD_PCT = 15.0  # matches analyse_results.py's threshold

# Sessions run under a deliberately different/changed condition (a one-off
# "strong network" test, a fresh-reboot diagnostic for host-load drift),
# not part of the main repeatability set even though they're otherwise
# valid sessions. Keep them out of the main consistency check so they
# aren't silently averaged in with normal-condition sessions; report them
# separately, by name, as supporting evidence for whatever they tested.
CONDITION_TEST_SESSIONS = {"strongnet1", "freshboot1"}


# --------------------------------------------------------------------------
# Latency
# --------------------------------------------------------------------------

def discover_latency_tags(include_condition_tests: bool = False) -> list[str]:
    paths = sorted(glob.glob(f"{RESULTS_DIR}/rsa_only_net_*.csv"))
    tags = [re.match(r"rsa_only_net_(.+)\.csv", os.path.basename(p)).group(1)
            for p in paths]
    tags = [t for t in tags
            if os.path.exists(f"{RESULTS_DIR}/hybrid_net_{t}.csv")]
    if not include_condition_tests:
        tags = [t for t in tags if t not in CONDITION_TEST_SESSIONS]
    return tags


def load_latency(tag: str) -> tuple[pd.Series, pd.Series]:
    rsa = pd.read_csv(f"{RESULTS_DIR}/rsa_only_net_{tag}.csv")[
        "handshake_time_seconds"] * 1000
    hyb = pd.read_csv(f"{RESULTS_DIR}/hybrid_net_{tag}.csv")[
        "handshake_time_seconds"] * 1000
    return rsa, hyb


def summarise(series: pd.Series) -> dict:
    return {
        "n": len(series),
        "median_ms": series.median(),
        "mean_ms": series.mean(),
        "stdev_ms": series.std(),
        "p95_ms": series.quantile(0.95),
        "min_ms": series.min(),
        "max_ms": series.max(),
    }


def check_consistency(values: list[float], labels: list[str], label: str,
                       threshold_pct: float = CONSISTENCY_THRESHOLD_PCT):
    overall = statistics.median(values)
    print(f"\n{label} cross-session consistency check "
          f"(median of sessions={overall:.4f}, threshold "
          f"{threshold_pct:.0f}%):")
    all_within = True
    for lab, v in zip(labels, values):
        pct_diff = abs(v - overall) / overall * 100
        flag = "" if pct_diff <= threshold_pct else "  <-- OUTLIER"
        print(f"  {lab}: {v:.4f}, {pct_diff:.1f}% from overall median{flag}")
        if pct_diff > threshold_pct:
            all_within = False
    if all_within:
        print(f"  All sessions within {threshold_pct:.0f}% of the overall "
              "median: repeatable.")
    else:
        print(f"  At least one session exceeds {threshold_pct:.0f}%. "
              "Report this honestly rather than quoting a single session.")


def run_latency_analysis(include_condition_tests: bool = False,
                         manual_exclude: set[str] = frozenset()):
    all_tags = discover_latency_tags(include_condition_tests=True)
    condition_tests = [t for t in all_tags if t in CONDITION_TEST_SESSIONS]
    tags = discover_latency_tags(include_condition_tests=include_condition_tests)
    tags = [t for t in tags if t not in manual_exclude]
    if manual_exclude & set(all_tags):
        print(f"Manually excluded: "
              f"{', '.join(sorted(manual_exclude & set(all_tags)))}")
    if not tags:
        print("No network latency sessions found "
              "(rsa_only_net_<tag>.csv / hybrid_net_<tag>.csv). Skipping.")
        return

    if condition_tests and not include_condition_tests:
        print(f"Excluding {len(condition_tests)} deliberate condition-test "
              f"session(s) from the main comparison: "
              f"{', '.join(condition_tests)}")
        print("These were run to test a specific changed condition (e.g. "
              "network strength, a fresh reboot), not as part of the main "
              "repeatability set. Run with include_condition_tests=True "
              "to include them, or read their numbers directly for the "
              "diagnostic they were testing.")

    print("=" * 60)
    print(f"NETWORK LATENCY: {len(tags)} main session(s) found: "
          f"{', '.join(tags)}")
    print("=" * 60)

    rsa_meds, hyb_meds, overhead_pcts = [], [], []
    for tag in tags:
        rsa, hyb = load_latency(tag)
        rsa_s, hyb_s = summarise(rsa), summarise(hyb)
        overhead_ms = hyb_s["median_ms"] - rsa_s["median_ms"]
        overhead_pct = overhead_ms / rsa_s["median_ms"] * 100
        print(f"\n{tag}:")
        print(f"  RSA-only : {rsa_s}")
        print(f"  Hybrid   : {hyb_s}")
        print(f"  Overhead : {overhead_ms:.4f} ms ({overhead_pct:.1f}%)")
        rsa_meds.append(rsa_s["median_ms"])
        hyb_meds.append(hyb_s["median_ms"])
        overhead_pcts.append(overhead_pct)

    check_consistency(rsa_meds, tags, "RSA-only median latency")
    check_consistency(hyb_meds, tags, "Hybrid median latency")

    print(f"\nOverhead across sessions: "
          f"{min(overhead_pcts):.1f}%-{max(overhead_pcts):.1f}% "
          f"(spread {max(overhead_pcts) - min(overhead_pcts):.1f} "
          "percentage points)")
    if len(tags) < 3:
        print("Fewer than 3 sessions: treat this range as provisional.")

    # Chart: median latency per session, RSA vs hybrid
    plt.figure()
    x = range(1, len(tags) + 1)
    plt.plot(x, rsa_meds, marker="o", label="RSA-only (network)")
    plt.plot(x, hyb_meds, marker="o", label="Hybrid (network)")
    plt.xticks(list(x), tags, rotation=30, ha="right")
    plt.ylabel("Median handshake latency (ms)")
    plt.title("Network Handshake Latency Across Sessions")
    plt.legend()
    plt.tight_layout()
    os.makedirs(FIGURES_DIR, exist_ok=True)
    plt.savefig(f"{FIGURES_DIR}/network_latency_sessions.png", dpi=200)
    plt.close()


# --------------------------------------------------------------------------
# Throughput
# --------------------------------------------------------------------------

def discover_throughput_tags(mode: str,
                             include_condition_tests: bool = False) -> list[str]:
    paths = sorted(glob.glob(f"{RESULTS_DIR}/throughput_{mode}_*.csv"))
    pattern = re.compile(rf"throughput_{mode}_(.+)\.csv")
    tags = [pattern.match(os.path.basename(p)).group(1) for p in paths]
    if not include_condition_tests:
        tags = [t for t in tags if t not in CONDITION_TEST_SESSIONS]
    return tags


def run_throughput_analysis(include_condition_tests: bool = False,
                            manual_exclude: set[str] = frozenset()):
    modes = ["rsa_only", "hybrid"]
    all_tags_by_mode = {
        m: discover_throughput_tags(m, include_condition_tests=True)
        for m in modes}
    tags_by_mode = {
        m: [t for t in discover_throughput_tags(
                m, include_condition_tests=include_condition_tests)
            if t not in manual_exclude]
        for m in modes}
    if not any(tags_by_mode.values()):
        print("\nNo throughput sessions found (throughput_<mode>_<tag>.csv)."
              " Skipping.")
        return

    print("\n" + "=" * 60)
    print("NETWORK THROUGHPUT")
    print("=" * 60)

    excluded_any = set()
    for m in modes:
        excluded_any |= (set(all_tags_by_mode[m]) - set(tags_by_mode[m]))
    if excluded_any:
        print(f"Excluding from main throughput comparison: "
              f"{', '.join(sorted(excluded_any))} "
              "(condition tests and/or manually excluded - same reasoning "
              "as the latency analysis above)")

    data = {m: {} for m in modes}  # mode -> concurrency -> [hps across sessions]
    for mode in modes:
        for tag in tags_by_mode[mode]:
            df = pd.read_csv(f"{RESULTS_DIR}/throughput_{mode}_{tag}.csv")
            total_errors = df["errors"].sum()
            if total_errors:
                print(f"  WARNING: {mode} {tag} had {total_errors} "
                      "connection error(s) - check before trusting this "
                      "session's numbers")
            for _, row in df.iterrows():
                c = int(row["concurrency"])
                data[mode].setdefault(c, []).append(row["handshakes_per_sec"])

    for mode in modes:
        if not data[mode]:
            continue
        print(f"\n{mode} (sessions: {', '.join(tags_by_mode[mode])}):")
        print(f"  {'concurrency':<12}{'median hps':>12}{'range':>20}")
        for c in sorted(data[mode]):
            vals = data[mode][c]
            print(f"  {c:<12}{statistics.median(vals):>12.1f}"
                  f"   ({min(vals):.1f}-{max(vals):.1f})")

    # Chart: median throughput vs concurrency, RSA vs hybrid, with
    # min-max range as error bars so session spread is visible rather
    # than hidden behind a single line.
    plt.figure()
    for mode, label in [("rsa_only", "RSA-only"), ("hybrid", "Hybrid")]:
        if not data[mode]:
            continue
        levels = sorted(data[mode])
        meds = [statistics.median(data[mode][c]) for c in levels]
        lo = [meds[i] - min(data[mode][c]) for i, c in enumerate(levels)]
        hi = [max(data[mode][c]) - meds[i] for i, c in enumerate(levels)]
        plt.errorbar(levels, meds, yerr=[lo, hi], marker="o", capsize=4,
                    label=label)
    plt.xlabel("Concurrent clients")
    plt.ylabel("Median handshakes/sec")
    plt.title("Network Throughput vs Concurrency\n"
              "(error bars show min-max range across sessions)")
    plt.legend()
    plt.tight_layout()
    os.makedirs(FIGURES_DIR, exist_ok=True)
    plt.savefig(f"{FIGURES_DIR}/network_throughput_concurrency.png", dpi=200)
    plt.close()

    print("\nNote for Chapter Three: throughput measured here reflects "
          "this threaded server implementation (Python's GIL limits "
          "genuine parallel CPU execution across threads) and per-"
          "handshake connection setup/teardown cost, not a theoretical "
          "multi-core ceiling. If throughput falls as concurrency rises, "
          "that is a property of this implementation to report, not a "
          "sign the measurement is broken.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-condition-tests", action="store_true",
                        help="include sessions tagged as deliberate "
                             "condition tests (e.g. strongnet1, "
                             "freshboot1) in the main comparison, instead "
                             "of reporting them separately")
    parser.add_argument("--exclude", type=str, default="",
                        help="comma-separated extra tags to exclude, e.g. "
                             "--exclude session2 for a known-bad capture")
    args = parser.parse_args()
    manual_exclude = {t.strip() for t in args.exclude.split(",") if t.strip()}

    run_latency_analysis(include_condition_tests=args.include_condition_tests,
                         manual_exclude=manual_exclude)
    run_throughput_analysis(include_condition_tests=args.include_condition_tests,
                            manual_exclude=manual_exclude)
    print(f"\nCharts saved to {FIGURES_DIR}/ (if any sessions were found)")


if __name__ == "__main__":
    main()
