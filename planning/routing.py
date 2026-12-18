"""A* routing + replanning rules.  OWNER: Ambulance Agent (with Environment)"""
import math
import networkx as nx


def plan_route(city, src, dst):
    """Return (path, eta) using A* with Euclidean distance heuristic when CityGraph exposes _open_view/pos."""
    if src == dst:
        return [src], 0.0
    if hasattr(city, "_open_view") and hasattr(city, "pos"):
        view = city._open_view()
        heuristic = lambda u, v: math.dist(city.pos(u), city.pos(v))
        path = nx.astar_path(view, src, dst, heuristic=heuristic, weight="weight")
    else:
        path = city.shortest_path(src, dst)
    eta = sum(city.g.edges[a, b]["weight"] for a, b in zip(path, path[1:]))
    return path, eta


def should_replan(old_eta, new_eta, last_replan_t, now, threshold=1.0, cooldown=3):
    """Stability controls: improvement threshold + cooldown (Section 12.1)."""
    return (old_eta - new_eta) > threshold and (now - last_replan_t) >= cooldown


def route_edges(path):
    """Return the edges [(a, b), ...] along a node path."""
    return list(zip(path, path[1:]))
