"""Google Sign-In + rotating refresh cookie (#147, ADR 0004). Google is mocked."""
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from src.core.google_auth import REFRESH_COOKIE

CLIENT_ID = "test-client.apps.googleusercontent.com"
VERIFY = "src.core.google_auth.id_token.verify_oauth2_token"


def claims(**kw):
    base = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "1234", "email": "Asha@Example.com",
            "email_verified": True, "given_name": "Asha", "family_name": "K", "picture": "https://p/x.png"}
    base.update(kw)
    return base


ORIGIN = "http://localhost:5173"


@override_settings(GOOGLE_CLIENT_ID=CLIENT_ID, CORS_ALLOWED_ORIGINS=[ORIGIN])
class GoogleAuthTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttles
        self.client.defaults["HTTP_ORIGIN"] = ORIGIN  # a browser on our own site

    def sign_in(self, verify_result=None, side_effect=None):
        with mock.patch(VERIFY, return_value=verify_result, side_effect=side_effect) as v:
            r = self.client.post("/api/auth/google/", {"credential": "google-id-token"}, format="json")
        return r, v

    # --- sign-in ---------------------------------------------------------
    def test_valid_token_creates_user_returns_access_and_sets_cookie(self):
        r, v = self.sign_in(claims())
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(v.call_args[0][2], CLIENT_ID)  # audience checked against OUR client id
        self.assertIn("access", r.data)
        self.assertNotIn("refresh", r.data)  # the refresh token is never in the body
        self.assertTrue(r.data["created"])
        self.assertEqual(r.data["user"]["email"], "asha@example.com")
        user = User.objects.get(email="asha@example.com")
        self.assertFalse(user.has_usable_password())
        cookie = r.cookies[REFRESH_COOKIE]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["path"], "/api/auth/")
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(r["Cache-Control"], "no-store")

    @override_settings(DEBUG=False)
    def test_cookie_is_secure_outside_debug(self):
        r, _ = self.sign_in(claims())
        self.assertTrue(r.cookies[REFRESH_COOKIE]["secure"])

    def test_access_token_works_on_the_api(self):
        r, _ = self.sign_in(claims())
        # POST /api/listings/ needs auth: with our access token we pass auth (400 = validation, not 401)
        self.assertEqual(self.client.post("/api/listings/", {}, format="json").status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(self.client.post("/api/listings/", {}, format="json").status_code, 400)

    def test_wrong_audience_rejected(self):
        r, _ = self.sign_in(side_effect=ValueError("Token has wrong audience"))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.data["error"]["code"], "invalid_token")
        r, _ = self.sign_in(claims(aud="someone-else"))  # defence in depth
        self.assertEqual(r.status_code, 401)

    def test_wrong_issuer_rejected(self):
        r, _ = self.sign_in(claims(iss="https://evil.example"))
        self.assertEqual(r.status_code, 401)

    def test_expired_token_rejected(self):
        r, _ = self.sign_in(side_effect=ValueError("Token expired"))
        self.assertEqual(r.status_code, 401)
        self.assertNotIn(REFRESH_COOKIE, r.cookies)

    def test_unverified_email_rejected(self):
        r, _ = self.sign_in(claims(email_verified=False))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.data["error"]["code"], "email_unverified")
        self.assertFalse(User.objects.filter(email__iexact="asha@example.com").exists())

    def test_missing_credential(self):
        r = self.client.post("/api/auth/google/", {}, format="json")
        self.assertEqual(r.status_code, 400)

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_not_configured_fails_closed(self):
        r, v = self.sign_in(claims())
        self.assertEqual(r.status_code, 401)
        v.assert_not_called()

    def test_existing_email_is_linked_not_duplicated(self):
        old = User.objects.create_user("asha_old", email="asha@example.com", password="x-Strong-pass-1")
        r, _ = self.sign_in(claims())
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["created"])
        self.assertEqual(r.data["user"]["id"], old.id)
        self.assertEqual(User.objects.filter(email__iexact="asha@example.com").count(), 1)

    def test_username_collision_gets_suffix(self):
        User.objects.create_user("asha", email="other@example.com")
        r, _ = self.sign_in(claims())
        self.assertEqual(r.data["user"]["username"], "asha2")

    def test_disabled_account_forbidden(self):
        User.objects.create_user("asha", email="asha@example.com", is_active=False)
        r, _ = self.sign_in(claims())
        self.assertEqual(r.status_code, 403)

    # --- refresh / rotation / logout --------------------------------------
    def test_refresh_rotates_and_old_token_is_rejected(self):
        r, _ = self.sign_in(claims())
        first = r.cookies[REFRESH_COOKIE].value
        r2 = self.client.post("/api/auth/refresh/")
        self.assertEqual(r2.status_code, 200)
        self.assertIn("access", r2.data)
        second = r2.cookies[REFRESH_COOKIE].value
        self.assertNotEqual(first, second)
        # reusing the rotated (blacklisted) refresh token -> 401 and the cookie is cleared
        self.client.cookies[REFRESH_COOKIE] = first
        r3 = self.client.post("/api/auth/refresh/")
        self.assertEqual(r3.status_code, 401)
        self.assertEqual(r3.cookies[REFRESH_COOKIE].value, "")
        # the new one still works
        self.client.cookies[REFRESH_COOKIE] = second
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 200)

    def test_refresh_without_cookie_401(self):
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 401)

    def test_refresh_with_garbage_cookie_401(self):
        self.client.cookies[REFRESH_COOKIE] = "not-a-jwt"
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 401)

    def test_refresh_for_disabled_user_401(self):
        r, _ = self.sign_in(claims())
        User.objects.filter(email="asha@example.com").update(is_active=False)
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 401)

    def test_logout_blacklists_and_clears_cookie(self):
        r, _ = self.sign_in(claims())
        token = r.cookies[REFRESH_COOKIE].value
        out = self.client.post("/api/auth/logout/")
        self.assertEqual(out.status_code, 204)
        self.assertEqual(out.cookies[REFRESH_COOKIE].value, "")
        self.client.cookies[REFRESH_COOKIE] = token
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 401)

    def test_foreign_origin_cannot_refresh_or_logout(self):
        r, _ = self.sign_in(claims())
        for url in ("/api/auth/refresh/", "/api/auth/logout/"):
            bad = self.client.post(url, HTTP_ORIGIN="https://evil.example")
            self.assertEqual(bad.status_code, 403, url)
            self.assertEqual(bad.data["error"]["code"], "bad_origin")
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 200)  # session untouched

    def test_missing_origin_rejected_referer_fallback_allowed(self):
        self.sign_in(claims())
        del self.client.defaults["HTTP_ORIGIN"]
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 403)
        ok = self.client.post("/api/auth/refresh/", HTTP_REFERER=f"{ORIGIN}/sell?x=1")
        self.assertEqual(ok.status_code, 200)

    def test_linking_disables_old_password_for_non_staff_only(self):
        User.objects.create_user("asha_old", email="asha@example.com", password="x-Strong-pass-1")
        self.sign_in(claims())
        self.assertFalse(User.objects.get(username="asha_old").has_usable_password())
        User.objects.create_user("boss", email="boss@example.com", password="x-Strong-pass-1", is_staff=True)
        self.sign_in(claims(email="boss@example.com"))
        self.assertTrue(User.objects.get(username="boss").has_usable_password())  # admin login kept

    def test_logout_without_cookie_is_fine(self):
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)

    # --- removed password endpoints ---------------------------------------
    def test_password_login_and_register_are_gone(self):
        for url in ("/api/token/", "/api/token/refresh/", "/api/register/"):
            self.assertEqual(self.client.post(url, {"username": "a", "password": "b"}).status_code, 404, url)

    def test_admin_login_still_exists(self):
        # Plain static storage: the prod manifest storage (#77) needs collectstatic.
        plain = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                 "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
        with override_settings(STORAGES=plain):
            self.assertEqual(self.client.get("/admin/login/").status_code, 200)

    # --- throttling ------------------------------------------------------
    @mock.patch.dict("os.environ", {"AUTH_GOOGLE_RATE": "2/min"})
    def test_google_endpoint_is_throttled(self):
        codes = [self.sign_in(side_effect=ValueError("bad"))[0].status_code for _ in range(3)]
        self.assertEqual(codes, [401, 401, 429])


@override_settings(GOOGLE_CLIENT_ID=CLIENT_ID)
class CorsCredentialsTests(APITestCase):
    @override_settings(CORS_ALLOWED_ORIGINS=["https://dealflow.example"], CORS_ALLOW_CREDENTIALS=True)
    def test_credentials_only_for_allowed_origin(self):
        ok = self.client.options("/api/auth/refresh/", HTTP_ORIGIN="https://dealflow.example",
                                 HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
        self.assertEqual(ok["Access-Control-Allow-Origin"], "https://dealflow.example")
        self.assertEqual(ok["Access-Control-Allow-Credentials"], "true")
        bad = self.client.options("/api/auth/refresh/", HTTP_ORIGIN="https://evil.example",
                                  HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
        self.assertNotIn("Access-Control-Allow-Origin", bad)
