import argparse
import csv
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from baseline.centralized import run_baseline
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS

METRICS = [
    "avg_response_time",
    "avg_time_to_hospital",
    "unserved",
    "replans",
    "overloads",
    "messages",
]


def _resolve_scenarios(names):
    if len(names) == 1 and names[0].upper() == "ALL":
        return list(SCENARIOS.items())
    resolved = []
    for name in names:
        if name in SCENARIOS:
            resolved.append((name, SCENARIOS[name]))
        else:
            matches = [k for k in SCENARIOS if k.startswith(name + "_")]
            if len(matches) == 1:
                resolved.append((matches[0], SCENARIOS[matches[0]]))
            else:
                raise ValueError(f"Unknown scenario: {name}")
    return resolved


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


def _mean_std(values):
    nums = [float(v) for v in values if v is not None]
    if not nums:
        return None, None
    mean = sum(nums) / len(nums)
    if len(nums) < 2:
        return mean, 0.0
    var = sum((x - mean) ** 2 for x in nums) / (len(nums) - 1)
    return mean, math.sqrt(var)


def _wilcoxon_signed_rank(x_vals, y_vals):
    diffs = []
    for a, b in zip(x_vals, y_vals):
        if a is None or b is None:
            continue
        d = float(a) - float(b)
        if d != 0.0:
            diffs.append(d)
    n = len(diffs)
    if n == 0:
        return None, None, 0, "no non-zero paired numeric values"

    abs_sorted = sorted(enumerate(diffs), key=lambda item: abs(item[1]))
    ranks = {}
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(abs_sorted[j + 1][1]) == abs(abs_sorted[i][1]):
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            orig_idx, _ = abs_sorted[k]
            ranks[orig_idx] = avg_rank
        i = j + 1

    w_pos = sum(ranks[idx] for idx, d in enumerate(diffs) if d > 0)
    w_neg = sum(ranks[idx] for idx, d in enumerate(diffs) if d < 0)
    w_stat = min(w_pos, w_neg)

    mu = n * (n + 1) / 4.0
    sigma = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0)
    if sigma == 0.0:
        return w_stat, None, n, "zero variance"
    z = (w_stat - mu) / sigma
    p_approx = math.erfc(abs(z) / math.sqrt(2.0))
    return w_stat, p_approx, n, "normal approx"


def _save_plot(out_dir: Path, summary_rows: list[dict]):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed; skipping PNG plot generation.")
        return None

    scenarios_order = list(dict.fromkeys(r["scenario"] for r in summary_rows))
    rm_unserved = [
        next((r["rm_mean"] for r in summary_rows if r["scenario"] == s and r["metric"] == "unserved"), 0.0) or 0.0
        for s in scenarios_order
    ]
    bl_unserved = [
        next((r["bl_mean"] for r in summary_rows if r["scenario"] == s and r["metric"] == "unserved"), 0.0) or 0.0
        for s in scenarios_order
    ]

    x = list(range(len(scenarios_order)))
    width = 0.38

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar([i - width / 2 for i in x], rm_unserved, width, label="RescueMesh (Mean Unserved)")
    ax.bar([i + width / 2 for i in x], bl_unserved, width, label="Baseline (Mean Unserved)")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios_order, rotation=20, ha="right")
    ax.set_ylabel("Mean Unserved Incidents")
    ax.set_title("RescueMesh vs. Centralized Baseline Across Scenarios")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()

    plots_dir = out_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)
    plot_path = plots_dir / "unserved_comparison.png"
    fig.savefig(plot_path, dpi=150)
    plt.close(fig)
    return plot_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", nargs="+", default=["ALL"])
    parser.add_argument("--seeds", default="1-30")
    parser.add_argument("--output-dir", default="data/results")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seeds = _parse_seeds(args.seeds)
    scenarios = _resolve_scenarios(args.scenarios)

    raw_rows = []
    summary_rows = []

    for scen_key, base_cfg in scenarios:
        scen_raw = []
        for seed in seeds:
            cfg = {**base_cfg, "seed": seed}
            rm_res = RescueModel(cfg).run()
            bl_res = run_baseline(cfg)

            row_rm = {"scenario": scen_key, "seed": seed, "model": "RescueMesh", **rm_res}
            row_bl = {"scenario": scen_key, "seed": seed, "model": "Baseline", **bl_res}
            raw_rows.extend([row_rm, row_bl])
            scen_raw.append((rm_res, bl_res))

        scen_csv = out_dir / f"{scen_key}_seeds_{seeds[0]}-{seeds[-1]}.csv"
        fieldnames = ["scenario", "seed", "model"] + METRICS
        with scen_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows([r for r in raw_rows if r["scenario"] == scen_key])

        for m in METRICS:
            rm_vals = [r[0].get(m) for r in scen_raw]
            bl_vals = [r[1].get(m) for r in scen_raw]
            rm_mean, rm_std = _mean_std(rm_vals)
            bl_mean, bl_std = _mean_std(bl_vals)
            w_stat, p_val, paired_n, note = _wilcoxon_signed_rank(rm_vals, bl_vals)

            summary_rows.append(
                {
                    "scenario": scen_key,
                    "metric": m,
                    "seeds_count": len(seeds),
                    "rm_mean": "" if rm_mean is None else round(rm_mean, 4),
                    "rm_std": "" if rm_std is None else round(rm_std, 4),
                    "bl_mean": "" if bl_mean is None else round(bl_mean, 4),
                    "bl_std": "" if bl_std is None else round(bl_std, 4),
                    "wilcoxon_w": "" if w_stat is None else round(w_stat, 4),
                    "p_value_approx": "" if p_val is None else round(p_val, 6),
                    "paired_n": paired_n,
                    "stat_note": note,
                }
            )

    summary_path = out_dir / f"summary_stats_{seeds[0]}-{seeds[-1]}.csv"
    sum_fields = [
        "scenario",
        "metric",
        "seeds_count",
        "rm_mean",
        "rm_std",
        "bl_mean",
        "bl_std",
        "wilcoxon_w",
        "p_value_approx",
        "paired_n",
        "stat_note",
    ]
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=sum_fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    plot_path = _save_plot(out_dir, summary_rows)
    print(f"Saved summary stats: {summary_path}")
    if plot_path:
        print(f"Saved plot: {plot_path}")


if __name__ == "__main__":
    main()
