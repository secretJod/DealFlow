"""Buyer deal agent (ADR 0006 §3): conversation sessions and saved listings."""
import uuid

from django.contrib.auth.models import User
from django.db import models

from src.listings.models import Listing


class BuyerSession(models.Model):
    """One buyer conversation. LangGraph thread = ``buyer:<id>``; ``state`` is a snapshot cache only."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="buyer_sessions")
    state = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def thread_id(self):
        return f"buyer:{self.pk}"


class SavedListing(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="saved_listings")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="saved_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "listing"], name="uniq_saved_listing")]
        ordering = ["-created_at"]
