"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from src.listings.views import RegisterView
from src.core.health import HealthView
from django.contrib import admin
from django.urls import path
from django.urls import path , include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import(
    TokenObtainPairView,
    TokenRefreshView,
)


# Auth endpoints with rate limits + password validation (#78). Listed first so
# they win over the plain views below (first match wins).
from src.core.auth_views import (  # noqa: E402
    SecureRegisterView, ThrottledTokenObtainPairView, ThrottledTokenRefreshView,
)

_hardened_auth = [
    path('api/token/', ThrottledTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', ThrottledTokenRefreshView.as_view(), name='token_refresh'),
    path('api/register/', SecureRegisterView.as_view(), name='auth_register'),
]

urlpatterns = _hardened_auth + [
    path('admin/', admin.site.urls),
    path('api/',include('src.listings.urls')),
    path('api/', include('src.conversations.urls')),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/register/', RegisterView.as_view(), name='auth_register'),    
    
]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Health check (#76): load balancers and uptime monitors.
urlpatterns += [path('api/health/', HealthView.as_view(), name='health')]
