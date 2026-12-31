"""Listing image upload validation (#80), run before anything reaches Cloudinary.

The type is checked from the file's bytes (Pillow), not from its name or the
client's Content-Type, both of which an attacker controls.
"""
import os

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
MAX_PIXELS = 40_000_000  # decompression-bomb guard (e.g. 8000 x 5000)


def max_upload_bytes():
    try:
        mb = float(os.getenv("MAX_UPLOAD_MB", "5"))
    except ValueError:
        mb = 5.0
    return int((mb if mb > 0 else 5.0) * 1024 * 1024)


def validate_listing_image(upload):
    if upload is None:
        return upload
    limit = max_upload_bytes()
    if upload.size > limit:
        raise serializers.ValidationError(f"Image is too large (max {limit // (1024 * 1024)} MB).")
    try:
        upload.seek(0)
        with Image.open(upload) as img:
            fmt = img.format
            width, height = img.size
            img.verify()  # detects truncated / corrupt files
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise serializers.ValidationError("Upload a valid image (JPEG, PNG, WebP or GIF).")
    finally:
        upload.seek(0)
    if fmt not in ALLOWED_FORMATS:
        raise serializers.ValidationError("Upload a valid image (JPEG, PNG, WebP or GIF).")
    if width * height > MAX_PIXELS:
        raise serializers.ValidationError("Image dimensions are too large.")
    return upload
