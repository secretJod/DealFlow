from django.contrib.auth.models import User
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models

from .phones import validate_e164_india

class Listing(models.Model):
    title = models.CharField(max_length=200, blank=True, default='')  # drafts start empty (#108)
    description = models.TextField(blank=True, default='')
    image = models.ImageField(upload_to='listing_images/', blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)  # set before publish
    category = models.CharField(max_length=100, blank=True, default='')
    location = models.CharField(max_length=100, blank=True, default='')
    # This connects the ad to a user
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='listings')
    created_at = models.DateTimeField(auto_now_add=True)
    # Full-text search document (#18), maintained by Postgres itself.
    # Title/category weigh more than description/location.
    search_vector = models.GeneratedField(
        expression=(
            SearchVector("title", weight="A", config="english")
            + SearchVector("category", weight="B", config="english")
            + SearchVector("description", weight="C", config="english")
            + SearchVector("location", weight="D", config="english")
        ),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        indexes = [GinIndex(fields=["search_vector"], name="listing_search_vector_gin")]

    # --- Phase 2A seller fields (#118) ---
    class Condition(models.TextChoices):
        NEW = "new", "New"
        LIKE_NEW = "like_new", "Like new"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        POOR = "poor", "Poor"

    class PriceSource(models.TextChoices):
        SELF = "self", "Set by seller"
        AI_SUGGESTED = "ai_suggested", "AI suggested"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    condition = models.CharField(max_length=16, choices=Condition.choices, blank=True, default="")
    brand = models.CharField(max_length=100, blank=True, default="")
    age_months = models.PositiveIntegerField(null=True, blank=True)
    # Private: never serialized in listing responses; see GET /api/listings/<id>/contact/.
    phone = models.CharField(max_length=13, blank=True, default="", validators=[validate_e164_india])
    whatsapp = models.CharField(max_length=13, blank=True, default="", validators=[validate_e164_india])
    contact_consent = models.BooleanField(default=False)
    price_source = models.CharField(max_length=16, choices=PriceSource.choices, default=PriceSource.SELF)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    # AI Seller Assistant state (#108, ADR 0003). Never holds phone/WhatsApp numbers.
    agent_state = models.JSONField(default=dict, blank=True)
    research_attempts = models.PositiveSmallIntegerField(default=0)

    # AI-written ad (#145): the write_ad node's version, alongside the seller's own text.
    class TextSource(models.TextChoices):
        ORIGINAL = "original", "Seller's original text"
        AI = "ai", "AI-written text"
        EDITED = "edited", "Edited by the seller"

    ai_title = models.CharField(max_length=70, blank=True, default="")
    ai_description = models.TextField(blank=True, default="")
    text_source = models.CharField(max_length=16, choices=TextSource.choices, default=TextSource.ORIGINAL)
    # The seller's own wording, kept when the AI text is applied at publish.
    original_title = models.CharField(max_length=200, blank=True, default="")
    original_description = models.TextField(blank=True, default="")
    # "Here's what I understood" (help-path research agent): structured details the understand
    # node extracted from the seller's free text; the seller can correct them.
    understood = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.title

# --- Vector embeddings (issue #16, ADR 0001: pgvector on Postgres) ---
from pgvector.django import HnswIndex, VectorField  # noqa: E402

EMBEDDING_DIMENSIONS = 384  # BAAI/bge-small-en-v1.5


class ListingEmbedding(models.Model):
    """One embedding vector per (listing, kind). Kept next to the listing so
    vector search can use the same SQL query as price/category filters."""

    class Kind(models.TextChoices):
        TEXT = "text", "Text (title + description + category + location)"

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="embeddings")
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.TEXT)
    model = models.CharField(max_length=100, help_text="Embedding model id, e.g. BAAI/bge-small-en-v1.5")
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS)
    content_hash = models.CharField(max_length=64, blank=True, default="",
                                    help_text="sha256 of model + input text; re-embed when it changes")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "kind"], name="uniq_listing_embedding_kind"),
        ]
        indexes = [
            HnswIndex(
                name="listing_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]

    def __str__(self):
        return f"{self.kind} embedding for listing {self.listing_id} ({self.model})"


class SearchUsage(models.Model):
    """Paid web-search calls per calendar month (Tavily, #108/#106). One row per month."""

    month = models.CharField(max_length=7, unique=True, help_text="YYYY-MM (UTC)")
    used = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.month}: {self.used}"
