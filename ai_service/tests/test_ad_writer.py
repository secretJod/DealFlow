"""write_ad (#107, client requirement 2026-12-24): AI writes the ad, never adds or changes facts."""
import os
import sys

import pytest
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seller import ad_writer as AW  # noqa: E402
from seller import workflow as W  # noqa: E402
from test_seller_graph import EST, HELP_START, SELF_FLOW, Researcher, answer  # noqa: E402

# 10 messy seller inputs (Hinglish, typos, shorthand).
MESSY = [
    {"title": "iphone 13 128gb blu", "category": "Mobiles", "condition": "good", "price": 38000, "location": "Jaipur",
     "description": "1 saal purana hai, box aur bill hai, battery 86%"},
    {"title": "royal enfeild classic 350", "category": "Vehicles", "condition": "fair", "price": 95000,
     "location": "Pune", "description": "2019 model 22000 km chali, new tyre"},
    {"title": "sofa 3 seater", "category": "Furniture", "condition": "like_new", "price": 12000, "location": "Delhi",
     "description": "bilkul new jaisa, grey colour, 6 mahine use kiya"},
    {"title": "dell laptop i5 8gb", "category": "Electronics", "condition": "good", "price": 28000,
     "location": "Bangalore", "description": "256 ssd, thoda scratch h lid pe, charger milega"},
    {"title": "samsng 55 inch tv", "category": "Electronics", "condition": "good", "price": 30000,
     "location": "Mumbai", "description": "4k smart tv, remote included, wall mount nhi h"},
    {"title": "cycle hercules", "category": "Sports", "condition": "fair", "price": 3500, "location": "Lucknow",
     "description": "gear wali, chain thodi loose"},
    {"title": "canon 1500d", "category": "Cameras", "condition": "like_new", "price": 26000, "location": "Kolkata",
     "description": "18-55 lens ke sath, shutter count 4500"},
    {"title": "study table", "category": "Furniture", "condition": "good", "price": 2500, "location": "Indore",
     "description": "wooden, 1 drawer, halka sa dent"},
    {"title": "ps5 disc edition", "category": "Gaming", "condition": "like_new", "price": 40000, "location": "Hyderabad",
     "description": "2 controller, 3 games, warranty 4 month baki"},
    {"title": "fridge lg 260L", "category": "Appliances", "condition": "good", "price": 14000, "location": "Chennai",
     "description": "double door, cooling ekdum badhiya"},
]


def good_ad(f):
    """A faithful rewrite: only restates input facts."""
    title = f["title"].title()[:70]
    desc = (f"Selling my {f['title']} in {f['condition'].replace('_', ' ')} condition, located in {f['location']}.\n\n"
            f"- Details: {f['description']}\n- Category: {f['category']}\n- Pickup: {f['location']}\n"
            f"Condition: {f['condition'].replace('_', ' ')}.")
    return title, desc


BAD_MUTATIONS = [
    ("adds warranty", lambda t, d: (t, d + "\n- 1 year warranty included")),
    ("changes a number", lambda t, d: (t + " 512GB", d)),
    ("invents a price", lambda t, d: (t, d + "\nOnly ₹99,999!")),
    ("adds bill/box", lambda t, d: (t, d + "\n- Original box and bill")),
    ("adds phone", lambda t, d: (t, d + "\nCall 9876543210")),
]


@pytest.mark.parametrize("fields", MESSY, ids=[m["title"] for m in MESSY])
def test_faithful_rewrite_passes_facts_check(fields):
    facts = AW.ad_facts(fields, photos=2)
    title, desc = good_ad(fields)
    assert AW.check_facts(facts, title, desc) == []
    res = AW.write_ad(fields, 2, lambda f: (title, desc, {"prompt_tokens": 1}))
    assert res["status"] == "ok" and res["ai"]["title"] == title


@pytest.mark.parametrize("fields", MESSY, ids=[m["title"] for m in MESSY])
@pytest.mark.parametrize("name,mutate", BAD_MUTATIONS, ids=[b[0] for b in BAD_MUTATIONS])
def test_any_new_fact_is_rejected_and_original_kept(fields, name, mutate):
    facts = AW.ad_facts(fields, photos=2)
    title, desc = mutate(*good_ad(fields))
    problems = AW.check_facts(facts, title, desc)
    if name == "adds warranty" and "warranty" in fields["description"]:
        problems = [p for p in problems if "claim" in p] or problems  # seller stated a warranty; "1" may still be new
    assert problems, f"{name} should be caught for {fields['title']}"
    res = AW.write_ad(fields, 2, lambda f: (title, desc, {}))
    # P0 2026-12-29: the offending sentence is dropped when that leaves a clean ad; otherwise original text
    if res["ai"] is None:
        assert res["status"] == "fallback:facts"
    else:
        assert res["status"] == "ok:stripped" and AW.check_facts(facts, res["ai"]["title"], res["ai"]["description"]) == []


