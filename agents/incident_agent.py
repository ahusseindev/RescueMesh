"""Incident Agent = Contract Net INITIATOR.  OWNER: Incident Agent
States: New / Negotiating / Assigned / OnScene / Resolved

Internal flow (state["stage"]):
  new -> collecting (CFP sent) -> awaiting_confirm (ACCEPT sent) -> assigned (all CONFIRMed)
      -> onscene (an ambulance arrived) -> resolved (every victim delivered)
A new, wider round is opened when: nobody offers, an ambulance does not CONFIRM,
an assigned ambulance CANCELs / fails, or stays silent after it should have arrived.
"""

import math

from .base_agent import BaseAgent
from communication.message import Performative as P
from communication import negotiation as neg

# ---- constants: the values tuned in phase 5 live here ----
INITIAL_RADIUS = 8  # radius (travel time) of the first CFP
RADIUS_GROWTH = 1.5  # radius multiplier every time we re-announce
ROUND_LENGTH = 1  # tuned in Task 3 (lowest response & unserved, highest resolved without SLA loss)
CONFIRM_TIMEOUT = 2  # steps to wait for CONFIRM after ACCEPT_PROPOSAL
SILENCE_STEPS = (
    8  # silent steps after the expected arrival before replacing an ambulance
)
VICTIMS_PER_AMBULANCE = 2  # one ambulance carries up to 2 victims


def classify_severity(report):
    """Rule-based severity classification (1..4, 4 = critical).

    Rules:
    1. Start from report["severity"] (1 if it is missing).
    2. If there are 3 or more victims, severity goes up by 1.
    3. The result is always kept between 1 and 4.
    """
    severity = report.get("severity", 1)
    if report.get("victims", 1) >= 3:
        severity += 1
    return max(1, min(4, severity))


def units_needed(report):
    """How many ambulances the incident needs: min(3, ceil(victims / 2))."""
    return min(3, math.ceil(report.get("victims", 1) / 2))


def required_equipment(report):
    """ALS (advanced) for severity >= 3, otherwise BLS (basic)."""
    return "ALS" if classify_severity(report) >= 3 else "BLS"


def equipment_match(offered, required):
    """1.0 exact match, 0.5 better than needed (ALS for a BLS case), 0.0 not enough."""
    if offered == required:
        return 1.0
    return 0.5 if offered == "ALS" else 0.0


