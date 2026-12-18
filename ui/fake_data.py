"""Fake snapshot for testing the map without the real model. OWNER: U1"""


def fake_snapshot():
    nodes = [{"id": i, "pos": [i % 4, i // 4]} for i in range(16)]
    edge_pairs = [(0, 1), (0, 4), (1, 2), (1, 5), (2, 3), (2, 6), (3, 7),
                  (4, 5), (4, 8), (5, 6), (5, 9), (6, 7), (6, 10), (7, 11),
                  (8, 9), (8, 12), (9, 10), (9, 13), (10, 11), (10, 14),
                  (11, 15), (12, 13), (13, 14), (14, 15)]
    edges = []
    for k, (u, v) in enumerate(edge_pairs):
        cong = [0.0, 0.2, 0.5, 0.9][k % 4]
        edges.append({"u": u, "v": v, "base": 2.0, "weight": 2.0 * (1 + cong),
                      "congestion": cong, "closed": (u, v) == (5, 6)})
    return {
        "time": 10,
        "nodes": nodes,
        "edges": edges,
        "ambulances": [
            {"id": "ambulance_0", "location": 0, "equipment": "ALS", "status": "EnRoute",
             "task": "incident_0", "route": [0, 1, 2, 6, 10], "eta": 6.5},
            {"id": "ambulance_1", "location": 1, "equipment": "BLS", "status": "Idle",
             "task": None, "route": [], "eta": None},
            {"id": "ambulance_2", "location": 2, "equipment": "ALS", "status": "Transporting",
             "task": "incident_1", "route": [2, 3, 7, 11, 15], "eta": 4.0},
        ],
        "hospitals": [
            {"id": "hospital_0", "location": 15, "capacity": 10, "specialties": ["cardiac", "general"],
             "free": 6, "reserved": 2, "occupied": 2, "congestion": 0.4},
            {"id": "hospital_1", "location": 14, "capacity": 10, "specialties": ["burn", "general"],
             "free": 10, "reserved": 0, "occupied": 0, "congestion": 0.0},
        ],
        "incidents": [
            {"id": "incident_0", "location": 10, "type": "cardiac", "severity": 4, "victims": 2, "status": "Assigned"},
            {"id": "incident_1", "location": 8, "type": "burn", "severity": 2, "victims": 1, "status": "New"},
        ],
        "metrics": {"avg_response_time": None, "avg_time_to_hospital": None,
                    "unserved": 1, "replans": 0, "overloads": 0, "messages": 0},
    }