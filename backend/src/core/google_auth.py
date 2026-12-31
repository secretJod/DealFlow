"""Google Sign-In + rotating refresh cookie (client decision 2026-12-24, ADR 0004).

Flow: GIS button -> Google ID token -> POST /api/auth/google/ {credential}
-> we verify it (signature, aud = GOOGLE_CLIENT_ID, iss, exp, email_verified)
-> find or create the user by verified email -> issue OUR JWTs.

The access token is returned in the body (the frontend keeps it in memory only).
The refresh token is only ever an httpOnly cookie scoped to /api/auth/, so page
JavaScript can never read it. Refresh rotates it and blacklists the old one.
"""
import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

logger = logging.getLogger(__name__)

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
REFRESH_COOKIE = "df_refresh"
REFRESH_COOKIE_PATH = "/api/auth/"


class _EnvRateThrottle(AnonRateThrottle):
    setting_name = ""
    default_rate = ""

    def get_rate(self):
        import os
        return os.environ.get(self.setting_name, self.default_rate)


class GoogleAuthThrottle(_EnvRateThrottle):
    scope = "auth_google"
    setting_name, default_rate = "AUTH_GOOGLE_RATE", "10/min"


class RefreshThrottle(_EnvRateThrottle):
    scope = "auth_refresh"
    setting_name, default_rate = "AUTH_REFRESH_RATE", "30/min"


def verify_google_credential(credential):
    """Return Google's verified claims, or raise ValueError. Network: Google's public certs."""
    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("GOOGLE_CLIENT_ID is not configured")
    info = id_token.verify_oauth2_token(credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID,
                                        clock_skew_in_seconds=10)
    if info.get("iss") not in GOOGLE_ISSUERS:
        raise ValueError("wrong issuer")
    if info.get("aud") != settings.GOOGLE_CLIENT_ID:  # belt and braces; the library checks too
        raise ValueError("wrong audience")
    return info


def _unique_username(email):
    base = (email.split("@")[0] or "user")[:140]
    candidate, n = base, 1
    while User.objects.filter(username=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


def user_for_google(info):
    """Find the user by verified email (links an existing account) or create one."""
    email = info["email"].strip().lower()
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email__iexact=email).order_by("id").first()
        if user:
            if not user.is_staff and user.has_usable_password():
                # Google is the only login now; an old password must not stay usable.
                user.set_unusable_password()
                user.save(update_fields=["password"])
            return user, False
        for _ in range(3):  # a concurrent sign-up could take the username
            try:
                with transaction.atomic():
                    user = User(username=_unique_username(email), email=email,
                                first_name=(info.get("given_name") or "")[:150],
                                last_name=(info.get("family_name") or "")[:150])
                    user.set_unusable_password()  # no password login for Google users
                    user.save()
                    return user, True
            except IntegrityError:
                continue
    raise IntegrityError("could not allocate a username")


def user_payload(user, picture=None):
    return {"id": user.id, "username": user.username, "email": user.email,
            "name": user.get_full_name(), "picture": picture}


def set_refresh_cookie(response, refresh):
    response.set_cookie(
        REFRESH_COOKIE, str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True, secure=not settings.DEBUG, samesite="Lax", path=REFRESH_COOKIE_PATH)
    return response


def clear_refresh_cookie(response):
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, samesite="Lax")
    return response


def request_origin(request):
    """Origin header, else scheme+host of Referer, else None."""
    origin = request.headers.get("Origin")
    if origin and origin != "null":
        return origin.rstrip("/")
    referer = request.headers.get("Referer")
    if referer:
        parts = urlsplit(referer)
        if parts.scheme and parts.netloc:
            return f"{parts.scheme}://{parts.netloc}"
    return None


def origin_allowed(request):
    """CSRF defence for the cookie endpoints: only our own site may use the refresh cookie."""
    return request_origin(request) in set(settings.CORS_ALLOWED_ORIGINS)


def _bad_origin():
    return Response({"error": {"code": "bad_origin", "message": "Request not allowed from this site."}},
                    status=status.HTTP_403_FORBIDDEN)


def _error(code, message, http_status):
    return Response({"error": {"code": code, "message": message}}, status=http_status)


class GoogleLoginView(APIView):
    authentication_classes = ()
    permission_classes = (permissions.AllowAny,)
    throttle_classes = (GoogleAuthThrottle,)

    def post(self, request):
        credential = request.data.get("credential")
        if not isinstance(credential, str) or not credential:
            return _error("missing_credential", "Missing Google credential.", status.HTTP_400_BAD_REQUEST)
        try:
            info = verify_google_credential(credential)
        except ValueError as exc:
            logger.info("google sign-in rejected: %s", exc)
            return _error("invalid_token", "Google sign-in failed. Please try again.", status.HTTP_401_UNAUTHORIZED)
        if info.get("email_verified") is not True or not info.get("email"):
            return _error("email_unverified", "Your Google email is not verified.", status.HTTP_401_UNAUTHORIZED)

        user, created = user_for_google(info)
        if not user.is_active:
            return _error("account_disabled", "This account is disabled.", status.HTTP_403_FORBIDDEN)

        refresh = RefreshToken.for_user(user)
        response = Response({"access": str(refresh.access_token), "user": user_payload(user, info.get("picture")),
                             "created": created}, status=status.HTTP_200_OK)
        response["Cache-Control"] = "no-store"
        return set_refresh_cookie(response, refresh)


class CookieRefreshView(APIView):
    """Reads the refresh cookie, rotates it (the old one is blacklisted), returns a new access."""
    authentication_classes = ()
    permission_classes = (permissions.AllowAny,)
    throttle_classes = (RefreshThrottle,)

    def post(self, request):
        if not origin_allowed(request):
            return _bad_origin()
        raw = request.COOKIES.get(REFRESH_COOKIE)
        if not raw:
            return _error("no_session", "Not signed in.", status.HTTP_401_UNAUTHORIZED)
        try:
            old = RefreshToken(raw)  # checks signature, expiry and the blacklist
            user = User.objects.filter(pk=old["user_id"], is_active=True).first()
            if user is None:
                raise TokenError("user gone or disabled")
            old.blacklist()
        except TokenError:
            return clear_refresh_cookie(_error("invalid_session", "Session expired. Please sign in again.",
                                               status.HTTP_401_UNAUTHORIZED))
        new = RefreshToken.for_user(user)
        response = Response({"access": str(new.access_token), "user": user_payload(user)})
        response["Cache-Control"] = "no-store"
        return set_refresh_cookie(response, new)


class LogoutView(APIView):
    authentication_classes = ()
    permission_classes = (permissions.AllowAny,)
    throttle_classes = (RefreshThrottle,)

    def post(self, request):
        if not origin_allowed(request):
            return _bad_origin()
        raw = request.COOKIES.get(REFRESH_COOKIE)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass  # already invalid: logging out is still fine
        return clear_refresh_cookie(Response(status=status.HTTP_204_NO_CONTENT))
