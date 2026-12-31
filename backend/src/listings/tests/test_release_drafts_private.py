"""release/1.0 integration: drafts (#132) never leak into search (#65), chat cards or profile (#69)."""
from unittest import mock

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from src.listings import search
from src.listings.models import Listing


class DraftsStayPrivateTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("seller", password="x")
        with mock.patch("src.listings.signals.enqueue_listing_embedding"):
            self.pub = Listing.objects.create(owner=self.user, title="Published bike", category="Bikes",
                                              price=1000, location="Pune")
            self.draft = Listing.objects.create(owner=self.user, title="Draft bike", category="Bikes",
                                                status=Listing.Status.DRAFT)

    def test_search_candidates_exclude_drafts(self):
        ids = set(search.filtered_listings(category="Bikes").values_list("pk", flat=True))
        self.assertEqual(ids, {self.pub.pk})

    def test_public_list_and_profile_exclude_drafts(self):
        titles = [x["title"] for x in self.client.get("/api/listings/").json()]
        self.assertNotIn("Draft bike", str(titles))
        self.client.force_authenticate(self.user)
        profile = str(self.client.get("/api/profile/").json())
        self.assertIn("Published bike", profile)
        self.assertNotIn("Draft bike", profile)

    def test_chat_cards_drop_cited_drafts(self):
        from src.conversations.services import hydrate_cards
        cards = hydrate_cards([self.draft.pk, self.pub.pk])
        self.assertEqual([c["id"] for c in cards], [self.pub.pk])

    def test_draft_save_does_not_embed_but_publish_does(self):
        with mock.patch("src.listings.signals.enqueue_listing_embedding") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):  # callbacks run on exit
                self.draft.title = "Draft bike v2"
                self.draft.save()
            enqueue.assert_not_called()
            with self.captureOnCommitCallbacks(execute=True):
                self.draft.status = Listing.Status.PUBLISHED
                self.draft.save()
            enqueue.assert_called_once_with(self.draft.pk)
