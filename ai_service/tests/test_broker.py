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
    assert r["state"]["node"] == "clarify" and r["ui"]["fields"] == ["km"]     # §10: required slots only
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
    assert r["state"]["node"] == "clarify" and r["ui"]["fields"] == ["condition"]
    r = step(gr, 2, {"type": "answer", "text": "good"})
    assert r["state"]["node"] == "confirm_details" and r["ui"]["type"] == "details_summary"


def test_correction_overwrites_and_says_updated():
    gr = g()
    start(gr, 3, "Honda Shine 2 saal purani Mumbai")
    r = step(gr, 3, {"type": "answer", "text": "actually it's 3 years old"})
    assert r["understood"]["age_months"] == 36 and r["state"]["node"] == "clarify"
    assert r["ui"]["ack"].startswith("Updated: ")


def test_dont_know_on_required_slot_gives_help_never_skips():
    gr = g()
    start(gr, 4, "Honda Shine 2 saal purani Mumbai good condition")
    r = step(gr, 4, {"type": "answer", "text": "km pata nahi"})
    assert "km" not in r["state"].get("unknown_slots", []) and r["state"]["node"] == "clarify"
    assert r["ui"]["help"]["photo"] is True and "km" in r["ui"]["help"]["fields"] and any("odometer" in t for t in r["ui"]["help"]["tips"])


def test_skip_event_single_field_and_all_fields():
    gr = g()
    r = start(gr, 5, "I want to sell my Samsung phone in Delhi")
    assert r["ui"]["fields"] == ["model", "storage"]
    r = step(gr, 5, {"type": "skip", "field": "storage"})          # §10.4: skip on a required slot is ignored
    assert not r["state"].get("unknown_slots") and r["state"]["node"] == "clarify"
    gr2 = g()
    start(gr2, 6, "I want to sell my Samsung phone in Delhi")
    r = step(gr2, 6, {"type": "skip"})
    assert not r["state"].get("unknown_slots") and r["state"]["node"] == "clarify" and r["ui"]["help"]["photo"]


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
    r = start(gr2, 8, "Honda Shine 2023, 18000 km, good condition, Mumbai")
    assert r["state"]["node"] == "confirm_details"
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
        assert r["state"]["node"] == "clarify" and any("RC" in t for t in r["ui"]["help"]["tips"])
    r = step(gr, 10, {"type": "skip"})
    assert r["state"]["node"] == "clarify" and "brand" in r["ui"]["fields"]
    r = step(gr, 10, {"type": "answer", "text": "Maruti Swift"})
    assert r["understood"]["model"] == "Swift"


def test_next_slots_priority_and_new_slot_rules():
    u = {"category": "Mobiles", "brand": "Apple", "model": "iPhone 13"}
    assert AC.next_slots(u) == ["storage", "age_months"]           # §10 mobile schema order
    full = {**u, "storage": "128GB", "age_months": 12, "condition": "good", "has_bill": "yes"}
    assert AC.next_slots(full) == []                                 # all required -> stop
    assert AC.next_slots(u, unknown=["storage"])[0] == "storage"     # "don't know" never skips a required slot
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
    assert r["reply"].endswith("Kitne km chali hai?") and r["ui"]["fields"] == ["km", "condition"]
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


# ------------------------------------------------------------------ client requirement 2026-12-29 (ADR 0003 §10)
from seller.agent import extract as AE  # noqa: E402
from seller.agent import plan as AP  # noqa: E402


def _research_calls(gr):
    return gr.agent_fetch.calls if hasattr(gr, "agent_fetch") else None


def test_bike_without_model_never_searches_car_sites_or_prices():
    gr = g()
    r = start(gr, 20, "bike bechni hai")
    assert r["understood"]["item_type"] == "bike" and r["state"]["node"] == "clarify"
    assert r["ui"]["fields"][:2] == ["brand", "model"]
    r = step(gr, 20, {"type": "answer", "text": "I dont know"})
    assert r["state"]["node"] == "clarify" and r["ui"]["help"]["photo"] and "proposal" not in r
    u = {"category": "Vehicles", "item_type": "bike"}
    assert AP.plan(u, 1)[0] == []                                   # never search with only the category
    car_pages = [{"url": "https://www.cardekho.com/used-cars+in+mumbai", "title": "Used Cars in Mumbai",
                  "content": "Honda City ₹5 lakh"}]
    assert AE.comparable_pages(car_pages, {**u, "brand": "Honda", "model": "City"}) == []


