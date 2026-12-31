"""Listing image upload validation (#80)."""
import io
import os
import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from src.listings.models import Listing

TMP_MEDIA = tempfile.mkdtemp()


def image_bytes(fmt="PNG", size=(20, 20)):
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, format=fmt)
    return buf.getvalue()


@override_settings(MEDIA_ROOT=TMP_MEDIA, EMBEDDINGS_ON_SAVE=False,
                   STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class UploadValidationTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_user("seller", password="x"))

    def post(self, upload):
        data = {"title": "Lamp", "description": "Desk lamp", "price": "500",
                "category": "Home", "location": "Pune", "image": upload}
        return self.client.post("/api/listings/", data, format="multipart")

    def test_valid_formats_accepted(self):
        for fmt, ext in [("PNG", "png"), ("JPEG", "jpg"), ("WEBP", "webp"), ("GIF", "gif")]:
            resp = self.post(SimpleUploadedFile(f"a.{ext}", image_bytes(fmt), content_type=f"image/{ext}"))
            self.assertEqual(resp.status_code, 201, (fmt, resp.data))

    def test_listing_without_image_still_ok(self):
        data = {"title": "Lamp", "description": "d", "price": "5", "category": "c", "location": "l"}
        self.assertEqual(self.client.post("/api/listings/", data, format="multipart").status_code, 201)

    def test_non_image_with_image_name_rejected(self):
        for name, body in [("evil.jpg", b"<html><script>alert(1)</script></html>"),
                           ("x.png", b"%PDF-1.4 fake"),
                           ("s.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")]:
            resp = self.post(SimpleUploadedFile(name, body, content_type="image/jpeg"))
            self.assertEqual(resp.status_code, 400, name)
            self.assertIn("image", resp.data)
        self.assertEqual(Listing.objects.count(), 0)

    def test_disallowed_real_image_format_rejected(self):
        resp = self.post(SimpleUploadedFile("a.bmp", image_bytes("BMP"), content_type="image/bmp"))
        self.assertEqual(resp.status_code, 400)

    def test_truncated_image_rejected(self):
        resp = self.post(SimpleUploadedFile("t.png", image_bytes("PNG")[:60], content_type="image/png"))
        self.assertEqual(resp.status_code, 400)

    @mock.patch.dict(os.environ, {"MAX_UPLOAD_MB": "0.01"})  # ~10 KB
    def test_too_large_rejected(self):
        big = SimpleUploadedFile("big.png", image_bytes("PNG") + b"\0" * 20_000, content_type="image/png")
        resp = self.post(big)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("too large", str(resp.data["image"]))

    @mock.patch("src.listings.validators.MAX_PIXELS", 100)
    def test_huge_dimensions_rejected(self):
        resp = self.post(SimpleUploadedFile("w.png", image_bytes("PNG", (20, 20)), content_type="image/png"))
        self.assertEqual(resp.status_code, 400)
