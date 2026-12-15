"""Ambulance movement & replanning.  OWNER: A2"""
from planning.routing import plan_route, route_edges

MOVING = ("EnRoute", "Transporting", "Returning")


class MotionMixin:
    """Movement, route planning and replanning for ambulances (A2)."""

    # ---- planning ----
    def _plan(self, dst, status):
        path, eta = plan_route(self.model.city, self.location, dst)
        self.state["route"] = list(path)   # starts at the current location
        self.state["eta"] = eta
        self.state["status"] = status
        self._progress = 0

    def _remaining_eta(self):
        city = self.model.city
        total = sum(city.g.edges[a, b]["weight"] for a, b in route_edges(self.state["route"]))
        return max(0, total - getattr(self, "_progress", 0))

    # ---- mission API (called by A1) ----
    def start_mission(self, location):
        self._plan(location, "EnRoute")

    def start_transport(self, hospital_node):
        self._plan(hospital_node, "Transporting")

    def start_return(self, home):
        self._plan(home, "Returning")

    # ---- movement (called every step from act()) ----
    def advance(self):
        if self.state.get("status") not in MOVING:
            return
        route = self.state["route"]
        if len(route) > 1:
            w = self.model.city.g.edges[route[0], route[1]]["weight"]
            self._progress = getattr(self, "_progress", 0) + 1
            if self._progress >= w:
                self.location = route[1]
                route.pop(0)
                self._progress = 0
            self.state["eta"] = self._remaining_eta()
        if len(route) <= 1:
            self._arrive()

    def _arrive(self):
        status = self.state["status"]
        self.state["eta"] = 0
        self._progress = 0
        if status == "EnRoute":
            self.state["status"] = "OnScene"
            self.model.metrics.on_ambulance_arrived(self.state.get("task"), self.model.time)
        elif status == "Transporting":
            self.state["status"] = "AtHospital"   # A1 then calls on_arrived_at_hospital() (phase 4)
        elif status == "Returning":
            self.state.update(status="Idle", task=None, patient=None, route=[])

    def fail(self):
        pass   # phase 2
