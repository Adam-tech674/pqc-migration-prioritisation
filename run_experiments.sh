#!/bin/bash

# Activate virtual environment
source venv/bin/activate

# Make sure results/raw exists
mkdir -p results/raw

# Loop three times
for i in 1 2 3
do
  echo "=== Run $i: RSA-only ==="
  python3 src/benchmark_harness.py --mode rsa_only --trials 100 --out results/raw/rsa_only_run${i}.csv

  echo "=== Run $i: Hybrid ==="
  python3 src/benchmark_harness.py --mode hybrid --trials 100 --out results/raw/hybrid_run${i}.csv

  echo "=== Completed run $i ==="
done
