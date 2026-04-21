from __future__ import annotations

from rest_framework import serializers

from .models import Clinic, ClinicUser, Organization


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ['id', 'name', 'slug']


class ClinicSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)

    class Meta:
        model = Clinic
        fields = [
            'id',
            'name',
            'slug',
            'timezone',
            'is_active',
            'organization',
            'sync_enabled',
            'sync_schedule_cron',
            'last_synced_at',
        ]


class ClinicMembershipSerializer(serializers.ModelSerializer):
    """Embeds the clinic with the user's role in it — used by sign-up + list views."""

    clinic = ClinicSerializer(read_only=True)

    class Meta:
        model = ClinicUser
        fields = ['clinic', 'role']
