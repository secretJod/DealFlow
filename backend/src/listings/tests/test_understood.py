"""Help-path research agent: draft.understood + credit-weighted search budget (ADR 0003 §8)."""
import os
from unittest import mock

from rest_framework.test import APIClient

from src.listings.models import Listing, SearchUsage
from src.listings.tests.test_drafts import DraftBase, ai_reply
from django.test import TestCase

BIKE = {"category": "Vehicles", "brand": "Honda", "model": "Shine", "age_months": 24, "km": 18000,
        "condition": "good", "defects": ["cosmetic scratches"], "city": "Mumbai"}


@mock.patch.dict(os.environ, {"FLASK_AI_URL": "http://ai:5001", "INTERNAL_API_TOKEN": "tok"})
class UnderstoodTests(DraftBase):
    @mock.patch("src.listings.drafts.requests.post")
    def test_step_mirrors_understood_from_graph_state(self, post):
        post.return_value = ai_reply({"node": "clarify", "path": "help", "fields": {},
                                      "understood": {**BIKE, "confidence": {"model": 0.9}, "notes": "call 98765 43210"}})
        r = self.client.post("/api/seller/step", {"event": {"type": "message", "text": "my bike honda"}}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        u = Listing.objects.get(pk=r.data["draft_id"]).understood
        self.assertEqual(u["model"], "Shine")
        self.assertEqual(u["defects"], ["cosmetic scratches"])
        self.assertNotIn("confidence", u)                 # unknown/nested keys dropped, valid ones kept
        self.assertNotIn("98765", u["notes"])             # phone numbers scrubbed

    def test_seller_can_edit_understood_with_validation(self):
        d = self.new_draft()
        r = self.client.patch(f"/api/listings/drafts/{d}/", {"understood": {"model": "Unicorn", "km": 20000}},
                              format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["understood"], {"model": "Unicorn", "km": 20000})
        for bad in ({"price": 5}, {"km": -1}, {"model": True}, {"defects": [1]}, "Shine"):
            r = self.client.patch(f"/api/listings/drafts/{d}/", {"understood": bad}, format="json")
            self.assertEqual(r.status_code, 400, bad)

    def test_long_text_capped(self):
        d = self.new_draft()
        r = self.client.patch(f"/api/listings/drafts/{d}/", {"understood": {"notes": "x" * 500}}, format="json")
        self.assertEqual(len(r.data["understood"]["notes"]), 120)


@mock.patch.dict(os.environ, {"INTERNAL_API_TOKEN": "tok", "SEARCH_MONTHLY_LIMIT": "20"})
class CreditWeightedBudgetTests(TestCase):
    """The AI reserves Tavily CREDITS: advanced search = 2, /extract = 1 per 5 URLs."""

    def call(self, credits):
        return APIClient().post("/api/internal/search-usage/", {"calls": credits}, format="json",
                                HTTP_AUTHORIZATION="Bearer tok")

    def test_one_help_research_attempt_fits(self):
        four_advanced, one_extract = 4 * 2, 1
        self.assertTrue(self.call(four_advanced).data["allowed"])
        self.assertTrue(self.call(one_extract).data["allowed"])
        self.assertEqual(SearchUsage.objects.get().used, 9)

    def test_limit_counts_credits_not_calls(self):
        self.assertTrue(self.call(18).data["allowed"])
        self.assertFalse(self.call(4).data["allowed"])      # 2 more advanced searches would overshoot 20

    def test_tavily_max_monthly_alias(self):
        with mock.patch.dict(os.environ, {"SEARCH_MONTHLY_LIMIT": "", "TAVILY_MAX_MONTHLY": "3"}):
            self.assertEqual(self.call(2).data["limit"], 3)
