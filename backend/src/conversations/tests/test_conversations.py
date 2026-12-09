"""Issue #22: per-user conversation memory (models, services, list/resume APIs)."""
import threading
import uuid

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from src.conversations.models import Conversation, Message
from src.conversations.services import (
    HISTORY_TURNS, ConversationNotFound, get_or_create_conversation, history_for,
    hydrate_cards, record_turn,
)
from src.listings.models import Listing


class ServiceTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", password="pw")
        self.bob = User.objects.create_user("bob", password="pw")

    def test_new_conversation_when_no_id(self):
        c = get_or_create_conversation(self.alice)
        self.assertEqual(c.user, self.alice)
        self.assertIsInstance(c.id, uuid.UUID)

    def test_resume_own_conversation(self):
        c = get_or_create_conversation(self.alice)
        self.assertEqual(get_or_create_conversation(self.alice, str(c.id)), c)

    def test_other_users_or_bad_id_is_not_found(self):
        c = get_or_create_conversation(self.alice)
        for bad in (str(c.id), "not-a-uuid", str(uuid.uuid4())):
            with self.subTest(bad=bad), self.assertRaises(ConversationNotFound):
                get_or_create_conversation(self.bob, bad)

    def test_record_turn_persists_both_messages_and_sets_title(self):
        c = get_or_create_conversation(self.alice)
        long_msg = "I am looking for a lightweight road bike for commuting in Pune under fifteen thousand"
        record_turn(c, long_msg, "Here are two [listing:1]", intent="product_search",
                    cited_listing_ids=["1"], prompt_tokens=80, completion_tokens=20, summary="wants a bike")
        c.refresh_from_db()
        self.assertEqual(len(c.title), 60)
        self.assertTrue(c.title.endswith("…"))
        self.assertEqual(c.summary, "wants a bike")
        user_msg, bot_msg = c.messages.all()
        self.assertEqual((user_msg.role, user_msg.tokens), ("user", 80))
        self.assertEqual((bot_msg.role, bot_msg.intent, bot_msg.cited_listing_ids), ("assistant", "product_search", [1]))

    def test_title_is_kept_after_first_turn(self):
        c = get_or_create_conversation(self.alice)
        record_turn(c, "first question", "a")
        record_turn(c, "second question", "b")
        c.refresh_from_db()
        self.assertEqual(c.title, "first question")

    def test_history_is_last_n_oldest_first(self):
        c = get_or_create_conversation(self.alice)
        for i in range(8):
            record_turn(c, f"q{i}", f"a{i}")
        history = history_for(c)
        self.assertEqual(len(history), HISTORY_TURNS)
        self.assertEqual(history[0], {"role": "user", "content": "q3"})
        self.assertEqual(history[-1], {"role": "assistant", "content": "a7"})

    def test_hydrate_cards_drops_deleted_and_duplicate_ids(self):
        bike = Listing.objects.create(title="Bike", description="d", price=10, category="Sports",
                                      location="Pune", owner=self.alice)
        cards = hydrate_cards([bike.id, 999999, bike.id])
        self.assertEqual(cards, [{"id": bike.id, "title": "Bike", "price": "10.00", "image_url": None,
                                  "location": "Pune", "category": "Sports"}])


class ConversationAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", password="pw")
        self.bob = User.objects.create_user("bob", password="pw")
        self.client = APIClient()

    def login(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")

    def test_requires_auth(self):
        self.assertEqual(self.client.get("/api/conversations/").status_code, 401)
        c = get_or_create_conversation(self.alice)
        self.assertEqual(self.client.get(f"/api/conversations/{c.id}/messages/").status_code, 401)

    def test_list_is_own_newest_first_and_skips_empty(self):
        old = get_or_create_conversation(self.alice)
        record_turn(old, "old chat", "ok")
        new = get_or_create_conversation(self.alice)
        record_turn(new, "new chat", "a reply that is quite long " * 5)
        get_or_create_conversation(self.alice)  # empty: not listed
        record_turn(get_or_create_conversation(self.bob), "bob's secret", "x")

        self.login(self.alice)
        body = self.client.get("/api/conversations/").json()
        self.assertEqual([c["id"] for c in body], [str(new.id), str(old.id)])
        self.assertEqual(set(body[0]), {"id", "title", "updated_at", "last_message"})
        self.assertEqual(body[0]["title"], "new chat")
        self.assertLessEqual(len(body[0]["last_message"]), 80)
        self.assertNotIn("bob's secret", str(body))

    def test_messages_oldest_first_with_hydrated_listings(self):
        bike = Listing.objects.create(title="Bike", description="d", price=10, category="Sports",
                                      location="Pune", owner=self.bob)
        c = get_or_create_conversation(self.alice)
        record_turn(c, "bike?", f"yes [listing:{bike.id}]", cited_listing_ids=[bike.id])
        self.login(self.alice)
        body = self.client.get(f"/api/conversations/{c.id}/messages/").json()
        self.assertEqual([m["role"] for m in body], ["user", "assistant"])
        self.assertEqual(set(body[0]), {"id", "role", "content", "listings", "created_at"})
        self.assertEqual(body[0]["listings"], [])
        self.assertEqual(body[1]["listings"][0]["id"], bike.id)

        bike.delete()  # deleted listing disappears from the resumed chat
        body = self.client.get(f"/api/conversations/{c.id}/messages/").json()
        self.assertEqual(body[1]["listings"], [])

    def test_other_users_conversation_is_404(self):
        c = get_or_create_conversation(self.alice)
        record_turn(c, "private", "x")
        self.login(self.bob)
        for cid in (c.id, "not-a-uuid", uuid.uuid4()):
            with self.subTest(cid=cid):
                self.assertEqual(self.client.get(f"/api/conversations/{cid}/messages/").status_code, 404)

    def test_deleting_user_deletes_conversations(self):
        record_turn(get_or_create_conversation(self.alice), "q", "a")
        self.alice.delete()
        self.assertEqual(Conversation.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)


class ConcurrentUsersTests(TransactionTestCase):
    """DoD: two users chatting at the same time never see each other's history."""

    def test_concurrent_users_have_isolated_history(self):
        users = [User.objects.create_user(f"user{i}", password="pw") for i in range(2)]
        conversations = [get_or_create_conversation(u) for u in users]
        barrier = threading.Barrier(2)
        errors = []

        def chat(idx):
            try:
                barrier.wait()
                for turn in range(15):
                    record_turn(conversations[idx], f"user{idx}-q{turn}", f"user{idx}-a{turn}")
                    for item in history_for(conversations[idx]):
                        assert item["content"].startswith(f"user{idx}-"), item
            except Exception as exc:  # surfaced below
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=chat, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])

        # and through the API, from a fresh process-level view (persisted in Postgres)
        client = APIClient()
        for idx, user in enumerate(users):
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
            msgs = client.get(f"/api/conversations/{conversations[idx].id}/messages/").json()
            self.assertEqual(len(msgs), 30)
            self.assertTrue(all(m["content"].startswith(f"user{idx}-") for m in msgs))
            other = conversations[1 - idx].id
            self.assertEqual(client.get(f"/api/conversations/{other}/messages/").status_code, 404)
