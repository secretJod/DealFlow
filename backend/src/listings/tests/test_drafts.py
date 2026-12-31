"""AI Seller Assistant drafts, publish, research attempts, step proxy, search usage (#108)."""
import io
import os
import shutil
import tempfile
import threading
from decimal import Decimal
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from src.listings.models import Listing, SearchUsage

TMP_MEDIA = tempfile.mkdtemp()
STORAGE = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
           "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


def png():
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "blue").save(buf, format="PNG")
    return SimpleUploadedFile("p.png", buf.getvalue(), content_type="image/png")


def ai_reply(state=None, **extra):
    resp = mock.Mock(status_code=200)
    resp.raise_for_status = mock.Mock()
    resp.json.return_value = {"state": state or {"node": "collect_details", "fields": {}}, "reply": "ok", **extra}
    return resp


@override_settings(MEDIA_ROOT=TMP_MEDIA, STORAGES=STORAGE, EMBEDDINGS_ON_SAVE=False)
class DraftBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user("alice", password="x")
        self.bob = User.objects.create_user("bob", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.alice)
        self.bob_client = APIClient()
        self.bob_client.force_authenticate(self.bob)

    def new_draft(self, **data):
        resp = self.client.post("/api/listings/drafts/", data, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data["id"]

    def complete(self, draft_id):
        resp = self.client.patch(f"/api/listings/drafts/{draft_id}/", {
            "title": "iPhone 13", "category": "Mobiles", "condition": "good", "price": "38000",
            "location": "Pune", "phone": "98765 43210", "contact_consent": "true", "image": png(),
        }, format="multipart")
        self.assertEqual(resp.status_code, 200, resp.data)


class DraftCrudTests(DraftBase):
    def test_empty_draft_then_field_by_field(self):
        draft_id = self.new_draft()
        d = self.client.get(f"/api/listings/drafts/{draft_id}/").data
        self.assertEqual(d["status"], "draft")
        self.assertIn("title", d["missing_for_publish"])
        r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"title": "Bike"}, format="json")
        self.assertEqual(r.data["title"], "Bike")
        r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"phone": "+91 98765 43210"}, format="json")
        self.assertEqual(r.data["phone"], "+919876543210")  # owner sees own number

    def test_field_validation(self):
        draft_id = self.new_draft()
        for field, bad in [("price", "0"), ("price", "-5"), ("phone", "12345"), ("whatsapp", "+14155550100"),
                           ("condition", "mint"), ("price_source", "guess")]:
            r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {field: bad}, format="json")
            self.assertEqual(r.status_code, 400, (field, bad))
            self.assertIn(field, r.data)

    def test_image_goes_through_upload_validator(self):
        draft_id = self.new_draft()
        bad = SimpleUploadedFile("x.jpg", b"<html>nope</html>", content_type="image/jpeg")
        r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"image": bad}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertIn("image", r.data)

    def test_drafts_not_public(self):
        draft_id = self.new_draft(title="Secret")
        anon = APIClient()
        self.assertEqual(anon.get("/api/listings/").data, [])
        self.assertEqual(anon.get(f"/api/listings/{draft_id}/").status_code, 404)
        self.assertEqual(anon.get("/api/listings/drafts/").status_code, 401)

    def test_other_user_cannot_see_edit_delete_or_publish(self):
        draft_id = self.new_draft(title="Alice's")
        self.complete(draft_id)
        self.assertEqual(self.bob_client.get("/api/listings/drafts/").data, [])
        url = f"/api/listings/drafts/{draft_id}/"
        self.assertEqual(self.bob_client.get(url).status_code, 404)
        self.assertEqual(self.bob_client.patch(url, {"title": "x"}, format="json").status_code, 404)
        self.assertEqual(self.bob_client.delete(url).status_code, 404)
        self.assertEqual(self.bob_client.post(url + "publish/").status_code, 404)
        self.assertEqual(self.bob_client.post(url + "research-attempts/").status_code, 404)
        self.assertEqual(Listing.objects.get(pk=draft_id).status, "draft")

    def test_direct_listing_create_still_requires_fields(self):
        r = self.client.post("/api/listings/", {"title": "x"}, format="json")
        self.assertEqual(r.status_code, 400)
        for field in ("description", "price", "category", "location"):
            self.assertIn(field, r.data)


