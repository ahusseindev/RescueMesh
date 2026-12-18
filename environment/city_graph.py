"""City road network (NetworkX).  OWNER: Environment & Traffic
Nodes: ints 0..n-1 laid out on a grid (attr pos=(x,y)).  Edges: attrs base_time, weight, closed.
Public API below is FROZEN - add methods freely, don't rename/remove.
"""
import math
import random
import networkx as nx


def edge_key(u, v):
    """Canonical (undirected) edge id."""
    return (u, v) if u <= v else (v, u)


class CityGraph:
    def __init__(self, n_nodes=16, n_edges=30, seed=42):
        self.rng = random.Random(seed)
        self.g = self._build(n_nodes, n_edges)

    # ------------------------------------------------------------------ build
    def _build(self, n, m):
        cols = max(2, math.ceil(math.sqrt(n)))
        g = nx.Graph()
        for i in range(n):
            g.add_node(i, pos=(i % cols, i // cols))
        # grid backbone => always connected
        for i in range(n):
            x, y = i % cols, i // cols
            if x + 1 < cols and i + 1 < n:
                self._add(g, i, i + 1)
            if i + cols < n:
                self._add(g, i, i + cols)
        # extra shortcuts (diagonals) up to m edges
        tries = 0
        while g.number_of_edges() < m and tries < 500:
            tries += 1
            u = self.rng.randrange(n)
            x, y = u % cols, u // cols
            v = (y + 1) * cols + x + self.rng.choice([-1, 1])
            if 0 <= v < n and abs((v % cols) - x) == 1 and not g.has_edge(u, v):
                self._add(g, u, v, factor=1.4)
        return g

    def _add(self, g, u, v, factor=1.0):
        (x1, y1), (x2, y2) = g.nodes[u]["pos"], g.nodes[v]["pos"]
        t = round(math.dist((x1, y1), (x2, y2)) * factor * self.rng.uniform(2.5, 4.5), 2)
        g.add_edge(u, v, base_time=t, weight=t, closed=False)

    # ------------------------------------------------------------------ routing API
    def travel_time(self, a, b):
        """Shortest travel time with CURRENT weights, closed edges ignored."""
        if a == b:
            return 0.0
        return nx.shortest_path_length(self._open_view(), a, b, weight="weight")

    def shortest_path(self, a, b):
        if a == b:
            return [a]
        return nx.shortest_path(self._open_view(), a, b, weight="weight")

    def path_time(self, path):
        return sum(self.g.edges[a, b]["weight"] for a, b in zip(path, path[1:]))

    def max_travel_time(self):
        """Used for ETA normalisation (eta_norm = eta / max_travel_time). Cached on base weights."""
        if not hasattr(self, "_maxt"):
            h = nx.Graph()
            h.add_weighted_edges_from((u, v, d["base_time"]) for u, v, d in self.g.edges(data=True))
            self._maxt = max(max(d.values()) for _, d in nx.all_pairs_dijkstra_path_length(h))
        return self._maxt

    def eta_norm(self, eta):
        return min(1.0, eta / self.max_travel_time())

    # ------------------------------------------------------------------ traffic API
    def set_weight(self, u, v, w):
        self.g.edges[u, v]["weight"] = w

    def reset_weight(self, u, v):
        self.g.edges[u, v]["weight"] = self.g.edges[u, v]["base_time"]

    def close_edge(self, u, v):
        """Close only if the network stays connected. Returns True if closed."""
        self.g.edges[u, v]["closed"] = True
        if not nx.is_connected(self._open_view()):
            self.g.edges[u, v]["closed"] = False
            return False
        return True

    def open_edge(self, u, v):
        self.g.edges[u, v]["closed"] = False

    # ------------------------------------------------------------------ read API (UI / agents)
    def nodes_data(self):
        return [{"id": n, "pos": d["pos"]} for n, d in self.g.nodes(data=True)]

    def edges_data(self):
        return [{"u": u, "v": v, "base": d["base_time"], "weight": d["weight"],
                 "congestion": d["weight"] / d["base_time"] - 1.0, "closed": d["closed"]}
                for u, v, d in self.g.edges(data=True)]

    def pos(self, node):
        return self.g.nodes[node]["pos"]

    def nodes_within(self, node, max_time):
        """All nodes reachable within max_time (for local broadcast)."""
        return list(nx.single_source_dijkstra_path_length(self._open_view(), node, cutoff=max_time, weight="weight"))

    def _open_view(self):
        return nx.subgraph_view(self.g, filter_edge=lambda u, v: not self.g.edges[u, v]["closed"])

    # ------------------------------------------------------------------ placement API
    def _farthest_point_nodes(self, k, start_node):
        """Deterministically pick k distinct nodes using greedy farthest-point on base_time."""
        if isinstance(k, bool) or not isinstance(k, int):
            raise TypeError(f"k must be an int, got {type(k).__name__}")
        if k < 0:
            raise ValueError(f"k must be non-negative, got {k}")
        if k == 0:
            return []
        nodes = sorted(self.g.nodes)
        if k > len(nodes):
            raise ValueError(f"Requested {k} nodes, but graph only has {len(nodes)}")
        dists = dict(nx.all_pairs_dijkstra_path_length(self.g, weight="base_time"))
        chosen = [start_node]
        chosen_set = {start_node}
        while len(chosen) < k:
            # Maximize minimum distance to already-chosen nodes; unreachable => inf; tie-break by smallest node id.
            best = max(
                (n for n in nodes if n not in chosen_set),
                key=lambda n: (min(dists[n].get(c, float("inf")) for c in chosen), -n),
            )
            chosen.append(best)
            chosen_set.add(best)
        return chosen

    def place_hospitals(self, k):
        """Return k well-spaced distinct nodes for hospitals via greedy farthest-point."""
        nodes = sorted(self.g.nodes)
        return self._farthest_point_nodes(k, start_node=nodes[-1] if nodes else None)

    def place_ambulances(self, k):
        """Return k well-spaced distinct nodes for ambulances via greedy farthest-point."""
        nodes = sorted(self.g.nodes)
        return self._farthest_point_nodes(k, start_node=nodes[0] if nodes else None)

    def alternative_exists(self, a, b, edge):
        """True if a and b stay connected over open roads without using `edge`."""
        ek = edge_key(*edge)
        view = nx.subgraph_view(
            self.g,
            filter_edge=lambda u, v: not self.g.edges[u, v]["closed"] and edge_key(u, v) != ek,
        )
        return nx.has_path(view, a, b)