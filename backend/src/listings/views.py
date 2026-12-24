import requests
import os
import uuid
import traceback
from django.db import IntegrityError
from django.contrib.auth.models import User
from rest_framework import permissions, generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .models import Listing
from .serializers import ListingSerializer

# --- AI Chat View (The Brain Connection) ---
class AIChatThrottle(UserRateThrottle):
    """ADR 0002: per-user chat rate limit (each turn costs LLM tokens)."""
    scope = "ai_chat"
    rate = os.getenv("AI_CHAT_RATE", "20/min")


class AIChatView(APIView):
    """Contract v2 (ADR 0002, #20). The AI service retrieves via /api/search itself,
    so no inventory is sent. Cited listings are hydrated here from the DB, which
    drops any ID that does not exist (the last-line hallucination guard)."""

    permission_classes = (permissions.IsAuthenticated,)  # ADR 0002 §1: JWT required
    throttle_classes = (AIChatThrottle,)

    def post(self, request):
        user_message = (request.data.get("message") or "").strip()
        if not user_message:
            return Response({"error": {"code": "bad_request", "message": "message is required"}},
                            status=status.HTTP_400_BAD_REQUEST)
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        user_id = request.user.id
        # Opaque string; becomes the Conversation UUID once #22 lands.
        conversation_id = request.data.get("conversation_id") or f"user:{user_id}"

        base = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001").rstrip("/")
        if base.endswith("/chat"):  # tolerate the old v1 value of FLASK_AI_URL
            base = base[: -len("/chat")]
        headers = {"X-Request-ID": request_id}
        if os.getenv("INTERNAL_API_TOKEN"):
            headers["Authorization"] = f"Bearer {os.getenv('INTERNAL_API_TOKEN')}"
        payload = {"user_id": user_id, "conversation_id": conversation_id, "message": user_message}

        try:
            response = requests.post(f"{base}/v2/chat", json=payload, headers=headers, timeout=25)
        except requests.Timeout:
            return Response({"error": {"code": "ai_timeout", "message": "The AI took too long.", "request_id": request_id}},
                            status=status.HTTP_504_GATEWAY_TIMEOUT)
        except requests.RequestException:
            return Response({"error": {"code": "ai_unavailable", "message": "The AI service is unavailable.", "request_id": request_id}},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if response.status_code != 200:
            try:
                err = response.json().get("error") or {}
            except ValueError:
                err = {}
            return Response({"error": {"code": err.get("code", "ai_unavailable"),
                                       "message": err.get("message", "The AI service failed."),
                                       "request_id": request_id}},
                            status=response.status_code if response.status_code in (400, 502, 503, 504) else 502)

        ai = response.json()
        cited = [i for i in ai.get("cited_listing_ids", []) if isinstance(i, int)]
        by_id = {l.id: l for l in Listing.objects.filter(id__in=cited)}
        listings = []
        for lid in cited:
            item = by_id.get(lid)
            if item is None:
                continue
            listings.append({
                "id": item.id,
                "title": item.title,
                "price": str(item.price),
                "location": item.location,
                "image_url": request.build_absolute_uri(item.image.url) if item.image else None,
            })
        return Response({
            "conversation_id": ai.get("conversation_id", conversation_id),
            "intent": ai.get("intent"),
            "reply": ai.get("reply"),
            "listings": listings,
        })

# --- Rest of the views (Register, ListCreate, Detail, Profile) stay the same ---
# (Keeping them for file completeness)
class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = (permissions.AllowAny,)
    def post(self, request, *args, **kwargs):
        username = request.data.get('username')
        password = request.data.get('password')
        if not username or not password:
            return Response({"error": "Username and password required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user = User.objects.create_user(username=username, password=password)
            return Response({"message": "User created successfully"}, status=status.HTTP_201_CREATED)
        except IntegrityError:
            return Response({"error": "This username is already taken."}, status=status.HTTP_400_BAD_REQUEST)

class ListingListCreateAPIView(generics.ListCreateAPIView):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer
    def get_permissions(self):
        if self.request.method == 'POST':
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

from .permissions import IsOwnerOrReadOnly  # noqa: E402  (#82)


class ListingDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer
    def get_permissions(self):
        if self.request.method in ['PUT', 'PATCH', 'DELETE']:
            return [permissions.IsAuthenticated(), IsOwnerOrReadOnly()]  # #82
        return [permissions.AllowAny()]

class UserProfileView(generics.ListAPIView):
    serializer_class = ListingSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        return Listing.objects.filter(owner=self.request.user)