class PublishTests(DraftBase):
    def test_every_condition_chip_can_publish_through_the_real_api(self):
        chip_values = (
            ("New", "new"),
            ("Like new", "like_new"),
            ("Good", "good"),
            ("Fair", "fair"),
            ("For parts", "poor"),
        )

        for label, expected_value in chip_values:
            with self.subTest(condition=label):
                draft_id = self.new_draft()
                self.complete(draft_id)

                update = self.client.patch(
                    f"/api/listings/drafts/{draft_id}/",
                    {"condition": label},
                    format="json",
                )
                self.assertEqual(update.status_code, 200, update.data)

                published = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
                self.assertEqual(published.status_code, 200, published.data)
                self.assertEqual(published.data["condition"], expected_value)

    def test_incomplete_draft_cannot_publish(self):
        draft_id = self.new_draft(title="Bike")
        r = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["error"]["code"], "incomplete")
        self.assertIn("price", r.data["error"]["missing"])
        self.assertIn("image", r.data["error"]["missing"])

    def test_owner_publishes_explicitly(self):
        draft_id = self.new_draft()
        self.complete(draft_id)
        r = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "published")
        self.assertNotIn("phone", r.data)
        self.assertEqual(APIClient().get(f"/api/listings/{draft_id}/").status_code, 200)
        # no longer a draft
        self.assertEqual(self.client.post(f"/api/listings/drafts/{draft_id}/publish/").status_code, 404)

    def test_publishing_is_never_automatic(self):
        draft_id = self.new_draft()
        self.complete(draft_id)
        self.assertEqual(Listing.objects.get(pk=draft_id).status, "draft")


class ResearchAttemptTests(DraftBase):
    def test_max_three_then_429(self):
        draft_id = self.new_draft()
        url = f"/api/listings/drafts/{draft_id}/research-attempts/"
        got = [self.client.post(url) for _ in range(4)]
        self.assertEqual([r.status_code for r in got], [200, 200, 200, 429])
        self.assertEqual(got[2].data, {"research_attempts": 3, "remaining": 0, "max": 3})
        self.assertEqual(got[3].data["error"]["code"], "research_exhausted")
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 3)

    def test_counter_not_writable_by_patch(self):
        draft_id = self.new_draft()
        self.client.patch(f"/api/listings/drafts/{draft_id}/", {"research_attempts": 0}, format="json")
        for _ in range(3):
            self.client.post(f"/api/listings/drafts/{draft_id}/research-attempts/")
        self.client.patch(f"/api/listings/drafts/{draft_id}/", {"research_attempts": 0}, format="json")
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 3)


