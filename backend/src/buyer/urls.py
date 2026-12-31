from django.urls import path

from . import views

urlpatterns = [
    path("internal/buyer/search", views.BuyerSearchView.as_view(), name="internal-buyer-search"),
    path("internal/buyer/search/", views.BuyerSearchView.as_view()),
    path("buyer/step", views.BuyerStepView.as_view(), name="buyer-step"),
    path("buyer/step/", views.BuyerStepView.as_view()),
    path("buyer/saved/", views.SavedListView.as_view(), name="buyer-saved"),
    path("buyer/saved/<int:listing_id>/", views.SavedDetailView.as_view(), name="buyer-saved-detail"),
]
