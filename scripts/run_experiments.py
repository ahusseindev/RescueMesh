import argparse
import csv
import os
from baseline.centralized import run_baseline
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def _resolve_scenarios(names):
    if not names or "all" in names:
        return list(SCENARIOS.keys())
    resolved = []
    for name in names:
        if name in SCENARIOS:
            resolved.append(name)
        else:
            matches = [k for k in SCENARIOS if k.startswith(name + "_")]
            resolved.extend(matches)
    return resolved


def run_single(scenario_name, seed):
    base_cfg = SCENARIOS[scenario_name]
    cfg_mas = {**base_cfg, "seed": seed}
    cfg_base = {**base_cfg, "seed": seed}

    model = RescueModel(cfg_mas)
    mas_res = model.run()
    base_res = run_baseline(cfg_base)

    rows = []
    for system_name, res in [("multi_agent", mas_res), ("baseline", base_res)]:
        row = {
            "scenario": scenario_name,
            "seed": seed,
            "system": system_name,
            **res,
        }
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", nargs="+", default=["S1"])
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--out_dir", default="data/results")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    selected = _resolve_scenarios(args.scenarios)

    for scenario_name in selected:
        all_rows = []
        for s in range(1, args.seeds + 1):
            rows = run_single(scenario_name, s)
            all_rows.extend(rows)

        out_path = os.path.join(args.out_dir, f"{scenario_name}.csv")
        fieldnames = list(all_rows[0].keys())
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_rows)

        print(f"Saved {out_path} ({len(all_rows)} rows)")


if __name__ == "__main__":
    main()