@override_settings(MEDIA_ROOT=TMP_MEDIA, STORAGES=STORAGE, EMBEDDINGS_ON_SAVE=False)
class ResearchAttemptConcurrencyTests(TransactionTestCase):
    def test_parallel_requests_never_exceed_three(self):
        alice = User.objects.create_user("alice", password="x")
        draft = Listing.objects.create(owner=alice, status="draft")
        codes = []

        def hit():
            c = APIClient()
            c.force_authenticate(alice)
            codes.append(c.post(f"/api/listings/drafts/{draft.pk}/research-attempts/").status_code)
            connection.close()

        threads = [threading.Thread(target=hit) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(codes.count(200), 3)
        self.assertEqual(codes.count(429), 5)
        draft.refresh_from_db()
        self.assertEqual(draft.research_attempts, 3)


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class SellerStepTests(DraftBase):
    def step(self, client=None, **body):
        return (client or self.client).post("/api/seller/step", body, format="json")

    @mock.patch("src.listings.drafts.requests.post")
    def test_first_call_creates_draft_and_saves_state(self, post):
        post.return_value = ai_reply({"node": "collect_details", "path": "help", "fields": {}},
                                     actions=["ask_field"], ui={"type": "question"}, usage={"tokens": 5})
        r = self.step(event={"type": "choose", "path": "help"})
        self.assertEqual(r.status_code, 200, r.data)
        draft = Listing.objects.get(pk=r.data["draft_id"])
        self.assertEqual((draft.status, draft.owner), ("draft", self.alice))
        self.assertEqual(draft.agent_state["path"], "help")
        self.assertEqual((r.data["actions"], r.data["ui"], r.data["usage"]),
                         (["ask_field"], {"type": "question"}, {"tokens": 5}))
        url, kwargs = post.call_args[0][0], post.call_args[1]
        self.assertEqual(url, "http://ai:5001/v2/seller/step")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer tok")
        self.assertIn("X-Request-ID", kwargs["headers"])
        self.assertEqual(kwargs["json"]["event"], {"type": "choose", "path": "help"})
        self.assertEqual(kwargs["json"]["draft_id"], draft.pk)
        self.assertEqual(kwargs["json"]["thread_id"], f"seller:{draft.pk}")
        self.assertEqual(kwargs["json"]["state"]["fields"],
                         {"has_phone": False, "has_whatsapp": False, "has_photo": False})

    @mock.patch("src.listings.drafts.requests.post")
    def test_saved_state_is_sent_back_next_turn(self, post):
        post.return_value = ai_reply({"node": "collect_details", "path": "self", "fields": {"title": "Bike"}})
        draft_id = self.step(event={"type": "choose", "path": "self"}).data["draft_id"]
        self.step(draft_id=draft_id, event={"type": "answer", "text": "Pune"})
        self.assertEqual(post.call_args[1]["json"]["state"]["fields"]["title"], "Bike")

    @mock.patch("src.listings.drafts.requests.post")
    def test_numbers_never_sent_to_ai_or_stored_in_state(self, post):
        draft_id = self.new_draft(phone="9876543210", whatsapp="9123456789")
        post.return_value = ai_reply({"node": "x", "phone": "+91999", "fields": {"title": "Bike",
                                                                                  "whatsapp": "+91888"}})
        self.step(draft_id=draft_id, event={"type": "answer", "text": "bike", "phone": "9876543210"})
        self.step(draft_id=draft_id, event={"type": "contact_saved", "phone": True, "whatsapp": False})
        first, second = [c[1]["json"] for c in post.call_args_list]
        self.assertNotIn("9876543210", str(first) + str(second))
        self.assertNotIn("9123456789", str(first) + str(second))
        self.assertEqual(second["event"], {"type": "contact_saved", "phone": True, "whatsapp": False})
        self.assertTrue(second["state"]["fields"]["has_phone"])
        draft = Listing.objects.get(pk=draft_id)
        self.assertNotIn("+91", str(draft.agent_state))
        self.assertEqual(draft.title, "Bike")  # AI-collected field copied to the column
        self.assertEqual(draft.phone, "+919876543210")  # untouched by the AI

    @mock.patch("src.listings.drafts.requests.post")
    def test_state_fields_copied_to_columns_for_publish(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {
            "title": "iPhone 13", "category": "Mobiles", "condition": "good", "price": 38000,
            "price_source": "ai_suggested", "location": "Pune", "description": "Blue"}})
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "approve"})
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual((d.title, d.category, d.condition, d.price, d.price_source, d.location, d.description),
                         ("iPhone 13", "Mobiles", "good", Decimal("38000"), "ai_suggested", "Pune", "Blue"))

    @mock.patch("src.listings.drafts.requests.post")
    def test_ai_cannot_publish_or_set_private_fields(self, post):
        draft_id = self.new_draft()
        post.return_value = ai_reply({"node": "preview", "fields": {
            "status": "published", "contact_consent": True, "price": "-1", "condition": "good"}})
        self.step(draft_id=draft_id, event={"type": "answer", "text": "x"})
        draft = Listing.objects.get(pk=draft_id)
        self.assertEqual(draft.status, "draft")
        self.assertFalse(draft.contact_consent)
        self.assertIsNone(draft.price)  # invalid value dropped
        self.assertEqual(draft.condition, "good")  # valid value kept

    @mock.patch("src.listings.drafts.requests.post")
    def test_other_users_draft_is_404(self, post):
        draft_id = self.new_draft()
        r = self.step(self.bob_client, draft_id=draft_id, event={"type": "answer", "text": "x"})
        self.assertEqual(r.status_code, 404)
        post.assert_not_called()

    def test_requires_auth_and_event(self):
        self.assertEqual(APIClient().post("/api/seller/step", {"event": {"type": "x"}}, format="json").status_code, 401)
        self.assertEqual(self.step(event="nope").status_code, 400)

    @mock.patch("src.listings.drafts.requests.post")
    def test_reserve_action_runs_research_then_exhausts(self, post):
        def reply(*args, **kwargs):
            event = kwargs["json"]["event"]
            if event["type"] == "reject":
                return ai_reply({"node": "research", "fields": {}}, actions=["reserve_research_attempt"])
            return ai_reply({"node": "decide", "fields": {}}, ui={"seen": event["type"]})
        post.side_effect = reply
        draft_id = self.new_draft()
        seen = [self.step(draft_id=draft_id, event={"type": "reject", "choice": "retry"}).data["ui"]["seen"]
                for _ in range(4)]
        self.assertEqual(seen, ["run_research"] * 3 + ["research_exhausted"])
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 3)

    @mock.patch("src.listings.drafts.requests.post")
    def test_research_event_takes_attempt_then_exhausted(self, post):
        post.return_value = ai_reply()
        draft_id = self.new_draft()
        for _ in range(4):
            self.step(draft_id=draft_id, event={"type": "research"})
        events = [c[1]["json"]["event"]["type"] for c in post.call_args_list]
        self.assertEqual(events, ["research"] * 3 + ["research_exhausted"])
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 3)

    @mock.patch("src.listings.drafts.requests.post")
    def test_ai_event_research_takes_attempt_and_calls_again(self, post):
        post.side_effect = [ai_reply({"node": "research", "fields": {}}, event={"type": "research"}),
                            ai_reply({"node": "decide", "fields": {}}, proposal={"suggested": 38000})]
        draft_id = self.new_draft()
        r = self.step(draft_id=draft_id, event={"type": "answer", "text": "iPhone 13"})
        self.assertEqual(post.call_args[1]["json"]["event"], {"type": "research"})
        self.assertEqual(r.data["proposal"], {"suggested": 38000})
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 1)

    @mock.patch("src.listings.drafts.requests.post")
    def test_retry_never_consumes_attempt_by_itself(self, post):
        post.return_value = ai_reply()
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "reject", "choice": "retry"})
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 0)

    @mock.patch("src.listings.drafts.requests.post")
    def test_timeout_is_friendly_and_refunds_attempt(self, post):
        post.side_effect = [ai_reply({"node": "research"}, actions=["reserve_research_attempt"]),
                            requests.Timeout()]
        draft_id = self.new_draft()
        r = self.step(draft_id=draft_id, event={"type": "reject", "choice": "retry"})
        self.assertEqual(r.status_code, 504)
        self.assertEqual(r.data["error"]["code"], "ai_timeout")
        self.assertTrue(r.data["reply"])
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 0)

    @mock.patch("src.listings.drafts.requests.post", side_effect=requests.ConnectionError())
    def test_ai_down_is_503(self, _):
        r = self.step(event={"type": "choose", "path": "self"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.data["error"]["code"], "ai_unavailable")


@mock.patch.dict(os.environ, {"INTERNAL_API_TOKEN": "tok", "SEARCH_MONTHLY_LIMIT": "5"})
class SearchUsageTests(TestCase):
    def call(self, calls=1, token="tok"):
        c = APIClient()
        return c.post("/api/internal/search-usage/", {"calls": calls}, format="json",
                      HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_counts_and_denies_past_limit(self):
        self.assertEqual(self.call(2).data, {"allowed": True, "used": 2, "limit": 5})
        self.assertEqual(self.call(3).data, {"allowed": True, "used": 5, "limit": 5})
        self.assertEqual(self.call(1).data, {"allowed": False, "used": 5, "limit": 5})
        self.assertEqual(SearchUsage.objects.get().used, 5)

    def test_partial_overshoot_denied_without_counting(self):
        self.call(3)
        self.assertEqual(self.call(3).data["allowed"], False)
        self.assertEqual(self.call(2).data["allowed"], True)

    def test_token_required(self):
        self.assertEqual(self.call(token="wrong").status_code, 403)
        self.assertEqual(APIClient().post("/api/internal/search-usage/", {"calls": 1}, format="json").status_code, 403)
        with mock.patch.dict(os.environ, {"INTERNAL_API_TOKEN": ""}):
            self.assertEqual(self.call(token="").status_code, 403)  # fail closed

    def test_bad_calls(self):
        for bad in [0, 21, "2", True, None]:
            self.assertEqual(self.call(bad).status_code, 400, bad)


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class PublishGateTests(DraftBase):
    """AI-assisted drafts publish only when the LangGraph publish node agrees (ADR 0003)."""

    def ai_draft(self):
        draft_id = self.new_draft()
        self.complete(draft_id)
        Listing.objects.filter(pk=draft_id).update(agent_state={"node": "preview", "fields": {}})
        return draft_id

    def publish(self, draft_id):
        return self.client.post(f"/api/listings/drafts/{draft_id}/publish/")

    @mock.patch("src.listings.drafts.requests.post")
    def test_publishes_when_graph_returns_publish_draft(self, post):
        post.return_value = ai_reply({"node": "done", "fields": {}}, actions=["publish_draft"])
        draft_id = self.ai_draft()
        r = self.publish(draft_id)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(post.call_args[1]["json"]["event"], {"type": "publish"})
        self.assertEqual(post.call_args[1]["json"]["thread_id"], f"seller:{draft_id}")
        self.assertEqual(Listing.objects.get(pk=draft_id).status, "published")

    @mock.patch("src.listings.drafts.requests.post")
    def test_not_published_without_publish_draft(self, post):
        post.return_value = ai_reply({"node": "preview", "fields": {}}, reply="Add a photo first", actions=["ask_field"])
        draft_id = self.ai_draft()
        r = self.publish(draft_id)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["error"]["code"], "not_ready")
        self.assertEqual(r.data["reply"], "Add a photo first")
        self.assertEqual(Listing.objects.get(pk=draft_id).status, "draft")

    @mock.patch("src.listings.drafts.requests.post", side_effect=requests.ConnectionError())
    def test_ai_down_blocks_ai_draft_publish_retryably(self, _):
        draft_id = self.ai_draft()
        r = self.publish(draft_id)
        self.assertEqual(r.status_code, 503)
        self.assertTrue(r.data["error"]["retryable"])
        self.assertEqual(Listing.objects.get(pk=draft_id).status, "draft")

    @mock.patch("src.listings.drafts.requests.post")
    def test_manual_draft_publishes_without_ai(self, post):
        draft_id = self.new_draft()
        self.complete(draft_id)
        self.assertEqual(self.publish(draft_id).status_code, 200)
        post.assert_not_called()

    @mock.patch("src.listings.drafts.requests.post")
    def test_incomplete_ai_draft_never_calls_ai(self, post):
        draft_id = self.new_draft(title="x")
        Listing.objects.filter(pk=draft_id).update(agent_state={"node": "collect_details"})
        self.assertEqual(self.publish(draft_id).status_code, 400)
        post.assert_not_called()

    @mock.patch("src.listings.drafts.requests.post")
    def test_other_user_cannot_trigger_publish(self, post):
        draft_id = self.ai_draft()
        self.assertEqual(self.bob_client.post(f"/api/listings/drafts/{draft_id}/publish/").status_code, 404)
        post.assert_not_called()


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class SyncResearchAttemptsTests(DraftBase):
    """Demo fix: a retry that finds nothing new must not spend an attempt (Architect, #133)."""

    def step(self, **body):
        return self.client.post("/api/seller/step", body, format="json")

    @mock.patch("src.listings.drafts.requests.post")
    def test_retry_with_nothing_new_refunds_the_reserved_attempt(self, post):
        draft_id = self.new_draft()
        Listing.objects.filter(pk=draft_id).update(research_attempts=1)  # one earlier real research
        post.return_value = ai_reply({"node": "proposal", "fields": {}, "research_attempts": 1},
                                     reply="Nothing new found", actions=["sync_research_attempts"])
        r = self.step(draft_id=draft_id, event={"type": "research"})  # Django reserves attempt #2
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 1)  # refunded
        self.assertEqual(r.data["draft"]["research_attempts"], 1)

    @mock.patch("src.listings.drafts.requests.post")
    def test_sync_is_idempotent_and_cannot_raise_the_count(self, post):
        draft_id = self.new_draft()
        Listing.objects.filter(pk=draft_id).update(research_attempts=1)
        post.return_value = ai_reply({"node": "proposal", "fields": {}, "research_attempts": 3},
                                     actions=["sync_research_attempts"])
        self.step(draft_id=draft_id, event={"type": "answer", "text": "ok"})
        self.step(draft_id=draft_id, event={"type": "answer", "text": "ok"})
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 1)

    @mock.patch("src.listings.drafts.requests.post")
    def test_without_the_action_a_research_run_keeps_its_attempt(self, post):
        draft_id = self.new_draft()
        post.return_value = ai_reply({"node": "proposal", "fields": {}, "research_attempts": 0})
        self.step(draft_id=draft_id, event={"type": "research"})
        self.assertEqual(Listing.objects.get(pk=draft_id).research_attempts, 1)

    @mock.patch("src.listings.drafts.requests.post")
    def test_help_path_age_is_stored_variant_stays_in_agent_state(self, post):
        post.return_value = ai_reply({"node": "collect_details",
                                      "fields": {"age_months": 14, "variant": "128GB"}})
        draft_id = self.new_draft()
        self.step(draft_id=draft_id, event={"type": "answer", "text": "14 months, 128GB"})
        d = Listing.objects.get(pk=draft_id)
        self.assertEqual(d.age_months, 14)
        self.assertEqual(d.agent_state["fields"]["variant"], "128GB")


