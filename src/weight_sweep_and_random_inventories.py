"""Weight sweep and random inventory simulation reported in Section 4.2.2.

Part 1 varies the sensitivity weight from 0.05 to 0.95 in steps of 0.05 and
compares the order with the 0.5/0.5 baseline using Spearman's coefficient.
Part 2 repeats the comparison on 10,000 random inventories of eight assets
(ratings drawn uniformly from 1 to 10, seed 2026).
Usage: python3 weight_sweep_and_random_inventories.py simulated_assets.json
"""
import json, sys
import numpy as np
from scipy.stats import spearmanr

A = json.load(open(sys.argv[1]))
S = np.array([a['data_sensitivity'] for a in A], float)
C = np.array([a['operational_criticality'] for a in A], float)

def score(s, c, w):
    return w * s + (1 - w) * c

base = score(S, C, 0.5)
print("Fine sweep: weight on sensitivity, Spearman vs baseline, top three")
for w in np.round(np.arange(0.05, 1.0, 0.05), 2):
    sc = score(S, C, w)
    r = spearmanr(base, sc)[0]
    same = set(np.argsort(-sc, kind='stable')[:3]) == set(np.argsort(-base, kind='stable')[:3])
    print(w, round(r, 3), 'top three same' if same else 'top three differs')

rng = np.random.default_rng(2026)
ws = [0.3, 0.4, 0.6, 0.7]
res = {w: [] for w in ws}
for _ in range(10000):
    s = rng.integers(1, 11, 8).astype(float)
    c = rng.integers(1, 11, 8).astype(float)
    b = score(s, c, 0.5)
    if np.ptp(b) == 0:
        continue
    for w in ws:
        x = score(s, c, w)
        if np.ptp(x) == 0:
            continue
        res[w].append(spearmanr(b, x)[0])
for w in ws:
    a = np.array(res[w])
    print(w, 'median', round(np.median(a), 3), '5th percentile', round(np.percentile(a, 5), 3),
          'share >= 0.9', round((a >= 0.9).mean(), 3))
