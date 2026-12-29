"""
Final analysis for in-process handshake-time benchmarking results.

Loads RSA-only and hybrid CSVs produced by:
    benchmark_harness.py --mode both --trials 100 --warmup 20 --tag <tag>
(or the older --mode rsa_only / --mode hybrid, same output format).

Sessions are discovered automatically from whatever rsa_only_<tag>.csv /
hybrid_<tag>.csv pairs exist in results/raw/, rather than a hardcoded
list, since session tags are free-form and change over the life of a
project (session1, session2_5, session7, ...). A hardcoded SESSIONS list
is exactly what broke this script before: it silently assumed clean
session1/session2/session3 names that didn't match the project's actual
files.

Only sessions run with --mode both (alternating RSA/hybrid within the
same process) are safe to compare directly against each other, since
that is what removes the session-to-session drift measured earlier in
this project. Older sessions run as separate --mode rsa_only / --mode
hybrid calls are a different experimental design (sequential, not
alternating) and are excluded from the cross-session comparison here by
default - mixing designs would confound "which session" with "which
methodology". Pass --include-legacy to include them anyway, clearly
labelled, if you specifically want to show the before/after contrast
between the two designs (a legitimate thing to report, just not as one
undifferentiated set).

Per the rest of this project's analysis: median is used (not mean - the
data is right-skewed), trial 0 is dropped (consistently the slowest
trial, a warm-up artefact), and nothing is pooled into a single headline
figure without first reporting whether the sessions agree.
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
CONSISTENCY_THRESHOLD_PCT = 15.0

# Sessions known to have used the OLD sequential (non-alternating) design,
# not --mode both. Edit this if you know of others; there is no reliable
# way to detect this automatically from the CSV alone.
LEGACY_SESSIONS = {"session1", "session2", "session2_3", "session2_5",
                   "session2_6"}

# Sessions run under deliberately different conditions (e.g. a one-off
# "strong network" test), not meant to be pooled into the main
# repeatability comparison even though they used --mode both. Add tags
# here, or exclude them at the command line with --exclude.
CONDITION_TEST_SESSIONS = {"strongnet1"}


def discover_sessions() -> list[str]:
    paths = sorted(glob.glob(f"{RESULTS_DIR}/rsa_only_*.csv"))
    tags = []
    for p in paths:
        name = os.path.basename(p)
        m = re.match(r"rsa_only_(.+)\.csv", name)
        if not m:
            continue
        tag = m.group(1)
        # Exclude network-latency files (rsa_only_net_<tag>.csv) and
        # migration-style logs, which share the rsa_only_ prefix but are
        # not handshake-time sessions in this format.
        if tag.startswith("net_"):
            continue
        if os.path.exists(f"{RESULTS_DIR}/hybrid_{tag}.csv"):
            tags.append(tag)
    return tags


def load_session(mode: str, tag: str) -> pd.Series:
    path = f"{RESULTS_DIR}/{mode}_{tag}.csv"
    df = pd.read_csv(path)
    series = df["handshake_time_seconds"] * 1000  # seconds -> ms
    return series.iloc[1:]  # drop trial 0 (warm-up artefact)


def summarise(series: pd.Series) -> dict:
    return {
        "n": len(series),
        "median_ms": series.median(),
        "mean_ms": series.mean(),
        "stdev_ms": series.std(),
        "min_ms": series.min(),
        "max_ms": series.max(),
    }


def check_consistency(values: list[float], labels: list[str], label: str,
                       threshold_pct: float = CONSISTENCY_THRESHOLD_PCT):
    overall = statistics.median(values)
    print(f"\n{label} cross-session consistency check "
          f"(median of sessions={overall:.4f} ms, threshold "
          f"{threshold_pct:.0f}%):")
    all_within = True
    for lab, v in zip(labels, values):
        pct_diff = abs(v - overall) / overall * 100
        flag = "" if pct_diff <= threshold_pct else "  <-- OUTLIER"
        print(f"  {lab}: median={v:.3f} ms, {pct_diff:.1f}% from overall "
              f"median{flag}")
        if pct_diff > threshold_pct:
            all_within = False
    if all_within:
        print(f"  All sessions within {threshold_pct:.0f}% of the overall "
              "median: results are repeatable.")
    else:
        print(f"  At least one session exceeds the {threshold_pct:.0f}% "
              "threshold. Report this honestly in Chapter Four rather "
              "than silently dropping the outlier session.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-legacy", action="store_true",
                        help="include sessions run with the old "
                             "non-alternating design (clearly labelled), "
                             "instead of only --mode both sessions")
    parser.add_argument("--include-condition-tests", action="store_true",
                        help="include sessions tagged as deliberate "
                             "condition tests (e.g. strongnet1), instead "
                             "of excluding them from the main comparison")
    parser.add_argument("--exclude", type=str, default="",
                        help="comma-separated extra tags to exclude from "
                             "this run, e.g. --exclude session5 for a "
                             "known-bad/noisy capture")
    args = parser.parse_args()
    manual_exclude = {t.strip() for t in args.exclude.split(",") if t.strip()}

    os.makedirs(FIGURES_DIR, exist_ok=True)

    all_tags = discover_sessions()
    if not all_tags:
        print(f"No sessions found in {RESULTS_DIR}/ "
              "(expected rsa_only_<tag>.csv + hybrid_<tag>.csv pairs).")
        return

    legacy = [t for t in all_tags if t in LEGACY_SESSIONS]
    condition_tests = [t for t in all_tags if t in CONDITION_TEST_SESSIONS]
    tags = list(all_tags)
    if not args.include_legacy:
        tags = [t for t in tags if t not in LEGACY_SESSIONS]
    if not args.include_condition_tests:
        tags = [t for t in tags if t not in CONDITION_TEST_SESSIONS]
    tags = [t for t in tags if t not in manual_exclude]

    if legacy and not args.include_legacy:
        print(f"Excluding {len(legacy)} legacy (non-alternating) "
              f"session(s) from the comparison: {', '.join(legacy)}")
        print("These used the old sequential rsa_only-then-hybrid design, "
              "not --mode both, so they are a different experimental "
              "design, not directly comparable session-to-session. "
              "Re-run with --include-legacy to include them anyway.")
    if condition_tests and not args.include_condition_tests:
        print(f"Excluding {len(condition_tests)} deliberate condition-test "
              f"session(s) from the comparison: "
              f"{', '.join(condition_tests)}")
        print("These were run to test a specific changed condition (e.g. "
              "network strength), not as part of the main repeatability "
              "set. Re-run with --include-condition-tests to include them "
              "anyway.")
    if manual_exclude & set(all_tags):
        print(f"Manually excluded via --exclude: "
              f"{', '.join(sorted(manual_exclude & set(all_tags)))}")

    if not tags:
        print("No --mode both sessions found. Run benchmark_harness.py "
              "--mode both to produce comparable sessions, or re-run with "
              "--include-legacy to analyse the old sessions as-is.")
        return

    print("=" * 60)
    print(f"PER-SESSION SUMMARY ({len(tags)} session(s): "
          f"{', '.join(tags)})")
    print("=" * 60)

    rsa_meds, hyb_meds = [], []
    for tag in tags:
        rsa = load_session("rsa_only", tag)
        hyb = load_session("hybrid", tag)
        rsa_s, hyb_s = summarise(rsa), summarise(hyb)
        overhead_ms = hyb_s["median_ms"] - rsa_s["median_ms"]
        overhead_pct = overhead_ms / rsa_s["median_ms"] * 100
        print(f"\n{tag}:")
        print(f"  RSA-only : {rsa_s}")
        print(f"  Hybrid   : {hyb_s}")
        print(f"  Overhead : {overhead_ms:.4f} ms ({overhead_pct:.1f}%)")
        rsa_meds.append(rsa_s["median_ms"])
        hyb_meds.append(hyb_s["median_ms"])

    print("\n" + "=" * 60)
    print("CROSS-SESSION CONSISTENCY")
    print("=" * 60)
    check_consistency(rsa_meds, tags, "RSA-only")
    check_consistency(hyb_meds, tags, "Hybrid")

    overhead_pcts = [(h - r) / r * 100 for r, h in zip(rsa_meds, hyb_meds)]
    print(f"\nOverhead across sessions: {min(overhead_pcts):.1f}%-"
          f"{max(overhead_pcts):.1f}% (spread "
          f"{max(overhead_pcts) - min(overhead_pcts):.1f} percentage "
          "points)")
    if len(tags) < 3:
        print("Fewer than 3 sessions: treat this range as provisional.")

    # Chart 1: per-session medians, RSA vs hybrid (replaces the pooled
    # boxplot - pooling sessions with known drift between them would
    # misrepresent the spread as a single clean distribution)
    plt.figure()
    x = range(1, len(tags) + 1)
    plt.plot(x, rsa_meds, marker="o", label="RSA-2048")
    plt.plot(x, hyb_meds, marker="o", label="RSA-Kyber Hybrid")
    plt.xticks(list(x), tags, rotation=30, ha="right")
    plt.ylabel("Median handshake time (ms)")
    plt.title("Median Handshake Time Across Sessions\n"
              "(trial 0 / warm-up excluded)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(f"{FIGURES_DIR}/session_consistency.png", dpi=200)
    plt.close()

    # Chart 2: overhead percentage per session, so the spread itself is
    # visible at a glance rather than inferred from two overlapping lines
    plt.figure()
    plt.bar([str(t) for t in tags], overhead_pcts)
    plt.ylabel("Hybrid overhead over RSA-only (%)")
    plt.title("Per-Session Hybrid Overhead")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(f"{FIGURES_DIR}/overhead_per_session.png", dpi=200)
    plt.close()

    print(f"\nCharts saved to {FIGURES_DIR}/")


if __name__ == "__main__":
    main()
