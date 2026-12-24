"""Rate-limited, password-validated auth endpoints (#78, #83).

Login, refresh and register are anonymous, so throttling is per client IP.
Rates come from env (AUTH_RATE, AUTH_REGISTER_RATE). DRF throttles use the
default cache: per process with LocMemCache, so the effective limit is
rate x workers. Good enough against brute force; use a shared cache for exact limits.
"""
import os

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from src.listings.views import RegisterView


class AuthRateThrottle(AnonRateThrottle):
    scope = "auth"

    def get_rate(self):
        return os.getenv("AUTH_RATE", "10/min")


class RegisterRateThrottle(AnonRateThrottle):
    scope = "auth_register"

    def get_rate(self):
        return os.getenv("AUTH_REGISTER_RATE", "5/hour")


class ThrottledTokenObtainPairView(TokenObtainPairView):
    throttle_classes = (AuthRateThrottle,)


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_classes = (AuthRateThrottle,)


class SecureRegisterView(RegisterView):
    throttle_classes = (RegisterRateThrottle,)

    def post(self, request, *args, **kwargs):
        password = request.data.get("password")
        if password:
            try:
                validate_password(password, user=User(username=request.data.get("username") or ""))
            except ValidationError as exc:
                return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return super().post(request, *args, **kwargs)