def test_bike_query_and_domains_use_type_brand_model_year():
    u = {"category": "Vehicles", "item_type": "bike", "brand": "Honda", "model": "Shine", "year": 2022}
    qs, domains, _ = AP.plan(u, 1)
    assert all("bike" in q.lower() and "shine" in q.lower() for q in qs[:2]) and any("2022" in q for q in qs)
    assert "bikedekho.com" in domains and "cardekho.com" not in domains and "carwale.com" not in domains


def test_car_requires_fuel_and_transmission_then_summary_card():
    gr = g()
    r = start(gr, 21, "Maruti Swift 2018, 45000 km, good condition, Delhi")
    assert r["understood"]["item_type"] == "car" and r["ui"]["fields"] == ["fuel", "transmission"]
    assert "petrol" in r["ui"]["choices"]["fuel"]
    r = step(gr, 21, {"type": "answer", "text": "petrol, manual"})
    assert r["state"]["node"] == "confirm_details"
    card = r["ui"]
    assert card["type"] == "details_summary" and card["item_type"] == "car" and card["missing"] == []
    assert card["details"]["fuel"] == "petrol" and card["details"]["transmission"] == "manual"
    r = step(gr, 21, {"type": "edit_understood", "fields": {"km": 52000}})
    assert r["state"]["node"] == "confirm_details" and r["ui"]["details"]["km"] == 52000
    r = step(gr, 21, {"type": "confirm_details"})
    assert r["state"]["node"] == "research"


def test_mobile_flow_asks_storage_age_and_bill_box():
    gr = g()
    r = start(gr, 22, "iPhone 13 good condition")
    assert r["understood"]["item_type"] == "mobile" and r["ui"]["fields"] == ["storage", "age_months"]
    r = step(gr, 22, {"type": "answer", "text": "128, 1-2y"})
    assert r["ui"]["fields"] == ["has_bill_box"]
    r = step(gr, 22, {"type": "answer", "text": "both"})
    assert r["state"]["node"] == "confirm_details" and r["ui"]["details"]["has_bill_box"] == "both"


def test_furniture_flow_asks_material_age_condition_city():
    gr = g()
    r = start(gr, 23, "sofa bechna hai")
    assert r["understood"]["item_type"] == "furniture"
    assert r["ui"]["fields"] == ["material_or_size", "age_months"]
    assert r["understood"]["what"] == "sofa"
    r = step(gr, 23, {"type": "answer", "text": "wooden, 3-5y"})
    assert r["ui"]["fields"] == ["condition", "city"]
    r = step(gr, 23, {"type": "answer", "text": "good, Pune"})
    assert r["state"]["node"] == "confirm_details" and r["ui"]["details"]["material_or_size"] == "wooden"



def test_age_shows_as_year_and_tips_are_a_short_list():
    import datetime
    from seller.agent import slots as S
    card = S.summary_card(AU.normalize({"category": "Vehicles", "item_type": "bike", "brand": "honda", "age_months": 24}))
    assert card["details"]["year"] == datetime.date.today().year - 2 and card["details"]["brand"] == "Honda"
    tips = AC.help_tips(["model"])
    assert isinstance(tips, list) and tips and not any("photo" in t.lower() for t in tips)
    gr = g()
    start(gr, 30, "honda bike 2 saal purani, good condition, Mumbai")
    r = step(gr, 30, {"type": "answer", "text": "pata nahi"})
    assert isinstance(r["ui"]["help"]["tips"], list) and r["reply"].count("upload a photo") <= 1


def test_help_tips_fit_the_item_type():
    assert not any("Settings" in t for t in AC.help_tips(["model"], "bike"))
