"""Ambulance movement & replanning.  OWNER: A2"""
import networkx as nx

from communication.message import Performative as P
from planning.routing import plan_route, route_edges, should_replan

MOVING = ("EnRoute", "Transporting", "Returning")
NEAR_HOPS = 2   # partial observability: react to roads within 2 nodes
ENABLE_REPLANNING = True        # ablation flag
MAX_REPLANS_PER_MISSION = 2     # anti-oscillation cap for optional replans


class MotionMixin:
    """Movement, route planning and replanning for ambulances (A2)."""

    # ---------- planning ----------
    def _plan(self, dst, status):
        path, eta = plan_route(self.model.city, self.location, dst)
        self.state["route"] = list(path)   # starts at the current location
        self.state["eta"] = eta
        self.state["status"] = status
        self._progress = 0
        self._treat_left = None

    def _remaining_eta(self):
        g = self.model.city.g
        total = sum(g.edges[a, b]["weight"] for a, b in route_edges(self.state["route"]))
        return max(0, total - getattr(self, "_progress", 0))

    # ---------- mission API (called by A1) ----------
    def start_mission(self, location):
        self._replans = 0
        self._plan(location, "EnRoute")

    def start_transport(self, hospital_node):
        self._plan(hospital_node, "Transporting")

    def start_return(self, home):
        self._plan(home, "Returning")

    # ---------- movement (called every step from act()) ----------
    def advance(self):
        status = self.state.get("status")
        if status == "OnScene":
            self._treat()
            return
        if status not in MOVING:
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
            self._treat_left = self._severity() + 2
            self._report_status("OnScene")
        elif status == "Transporting":
            self.state["status"] = "AtHospital"
            hook = getattr(self, "on_arrived_at_hospital", None)   # A1 hook
            if hook:
                hook()
        elif status == "Returning":
            self.state.update(status="Idle", task=None, patient=None, route=[])

    # ---------- treatment on scene ----------
    def _severity(self):
        task = self.state.get("task")
        for inc in getattr(self.model, "incidents", []):
            if inc.id == task:
                return inc.report.get("severity", 2)
        return 2

    def _treat(self):
        left = getattr(self, "_treat_left", None)
        if left is None:
            return
        self._treat_left = left - 1
        if self._treat_left <= 0:
            self._treat_left = None
            choose = getattr(self, "choose_hospital", None)   # A1's method
            if choose:
                choose()

    def _report_status(self, status):
        task = self.state.get("task")
        if task is None:
            return
        conv = self.state.get("task_conversation") or task
        self.send(P.STATUS_UPDATE, task, conv, {"status": status})

    # ---------- replanning ----------
    def handle_motion_messages(self, inbox):
        for msg in inbox:
            if msg.performative == P.UPDATE_ROAD:
                self.handle_road_update(msg.content)

    def handle_road_update(self, content):
        """Replan if the road change affects my route. Returns True if replanned."""
        if not ENABLE_REPLANNING:
            return False
        route = self.state.get("route") or []
        if self.state.get("status") not in MOVING or len(route) < 2:
            return False
        u, v = content["edge"]
        city = self.model.city
        on_route = any({a, b} == {u, v} for a, b in route_edges(route))
        near = nx.single_source_shortest_path_length(city.g, self.location, cutoff=NEAR_HOPS)
        if not (on_route or u in near or v in near):
            return False
        try:
            path, new_eta = plan_route(city, self.location, route[-1])
        except nx.NetworkXException:
            return False
        closed_on_route = bool(content.get("closed")) and on_route
        old_eta = self._remaining_eta()
        now = self.model.time
        last = getattr(self, "_last_replan_t", -10**9)
        optional = (getattr(self, "_replans", 0) < MAX_REPLANS_PER_MISSION
                    and should_replan(old_eta, new_eta, last, now))
        if closed_on_route or optional:
            self.state["route"] = list(path)
            self.state["eta"] = new_eta
            self._progress = 0
            self._last_replan_t = now
            self._replans = getattr(self, "_replans", 0) + 1
            self.model.metrics.on_replan()
            return True
        return False

    # ---------- failure ----------
    def fail(self):
        self.state.update(status="Failed", task=None, patient=None, route=[], eta=None)
        self._treat_left = None   # a failed unit stays silent: no messages
