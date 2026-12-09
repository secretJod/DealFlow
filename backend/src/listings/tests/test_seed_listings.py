"""Issue #50: seed_listings management command."""
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from src.listings.management.commands.seed_listings import CITIES, generate
from src.listings.models import Listing


class GenerateTests(TestCase):
    def test_deterministic_for_same_seed(self):
        self.assertEqual(generate(50, seed=1), generate(50, seed=1))
        self.assertNotEqual(generate(50, seed=1), generate(50, seed=2))

    def test_default_dataset_is_varied_and_realistic(self):
        rows = generate()
        self.assertEqual(len(rows), 200)
        self.assertGreaterEqual(len({r["category"] for r in rows}), 8)
        self.assertGreaterEqual(len({r["location"] for r in rows}), 15)
        self.assertGreaterEqual(len({r["title"] for r in rows}), 100)
        for r in rows:
            self.assertIn(r["location"], CITIES)
            self.assertGreater(r["price"], 0)
            self.assertLess(r["price"], 10**8)  # fits DecimalField(max_digits=10, dp=2)
            self.assertLessEqual(len(r["title"]), 200)
            self.assertTrue(r["description"])

    def test_vehicles_cost_more_than_books(self):
        rows = generate()
        avg = lambda c: sum(r["price"] for r in rows if r["category"] == c) / sum(1 for r in rows if r["category"] == c)
        self.assertGreater(avg("Vehicles"), avg("Books"))


class SeedCommandTests(TestCase):
    def run_cmd(self, *args):
        out = StringIO()
        call_command("seed_listings", *args, stdout=out)
        return out.getvalue()

    def test_seeds_listings_and_is_idempotent(self):
        self.run_cmd("--count", "30")
        self.assertEqual(Listing.objects.count(), 30)
        out = self.run_cmd("--count", "30")
        self.assertIn("Already seeded", out)
        self.assertEqual(Listing.objects.count(), 30)

    def test_reset_only_touches_seed_data(self):
        real = User.objects.create_user(username="realuser", password="pw")
        Listing.objects.create(owner=real, title="Mine", description="d", price=1, category="c", location="l")
        self.run_cmd("--count", "20")
        self.run_cmd("--reset", "--count", "10")
        self.assertEqual(Listing.objects.count(), 11)
        self.assertTrue(Listing.objects.filter(title="Mine").exists())

    def test_seed_users_cannot_log_in(self):
        self.run_cmd("--count", "5")
        for u in User.objects.filter(username__startswith="seed_"):
            self.assertFalse(u.has_usable_password())
