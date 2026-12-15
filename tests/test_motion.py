from planning.routing import route_edges


def test_route_edges():
    assert route_edges([1, 2, 3]) == [(1, 2), (2, 3)]
    assert route_edges([1]) == []