class ConditionLabelTests(DraftBase):
    """Client-found bug: the UI sent display labels ("Like new", "For parts") and publish failed."""

    UI_CHIPS = {"New": "new", "Like new": "like_new", "Good": "good", "Fair": "fair", "For parts": "poor"}

    def test_every_ui_chip_label_publishes(self):
        for label, stored in self.UI_CHIPS.items():
            draft_id = self.new_draft()
            self.complete(draft_id)
            r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"condition": label}, format="json")
            self.assertEqual(r.status_code, 200, (label, r.data))
            self.assertEqual(r.data["condition"], stored)
            pub = self.client.post(f"/api/listings/drafts/{draft_id}/publish/")
            self.assertEqual(pub.status_code, 200, (label, pub.data))
            self.assertEqual(Listing.objects.get(pk=draft_id).condition, stored)

    def test_values_and_case_variants_accepted(self):
        draft_id = self.new_draft()
        for sent, stored in [("like_new", "like_new"), ("LIKE NEW", "like_new"), ("like-new", "like_new"),
                             (" Good ", "good"), ("POOR", "poor"), ("for_parts", "poor")]:
            r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"condition": sent}, format="json")
            self.assertEqual((r.status_code, r.data.get("condition")), (200, stored), sent)

    def test_unknown_condition_gets_a_clear_field_error(self):
        draft_id = self.new_draft()
        r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"condition": "mint-ish"}, format="json")
        self.assertEqual(r.status_code, 400)
        msg = str(r.data["condition"][0])
        self.assertIn("not a valid condition", msg)
        self.assertIn("like_new", msg)

    def test_blank_condition_still_allowed_on_a_draft(self):
        draft_id = self.new_draft()
        r = self.client.patch(f"/api/listings/drafts/{draft_id}/", {"condition": ""}, format="json")
        self.assertEqual(r.status_code, 200)

    @mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
    @mock.patch("src.listings.drafts.requests.post")
    def test_ai_sent_label_is_normalised(self, post):
        post.return_value = ai_reply({"node": "collect_details", "fields": {"condition": "Like new"}})
        draft_id = self.new_draft()
        self.client.post("/api/seller/step", {"draft_id": draft_id, "event": {"type": "answer", "text": "x"}},
                         format="json")
        self.assertEqual(Listing.objects.get(pk=draft_id).condition, "like_new")