def test_facts_sent_to_llm_exclude_contact_numbers():
    facts = AW.ad_facts({"title": "x", "phone": "+919876543210", "whatsapp": "+919876543210", "price": 10}, 0)
    assert "phone" not in facts and "whatsapp" not in facts


def test_long_title_and_emoji_rejected():
    f = MESSY[0]
    facts = AW.ad_facts(f)
    assert "title length" in AW.check_facts(facts, "x" * 71, "ok")
    assert "emoji" in AW.check_facts(facts, "iPhone 13", "Great phone 🔥🔥")


@pytest.mark.parametrize("exc", [TimeoutError, ValueError, RuntimeError])
def test_llm_error_falls_back_to_original(exc):
    def writer(facts):
        raise exc("boom")
    res = AW.write_ad(MESSY[0], 1, writer)
    assert res["ai"] is None and res["status"] == f"fallback:{exc.__name__}"


# --------------------------------------------------------------------------- graph: write_ad + preview choices
class Writer:
    def __init__(self, bad=False, fail=False, bad_title=False):
        self.calls, self.bad, self.fail, self.bad_title = 0, bad, fail, bad_title

    def __call__(self, facts):
        self.calls += 1
        if self.fail:
            raise TimeoutError
        title = f"{facts['title'].title()} v{self.calls}"[:70] if self.calls > 1 else facts["title"].title()
        title = title if self.calls == 1 else f"{facts['title'].title()} - rewrite"
        desc = f"Well kept {facts['title']} in {facts['location']}.\n- {facts.get('description', '')}\nCondition: {facts['condition']}."
        if self.bad:
            desc += "\n- 2 year warranty"
        if self.bad_title:
            title += " with warranty"
        return title, desc, {"prompt_tokens": 5}


def seller(writer):
    g = W.build_graph(InMemorySaver(), research_fn=Researcher(), writer=writer)
    did = id(writer)

    def send(*events):
        out = None
        for ev in events:
            out = W.run_step(g, did, ev)
        return out
    return send, lambda: g.get_state(W.thread_config(did)).values


def test_self_path_preview_shows_ai_text_by_default():
    w = Writer()
    send, state = seller(w)
    res = send(*SELF_FLOW)
    card = res["card"]
    assert w.calls == 1 and card["text_source"] == "ai" and card["title"] == card["ai_title"] == "Iphone 13 128Gb"
    assert card["original_title"] == "iPhone 13 128GB" and card["price"] == 40000
    assert set(res["ui"]["options"]) == {"publish", "edit", "use_ai_text", "keep_original", "rewrite"}
    assert res["ad_text"]["ai_title"] == card["ai_title"] and res["ad_text"]["text_source"] == "ai"


def test_help_path_also_uses_write_ad():
    w = Writer()
    send, state = seller(w)
    res = send(*HELP_START, {"type": "research"}, {"type": "approve"}, answer("Jaipur"), answer("skip"),
               {"type": "photos_saved", "count": 1}, {"type": "contact_saved", "phone": True})
    assert w.calls == 1 and res["card"]["text_source"] == "ai" and res["card"]["price"] == EST["suggested"]


def test_choice_keep_original_then_use_ai_text():
    send, state = seller(Writer())
    send(*SELF_FLOW)
    res = send({"type": "keep_original"})
    assert res["card"]["text_source"] == "original" and res["card"]["title"] == "iPhone 13 128GB"
    assert res["state"]["node"] == "preview"
    res = send({"type": "use_ai_text"})
    assert res["card"]["text_source"] == "ai" and res["ad_text"]["publish_title"] == res["card"]["ai_title"]


def test_choice_edit_with_text_marks_edited():
    send, state = seller(Writer())
    send(*SELF_FLOW)
    res = send({"type": "edit", "field": "description", "text": "My own words."})
    assert res["card"]["text_source"] == "edited" and res["card"]["description"] == "My own words."
    assert res["card"]["title"] == res["card"]["ai_title"]  # edit started from the shown (AI) version
    assert res["ad_text"]["publish_description"] == "My own words." and res["ad_text"]["text_source"] == "edited"


