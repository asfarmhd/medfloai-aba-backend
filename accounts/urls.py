from django.urls import path

from .views import SignUpView


urlpatterns = [
    path('admin/sign-up/', SignUpView.as_view(), name='admin-sign-up'),
]
