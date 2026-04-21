"""
Root URL configuration for medfloai-aba-backend.

All API routes are mounted under /api/ to match the main backend's convention
and the frontend's expected base URL.
"""
from django.contrib import admin
from django.urls import path, include


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('accounts.urls')),
    path('api/', include('clinics.urls')),
    path('api/', include('centralreach.urls')),
]
