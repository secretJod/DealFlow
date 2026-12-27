"""Public market-price knowledge base (ADR 0005 §2).

Separate from Listing: never shown by marketplace search/feed/detail and never
rendered as an ad. No PII: no seller name, phone, email, photo, address or
owner id. Rows are written only through ``clean.clean_market_row``.
"""
from django.db import models
from pgvector.django import HnswIndex, VectorField

from src.listings.models import EMBEDDING_DIMENSIONS


class MarketPrice(models.Model):
    class PriceType(models.TextChoices):
        USED_ASKING = "used_asking"
        NEW = "new"

    class Origin(models.TextChoices):
        BACKFILL = "backfill"
        LIVE = "live"
        LISTING = "listing"

    category = models.CharField(max_length=40)
    brand = models.CharField(max_length=80)
    model = models.CharField(max_length=80)
    variant = models.CharField(max_length=80, blank=True, default="")
    display = models.CharField(max_length=160, blank=True, default="")
    year = models.SmallIntegerField(null=True, blank=True)
    age_months = models.SmallIntegerField(null=True, blank=True)
    condition = models.CharField(max_length=10, null=True, blank=True)
    km = models.IntegerField(null=True, blank=True)
    specs = models.JSONField(default=dict, blank=True)
    city = models.CharField(max_length=60, null=True, blank=True)
    state = models.CharField(max_length=60, null=True, blank=True)
    price = models.IntegerField()
    price_type = models.CharField(max_length=12, choices=PriceType.choices)
    source_name = models.CharField(max_length=40)
    source_url = models.CharField(max_length=500, unique=True)
    title = models.CharField(max_length=160, blank=True, default="")
    observed_at = models.DateTimeField(db_index=True)
    origin = models.CharField(max_length=12, choices=Origin.choices)
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)

    class Meta:
        db_table = "market_price"
        indexes = [
            models.Index(fields=["category", "brand", "model"], name="market_price_cbm"),
            HnswIndex(name="market_price_hnsw", fields=["embedding"], m=16,
                      ef_construction=64, opclasses=["vector_cosine_ops"]),
        ]

    def __str__(self):
        return f"{self.display or self.model} ₹{self.price} ({self.source_name})"
