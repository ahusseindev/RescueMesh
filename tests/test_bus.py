"""tests/test_bus.py  OWNER: M1 (Communication & Negotiation)

Phase-1 checklist coverage:
  [x] broadcast respects radius
  [x] unregistered receiver is ignored
  [x] message ids are unique / sequential
  [x] drop_prob uses a seeded rng (reproducible), lost msgs -> bus.dropped, NOT delivered
  [x] delay_steps holds messages until bus.tick(time)
"""
import pytest
from communication.bus import MessageBus
from communication.message import Message, Performative


def make_bus(**kw):
    bus = MessageBus(**kw)
    for aid, atype in [("inc_1", "incident"), ("amb_1", "ambulance"),
                       ("amb_2", "ambulance"), ("amb_3", "ambulance")]:
        bus.register(aid, atype)
    return bus


def cfp(sender="inc_1", receiver="amb_1"):
    return Message(Performative.CALL_FOR_PROPOSALS, sender, receiver, "inc_1", {
        "incident_id": "inc_1", "location": 5, "severity": 3, "victims": 2,
        "units_needed": 1, "required_equipment": "BLS",
        "deadline": 10, "round": 1,
    })


# --- Phase 1.1: broadcast respects radius -----------------------------------
def test_broadcast_respects_radius():
    bus = make_bus()
    dist = {("inc_1", "amb_1"): 3.0, ("inc_1", "amb_2"): 7.0, ("inc_1", "amb_3"): 12.0}
    bus.distance_fn = lambda a, b: dist.get((a, b), 999.0)

    bus.broadcast("inc_1", Performative.CALL_FOR_PROPOSALS, "inc_1",
                  cfp().content, receiver_type="ambulance", radius=5.0)

    got = {m.sender for m in bus.read_inbox("amb_1")}
    assert "inc_1" in got                       # amb_1 inside radius
    assert bus.read_inbox("amb_2") == []        # amb_2 outside radius
    assert bus.read_inbox("amb_3") == []


def test_broadcast_without_radius_reaches_all_of_type():
    bus = make_bus()
    bus.broadcast("inc_1", Performative.CALL_FOR_PROPOSALS, "inc_1",
                  cfp().content, receiver_type="ambulance")
    assert len(bus.read_inbox("amb_1")) == 1
    assert len(bus.read_inbox("amb_2")) == 1
    assert len(bus.read_inbox("amb_3")) == 1


# --- Phase 1.1: unregistered receiver ignored --------------------------------
def test_send_to_unregistered_receiver_is_ignored():
    bus = make_bus()
    bus.send(cfp(receiver="ghost_amb"))          # must not raise
    assert bus.dropped == []                     # not a drop either
    assert bus.log[-1].receiver == "ghost_amb"     # transport logged, delivery skipped
    assert bus.pending_count == 0


# --- Phase 1.1: unique ids ----------------------------------------------------
def test_message_ids_unique_and_sequential():
    bus = make_bus()
    ids = [bus.send(cfp()).id for _ in range(3)]
    assert len(set(ids)) == 3
    assert ids == ["msg_0001", "msg_0002", "msg_0003"]


def test_read_inbox_drains():
    bus = make_bus()
    bus.send(cfp(receiver="amb_1"))
    assert len(bus.read_inbox("amb_1")) == 1
    assert bus.read_inbox("amb_1") == []         # drained


# --- Phase 1.2: drop_prob ------------------------------------------------------
def test_drop_prob_records_and_skips_delivery():
    bus = make_bus(seed=7)
    bus.drop_prob = 0.5
    sent = [bus.send(cfp(receiver="amb_1")) for _ in range(20)]
    delivered = bus.read_inbox("amb_1")
    assert len(delivered) + len(bus.dropped) == 20
    assert set(m.id for m in delivered).isdisjoint(m.id for m in bus.dropped)
    assert all(m.receiver == "amb_1" for m in bus.dropped)


def test_drop_prob_is_seeded_and_reproducible():
    drops_a, drops_b, drops_c = [], [], []
    for bus, sink in [(make_bus(seed=42), drops_a), (make_bus(seed=42), drops_b),
                      (make_bus(seed=43), drops_c)]:
        bus.drop_prob = 0.3
        for _ in range(50):
            bus.send(cfp(receiver="amb_1"))
        sink.extend(m.id for m in bus.dropped)
    assert drops_a == drops_b        # same seed -> same losses
    assert drops_a != []


def test_drop_prob_zero_delivers_everything():
    bus = make_bus(seed=1)
    for _ in range(10):
        bus.send(cfp(receiver="amb_1"))
    assert len(bus.read_inbox("amb_1")) == 10
    assert bus.dropped == []


# --- Phase 2.2: delay_steps ----------------------------------------------------
def test_delay_steps_holds_until_tick():
    bus = make_bus(seed=0)
    bus.delay_steps = 1
    bus.send(cfp(receiver="amb_1"))
    assert bus.read_inbox("amb_1") == []          # not yet
    bus.tick(bus.time + 1)                        # model.step() calls bus.tick(time)
    assert len(bus.read_inbox("amb_1")) == 1


def test_tick_leaves_future_messages_pending():
    bus = make_bus(seed=0)
    bus.delay_steps = 5
    bus.send(cfp(receiver="amb_1"))
    bus.tick(bus.time + 3)
    assert bus.read_inbox("amb_1") == []
    assert bus.pending_count == 1
    bus.tick(bus.time + 2)
    assert len(bus.read_inbox("amb_1")) == 1


def test_unregister_clears_pending_messages():
    bus = make_bus(seed=0)
    bus.delay_steps = 5
    bus.send(cfp(receiver="amb_1"))
    bus.unregister("amb_1")
    bus.tick(100)
    assert bus.pending_count == 0


# --- strict validation still on -------------------------------------------------
def test_strict_rejects_bad_content():
    bus = make_bus()
    bad = Message(Performative.PROPOSE, "amb_1", "inc_1", "inc_1",
                  {"eta": 5})                     # missing utility & equipment
    with pytest.raises(ValueError):
        bus.send(bad)


def test_messages_per_conversation():
    bus = make_bus()
    bus.send(cfp())
    bus.send(cfp(receiver="amb_2"))
    bus.send(Message(Performative.PROPOSE, "amb_1", "inc_1", "inc_1",
                     {"eta": 4.5, "utility": 0.8, "equipment": "ALS"}))
    counts = bus.messages_per_conversation()
    assert counts == {"inc_1": 3}
