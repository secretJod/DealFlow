"""#184: dummy seed data is gone from the repo and can be purged from old databases."""
import io
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from src.listings.models import Listing

BACKEND = Path(__file__).resolve().parents[3]


class PurgeSeedDataTests(TestCase):
    def setUp(self):
        self.seed = User.objects.create_user("seed_asha", "asha@seed.dealflow.invalid")
        self.real = User.objects.create_user("real", "real@example.com")
        # a real user whose name happens to start with seed_ must survive
        self.lookalike = User.objects.create_user("seed_lover", "me@example.com")
        for u in (self.seed, self.real, self.lookalike):
            Listing.objects.create(owner=u, title="x", price=100, status="published")

    def run_cmd(self, *args):
        out = io.StringIO()
        call_command("purge_seed_data", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_deletes_nothing(self):
        self.assertIn("would delete 1 seed users and 1 listings", self.run_cmd())
        self.assertEqual(Listing.objects.count(), 3)

    def test_yes_deletes_only_seed_users(self):
        self.run_cmd("--yes")
        self.assertFalse(User.objects.filter(pk=self.seed.pk).exists())
        self.assertEqual(set(Listing.objects.values_list("owner__username", flat=True)), {"real", "seed_lover"})

    def test_no_seed_files_or_command_left(self):
        self.assertFalse((BACKEND / "full_backup.json").exists())
        self.assertFalse((BACKEND / "listings_backup.json").exists())
        self.assertFalse((BACKEND / "src/listings/management/commands/seed_listings.py").exists())
