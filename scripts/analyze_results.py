import csv
import glob
import math
import os
from scipy.stats import wilcoxon


METRICS = [
    "avg_response_time",
    "avg_time_to_hospital",
    "unserved",
    "replans",
    "overloads",
    "sla_rate",
    "utilization",
    "messages_per_incident",
]


def _mean_std(vals):
    clean = [float(v) for v in vals if v not in (None, "", "None")]
    if not clean:
        return None, None
    mean = sum(clean) / len(clean)
    var = sum((x - mean) ** 2 for x in clean) / len(clean)
    return mean, math.sqrt(var)


def _paired_p_value(mas_vals, base_vals):
    pairs = [
        (float(m), float(b))
        for m, b in zip(mas_vals, base_vals)
        if m not in (None, "", "None") and b not in (None, "", "None")
    ]
    if len(pairs) < 5:
        return None
    diffs = [m - b for m, b in pairs]
    if all(d == 0 for d in diffs):
        return 1.0
    _, p_val = wilcoxon([m for m, _ in pairs], [b for _, b in pairs])
    return float(p_val)


def analyze_file(csv_path):
    with open(csv_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    mas_rows = sorted([r for r in rows if r["system"] == "multi_agent"], key=lambda r: int(r["seed"]))
    base_rows = sorted([r for r in rows if r["system"] == "baseline"], key=lambda r: int(r["seed"]))
    scenario = rows[0]["scenario"] if rows else os.path.basename(csv_path)

    summary_rows = []
    for metric in METRICS:
        mas_vals = [r.get(metric) for r in mas_rows]
        base_vals = [r.get(metric) for r in base_rows]
        m_mean, m_std = _mean_std(mas_vals)
        b_mean, b_std = _mean_std(base_vals)
        p_val = _paired_p_value(mas_vals, base_vals)
        summary_rows.append({
            "scenario": scenario,
            "metric": metric,
            "mas_mean": round(m_mean, 4) if m_mean is not None else None,
            "mas_std": round(m_std, 4) if m_std is not None else None,
            "base_mean": round(b_mean, 4) if b_mean is not None else None,
            "base_std": round(b_std, 4) if b_std is not None else None,
            "p_value": round(p_val, 6) if p_val is not None else None,
        })
    return summary_rows


def main():
    files = sorted(glob.glob("data/results/S*.csv"))
    all_summary = []
    for path in files:
        all_summary.extend(analyze_file(path))

    os.makedirs("data/results", exist_ok=True)
    out_csv = "data/results/summary_stats.csv"
    if all_summary:
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_summary[0].keys()))
            writer.writeheader()
            writer.writerows(all_summary)
        print(f"Saved {out_csv} ({len(all_summary)} rows)")


if __name__ == "__main__":
    main()
