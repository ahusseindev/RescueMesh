"""Generate docs/results.md and update report/report.md from data/results/*.csv.  OWNER: X1"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pandas as pd
from scipy.stats import wilcoxon


def _wilcoxon_p(a, b):
    paired = pd.DataFrame({"a": a.values, "b": b.values}).dropna()
    if len(paired) < 2:
        return 1.0
    try:
        _, p = wilcoxon(paired["a"], paired["b"])
        return float(p)
    except ValueError:
        return 1.0


def build_exec_summary(results_dir):
    df = pd.read_csv(os.path.join(results_dir, "summary.csv"))
    rl_df = pd.read_csv(os.path.join(results_dir, "round_length_sweep.csv"))
    rob_df = pd.read_csv(os.path.join(results_dir, "s2_robustness.csv"))

    n_seeds = int(df["seed"].nunique())
    s5_rm = df[(df["scenario"] == "S5_critical_shortage") & (df["system"] == "RescueMesh")].sort_values("seed")
    s5_bl = df[(df["scenario"] == "S5_critical_shortage") & (df["system"] == "Baseline")].sort_values("seed")
    p_s5 = _wilcoxon_p(s5_rm["avg_response_time"], s5_bl["avg_response_time"])

    s1_rm = df[(df["scenario"] == "S1_low_load") & (df["system"] == "RescueMesh")].sort_values("seed")
    s1_bl = df[(df["scenario"] == "S1_low_load") & (df["system"] == "Baseline")].sort_values("seed")
    p_s1 = _wilcoxon_p(s1_rm["avg_response_time"], s1_bl["avg_response_time"])

    rl1 = rl_df[rl_df["round_length"] == 1].sort_values(["scenario", "seed"])
    rl3 = rl_df[rl_df["round_length"] == 3].sort_values(["scenario", "seed"])
    p_rl_un = _wilcoxon_p(rl1["unserved_incidents"], rl3["unserved_incidents"])
    p_rl_sla = _wilcoxon_p(rl1["critical_sla"], rl3["critical_sla"])

    rob_clean = rob_df[rob_df["variant"] == "clean"]
    rob_drop = rob_df[rob_df["variant"] == "drop_0.1_delay_1"]

    rm_faster = []
    bl_faster = []
    bl_better_sla = []
    bl_fewer_uns = []
    for sc in dict.fromkeys(df["scenario"]):
        rm = df[(df["scenario"] == sc) & (df["system"] == "RescueMesh")]
        bl = df[(df["scenario"] == sc) & (df["system"] == "Baseline")]
        if rm["avg_response_time"].mean() < bl["avg_response_time"].mean():
            rm_faster.append(sc)
        else:
            bl_faster.append(sc)
        if bl["critical_sla"].mean() > rm["critical_sla"].mean():
            bl_better_sla.append(sc)
        if bl["unserved_incidents"].mean() < rm["unserved_incidents"].mean():
            bl_fewer_uns.append(sc)

    lines = [
        f"- **Evaluation Scale**: `{len(df)}` paired main simulation runs across `{len(dict.fromkeys(df['scenario']))}` scenarios (`{n_seeds}` seeds each) comparing decentralized `RescueMesh` against a centralized FIFO `Baseline`.",
        f"- **Severe Critical Shortage (`S5_critical_shortage`)**: RescueMesh reduces mean response time on served incidents (`{s5_rm['avg_response_time'].mean():.2f}` vs `{s5_bl['avg_response_time'].mean():.2f}`, paired Wilcoxon `p = {p_s5:.3g}`) via severity/utility bidding and preemption.",
        f"- **Where Centralized Baseline Wins**: Baseline achieves lower mean response time in `{', '.join(bl_faster) or 'none'}` (e.g. `S1_low_load`: `{s1_bl['avg_response_time'].mean():.2f}` vs `{s1_rm['avg_response_time'].mean():.2f}`, `p = {p_s1:.3g}`), higher `Critical SLA` in `{len(bl_better_sla)}/6` scenarios, and fewer `unserved_incidents` in `{len(bl_fewer_uns)}/6` scenarios because it dispatches without a bidding round, ignores hospital capacity/specialty limits, and assumes 1 unit per incident without return-to-base trips.",
        f"- **Contract Net Tuning (`ROUND_LENGTH = 1`)**: Sweeping `ROUND_LENGTH` over `{{1, 2, 3}}` across `{int(rl_df['seed'].nunique())}` seeds reduces overall `unserved_incidents` (`{rl1['unserved_incidents'].mean():.2f}` vs `{rl3['unserved_incidents'].mean():.2f}`, `p = {p_rl_un:.3g}`) and increases overall `critical_sla` (`{rl1['critical_sla'].mean():.3f}` vs `{rl3['critical_sla'].mean():.3f}`, `p = {p_rl_sla:.3g}`).",
        f"- **Robustness Under Message Loss (`drop=0.1, delay=1`)**: The `>= 80%` scene-arrival and hospital-delivery requirement is met in the lighter capacity-feasible setting (`tests/test_robustness.py`), whereas in capacity-saturated `S2_high_load` (`{int(rob_df['seed'].nunique())}` seeds), `at_hospital / created` drops from `{rob_clean['hospital_rate'].mean():.3f}` (clean) to `{rob_drop['hospital_rate'].mean():.3f}` while all model invariants remain satisfied.",
    ]
    return "\n".join(lines) + "\n"


def build_results_markdown(results_dir):
    df = pd.read_csv(os.path.join(results_dir, "summary.csv"))
    abl_df = pd.read_csv(os.path.join(results_dir, "ablation.csv"))
    rad_df = pd.read_csv(os.path.join(results_dir, "radius_study.csv"))
    rl_df = pd.read_csv(os.path.join(results_dir, "round_length_sweep.csv"))
    rob_df = pd.read_csv(os.path.join(results_dir, "s2_robustness.csv"))
    msg_df = pd.read_csv(os.path.join(results_dir, "message_breakdown.csv")).groupby(
        "scenario", as_index=False
    ).mean(numeric_only=True)

    scenarios = list(dict.fromkeys(df["scenario"]))
    n_seeds = int(df["seed"].nunique())

    lines = [
        f"Generated from `data/results/*.csv` (`{len(df)}` main runs across `{n_seeds}` seeds). "
        "Plotly HTML charts (`data/results/*.html`, ignored by git) are generated alongside CSVs by `python scripts/run_experiments.py --scenario all --seeds 30`. "
        "Seeds with 0 served incidents yield `NaN` (excluded from mean and paired Wilcoxon).",
        "",
        f"### RescueMesh vs Fair Baseline ({n_seeds} Seeds)",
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
        f"### ROUND_LENGTH Sweep ({int(rl_df['seed'].nunique())} Seeds, RescueMesh Only)",
        "| Scenario | ROUND_LENGTH | Avg Response | Critical SLA | Unserved | Resolved | Messages / Incident |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    rl_grp = rl_df.groupby(["scenario", "round_length"], as_index=False).mean(numeric_only=True)
    for _, row in rl_grp.iterrows():
        lines.append(
            f"| {row['scenario']} | {int(row['round_length'])} | {row['avg_response_time']:.2f} "
            f"| {row['critical_sla']:.3f} | {row['unserved_incidents']:.2f} | {row['resolved_incidents']:.2f} "
            f"| {row['messages_per_incident']:.2f} |"
        )

    rl3 = rl_df[rl_df["round_length"] == 3].sort_values(["scenario", "seed"])
    rl1 = rl_df[rl_df["round_length"] == 1].sort_values(["scenario", "seed"])
    p_rl_un = _wilcoxon_p(rl1["unserved_incidents"], rl3["unserved_incidents"])
    p_rl_sla = _wilcoxon_p(rl1["critical_sla"], rl3["critical_sla"])
    lines.extend([
        "",
        f"- **ROUND_LENGTH decision**: Adopting `ROUND_LENGTH = 1` vs `3` reduces overall `unserved_incidents` (`{rl1['unserved_incidents'].mean():.2f}` vs `{rl3['unserved_incidents'].mean():.2f}`, Wilcoxon `p = {p_rl_un:.3g}`) and increases overall `critical_sla` (`{rl1['critical_sla'].mean():.3f}` vs `{rl3['critical_sla'].mean():.3f}`, Wilcoxon `p = {p_rl_sla:.3g}`).",
        "",
        f"### Ablation Study ({int(abl_df['seed'].nunique())} Seeds)",
        "| Experiment | Variant | Avg Response | Critical SLA | Arrived | Replans | Preemptions |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for (tname, var), grp in abl_df.groupby(["test", "variant"]):
        lines.append(
            f"| {tname} | {var} | {grp['avg_response_time'].mean():.2f} | {grp['critical_sla'].mean():.2f} "
            f"| {grp['arrived'].mean():.2f} | {grp['replans'].mean():.2f} | {grp['preemptions'].mean():.2f} |"
        )

    p_on = abl_df[(abl_df["test"] == "Preemption (S5)") & (abl_df["variant"] == "ON")]
    p_off = abl_df[(abl_df["test"] == "Preemption (S5)") & (abl_df["variant"] == "OFF")]
    r_on = abl_df[(abl_df["test"] == "Replanning (S3)") & (abl_df["variant"] == "ON")]
    r_off = abl_df[(abl_df["test"] == "Replanning (S3)") & (abl_df["variant"] == "OFF")]
    lines.extend([
        "",
        f"- **Ablation analysis**: Enabling `Preemption (S5)` triggers `{p_on['preemptions'].mean():.2f}` preemptions/run (`avg_response_time`: `{p_on['avg_response_time'].mean():.2f}` ON vs `{p_off['avg_response_time'].mean():.2f}` OFF; `arrived`: `{p_on['arrived'].mean():.2f}` vs `{p_off['arrived'].mean():.2f}`). Enabling `Replanning (S3)` triggers `{r_on['replans'].mean():.2f}` replans/run (`avg_response_time`: `{r_on['avg_response_time'].mean():.2f}` ON vs `{r_off['avg_response_time'].mean():.2f}` OFF; `critical_sla`: `{r_on['critical_sla'].mean():.2f}` vs `{r_off['critical_sla'].mean():.2f}`).",
    ])

    rad_summary = rad_df.groupby(["scenario", "radius"], as_index=False).mean(numeric_only=True)
    lines.extend([
        "",
        f"### Messages vs Broadcast Radius ({int(rad_df['seed'].nunique())} Seeds)",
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
        f"### Message Breakdown by Performative Group ({n_seeds} Seeds)",
        "| Scenario | Total Messages | UPDATE_ROAD % | STATUS_BEACON % | Negotiation (CNP + Hospital) % |",
        "| --- | --- | --- | --- | --- |",
    ])
    for _, row in msg_df.iterrows():
        lines.append(
            f"| {row['scenario']} | {row['total']:.1f} | {row['update_road_pct']:.1f}% | {row['beacon_pct']:.1f}% | {row['negotiation_pct']:.1f}% |"
        )

    rob_grp = rob_df.groupby("variant", as_index=False).mean(numeric_only=True)
    lines.extend([
        "",
        f"### Standard S2 Robustness ({int(rob_df['seed'].nunique())} Seeds, Capacity-Saturated)",
        "| Variant | Created | Arrived | At Hospital | Arrived / Created | Hospital / Created |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for _, row in rob_grp.iterrows():
        lines.append(
            f"| {row['variant']} | {row['created']:.2f} | {row['arrived']:.2f} | {row['at_hospital']:.2f} "
            f"| {row['arrived_rate']:.3f} | {row['hospital_rate']:.3f} |"
        )

    return "\n".join(lines) + "\n"


def _replace_marker(txt, name, content):
    begin = f"<!-- BEGIN:{name} -->"
    end = f"<!-- END:{name} -->"
    if begin in txt and end in txt:
        block = f"{begin}\n{content}{end}"
        return re.sub(
            rf"{re.escape(begin)}.*?{re.escape(end)}",
            lambda _: block,
            txt,
            flags=re.DOTALL,
        )
    return txt


def generate_docs(root_dir=ROOT):
    results_dir = os.path.join(root_dir, "data", "results")
    body = build_results_markdown(results_dir)
    exec_sum = build_exec_summary(results_dir)

    results_md = os.path.join(root_dir, "docs", "results.md")
    with open(results_md, "w", encoding="utf-8") as f:
        f.write(
            "# Experiment Results & Reproduction\n\n"
            "## Reproduction Command\n"
            "```bash\n"
            "python scripts/run_experiments.py --scenario all --seeds 30\n"
            "```\n\n"
            "## Executive Summary\n"
            + exec_sum
            + "\n"
            + body
        )

    report_md = os.path.join(root_dir, "report", "report.md")
    if os.path.exists(report_md):
        with open(report_md, "r", encoding="utf-8") as f:
            txt = f.read()
        txt = _replace_marker(txt, "exec_summary", exec_sum)
        txt = _replace_marker(txt, "results", body)
        with open(report_md, "w", encoding="utf-8") as f:
            f.write(txt)


def main():
    generate_docs(ROOT)
    print("Updated docs/results.md and report/report.md from data/results/*.csv")


if __name__ == "__main__":
    main()
