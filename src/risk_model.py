import json, csv, time, os

def load_assets(path: str) -> list[dict]:
    with open(path) as f:
        return json.load(f)

def score_asset(asset: dict, w_sensitivity: float = 0.5,
                w_criticality: float = 0.5) -> float:
    return (w_sensitivity * asset["data_sensitivity"]
            + w_criticality * asset["operational_criticality"])

def rank_assets(assets: list[dict]) -> list[dict]:
    for a in assets:
        a["risk_score"] = score_asset(a)
    return sorted(assets, key=lambda a: a["risk_score"], reverse=True)

def log_to_csv(ranked_assets, filename="risk_scores.csv"):
    file_exists = os.path.isfile(filename)
    with open(filename, mode="a", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["timestamp", "asset_id", "risk_score"])
        for a in ranked_assets:
            writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), a["asset_id"], f"{a['risk_score']:.2f}"])

if __name__ == "__main__":
    assets = load_assets("data/simulated_assets.json")
    ranked = rank_assets(assets)
    print("=== Asset Risk Ranking ===")
    for a in ranked:
        print(f'{a["asset_id"]}: score={a["risk_score"]:.2f}')
    log_to_csv(ranked)

