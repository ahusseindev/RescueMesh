"""Performance metrics (Section 3.2).  OWNER: Experiments & Report
Other agents call the on_* hooks; do not compute metrics inside agents."""


class Metrics:
    def __init__(self):
        self.created, self.arrived, self.at_hospital = {}, {}, {}
        self.severity = {}
        self.replans = 0
        self.overloads = 0
        self.total_steps = 0
        self.busy_ambulance_steps = 0
        self.total_ambulance_steps = 0

    def on_incident_created(self, inc_id, t, severity=None):
        self.created[inc_id] = t
        self.severity[inc_id] = severity

    def on_ambulance_arrived(self, inc_id, t):   self.arrived.setdefault(inc_id, t)
    def on_hospital_arrival(self, inc_id, t):    self.at_hospital.setdefault(inc_id, t)
    def on_replan(self):                         self.replans += 1
    def on_hospital_overload(self):              self.overloads += 1

    def on_step(self, model):
        self.total_steps += 1
        ambulances = getattr(model, "ambulances", [])
        self.total_ambulance_steps += len(ambulances)
        busy = 0
        for a in ambulances:
            status = a.state.get("status") if hasattr(a, "state") else None
            if status and status not in ("Idle", "Returned", "Failed"):
                busy += 1
        self.busy_ambulance_steps += busy

    def sla_rate(self, threshold=8):
        critical_ids = [inc_id for inc_id, sev in self.severity.items() if sev is not None and sev >= 3]
        if not critical_ids:
            return 1.0
        met = 0
        for inc_id in critical_ids:
            if inc_id in self.arrived and inc_id in self.created:
                if (self.arrived[inc_id] - self.created[inc_id]) <= threshold:
                    met += 1
        return met / len(critical_ids)

    def utilization(self):
        if self.total_ambulance_steps == 0:
            return 0.0
        return self.busy_ambulance_steps / self.total_ambulance_steps

    def messages_per_incident(self, model):
        total_incidents = len(self.created)
        if total_incidents == 0:
            return 0.0
        bus = getattr(model, "bus", None)
        msg_count = len(getattr(bus, "log", []))
        return msg_count / total_incidents

    def summary(self, model):
        resp = [self.arrived[i] - self.created[i] for i in self.arrived]
        h2h = [self.at_hospital[i] - self.created[i] for i in self.at_hospital]
        avg = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
        sla = self.sla_rate(threshold=8)
        unserved = len(self.created) - len(self.at_hospital)
        return {
            "avg_response_time": avg(resp),
            "avg_time_to_hospital": avg(h2h),
            "unserved": unserved,
            "unserved_incidents": unserved,
            "replans": self.replans,
            "replanning_count": self.replans,
            "overloads": self.overloads,
            "hospital_overload_rate": round(self.overloads / max(1, len(self.at_hospital)), 4),
            "messages": len(model.bus.log),
            "sla_rate": sla,
            "critical_sla": sla,
            "utilization": self.utilization(),
            "messages_per_incident": self.messages_per_incident(model),
        }
