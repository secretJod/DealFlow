from django.urls import path
from .views import ListingListCreateAPIView, ListingDetailAPIView # Add DetailView
from .views import AIChatView, SearchView

urlpatterns = [
    path('listings/', ListingListCreateAPIView.as_view(), name='listing-list'),
    path('listings/<int:pk>/', ListingDetailAPIView.as_view(), name='listing-detail'),
    path('search', SearchView.as_view(), name='search'),
    path('search/', SearchView.as_view()),
    path('ai/chat/', AIChatView.as_view(), name='ai_chat'),
]


# My listings for the logged-in user (#8). Kept separate to avoid merge conflicts.
from .views import UserProfileView  # noqa: E402

urlpatterns += [
    path('profile/', UserProfileView.as_view(), name='user-profile'),
]
