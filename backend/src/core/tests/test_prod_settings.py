"""Production settings (#77): run Django in subprocesses with DJANGO_DEBUG=False."""
import os
import runpy
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase, TestCase

BACKEND = Path(__file__).resolve().parents[3]
PROD_ENV = {
    "DJANGO_DEBUG": "False",
    "DJANGO_SECRET_KEY": "x" * 60 + "-prod-test-key-!@#$%^&*()",
    "DJANGO_ALLOWED_HOSTS": "api.example.com",
    "CLOUDINARY_CLOUD_NAME": "demo",
}


def run_django(code, extra_env=None):
    env = {**os.environ, **PROD_ENV, **(extra_env or {})}
    env.pop("DJANGO_SETTINGS_MODULE", None)
    env["DJANGO_SETTINGS_MODULE"] = "src.core.settings"
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=120)


SETUP = "import django; django.setup(); from django.conf import settings as s; "


class ProductionSettingsTests(SimpleTestCase):
    def test_check_deploy_is_clean(self):
        r = run_django(SETUP + "from django.core.management import call_command; "
                       "call_command('check', deploy=True, fail_level='WARNING')")
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])

    def test_security_settings_on_when_debug_off(self):
        r = run_django(SETUP + "print(s.SECURE_SSL_REDIRECT, s.SECURE_HSTS_SECONDS, s.SESSION_COOKIE_SECURE, "
                       "s.CSRF_COOKIE_SECURE, s.X_FRAME_OPTIONS, s.SECURE_CONTENT_TYPE_NOSNIFF)")
        self.assertEqual(r.stdout.split(), ["True", "31536000", "True", "True", "DENY", "True"], r.stderr[-2000:])

    def test_storages_use_cloudinary_and_whitenoise(self):
        r = run_django(SETUP + "print(s.STORAGES['default']['BACKEND']); print(s.STORAGES['staticfiles']['BACKEND'])")
        self.assertEqual(r.stdout.split(), [
            "cloudinary_storage.storage.MediaCloudinaryStorage",
            "whitenoise.storage.CompressedManifestStaticFilesStorage",
        ], r.stderr[-2000:])

    def test_production_without_cloudinary_refuses_to_start(self):
        r = run_django(SETUP, {"CLOUDINARY_CLOUD_NAME": ""})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CLOUDINARY_CLOUD_NAME", r.stderr)

    def test_gunicorn_timeout_above_ai_chat_timeout(self):
        conf = runpy.run_path(str(BACKEND / "gunicorn.conf.py"))
        self.assertGreater(conf["timeout"], 25)
        self.assertEqual(conf["worker_class"], "gthread")


class SecurityHeaderTests(TestCase):
    def test_headers_on_api_responses(self):
        resp = self.client.get("/api/listings/")
        self.assertEqual(resp["X-Content-Type-Options"], "nosniff")
        self.assertEqual(resp["X-Frame-Options"], "DENY")
        self.assertEqual(resp["Referrer-Policy"], "strict-origin-when-cross-origin")


class CollectStaticTests(SimpleTestCase):
    def test_collectstatic_builds_manifest(self):
        """Regression (DevOps on #93): cloudinary_storage above staticfiles broke the manifest."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            r = run_django(SETUP + "from django.test import override_settings; "
                           "from django.core.management import call_command; "
                           f"override_settings(STATIC_ROOT={tmp!r}).enable(); "
                           "call_command('collectstatic', interactive=False, verbosity=0)")
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            self.assertTrue(os.path.exists(os.path.join(tmp, "staticfiles.json")))


class WsgiBootTests(SimpleTestCase):
    def test_wsgi_and_asgi_load_without_settings_env(self):
        """Regression (DevOps): wsgi/asgi pointed at 'core.settings', so gunicorn workers failed to boot."""
        for module in ("src.core.wsgi", "src.core.asgi"):
            env = {**os.environ, **PROD_ENV}
            env.pop("DJANGO_SETTINGS_MODULE", None)
            r = subprocess.run([sys.executable, "-c", f"import {module} as m; print(callable(m.application))"],
                               cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.stdout.strip(), "True", r.stderr[-2000:])
