"""Ambulance movement & replanning.  OWNER: A2"""


class MotionMixin:
    """Movement, route planning and replanning for ambulances (A2)."""

    def start_mission(self, location):
        pass

    def start_transport(self, hospital_node):
        pass

    def start_return(self, home):
        pass

    def advance(self):
        pass

    def fail(self):
        pass
