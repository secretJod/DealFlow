from django.urls import path

from .views import MarketPricesView

urlpatterns = [
    path("internal/market-prices/", MarketPricesView.as_view(), name="internal-market-prices"),
]
