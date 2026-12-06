import django.db.models.deletion
import pgvector.django
from django.db import migrations, models
from pgvector.django import VectorExtension


class Migration(migrations.Migration):

    dependencies = [
        ("listings", "0002_listing_image"),
    ]

    operations = [
        # CREATE EXTENSION IF NOT EXISTS vector (Neon and pgvector/pgvector images ship it).
        VectorExtension(),
        migrations.CreateModel(
            name="ListingEmbedding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("text", "Text (title + description + category + location)")], default="text", max_length=16)),
                ("model", models.CharField(help_text="Embedding model id, e.g. BAAI/bge-small-en-v1.5", max_length=100)),
                ("embedding", pgvector.django.VectorField(dimensions=384)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="embeddings", to="listings.listing")),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("listing", "kind"), name="uniq_listing_embedding_kind")],
                "indexes": [pgvector.django.HnswIndex(ef_construction=64, fields=["embedding"], m=16, name="listing_embedding_hnsw", opclasses=["vector_cosine_ops"])],
            },
        ),
    ]