def test_choice_edit_rejects_phone_number():
    send, state = seller(Writer())
    send(*SELF_FLOW)
    res = send({"type": "edit", "field": "description", "text": "call 98765 43210"})
    assert res["card"]["text_source"] == "ai" and "phone" in res["reply"]


def test_choice_rewrite_max_three():
    w = Writer()
    send, state = seller(w)
    send(*SELF_FLOW)
    for i in range(3):
        res = send({"type": "rewrite"})
        assert res["card"]["rewrites_left"] == 2 - i and res["card"]["text_source"] == "ai"
    n = w.calls                                     # a repeated draft costs one retry (P0 #3)
    assert 4 <= n <= 7 and "rewrite" not in res["ui"]["options"]
    res = send({"type": "rewrite"})
    assert w.calls == n and "last of 3 rewrites" in res["reply"]


def test_rewrite_after_edit_returns_to_ai_text():
    send, state = seller(Writer())
    send(*SELF_FLOW, {"type": "edit", "field": "title", "text": "Mine"})
    res = send({"type": "rewrite"})
    assert res["card"]["text_source"] == "ai" and res["card"]["title"] != "Mine"


def test_bad_line_is_dropped_not_whole_ad():
    w = Writer(bad=True)
    send, state = seller(w)
    res = send(*SELF_FLOW)
    assert state()["ad_status"] == "ok:stripped" and res["card"]["text_source"] == "ai"
    assert "warranty" not in res["card"]["ai_description"].lower() and w.calls == 2   # one retry first


def test_bad_llm_output_falls_back_to_original_in_graph():
    send, state = seller(Writer(bad_title=True))
    res = send(*SELF_FLOW)
    assert res["card"]["text_source"] == "original" and res["card"]["ai_title"] is None
    assert "use_ai_text" not in res["ui"]["options"] and "original text" in res["reply"]
    assert state()["ad_status"] == "fallback:facts"


def test_llm_error_falls_back_in_graph():
    send, state = seller(Writer(fail=True))
    res = send(*SELF_FLOW)
    assert res["card"]["text_source"] == "original" and state()["ad_status"] == "fallback:TimeoutError"


def test_writer_not_called_again_when_nothing_changed():
    w = Writer()
    send, state = seller(w)
    send(*SELF_FLOW, {"type": "keep_original"}, {"type": "use_ai_text"}, {"type": "hello"})
    assert w.calls == 1


def test_editing_a_fact_regenerates_ai_text():
    w = Writer()
    send, state = seller(w)
    send(*SELF_FLOW, {"type": "edit", "field": "location"})
    res = send(answer("Udaipur"))
    assert w.calls == 2 and "Udaipur" in res["card"]["ai_description"]


def test_publish_uses_chosen_text_and_still_needs_explicit_resume():
    send, state = seller(Writer())
    send(*SELF_FLOW, {"type": "keep_original"})
    res = send({"type": "publish"})
    assert res["actions"] == ["publish_draft"]
    assert res["ad_text"]["text_source"] == "original" and res["ad_text"]["publish_title"] == "iPhone 13 128GB"


def test_ad_text_mirrored_in_state_fields_for_django():
    send, state = seller(Writer())
    res = send(*SELF_FLOW)
    f = res["state"]["fields"]
    assert f["ai_title"] == res["card"]["ai_title"] and len(f["ai_title"]) <= 70
    assert f["text_source"] == "ai" and f["title"] == "iPhone 13 128GB"  # original wording kept
    res = send({"type": "keep_original"})
    assert res["state"]["fields"]["text_source"] == "original"
    assert "ai_title" not in state()["fields"]  # mirror only; graph state stays clean


def test_write_ad_status_and_tokens_in_usage():
    send, state = seller(Writer())
    res = send(*SELF_FLOW)
    assert res["usage"]["write_ad"]["status"] == "ok" and res["usage"]["write_ad"]["prompt_tokens"] == 5
    send2, _ = seller(Writer(bad_title=True))
    res = send2(*SELF_FLOW)
    assert res["usage"]["write_ad"]["status"] == "fallback:facts"
    assert any("warranty" in p for p in res["usage"]["write_ad"]["problems"])


