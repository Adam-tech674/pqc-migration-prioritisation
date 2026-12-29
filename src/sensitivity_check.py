"""
Sensitivity check for the risk assessment model.

The scoring model in risk_model.py weights data sensitivity and
operational criticality equally (0.5 / 0.5) by default, since there
is no empirical basis to justify weighting one more than the other.
This script checks how much that specific choice matters: it
re-ranks the same asset inventory under several alternative weight
splits and reports whether the resulting migration order is stable.

This computation is deterministic. There is no randomness or timing
involved, unlike the benchmark harness, so running it more than once
on the same asset file will always produce the exact same output.
Run it once, after your asset inventory is finalised.
"""

import argparse
import csv
import os

from risk_model import load_assets, score_asset

# Weight combinations to test: (w_sensitivity, w_criticality).
# 0.5/0.5 is the model's default. The others test how far the
# ranking shifts if sensitivity or criticality is treated as more
# important, in a mild step (0.6/0.4) and a stronger step (0.7/0.3).
WEIGHT_SETS = [
    (0.5, 0.5),
    (0.6, 0.4),
    (0.4, 0.6),
    (0.7, 0.3),
    (0.3, 0.7),
]


def rank_under_weights(assets: list[dict], w_sensitivity: float,
                        w_criticality: float) -> list[str]:
    scored = [
        (a["asset_id"], score_asset(a, w_sensitivity, w_criticality))
        for a in assets
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [asset_id for asset_id, _ in scored]


def run_sensitivity_check(assets_path: str, out_path: str):
    assets = load_assets(assets_path)

    rankings = {}
    for w_sens, w_crit in WEIGHT_SETS:
        label = f"{w_sens:.1f}/{w_crit:.1f}"
        rankings[label] = rank_under_weights(assets, w_sens, w_crit)

    baseline_label = "0.5/0.5"
    baseline_order = rankings[baseline_label]

    directory = os.path.dirname(out_path)
    if directory:
        os.makedirs(directory, exist_ok=True)

    # Table: rows are assets in baseline order, columns are the rank
    # position (1 = highest risk) that asset holds under each tested
    # weight split.
    with open(out_path, "w", newline="") as f:
        writer = csv.writer(f)
        header = ["asset_id"] + list(rankings.keys())
        writer.writerow(header)
        for asset_id in baseline_order:
            row = [asset_id]
            for label in rankings:
                position = rankings[label].index(asset_id) + 1
                row.append(position)
            writer.writerow(row)

    print(f"Baseline ranking ({baseline_label}):")
    for i, asset_id in enumerate(baseline_order, start=1):
        print(f"  {i}. {asset_id}")

    print("\nStability check against baseline:")
    any_change = False
    for label, order in rankings.items():
        if label == baseline_label:
            continue
        if order == baseline_order:
            print(f"  {label}: identical to baseline")
        else:
            any_change = True
            moved = [
                a for a in baseline_order
                if order.index(a) != baseline_order.index(a)
            ]
            print(f"  {label}: order differs; assets that moved rank: "
                  f"{', '.join(moved)}")

    if not any_change:
        print("\nThe ranking is identical across every tested weight "
              "split; the top and bottom assets do not depend on the "
              "exact 0.5/0.5 choice.")

    print(f"\nFull comparison table saved to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=str,
                         default="data/simulated_assets.json")
    parser.add_argument("--out", type=str,
                         default="results/raw/weight_sensitivity.csv")
    args = parser.parse_args()

    run_sensitivity_check(args.assets, args.out)
