"""Performance metrics (Section 3.2).  OWNER: Experiments & Report
Other agents call the on_* hooks; do not compute metrics inside agents."""


class Metrics:
    def __init__(self):
        self.created, self.arrived, self.at_hospital = {}, {}, {}
        self.severity = {}
        self.replans = 0
        self.overloads = 0

    def on_incident_created(self, inc_id, t, severity=None):
        self.created[inc_id] = t
        self.severity[inc_id] = severity

    def on_ambulance_arrived(self, inc_id, t):   self.arrived.setdefault(inc_id, t)
    def on_hospital_arrival(self, inc_id, t):    self.at_hospital.setdefault(inc_id, t)
    def on_replan(self):                         self.replans += 1
    def on_hospital_overload(self):              self.overloads += 1

    def summary(self, model):
        resp = [self.arrived[i] - self.created[i] for i in self.arrived]
        h2h = [self.at_hospital[i] - self.created[i] for i in self.at_hospital]
        avg = lambda xs: sum(xs) / len(xs) if xs else None
        # TODO: SLA%, utilisation, messages/incident (bus.messages_per_conversation)
        return {"avg_response_time": avg(resp), "avg_time_to_hospital": avg(h2h),
                "unserved": len(self.created) - len(self.at_hospital),
                "replans": self.replans, "overloads": self.overloads,
                "messages": len(model.bus.log)}
