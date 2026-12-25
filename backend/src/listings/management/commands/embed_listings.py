from django.core.management.base import BaseCommand

from src.listings.embeddings import embed_listings, model_id
from src.listings.models import Listing


class Command(BaseCommand):
    help = "Backfill/refresh listing text embeddings (only missing or stale ones unless --force)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Re-embed every listing.")
        parser.add_argument("--batch-size", type=int, default=64)

    def handle(self, *args, force=False, batch_size=64, **options):
        qs = Listing.objects.filter(status=Listing.Status.PUBLISHED).order_by("pk")
        total = qs.count()
        done = 0
        for start in range(0, total, batch_size):
            done += embed_listings(qs[start:start + batch_size], force=force)
        self.stdout.write(self.style.SUCCESS(
            f"Embedded {done} of {total} listings with {model_id()} ({total - done} already current)."
        ))
