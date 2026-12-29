"""
Migration Sequencer (Phase 9 of the implementation guide)

Reads the ranked asset list produced by risk_model.py and simulates
migrating each asset from the RSA-2048 baseline to the hybrid
RSA-Kyber configuration, strictly in ranked order (highest risk
score first).

For each asset, in rank order, this script:
  1. Generates that asset's own RSA and Kyber keypair, representing
     its long-lived service identity. This step is NOT timed, since
     a real service generates its keypair once at startup, not on
     every migration event.
  2. Records the UTC timestamp migration begins for that asset.
  3. Performs one real, timed hybrid RSA-Kyber handshake against that
     asset's own keypair using run_hybrid_handshake(), representing
     that asset's new post-migration configuration.
  4. Logs the asset's rank, risk score, previous mode, new mode,
     migration timestamps, and handshake duration.

The output, results/raw/migration_log.csv, is the concrete artefact
Chapter Four needs: a table showing which asset migrated in which
order and how long each migration's handshake took. Because key
generation is excluded from the timed step, these per-asset
handshake times should be small and consistent, directly comparable
to the numbers benchmark_harness.py reports, not dominated by RSA
key generation noise.
"""

import argparse
import csv
import os
import time
from datetime import datetime, timezone

from risk_model import load_assets, rank_assets
from rsa_handshake import rsa_generate_keypair
from hybrid_handshake import run_hybrid_handshake, server_generate_kem_keypair


def migrate_assets(assets_path: str, log_path: str,
                    delay_between: float = 0.0) -> list[dict]:
    assets = load_assets(assets_path)
    ranked = rank_assets(assets)

    if not ranked:
        raise ValueError(f"No assets found in {assets_path}")

    directory = os.path.dirname(log_path)
    if directory:
        os.makedirs(directory, exist_ok=True)

    rows = []
    print(f"Migrating {len(ranked)} assets in risk-ranked order "
          f"(highest risk first):\n")

    for position, asset in enumerate(ranked, start=1):
        asset_id = asset["asset_id"]
        risk_score = asset["risk_score"]

        # Generate this asset's own service identity (its RSA and
        # Kyber keypairs) once. Not timed: this is a one-time setup
        # cost, not part of the per-connection handshake.
        server_rsa_private, server_rsa_public = rsa_generate_keypair()
        kem, server_kyber_public = server_generate_kem_keypair()

        migration_start = datetime.now(timezone.utc).isoformat()
        t0 = time.perf_counter()

        # "Migrating" this asset means it now uses the hybrid
        # RSA-Kyber handshake instead of the RSA-only baseline. Only
        # the exchange itself is timed here.
        run_hybrid_handshake(server_rsa_private, server_rsa_public,
                              kem, server_kyber_public)

        handshake_seconds = time.perf_counter() - t0
        migration_end = datetime.now(timezone.utc).isoformat()

        print(f"  [{position}/{len(ranked)}] {asset_id} "
              f"(risk_score={risk_score:.2f}) -> hybrid in "
              f"{handshake_seconds * 1000:.2f} ms")

        rows.append({
            "rank": position,
            "asset_id": asset_id,
            "risk_score": round(risk_score, 4),
            "previous_mode": "rsa_only",
            "new_mode": "hybrid_rsa_kyber",
            "migration_start_utc": migration_start,
            "migration_end_utc": migration_end,
            "handshake_time_seconds": handshake_seconds,
        })

        if delay_between > 0:
            time.sleep(delay_between)

    with open(log_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nMigration log saved to {log_path}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Migrate simulated assets from RSA-only to hybrid "
                     "RSA-Kyber, in risk-ranked order.")
    parser.add_argument("--assets", type=str,
                         default="data/simulated_assets.json")
    parser.add_argument("--out", type=str,
                         default="results/raw/migration_log.csv")
    parser.add_argument("--delay", type=float, default=0.0,
                         help="Optional pause in seconds between "
                              "migrating each asset")
    args = parser.parse_args()

    migrate_assets(args.assets, args.out, args.delay)
