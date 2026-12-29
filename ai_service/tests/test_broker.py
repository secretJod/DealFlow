"""ADR 0003 §9: broker-style conversation (understand + clarify)."""
from langgraph.checkpoint.memory import InMemorySaver

from seller import workflow as W
from seller.agent import clarify as AC
from seller.agent import understand as AU
from tests.test_agent import FakeFetch, step


def g():
    return W.build_graph(InMemorySaver(), agent=W.Agent(llm_json=None, fetch=FakeFetch(), comparables=lambda q: []))


def start(graph, d, text):
    step(graph, d, {"type": "hello"})
    r = step(graph, d, {"type": "choose", "path": "help"})
    assert "Tell me about what you're selling" in r["reply"]
    return step(graph, d, {"type": "answer", "text": text})


def test_hinglish_bike_example():
    gr = g()
    r = start(gr, 1, "Honda Shine hai, 2 saal purani, thode scratches, Mumbai")
    u = r["understood"]
    assert (u["brand"], u["model"], u["age_months"], u["city"]) == ("Honda", "Shine", 24, "Mumbai")
    assert u["condition"] == "good" and u["defects"]
    assert r["state"]["node"] == "clarify" and r["ui"]["fields"] == ["km", "accessories"]
    assert r["ui"]["ack"].startswith("Got it: Honda Shine") and "Mumbai" in r["reply"]
    assert "model" not in r["ui"]["fields"]          # never re-ask a known slot


def test_out_of_order_details_across_messages():
    gr = g()
    r = start(gr, 2, "selling my bike in Pune")
    assert r["ui"]["fields"][:2] == ["brand", "model"]          # vehicles: make + model required
    r = step(gr, 2, {"type": "answer", "text": "it's around 3 years old, Honda"})
    assert r["understood"]["age_months"] == 36 and r["understood"]["city"] == "Pune"
    r = step(gr, 2, {"type": "answer", "text": "Unicorn, 30000 km"})
    assert r["understood"]["model"] == "Unicorn" and r["understood"]["km"] == 30000
    assert r["state"]["node"] == "research"


def test_correction_overwrites_and_says_updated():
    gr = g()
    start(gr, 3, "Honda Shine 2 saal purani Mumbai")
    r = step(gr, 3, {"type": "answer", "text": "actually it's 3 years old"})
    assert r["understood"]["age_months"] == 36 and r["state"]["node"] == "clarify"
    assert r["ui"]["ack"].startswith("Updated: ")


def test_dont_know_marks_unknown_and_never_asks_again():
    gr = g()
    start(gr, 4, "Honda Shine 2 saal purani Mumbai")
    r = step(gr, 4, {"type": "answer", "text": "km pata nahi"})
    assert "km" in r["state"]["unknown_slots"] and r["state"]["node"] == "research"


def test_skip_event_single_field_and_all_fields():
    gr = g()
    r = start(gr, 5, "I want to sell my Samsung phone in Delhi")
    assert r["ui"]["fields"] == ["model", "storage"]
    r = step(gr, 5, {"type": "skip", "field": "storage"})
    assert r["state"]["unknown_slots"] == ["storage"]
    gr2 = g()
    start(gr2, 6, "I want to sell my Samsung phone in Delhi")
    r = step(gr2, 6, {"type": "skip"})
    assert set(r["state"]["unknown_slots"]) == {"model", "storage"} and r["state"]["node"] == "research"


def test_turn_cap_and_bas():
    gr = g()
    start(gr, 7, "selling a bike")
    r = None
    for i in range(6):
        r = step(gr, 7, {"type": "answer", "text": "hmm let me think about it ok"})
        if r["state"]["node"] != "clarify":
            break
    # P0 2026-12-29: no make/model for a vehicle -> keep asking, never research
    assert r["state"]["node"] == "clarify" and "model" in r["ui"]["fields"]
    gr2 = g()
    start(gr2, 8, "selling a Honda Shine")
    r = step(gr2, 8, {"type": "answer", "text": "bas, that's all"})
    assert r["state"]["node"] == "research"
    gr3 = g()
    start(gr3, 9, "selling a Honda bike")
    r = step(gr3, 9, {"type": "answer", "text": "bas, that's all"})
    assert r["state"]["node"] == "clarify" and r["ui"]["fields"][0] == "model"


