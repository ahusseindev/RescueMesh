"""Live map (Plotly). OWNER: U1"""
import plotly.graph_objects as go
import streamlit as st

STATUS_COLORS = {
    "Idle": "#2ca02c", "Bidding": "#bcbd22", "EnRoute": "#1f77b4",
    "OnScene": "#ff7f0e", "Transporting": "#d62728", "AtHospital": "#9467bd",
    "Returning": "#17becf", "Failed": "#7f7f7f",
}


def _congestion_color(c):
    if c < 0.25:
        return "#4caf50"
    if c < 0.6:
        return "#ffb300"
    return "#e53935"


def render_map(snapshot):
    pos = {n["id"]: n["pos"] for n in snapshot["nodes"]}
    fig = go.Figure()

    # roads, grouped by style (3 congestion colors + closed) for speed
    groups = {}
    for e in snapshot["edges"]:
        if e["closed"]:
            key = ("#9e9e9e", "dash")
        else:
            key = (_congestion_color(e["congestion"]), "solid")
        groups.setdefault(key, []).append(e)
    for (color, dash), edges in groups.items():
        xs, ys, texts = [], [], []
        for e in edges:
            x0, y0 = pos[e["u"]]
            x1, y1 = pos[e["v"]]
            xs += [x0, x1, None]
            ys += [y0, y1, None]
            texts += [f"{e['u']}-{e['v']} | w {e['weight']:.2f} | cong {e['congestion']:.2f}"
                      + (" | CLOSED" if e["closed"] else "")] * 3
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", line=dict(color=color, width=3, dash=dash),
            hoverinfo="text", text=texts, showlegend=False))

    # nodes
    fig.add_trace(go.Scatter(
        x=[p[0] for p in pos.values()], y=[p[1] for p in pos.values()],
        mode="markers+text", text=[str(i) for i in pos],
        textposition="top center", marker=dict(size=8, color="#555"),
        name="Nodes", hoverinfo="skip"))

    # planned routes of moving ambulances
    for a in snapshot["ambulances"]:
        route = a.get("route") or []
        if len(route) > 1:
            fig.add_trace(go.Scatter(
                x=[pos[n][0] for n in route], y=[pos[n][1] for n in route],
                mode="lines", line=dict(color="rgba(31,119,180,0.35)", width=8),
                hoverinfo="skip", showlegend=False))

    # hospitals (cross)
    hs = snapshot["hospitals"]
    fig.add_trace(go.Scatter(
        x=[pos[h["location"]][0] for h in hs], y=[pos[h["location"]][1] for h in hs],
        mode="markers", name="Hospital",
        marker=dict(symbol="cross", size=24, color="#e91e63",
                    line=dict(width=1, color="white")),
        hovertext=[f"{h['id']} | free {h['free']}/{h['capacity']} | reserved {h['reserved']} | "
                   f"congestion {h['congestion']:.2f}" for h in hs],
        hoverinfo="text"))

    # incidents (stars, size by severity)
    inc = snapshot["incidents"]
    if inc:
        fig.add_trace(go.Scatter(
            x=[pos[i["location"]][0] + 0.12 for i in inc],
            y=[pos[i["location"]][1] + 0.12 for i in inc],
            mode="markers", name="Incident",
            marker=dict(symbol="star", size=[12 + 7 * i["severity"] for i in inc],
                        color="#ff1744", line=dict(width=1, color="black")),
            hovertext=[f"{i['id']} | {i['type']} | severity {i['severity']} | "
                       f"victims {i['victims']} | {i['status']}" for i in inc],
            hoverinfo="text"))

    # ambulances (triangles, color by status), one trace per status for the legend
    by_status = {}
    for a in snapshot["ambulances"]:
        by_status.setdefault(a["status"], []).append(a)
    for status, items in by_status.items():
        fig.add_trace(go.Scatter(
            x=[pos[a["location"]][0] - 0.12 for a in items],
            y=[pos[a["location"]][1] - 0.12 for a in items],
            mode="markers", name=f"Ambulance: {status}",
            marker=dict(symbol="triangle-up", size=18,
                        color=STATUS_COLORS.get(status, "#000"),
                        line=dict(width=1, color="black")),
            hovertext=[f"{a['id']} | {a['status']} | {a['equipment']} | eta {a['eta']}"
                       for a in items],
            hoverinfo="text"))

    fig.update_layout(
        height=600, margin=dict(l=10, r=10, t=30, b=10),
        xaxis=dict(visible=False), yaxis=dict(visible=False, scaleanchor="x"),
        legend=dict(orientation="h", y=-0.05),
        title=f"City map  |  t = {snapshot['time']}")
    st.plotly_chart(fig, use_container_width=True)


def render_agents(snapshot):
    rows = [{"id": a["id"], "status": a["status"], "location": a["location"],
             "eta": a["eta"]} for a in snapshot["ambulances"]]
    st.subheader("Ambulances")
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_kpis(snapshot):
    active = [i for i in snapshot["incidents"] if i["status"] != "Resolved"]
    idle = [a for a in snapshot["ambulances"] if a["status"] == "Idle"]
    avg = snapshot["metrics"].get("avg_response_time")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Time (t)", snapshot["time"])
    c2.metric("Active incidents", len(active))
    c3.metric("Idle ambulances", f"{len(idle)} / {len(snapshot['ambulances'])}")
    c4.metric("Avg response time", "-" if avg is None else f"{avg:.1f}")