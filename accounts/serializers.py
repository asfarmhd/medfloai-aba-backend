from __future__ import annotations

from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            'id',
            'email',
            'first_name',
            'last_name',
            'phone_number',
            'uid',
            'is_active',
            'is_admin',
            'is_staff',
            'date_joined',
            'last_activity_at',
        ]
        read_only_fields = fields


class SignUpSerializer(serializers.Serializer):
    """Body shape for POST /api/admin/sign-up/.

    Mirrors g:/medflo/src/pages/admissions/sign-in/auth.jsx — the frontend
    sends these fields after Firebase authenticates the user.
    """

    email = serializers.EmailField()
    uid = serializers.CharField(max_length=128)
    first_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default='')
    position = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
