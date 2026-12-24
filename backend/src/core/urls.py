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
from django.contrib import admin
from django.urls import path
from django.urls import path , include
from django.conf import settings
from django.conf.urls.static import static
from src.core.google_auth import CookieRefreshView, GoogleLoginView, LogoutView



urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/',include('src.listings.urls')),
    # Google Sign-In only (client decision 2026-12-24, ADR 0004). /api/token/ and
    # /api/register/ are gone; Django admin keeps its own staff password login.
    path('api/auth/google/', GoogleLoginView.as_view(), name='auth_google'),
    path('api/auth/refresh/', CookieRefreshView.as_view(), name='auth_refresh'),
    path('api/auth/logout/', LogoutView.as_view(), name='auth_logout'),
    
]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
