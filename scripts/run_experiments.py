import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from baseline.centralized import run_baseline
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def _resolve_scenario(name: str):
    if name in SCENARIOS:
        return name, SCENARIOS[name]
    matches = [k for k in SCENARIOS if k.startswith(name + "_")]
    if len(matches) == 1:
        return matches[0], SCENARIOS[matches[0]]
    raise ValueError(f"Unknown scenario: {name}")


def _parse_seeds(seeds_str: str):
    seeds = []
    for part in seeds_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            seeds.extend(range(int(a), int(b) + 1))
        else:
            seeds.append(int(part))
    return seeds


def _save_csv(out_dir: Path, scenario_key: str, rows: list[dict]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{scenario_key}_results.csv"
    fieldnames = [
        "scenario",
        "seed",
        "model",
        "avg_response_time",
        "avg_time_to_hospital",
        "unserved",
        "replans",
        "overloads",
        "messages",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return csv_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--seeds", required=True)
    parser.add_argument("--output-dir", default="data/results")
    parser.add_argument("--no-csv", action="store_true")
    args = parser.parse_args()

    key, base_cfg = _resolve_scenario(args.scenario)
    seeds = _parse_seeds(args.seeds)
    print(f"Scenario: {key} | Seeds: {seeds}")

    csv_rows = []
    for seed in seeds:
        cfg = {**base_cfg, "seed": seed}
        rm_res = RescueModel(cfg).run()
        bl_res = run_baseline(cfg)
        print(f"--- Seed {seed} ---")
        print("RescueMesh:", rm_res)
        print("Baseline  :", bl_res)

        if "incidents" in rm_res and "incidents" in bl_res:
            assert rm_res["incidents"] == bl_res["incidents"]

        csv_rows.append({"scenario": key, "seed": seed, "model": "RescueMesh", **rm_res})
        csv_rows.append({"scenario": key, "seed": seed, "model": "Baseline", **bl_res})

    if not args.no_csv:
        saved_path = _save_csv(Path(args.output_dir), key, csv_rows)
        print(f"Saved CSV: {saved_path}")


if __name__ == "__main__":
    main()
