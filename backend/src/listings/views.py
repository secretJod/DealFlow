import requests
import os
import traceback
from django.db import IntegrityError
from django.contrib.auth.models import User
from rest_framework import permissions, generics, status
from rest_framework.views import APIView
from rest_framework.response import Response

from .models import Listing
from .search import hybrid_search
from .serializers import ListingSerializer, SearchParamsSerializer, SearchResultSerializer

# --- AI Chat View (The Brain Connection) ---
class AIChatView(APIView):
    def post(self, request):
        user_message = request.data.get("message")
        
        # 1. Fetch current listings
        listings = Listing.objects.all()
        
        # 2. Format inventory with ID and Absolute Image URLs
        inventory_items = []
        for item in listings:
            image_url = request.build_absolute_uri(item.image.url) if item.image else "No Image Available"
            # We add ID: {item.id} so the AI can reference it for the "Buy" button
            item_str = (
                f"ID: {item.id} | Product: {item.title} | Price: ₹{item.price} | "
                f"Description: {item.description} | Location: {item.location} | "
                f"Image_URL: {image_url}"
            )
            inventory_items.append(item_str)
        
        inventory_text = "\n".join(inventory_items)

        # 3. Connect to Flask AI Service
        flask_url = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001/chat")
        payload = {
            "message": user_message,
            "inventory": inventory_text,
            # Scope AI chat memory per user (issue #6). Authenticated users are
            # keyed on their JWT user id; anonymous users get no shared memory.
            "session_id": f"user:{request.user.id}" if request.user.is_authenticated else None,
        }

        try:
            response = requests.post(flask_url, json=payload, timeout=10)
            response.raise_for_status()
            ai_data = response.json()
            
            return Response({
                "reply": ai_data.get("reply"),
                "intent": ai_data.get("intent")
            })
        except Exception as e:
            print(f"❌ AI Bridge Error: {str(e)}")
            return Response(
                {"reply": "The AI is currently resting. Please ensure the AI service is running on port 5001."}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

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

class ListingDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer
    def get_permissions(self):
        if self.request.method in ['PUT', 'PATCH', 'DELETE']:
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

class UserProfileView(generics.ListAPIView):
    serializer_class = ListingSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        return Listing.objects.filter(owner=self.request.user)


# --- Hybrid search (#18): GET /api/search ---
import logging  # noqa: E402
import time  # noqa: E402

search_logger = logging.getLogger("src.listings.search")


class SearchView(APIView):
    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()  # public; don't 401 on a stale token

    def get(self, request):
        request_id = request.headers.get("X-Request-ID", "")
        params = SearchParamsSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data

        started = time.perf_counter()
        hits = hybrid_search(
            p["q"], limit=p["limit"],
            category=p.get("category") or None,
            min_price=p.get("min_price"), max_price=p.get("max_price"),
            location=p.get("location") or None,
        )
        search_logger.info(
            "search request_id=%s q=%r results=%d ms=%.1f",
            request_id, p["q"], len(hits), (time.perf_counter() - started) * 1000,
        )
        data = SearchResultSerializer(
            [listing for listing, _ in hits], many=True,
            context={"request": request, "scores": {l.id: s for l, s in hits}},
        ).data
        response = Response({"results": data, "count": len(data)})
        if request_id:
            response["X-Request-ID"] = request_id
        return response
