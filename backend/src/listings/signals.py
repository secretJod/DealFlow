from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .embeddings import enqueue_listing_embedding
from .models import Listing


@receiver(post_save, sender=Listing, dispatch_uid="listing_embed_on_save")
def embed_listing_on_save(sender, instance, raw=False, **kwargs):
    if raw:  # loaddata fixtures: use `manage.py embed_listings` instead
        return
    if instance.status != Listing.Status.PUBLISHED:  # drafts are embedded when published
        return
    listing_id = instance.pk
    transaction.on_commit(lambda: enqueue_listing_embedding(listing_id))