def test_car_dont_know_model_reasks_with_chips_and_help():
    """Exact Codespaces case: a car, seller says "I dont know" -> re-ask, never research."""
    gr = g()
    r = start(gr, 10, "selling my car in Delhi")
    assert r["ui"]["fields"][:2] == ["brand", "model"] and "Maruti" in r["ui"]["choices"]["brand"]
    for _ in range(4):
        r = step(gr, 10, {"type": "answer", "text": "I dont know"})
        assert r["state"]["node"] == "clarify" and "RC card" in r["reply"]
    r = step(gr, 10, {"type": "skip"})
    assert r["state"]["node"] == "clarify" and "brand" in r["ui"]["fields"]
    r = step(gr, 10, {"type": "answer", "text": "Maruti Swift"})
    assert r["understood"]["model"] == "Swift"


def test_next_slots_priority_and_new_slot_rules():
    u = {"category": "Mobiles", "brand": "Apple", "model": "iPhone 13"}
    assert AC.next_slots(u) == ["storage", "has_bill"]
    assert AC.next_slots({**u, "storage": "128GB"}) == []           # critical done -> stop
    assert AC.next_slots(u, unknown=["storage"]) == []
    r = AU.rules("iphone 13 128gb bill hai, 6 months warranty left, expecting 45k")
    assert r["has_bill"] == "yes" and r["warranty_months"] == 6 and r["expected_price"] == 45000
    assert AU.rules("no bill, warranty khatam")["has_bill"] == "no"
    assert AU.rules("no bill, warranty khatam")["warranty_months"] == 0


def test_llm_only_phrases_and_bad_phrasing_falls_back():
    calls = []

    def llm(task, payload):
        calls.append(task)
        if task == "broker_turn":
            return {"reply": "Accha, Honda Shine Mumbai mein. Kitne km chali hai?"}, {}
        raise RuntimeError("rules only")
    gr = W.build_graph(InMemorySaver(), agent=W.Agent(llm_json=llm, fetch=FakeFetch(), comparables=lambda q: []))
    r = start(gr, 9, "Honda Shine hai, 2 saal purani, Mumbai")
    assert r["reply"].endswith("Kitne km chali hai?") and r["ui"]["fields"] == ["km", "accessories"]
    assert "broker_turn" in calls


def test_bas_as_just_only_does_not_stop():
    gr = g()
    start(gr, 10, "selling a Honda bike in Mumbai")
    r = step(gr, 10, {"type": "answer", "text": "Shine hai, bas 2 saal purani hai, servicing done"})
    assert r["understood"]["age_months"] == 24 and r["state"].get("clarify_done") is False
    assert r["state"]["node"] == "clarify" and r["ui"]["fields"][0] == "km"


def test_stop_phrase_alone_or_with_nothing_new_stops():
    assert AC.is_stop("bas", True) and AC.is_stop("that's all thanks", True)
    assert AC.is_stop("bas yahi hai mere paas aur kuch nahi bhai", False)
    assert not AC.is_stop("bas 2 saal purani hai mumbai mein", True)
    assert not AC.is_stop("servicing done, enough mileage", False)


def test_dont_know_named_field_only():
    assert AC.dont_know_fields("km pata nahi", ["km", "accessories"], {}) == ["km"]
    assert AC.dont_know_fields("pata nahi", ["km", "accessories"], {}) == ["km", "accessories"]
    assert AC.dont_know_fields("box hai, km pata nahi", ["km", "accessories"], {"accessories": ["box"]}) == ["km"]
