"""AI-written ad fields, no-new-facts guard and publish choice (#145)."""
import os
from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase

from src.listings.ad_facts import invented_numbers, numbers_in
from src.listings.models import Listing
from src.listings.tests.test_drafts import DraftBase, ai_reply


def listing(**kw):
    base = dict(title="iphone 13 128gb blue", description="1 saal purana, box charger sab hai, battery 89%",
                price=Decimal("38000"), brand="Apple", location="Pune", category="Mobiles", age_months=12)
    base.update(kw)
    return Listing(**base)


class NumbersInTests(SimpleTestCase):
    def test_normalises_grouping_and_decimals(self):
        self.assertEqual(numbers_in("₹38,000 or Rs 38000.00, 1,23,456 and 0.5"), {"38000", "123456", "0.5"})


class InventedNumbersTests(SimpleTestCase):
    """The same rule the write_ad node uses: no number the seller didn't give."""

    def test_faithful_rewrites_pass(self):
        cases = [
            ("iPhone 13 (128GB, Blue)", "One-year-old iPhone 13 with 128GB storage. Battery health 89%. "
             "Comes with box and charger. Price ₹38,000, pickup in Pune."),
            ("Apple iPhone 13 – 128GB", "Price: Rs. 38000. Battery 89%."),
            ("iPhone 13 128 GB", "Used for 12 months."),
        ]
        for title, desc in cases:
            self.assertEqual(invented_numbers(listing(), title, desc), set(), title)

    def test_invented_specs_or_changed_price_are_caught(self):
        cases = [
            ("iPhone 13 256GB", "", {"256"}),                      # changed storage
            ("iPhone 13", "Price ₹35,000", {"35000"}),             # changed price
            ("iPhone 13", "6 months warranty left", {"6"}),        # invented warranty
            ("iPhone 13 Pro 128GB", "Battery 95%", {"95"}),        # changed battery
            ("iPhone 14 128GB", "", {"14"}),                       # changed model
        ]
        for title, desc, expected in cases:
            self.assertEqual(invented_numbers(listing(), title, desc), expected, title)

    def test_messy_hinglish_and_typos_inputs(self):
        samples = [
            dict(title="royl enfeild classic 350 2019", description="18000 km chali hai, single owner",
                 price=Decimal("120000"), brand="", age_months=None),
            dict(title="sofa set 3+1+1", description="3 saal purana grey colour", price=Decimal("15000"),
                 brand="", age_months=36),
            dict(title="ps5 disc", description="2 controller 3 games ke saath", price=Decimal("42000"),
                 brand="Sony", age_months=None),
            dict(title="samsng 1.5 ton ac", description="3 star inverter, 2 yr old", price=Decimal("22000"),
                 brand="Samsung", age_months=24),
        ]
        rewrites = [
            ("Royal Enfield Classic 350 (2019)", "Driven 18,000 km, single owner. ₹1,20,000."),
            ("3+1+1 Sofa Set", "Grey sofa set, 3 years old. ₹15,000."),
            ("Sony PS5 Disc Edition", "Includes 2 controllers and 3 games. ₹42,000."),
            ("Samsung 1.5 Ton Split AC", "3-star inverter AC, 2 years old. ₹22,000."),
        ]
        for data, (title, desc) in zip(samples, rewrites):
            self.assertEqual(invented_numbers(listing(**data), title, desc), set(), title)
        self.assertEqual(invented_numbers(listing(**samples[0]), "Royal Enfield Classic 350 (2020)", ""), {"2020"})


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class AiAdTextApiTests(DraftBase):
    def ai_text_draft(self, ai_title, ai_description):
        draft_id = self.new_draft()
        self.complete(draft_id)  # title "iPhone 13", price 38000, Pune, good
        Listing.objects.filter(pk=draft_id).update(ai_title=ai_title, ai_description=ai_description)
        return draft_id

    def test_seller_cannot_write_ai_fields_directly(self):
        draft_id = self.new_draft()
        self.client.patch(f"/api/listings/drafts/{draft_id}/", {"ai_title": "hack", "ai_description": "x"},
                          format="json")
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.ai_title, d.ai_description), ("", ""))

    def test_text_source_not_patchable_by_client(self):
        draft_id = self.ai_text_draft("AI title", "AI text")
        self.client.patch(f"/api/listings/drafts/{draft_id}/", {"text_source": "ai"}, format="json")
        self.assertEqual(Listing.objects.get(pk=draft_id).text_source, "original")

    @mock.patch("src.listings.drafts.requests.post")
    def test_ai_cannot_choose_ai_text_that_does_not_exist(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {"text_source": "ai"}})
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "use_ai_text"})
        self.assertEqual(Listing.objects.get(pk=draft_id).text_source, "original")

    @mock.patch("src.listings.drafts.requests.post")
    def test_step_proxy_stores_ai_text_from_write_ad(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {
            "ai_title": "iPhone 13 (128GB) in good condition",
            "ai_description": "Well kept iPhone 13. Price ₹38,000.", "text_source": "ai"}})
        draft_id = self.new_draft(title="iPhone 13")
        self.step(draft_id=draft_id, event={"type": "use_ai_text"})
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual(d.ai_title, "iPhone 13 (128GB) in good condition")
        self.assertEqual(d.text_source, "ai")
        self.assertEqual(d.title, "iPhone 13")  # the original stays until publish

    @mock.patch("src.listings.drafts.requests.post")
    def test_ai_title_over_70_chars_is_rejected(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {"ai_title": "x" * 71}})
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "rewrite"})
        self.assertEqual(Listing.objects.get(pk=draft_id).ai_title, "")

    def step(self, **body):
        return self.client.post("/api/seller/step", body, format="json")

    def test_publish_with_ai_text_keeps_original(self):
        draft_id = self.ai_text_draft("iPhone 13 – good condition", "Clean iPhone 13. ₹38,000, Pune.")
        Listing.objects.filter(pk=draft_id).update(text_source="ai")
        r = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
        self.assertEqual(r.status_code, 200, r.data)
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.title, d.description), ("iPhone 13 – good condition", "Clean iPhone 13. ₹38,000, Pune."))
        self.assertEqual(d.original_title, "iPhone 13")
        self.assertEqual(r.data["title"], "iPhone 13 – good condition")

    def test_publish_falls_back_when_ai_text_invents_numbers(self):
        draft_id = self.ai_text_draft("iPhone 13 256GB", "Comes with 6 months warranty")
        Listing.objects.filter(pk=draft_id).update(text_source="ai")
        r = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
        self.assertEqual(r.status_code, 200)
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual(d.title, "iPhone 13")
        self.assertEqual(d.text_source, "original")

    def test_keep_original_and_edited_publish_seller_text(self):
        for source, patch in [("original", {}), ("edited", {"title": "iPhone 13, mint"})]:
            draft_id = self.ai_text_draft("AI title", "AI text")
            Listing.objects.filter(pk=draft_id).update(text_source=source, **patch)
            self.assertEqual(self.client.post(f"/api/listings/drafts/{draft_id}/publish/").status_code, 200)
            d = Listing.objects.get(pk=draft_id)
            self.assertEqual(d.title, patch.get("title", "iPhone 13"), source)
            self.assertEqual(d.text_source, source)


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class PreviewEventTests(DraftBase):
    """Preview buttons arrive as /api/seller/step events (Architect's graph, Frontend #129)."""

    def step(self, **body):
        return self.client.post("/api/seller/step", body, format="json")

    @mock.patch("src.listings.drafts.requests.post")
    def test_edit_event_stores_scrubbed_text_and_marks_edited(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {}})
        draft_id = self.new_draft(title="iPhone 13")
        self.step(draft_id=draft_id, event={"type": "edit", "field": "description",
                                             "text": "Mint condition, call 98765 43210 or +91-91234-56789"})
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual(d.description, "Mint condition, call [number hidden] or [number hidden]")
        self.assertEqual(d.text_source, "edited")
        sent = post.call_args[1]["json"]["event"]
        self.assertNotIn("98765", str(sent))
        self.assertNotIn("91234", str(sent))

    @mock.patch("src.listings.drafts.requests.post")
    def test_phone_scrubbed_from_any_answer_text_but_specs_kept(self, post):
        post.return_value = ai_reply()
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "answer", "text": "128GB, ₹38000, my no 09876543210"})
        self.assertEqual(post.call_args[1]["json"]["event"]["text"], "128GB, ₹38000, my no [number hidden]")

    @mock.patch("src.listings.drafts.requests.post")
    def test_ad_text_block_is_stored(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {}}, ad_text={
            "ai_title": "iPhone 13, 128GB", "ai_description": "Clean phone.", "text_source": "ai",
            "publish_title": "iPhone 13, 128GB", "publish_description": "Clean phone."})
        draft_id = self.new_draft(title="iPhone 13")
        r = self.step(draft_id=draft_id, event={"type": "use_ai_text"})
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.ai_title, d.text_source, d.title), ("iPhone 13, 128GB", "ai", "iPhone 13"))
        self.assertEqual(r.data["ad_text"]["publish_title"], "iPhone 13, 128GB")

    def ai_draft(self):
        draft_id = self.new_draft()
        self.complete(draft_id)
        Listing.objects.filter(pk=draft_id).update(agent_state={"node": "preview"})
        return draft_id

    @mock.patch("src.listings.drafts.requests.post")
    def test_publish_uses_graph_publish_text(self, post):
        post.return_value = ai_reply({"node": "done"}, actions=["publish_draft"], ad_text={
            "publish_title": "iPhone 13 in good condition", "publish_description": "₹38,000 in Pune."})
        draft_id = self.ai_draft()
        self.assertEqual(self.client.post(f"/api/listings/drafts/{draft_id}/publish/").status_code, 200)
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.title, d.description), ("iPhone 13 in good condition", "₹38,000 in Pune."))
        self.assertEqual(d.original_title, "iPhone 13")

    @mock.patch("src.listings.drafts.requests.post")
    def test_publish_text_with_invented_number_falls_back(self, post):
        post.return_value = ai_reply({"node": "done"}, actions=["publish_draft"], ad_text={
            "publish_title": "iPhone 13 256GB", "publish_description": "1 year warranty"})
        draft_id = self.ai_draft()
        self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.title, d.text_source, d.status), ("iPhone 13", "original", "published"))


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class EditSurvivesStepTests(DraftBase):
    """Regression (Architect): the graph echoes the ORIGINAL title/description in state.fields."""

    def setup_edit(self, post):
        draft_id = self.new_draft()
        self.complete(draft_id)
        Listing.objects.filter(pk=draft_id).update(description="Blue phone", agent_state={"node": "preview"})
        self.original_fields = {"title": "iPhone 13", "description": "Blue phone", "price": 38000}
        self.edited = "Blue iPhone 13, barely used. ₹38000 in Pune."
        post.return_value = ai_reply({"node": "preview", "fields": {**self.original_fields, "text_source": "edited"}},
                                     ad_text={"text_source": "edited", "publish_title": "iPhone 13",
                                              "publish_description": self.edited})
        self.client.post("/api/seller/step", {"draft_id": draft_id, "event": {
            "type": "edit", "field": "description", "text": self.edited}}, format="json")
        return draft_id

    def publish_with(self, post, draft_id, ad_text):
        post.return_value = ai_reply({"node": "done"}, actions=["publish_draft"], ad_text=ad_text)
        self.assertEqual(self.client.post(f"/api/listings/drafts/{draft_id}/publish/").status_code, 200)
        return Listing.objects.get(pk=draft_id)

    @mock.patch("src.listings.drafts.requests.post")
    def test_edit_then_step_then_publish_keeps_edit(self, post):
        draft_id = self.setup_edit(post)
        post.return_value = ai_reply({"node": "preview", "fields": self.original_fields})  # echoes original
        self.client.post("/api/seller/step", {"draft_id": draft_id, "event": {"type": "answer", "text": "ok"}},
                         format="json")
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.description, d.text_source), (self.edited, "edited"))
        d = self.publish_with(post, draft_id, {"text_source": "edited", "publish_title": "iPhone 13",
                                               "publish_description": self.edited})
        self.assertEqual((d.description, d.status, d.original_description),
                         (self.edited, "published", "Blue phone"))

    @mock.patch("src.listings.drafts.requests.post")
    def test_edit_then_rewrite_publishes_new_ai_text(self, post):
        draft_id = self.setup_edit(post)
        new_ai = {"ai_title": "iPhone 13, well kept", "ai_description": "Blue iPhone 13. ₹38,000, Pune."}
        post.return_value = ai_reply({"node": "preview", "fields": {**self.original_fields, **new_ai,
                                                                     "text_source": "ai"}},
                                     ad_text={**new_ai, "text_source": "ai", "publish_title": new_ai["ai_title"],
                                              "publish_description": new_ai["ai_description"]})
        self.client.post("/api/seller/step", {"draft_id": draft_id, "event": {"type": "rewrite"}}, format="json")
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.text_source, d.ai_title), ("ai", "iPhone 13, well kept"))
        self.assertEqual(d.description, self.edited)  # the edit stays in the column, not overwritten
        d = self.publish_with(post, draft_id, {"text_source": "ai", "publish_title": new_ai["ai_title"],
                                               "publish_description": new_ai["ai_description"]})
        self.assertEqual((d.title, d.description), (new_ai["ai_title"], new_ai["ai_description"]))
        self.assertEqual(d.original_description, "Blue phone")  # first wording kept
