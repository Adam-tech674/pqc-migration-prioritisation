"""Paired tests on the in process trials reported in Sections 3.9 and 4.5.
For each run: median overhead, bootstrap 95% interval (pairs resampled together,
10,000 resamples), median paired difference with interval, Wilcoxon signed rank
test and sign test.
Usage: python3 paired_tests.py <folder containing paired_day2.csv, paired_day3.csv, paired_day4.csv>
"""
import csv, sys, numpy as np
from scipy.stats import wilcoxon, binomtest
rng=np.random.default_rng(7)
for d in (2,3,4):
    rows=list(csv.DictReader(open(f'{sys.argv[1]}/paired_day{d}.csv')))
    r=np.array([float(x['rsa_only_seconds']) for x in rows])*1e3
    h=np.array([float(x['hybrid_seconds']) for x in rows])*1e3
    df=h-r; n=len(df)
    ov=100*(np.median(h)/np.median(r)-1)
    w=wilcoxon(df,alternative='two-sided')
    pos=int((df>0).sum()); sg=binomtest(pos,n,0.5)
    idx=rng.integers(0,n,(10000,n))
    # bootstrap on paired differences (median of paired diff) -- resample pairs
    bm=np.median(df[idx],axis=1); lo,hi=np.percentile(bm,[2.5,97.5])
    bo=100*(np.median(h[idx],axis=1)/np.median(r[idx],axis=1)-1); olo,ohi=np.percentile(bo,[2.5,97.5])
    print(f"day{d}: n={n} medR={np.median(r):.4f} medH={np.median(h):.4f} overhead={ov:.2f}% CI[{olo:.2f},{ohi:.2f}] medDiff={np.median(df):.4f}ms CI[{lo:.4f},{hi:.4f}] wilcoxon p={w.pvalue:.3g} hybrid slower in {pos}/{n} sign p={sg.pvalue:.3g}")
