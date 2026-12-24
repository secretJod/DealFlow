from django.urls import path
from .views import ListingListCreateAPIView, ListingDetailAPIView # Add DetailView
from .views import AIChatView, SearchView

# Contact reveal, Phase 2A (#110): logged-in, throttled, consent only.
from .contact_views import ListingContactView  # noqa: E402

_contact_urls = [path('listings/<int:pk>/contact/', ListingContactView.as_view(), name='listing-contact')]


# AI Seller Assistant drafts + step proxy (#108). Before listings/<int:pk>/.
from . import drafts  # noqa: E402
from .search_usage import SearchUsageView  # noqa: E402

_seller_urls = [
    path('listings/drafts/', drafts.DraftListCreateView.as_view(), name='draft-list'),
    path('listings/drafts/<int:pk>/', drafts.DraftDetailView.as_view(), name='draft-detail'),
    path('listings/drafts/<int:pk>/publish/', drafts.DraftPublishView.as_view(), name='draft-publish'),
    path('listings/drafts/<int:pk>/research-attempts/', drafts.ResearchAttemptView.as_view(),
         name='draft-research-attempts'),
    path('seller/step', drafts.SellerStepView.as_view(), name='seller-step'),
    path('seller/step/', drafts.SellerStepView.as_view()),
    path('internal/search-usage/', SearchUsageView.as_view(), name='internal-search-usage'),
]


urlpatterns = _seller_urls + _contact_urls + [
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
