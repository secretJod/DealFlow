"""One-off: delete the dummy users created by the old ``seed_listings`` command (#184).

    python manage.py purge_seed_data            # dry run: prints what would go
    python manage.py purge_seed_data --yes      # delete

Only users matching BOTH the old username prefix ``seed_`` AND the
``@seed.dealflow.invalid`` email are removed (their listings, images and
embeddings go with them through the cascade). Real accounts are never touched.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from src.listings.models import Listing

SEED_PREFIX = "seed_"
SEED_EMAIL_DOMAIN = "@seed.dealflow.invalid"


def seed_users():
    return get_user_model().objects.filter(
        username__startswith=SEED_PREFIX, email__endswith=SEED_EMAIL_DOMAIN
    )


class Command(BaseCommand):
    help = "Delete the dummy seed_* users and their listings (dry run unless --yes)."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="actually delete")

    def handle(self, *args, **opts):
        users = seed_users()
        n_users = users.count()
        n_listings = Listing.objects.filter(owner__in=users).count()
        if not opts["yes"]:
            self.stdout.write(f"dry run: would delete {n_users} seed users and {n_listings} listings (pass --yes)")
            return
        with transaction.atomic():
            users.delete()
        self.stdout.write(self.style.SUCCESS(f"deleted {n_users} seed users and {n_listings} listings"))