class IncidentAgent(BaseAgent):
    agent_type = "incident"

    def __init__(self, agent_id, model, report):
        super().__init__(agent_id, model)
        self.report = report  # {location,type,severity,victims}
        severity = classify_severity(report)
        report["severity"] = severity
        self.state.update(
            status="New",
            created=model.time,
            proposals=[],
            assigned=[],
            severity=severity,
            needed=units_needed(report),
            round=1,
            stage="new",
            radius=INITIAL_RADIUS,
            deadline=None,
            refusals=[],
            pending=[],
            confirm_by=None,
            award_table=[],
            urgency=neg.urgency(severity, 0),
            victims_left=report["victims"],
            on_scene=[],
            delivered=[],
            watch={},
            why=None,
        )
        self.goal = "get enough suitable ambulances ASAP"

    # ------------------------------------------------------------ building blocks
    def _missing(self):
        """Ambulances still needed (not yet confirmed)."""
        return max(0, self.state["needed"] - len(self.state["assigned"]))

    def _build_cfp(self):
        """Build the content of a CALL_FOR_PROPOSALS message (see communication/schemas.py)."""
        delay_pad = 2 * getattr(self.model.bus, "delay_steps", 0)
        return dict(
            incident_id=self.id,
            location=self.report["location"],
            severity=self.state["severity"],
            victims=self.report["victims"],
            units_needed=self._missing(),
            required_equipment=required_equipment(self.report),
            deadline=self.now + ROUND_LENGTH + delay_pad,
            round=self.state["round"],
        )

    def _announce(self, widen=False):
        """Open a round: broadcast a CFP to the ambulances inside the current radius."""
        s = self.state
        why = s["why"] or ("no offers" if s["stage"] == "collecting" else "")
        if widen:
            s["radius"] *= RADIUS_GROWTH
            s["round"] += 1
        s["urgency"] = neg.urgency(s["severity"], self.now - s["created"])
        s["proposals"], s["refusals"], s["why"] = [], [], None
        cfp = self._build_cfp()
        s["deadline"] = cfp["deadline"]
        self.broadcast(
            P.CALL_FOR_PROPOSALS, self.id, cfp, "ambulance", radius=s["radius"]
        )
        s["stage"], s["status"] = "collecting", "Negotiating"
        reason = f" ({why}: wider radius)" if widen and why else ""
        self.last_decision = (
            f"round {cfp['round']}: sent CFP for {cfp['units_needed']} {cfp['required_equipment']} "
            f"unit(s), radius {s['radius']:.1f}, urgency {s['urgency']:.2f}{reason}"
        )

    def _award(self):
        """Score every offer, ACCEPT the best ones, REJECT the rest."""
        s = self.state
        required = required_equipment(self.report)
        table = []
        for p in s["proposals"]:
            match = equipment_match(p["equipment"], required)
            score = neg.award_score(self.model.city.eta_norm(p["eta"]), match)
            table.append({**p, "score": round(score, 3)})
        table.sort(key=lambda row: (-row["score"], row["eta"], row["sender"]))
        k = self._missing()
        winners, losers = table[:k], table[k:]
        for w in winners:
            self.send(
                P.ACCEPT_PROPOSAL,
                w["sender"],
                self.id,
                dict(
                    location=self.report["location"],
                    severity=s["severity"],
                    incident_type=self.report.get("type", "traffic"),
                ),
            )
        for loser in losers:
            self.send(
                P.REJECT_PROPOSAL, loser["sender"], self.id, dict(reason="better_offer")
            )
        for i, row in enumerate(table):
            row["winner"] = i < k
        s["award_table"] = table
        s["pending"] = [w["sender"] for w in winners]
        delay_pad = 2 * getattr(self.model.bus, "delay_steps", 0)
        s["confirm_by"] = self.now + CONFIRM_TIMEOUT + delay_pad
        s["stage"] = "awaiting_confirm"
        self.last_decision = (
            f"round {s['round']}: {len(table)} offers, accepted "
            f"{[w['sender'] for w in winners]} (best score {winners[0]['score']}), "
            f"rejected {len(losers)}"
        )

    def _drop(self, ambulance, why):
        """An ambulance we counted on is gone (CANCEL / failure / silence): reopen the search."""
        s = self.state
        for key in ("pending", "assigned", "on_scene"):
            if ambulance in s[key]:
                s[key].remove(ambulance)
        s["watch"].pop(ambulance, None)
        s["why"] = f"{ambulance} {why}"
        if s["stage"] in ("assigned", "onscene"):
            s["stage"], s["status"] = "awaiting_confirm", "Negotiating"

    def _on_status_update(self, ambulance, status):
        s = self.state
        if status == "OnScene":
            s["watch"].pop(ambulance, None)  # it arrived: stop watching for silence
            if ambulance not in s["on_scene"]:
                s["on_scene"].append(ambulance)
        elif status == "Delivered":
            s["watch"].pop(ambulance, None)
            if ambulance not in s["delivered"]:
                s["delivered"].append(ambulance)
                s["victims_left"] = max(0, s["victims_left"] - VICTIMS_PER_AMBULANCE)
        elif status == "Failed":
            self._drop(ambulance, "failed")

    # ------------------------------------------------------------ agent loop
    def reason(self, percepts):
        """Read the inbox and update what we believe about the negotiation."""
        s = self.state
        if s["stage"] == "resolved":
            return percepts
        for msg in percepts["inbox"]:
            kind, who = msg.performative, msg.sender
            if kind == P.PROPOSE:
                if s["stage"] == "collecting":
                    s["proposals"].append(
                        dict(
                            sender=who,
                            eta=msg.content["eta"],
                            utility=msg.content["utility"],
                            equipment=msg.content["equipment"],
                        )
                    )
                else:  # late offer: free the ambulance
                    self.send(P.REJECT_PROPOSAL, who, self.id)
            elif kind == P.REFUSE and s["stage"] == "collecting":
                s["refusals"].append(dict(sender=who, reason=msg.content["reason"]))
            elif kind == P.CONFIRM and who in s["pending"]:
                s["pending"].remove(who)
                s["assigned"].append(who)
                s["watch"][who] = self.now + msg.content["eta"] + SILENCE_STEPS
            elif kind == P.CANCEL and (who in s["pending"] or who in s["assigned"]):
                self._drop(who, f"cancelled ({msg.content['reason']})")
            elif kind == P.STATUS_UPDATE and who in s["assigned"]:
                self._on_status_update(who, msg.content["status"])
        # accepted ambulances that never confirmed
        if (
            s["stage"] == "awaiting_confirm"
            and s["pending"]
            and self.now >= s["confirm_by"]
        ):
            s["why"] = f"{', '.join(s['pending'])} did not confirm"
            s["pending"] = []
        # confirmed ambulances that never arrived nor reported
        for who, limit in list(s["watch"].items()):
            if self.now >= limit:
                self._drop(who, "silent")
        return percepts

    def decide(self, beliefs):
        s = self.state
        stage = s["stage"]
        if stage == "new":
            return "announce"
        if stage == "resolved":
            return None
        if s["victims_left"] <= 0:
            return "resolve"
        if stage == "collecting" and self.now >= s["deadline"]:
            return "award" if s["proposals"] else "retry"
        if stage == "awaiting_confirm" and not s["pending"]:
            return "complete" if len(s["assigned"]) >= s["needed"] else "retry"
        if stage == "assigned" and s["on_scene"]:
            return "on_scene"
        return None

    def act(self, decision):
        s = self.state
        if s["stage"] != "resolved":
            s["urgency"] = neg.urgency(
                s["severity"],
                self.now - s["created"]
            )
        if decision == "announce":
            self._announce()
        elif decision == "retry":
            self._announce(widen=True)
        elif decision == "award":
            self._award()
        elif decision == "complete":
            s["stage"], s["status"] = "assigned", "Assigned"
            self.last_decision = f"all units confirmed: {s['assigned']}"
        elif decision == "on_scene":
            s["stage"], s["status"] = "onscene", "OnScene"
            self.last_decision = f"{s['on_scene']} reached the scene"
        elif decision == "resolve":
            s["stage"], s["status"] = "resolved", "Resolved"
            self.last_decision = (
                f"all victims delivered by {s['delivered']}: incident resolved"
            )
            self.shutdown()
