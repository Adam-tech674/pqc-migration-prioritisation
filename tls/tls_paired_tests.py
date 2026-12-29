"""Paired analysis of the TLS 1.3 handshake timings (tls_bench output).

For each CSV: medians and 95th percentiles of both groups, overhead of the
hybrid group over the classical group (median ratio minus one), a 95%
bootstrap interval for the overhead (trial pairs resampled together, 10,000
resamples, fixed seed), the median paired difference, a Wilcoxon signed rank
test, a sign test, and the lag 1 autocorrelation of the paired differences.

Usage:
  python3 tls_paired_tests.py CLASSICAL_COLUMN HYBRID_COLUMN file1.csv [file2.csv ...]
e.g.
  python3 tls_paired_tests.py X25519_seconds X25519MLKEM768_seconds tls_day1.csv tls_day2.csv
"""
import csv
import sys

import numpy as np
from scipy.stats import binomtest, wilcoxon

classical_col, hybrid_col = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(2026)
for path in sys.argv[3:]:
    rows = list(csv.DictReader(open(path)))
    c = np.array([float(r[classical_col]) for r in rows]) * 1e3
    h = np.array([float(r[hybrid_col]) for r in rows]) * 1e3
    d = h - c
    n = len(d)
    overhead = 100 * (np.median(h) / np.median(c) - 1)
    idx = rng.integers(0, n, (10000, n))
    boot = 100 * (np.median(h[idx], axis=1) / np.median(c[idx], axis=1) - 1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    w = wilcoxon(d)
    pos = int((d > 0).sum())
    sg = binomtest(pos, n, 0.5)
    x = d - d.mean()
    ac = float((x[:-1] * x[1:]).sum() / (x * x).sum())
    print(f"{path}: n={n}")
    print(f"  classical median {np.median(c):.4f} ms, p95 {np.percentile(c, 95):.4f} ms")
    print(f"  hybrid    median {np.median(h):.4f} ms, p95 {np.percentile(h, 95):.4f} ms")
    print(f"  overhead {overhead:.2f}%  95% interval [{lo:.2f}, {hi:.2f}]")
    print(f"  median paired difference {np.median(d):.4f} ms")
    print(f"  hybrid slower in {pos} of {n} trials; Wilcoxon p = {w.pvalue:.3g}; sign test p = {sg.pvalue:.3g}")
    print(f"  lag 1 autocorrelation of the paired differences {ac:.2f}")
