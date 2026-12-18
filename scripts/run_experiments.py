"""Run RescueMesh vs Baseline experiments, ablation, radius, and message breakdown.  OWNER: X1"""
import argparse
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pandas as pd
import plotly.express as px
from scipy.stats import wilcoxon

import agents.ambulance_agent as amb_mod
import agents.ambulance_motion as motion_mod
import agents.incident_agent as inc_mod
from baseline.centralized import run_baseline
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def _wilcoxon_p(a, b):
    paired = pd.DataFrame({"a": a.values, "b": b.values}).dropna()
    if len(paired) < 2:
        return 1.0
    try:
        _, p = wilcoxon(paired["a"], paired["b"])
        return float(p)
    except ValueError:
        return 1.0


def _parse_seeds(val, seeds_path):
    s = str(val).strip()
    if s == "30" and os.path.exists(seeds_path):
        with open(seeds_path, "r", encoding="utf-8") as f:
            return json.load(f)["seeds"]
    if "-" in s:
        a, b = s.split("-", 1)
        return list(range(int(a), int(b) + 1))
    if "," in s:
        return [int(x.strip()) for x in s.split(",") if x.strip()]
    return list(range(1, int(s) + 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="all", help="Scenario key or 'all'")
    parser.add_argument("--seeds", default="30", help="Number of seeds (e.g. 30 or 1-5)")
    args = parser.parse_args()

    seeds_path = os.path.join(ROOT, "data", "seeds.json")
    seed_list = _parse_seeds(args.seeds, seeds_path)

    scenarios = list(SCENARIOS.keys()) if args.scenario == "all" else [args.scenario]
    rows = []
    msg_breakdown_rows = []
    for sc in scenarios:
        for seed in seed_list:
            cfg = {**SCENARIOS[sc], "seed": seed}
            m = RescueModel(cfg)
            rm = m.run()
            bl = run_baseline(cfg)
            rows.append({"scenario": sc, "system": "RescueMesh", "seed": seed, **rm})
            rows.append({"scenario": sc, "system": "Baseline", "seed": seed, **bl})

            counts = Counter(msg.performative.value for msg in m.bus.log)
            total_m = max(1, len(m.bus.log))
            road_m = counts.get("UPDATE_ROAD", 0)
            beacon_m = counts.get("STATUS_BEACON", 0)
            neg_m = total_m - road_m - beacon_m
            msg_breakdown_rows.append({
                "scenario": sc,
                "seed": seed,
                "total": len(m.bus.log),
                "update_road_pct": 100.0 * road_m / total_m,
                "beacon_pct": 100.0 * beacon_m / total_m,
                "negotiation_pct": 100.0 * neg_m / total_m,
            })

    out_dir = os.path.join(ROOT, "data", "results")
    os.makedirs(out_dir, exist_ok=True)
    df = pd.DataFrame(rows)
    out_path = os.path.join(out_dir, "summary.csv")
    df.to_csv(out_path, index=False)
    print(f"Saved {len(df)} rows to {out_path}")

    msg_df = pd.DataFrame(msg_breakdown_rows).groupby("scenario", as_index=False).mean(numeric_only=True)

    fig_box = px.box(df, x="scenario", y="avg_response_time", color="system", title="Response Time (30 Seeds, NaN if 0 served)")
    fig_box.write_html(os.path.join(out_dir, "response_box.html"), include_plotlyjs="cdn")
    sla_df = df.groupby(["scenario", "system"], as_index=False)["critical_sla"].mean()
    fig_bar = px.bar(sla_df, x="scenario", y="critical_sla", color="system", barmode="group", title="Mean Critical SLA")
    fig_bar.write_html(os.path.join(out_dir, "sla_bar.html"), include_plotlyjs="cdn")

    # Ablation (Preemption on S5, Replanning on S3)
    abl_rows = []
    for seed in seed_list[:10]:
        cfg_s5 = {**SCENARIOS["S5_critical_shortage"], "seed": seed}
        amb_mod.ENABLE_PREEMPTION = True
        m5_on = RescueModel(cfg_s5)
        r_on = m5_on.run()
        preempt_on = sum(1 for msg in m5_on.bus.log if msg.performative.value == "CANCEL" and msg.content.get("reason") == "preempted")

        amb_mod.ENABLE_PREEMPTION = False
        m5_off = RescueModel(cfg_s5)
        r_off = m5_off.run()
        amb_mod.ENABLE_PREEMPTION = True
        abl_rows.append({"test": "Preemption (S5)", "variant": "ON", "seed": seed, "preemptions": preempt_on, "arrived": len(m5_on.metrics.arrived), **r_on})
        abl_rows.append({"test": "Preemption (S5)", "variant": "OFF", "seed": seed, "preemptions": 0, "arrived": len(m5_off.metrics.arrived), **r_off})

        cfg_s3 = {**SCENARIOS["S3_road_closures"], "seed": seed}
        motion_mod.ENABLE_REPLANNING = True
        m3_on = RescueModel(cfg_s3)
        m_on = m3_on.run()
        motion_mod.ENABLE_REPLANNING = False
        m3_off = RescueModel(cfg_s3)
        m_off = m3_off.run()
        motion_mod.ENABLE_REPLANNING = True
        abl_rows.append({"test": "Replanning (S3)", "variant": "ON", "seed": seed, "preemptions": 0, "arrived": len(m3_on.metrics.arrived), **m_on})
        abl_rows.append({"test": "Replanning (S3)", "variant": "OFF", "seed": seed, "preemptions": 0, "arrived": len(m3_off.metrics.arrived), **m_off})

    abl_df = pd.DataFrame(abl_rows)
    abl_df.to_csv(os.path.join(out_dir, "ablation.csv"), index=False)

    # Messages vs Broadcast Radius across seeds (S1 & S2)
    rad_rows = []
    orig_r = inc_mod.INITIAL_RADIUS
    for sc in ("S1_low_load", "S2_high_load"):
        for r in (4, 8, 12):
            inc_mod.INITIAL_RADIUS = r
            for seed in seed_list:
                m = RescueModel({**SCENARIOS[sc], "seed": seed})
                res = m.run()
                rad_rows.append({
                    "scenario": sc,
                    "radius": r,
                    "seed": seed,
                    "messages": res["messages"],
                    "messages_per_incident": res["messages_per_incident"],
                    "avg_response_time": res["avg_response_time"],
                    "arrived": len(m.metrics.arrived),
                    "unserved_incidents": res["unserved_incidents"],
                })
    inc_mod.INITIAL_RADIUS = orig_r
    rad_df = pd.DataFrame(rad_rows)
    rad_df.to_csv(os.path.join(out_dir, "radius_study.csv"), index=False)
    rad_summary = rad_df.groupby(["scenario", "radius"], as_index=False).mean(numeric_only=True)
    fig_rad = px.line(rad_summary, x="radius", y="messages_per_incident", color="scenario", markers=True,
                      title="Mean Messages per Incident vs Broadcast Radius (30 Seeds)")
    fig_rad.write_html(os.path.join(out_dir, "messages_vs_radius.html"), include_plotlyjs="cdn")

    lines = [
        "# Experiment Results & Reproduction",
        "",
        "## Reproduction Command",
        "```bash",
        "python scripts/run_experiments.py --scenario all --seeds 30",
        "```",
        "",
        f"Saved `{len(df)}` rows to `data/results/summary.csv`, ablation to `data/results/ablation.csv`, 30-seed radius study to `data/results/radius_study.csv`, and Plotly charts to `data/results/*.html`. Seeds with 0 served incidents yield `NaN` (excluded from mean and paired Wilcoxon).",
        "",
        "## RescueMesh vs Fair Baseline (30 Seeds)",
        "| Scenario | RM Resp (n) | BL Resp | p (Resp) | RM SLA | BL SLA | p (SLA) | RM Unserved | BL Unserved | p (Unserved) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for sc in scenarios:
        rm_df = df[(df["scenario"] == sc) & (df["system"] == "RescueMesh")].sort_values("seed")
        bl_df = df[(df["scenario"] == sc) & (df["system"] == "Baseline")].sort_values("seed")
        p_resp = _wilcoxon_p(rm_df["avg_response_time"], bl_df["avg_response_time"])
        p_sla = _wilcoxon_p(rm_df["critical_sla"], bl_df["critical_sla"])
        p_uns = _wilcoxon_p(rm_df["unserved_incidents"], bl_df["unserved_incidents"])
        n_rm = int(rm_df["avg_response_time"].notna().sum())
        lines.append(
            f"| {sc} | {rm_df['avg_response_time'].mean():.2f}±{rm_df['avg_response_time'].std():.2f} ({n_rm}) "
            f"| {bl_df['avg_response_time'].mean():.2f}±{bl_df['avg_response_time'].std():.2f} | {p_resp:.3g} "
            f"| {rm_df['critical_sla'].mean():.2f} | {bl_df['critical_sla'].mean():.2f} | {p_sla:.3g} "
            f"| {rm_df['unserved_incidents'].mean():.2f} | {bl_df['unserved_incidents'].mean():.2f} | {p_uns:.3g} |"
        )

    lines.extend([
        "",
        "## Ablation Study (10 Seeds)",
        "| Experiment | Variant | Avg Response | Critical SLA | Arrived | Replans | Preemptions |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for (tname, var), grp in abl_df.groupby(["test", "variant"]):
        lines.append(
            f"| {tname} | {var} | {grp['avg_response_time'].mean():.2f} | {grp['critical_sla'].mean():.2f} "
            f"| {grp['arrived'].mean():.2f} | {grp['replans'].mean():.2f} | {grp['preemptions'].mean():.2f} |"
        )

    lines.extend([
        "",
        "## Messages vs Broadcast Radius (30 Seeds)",
        "| Scenario | Radius | Total Messages | Messages / Incident | Avg Response | Arrived | Unserved |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for _, row in rad_summary.iterrows():
        lines.append(
            f"| {row['scenario']} | {int(row['radius'])} | {row['messages']:.1f} | {row['messages_per_incident']:.2f} "
            f"| {row['avg_response_time']:.2f} | {row['arrived']:.2f} | {row['unserved_incidents']:.2f} |"
        )

    lines.extend([
        "",
        "## Message Breakdown by Performative Group (30 Seeds)",
        "| Scenario | Total Messages | UPDATE_ROAD % | STATUS_BEACON % | Negotiation (CNP + Hospital) % |",
        "| --- | --- | --- | --- | --- |",
    ])
    for _, row in msg_df.iterrows():
        lines.append(
            f"| {row['scenario']} | {row['total']:.1f} | {row['update_road_pct']:.1f}% | {row['beacon_pct']:.1f}% | {row['negotiation_pct']:.1f}% |"
        )

    results_md = os.path.join(ROOT, "docs", "results.md")
    with open(results_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Updated {results_md}")


if __name__ == "__main__":
    main()