def test_write_ad_runs_counter_counts_every_real_call():
    w = Writer()
    send, state = seller(w)
    runs = lambda r: r["usage"]["write_ad"]["runs"]
    assert runs(send(*SELF_FLOW)) == 1
    assert runs(send({"type": "keep_original"})) == 1          # cached, not a new call
    assert runs(send({"type": "rewrite"})) == 2
    send({"type": "edit", "field": "location"})
    assert runs(send(answer("Udaipur"))) == 3                    # fact changed -> regenerated
    assert w.calls == 3


# --------------------------------------------------------------------------- P0 2026-12-29 (Honda Shine demo)
SHINE = {"title": "Honda Shine", "category": "Vehicles", "brand": "Honda", "condition": "good", "age_months": 24,
         "km": 18000, "defects": ["cosmetic scratches"], "accessories": ["papers"], "location": "Mumbai",
         "price": 52000, "description": "Single owner, serviced at Honda every 6 months, new tyres last month"}
SHINE_NOTES = ["Honda Shine hai, 2 saal purani, thode scratches, Mumbai", "around 18000 km, papers sab hai, both keys"]


def test_understood_slots_and_seller_words_reach_the_writer():
    facts = AW.ad_facts(SHINE, 1, SHINE_NOTES)
    assert facts["km"] == 18000 and facts["age"] == "24 months" and facts["location"] == "Mumbai"
    assert "both keys" in facts["seller_notes"] and facts["defects"] == ["cosmetic scratches"]


def test_papers_and_keys_are_allowed_when_seller_said_them():
    facts = AW.ad_facts(SHINE, 1, SHINE_NOTES)
    desc = ("Single-owner Honda Shine, 2 years old, 18,000 km, serviced at Honda every 6 months.\n"
            "- Both keys and all papers included\n- New tyres last month\nCondition: good, a few scratches.")
    assert AW.check_facts(facts, "Honda Shine - 18,000 km, single owner", desc) == []


def test_unstated_bill_is_retried_with_feedback_then_dropped():
    calls = []

    def writer(facts, feedback=""):
        calls.append(feedback)
        return ("Honda Shine - single owner",
                "Well kept Honda Shine in Mumbai.\n- Original bill available\n- Both keys\nCondition: good.", {})
    res = AW.write_ad(SHINE, 1, writer, notes=SHINE_NOTES)
    assert len(calls) == 2 and calls[0] == "" and "new claim: bill" in calls[1]
    assert res["status"] == "ok:stripped" and "bill" not in res["ai"]["description"].lower()
    assert "Both keys" in res["ai"]["description"]


def test_papers_never_count_as_bill():
    facts = AW.ad_facts(SHINE, 1, SHINE_NOTES)
    assert "new claim: bill" in AW.check_facts(facts, "Honda Shine", "Bill included.\nCondition: good.")


def test_rewrite_never_returns_the_same_draft():
    prev = {"title": "Honda Shine - single owner", "description": "Well kept Honda Shine.\nCondition: good."}
    seen = []

    def writer(facts, feedback=""):
        seen.append(feedback)
        if len(seen) == 1:
            return prev["title"], prev["description"], {}
        return "Honda Shine, 18,000 km, Mumbai", "Single owner, both keys.\nCondition: good.", {}
    res = AW.write_ad(SHINE, 1, writer, notes=SHINE_NOTES, avoid=[prev])
    assert "differently" in seen[0] and res["ai"]["title"] != prev["title"] and res["status"] == "ok:repaired"


def test_stripping_everything_falls_back_to_original():
    res = AW.write_ad(SHINE, 1, lambda f: ("Honda Shine", "Bill and warranty included.", {}), notes=SHINE_NOTES)
    assert res["ai"] is None and res["status"] == "fallback:facts"


def test_synonym_groups_are_separate_and_word_bounded():
    facts = AW.ad_facts({**SHINE, "accessories": []}, 1, ["both keys hai"])
    assert "new claim: accessories" in AW.check_facts(facts, "Honda Shine", "Earphones included.\nCondition: good.")
    assert AW.check_facts(facts, "Honda Shine", "Both keys included.\nCondition: good.") == []
    assert not AW._has("keyboard included", "key") and AW._has("two keys", "key")


def test_write_ad_timing_reported():
    send, state = seller(Writer())
    send(*SELF_FLOW)
    assert "write_ad" in state()["timings_ms"]
