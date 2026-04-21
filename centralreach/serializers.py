from __future__ import annotations

from rest_framework import serializers

from .models import (
    CentralReachClient,
    CRAppointment,
    CRAuthorizationSummary,
    CRBillingEntry,
    CRCareTeamMember,
    CRInsurance,
    CRMetadata,
    SyncJob,
)


class CRInsuranceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CRInsurance
        fields = [
            'id', 'cr_insurance_id', 'payer_name', 'policy_number', 'group_number',
            'plan_type', 'is_primary', 'auth_exists', 'effective_date', 'term_date',
            'verification_status',
        ]


class CRAuthorizationSummarySerializer(serializers.ModelSerializer):
    client_id = serializers.IntegerField(source='client.pk', read_only=True)
    client_name = serializers.SerializerMethodField()

    class Meta:
        model = CRAuthorizationSummary
        fields = [
            'id', 'client_id', 'client_name',
            'cr_payor_id', 'payor_name', 'auth_number',
            'start_date', 'end_date',
            'units_authorized', 'units_used', 'units_remaining',
            'hours_authorized', 'hours_remaining',
            'amount_authorized', 'amount_remaining',
            'weeks', 'months',
        ]

    def get_client_name(self, obj) -> str:
        return f'{obj.client.last_name}, {obj.client.first_name}'.strip(', ')


class CRCareTeamMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = CRCareTeamMember
        fields = ['id', 'cr_user_id', 'name', 'role', 'email']


class CRMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = CRMetadata
        fields = ['custom_fields']


class CRAppointmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = CRAppointment
        fields = [
            'id', 'cr_appointment_id', 'start_at', 'end_at', 'status',
            'service_code', 'provider_name',
        ]


class CRBillingEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = CRBillingEntry
        fields = [
            'id', 'cr_entry_id', 'service_date', 'service_code', 'units',
            'amount', 'claim_status',
        ]


class CentralReachClientListSerializer(serializers.ModelSerializer):
    """Compact shape for list endpoints."""

    class Meta:
        model = CentralReachClient
        fields = [
            'id', 'cr_client_id',
            'first_name', 'last_name', 'dob',
            'guardian_first_name', 'guardian_last_name', 'guardian_phone',
            'status', 'is_active', 'updated_at',
        ]


class CentralReachClientDetailSerializer(serializers.ModelSerializer):
    """Full shape for detail endpoint — inlines related rows."""

    insurances = CRInsuranceSerializer(many=True, read_only=True)
    auth_summaries = CRAuthorizationSummarySerializer(many=True, read_only=True)
    care_team = CRCareTeamMemberSerializer(many=True, read_only=True)
    metadata = CRMetadataSerializer(read_only=True)

    class Meta:
        model = CentralReachClient
        fields = [
            'id', 'cr_client_id',
            'first_name', 'last_name', 'dob', 'gender',
            'guardian_first_name', 'guardian_last_name',
            'guardian_phone', 'guardian_email',
            'status', 'is_active',
            'insurances', 'auth_summaries', 'care_team', 'metadata',
            'updated_at',
        ]


class SyncJobSerializer(serializers.ModelSerializer):
    clinic_id = serializers.IntegerField(source='clinic.pk', read_only=True)

    class Meta:
        model = SyncJob
        fields = [
            'id', 'clinic_id', 'status', 'trigger', 'scope', 'target_cr_client_id',
            'started_at', 'finished_at',
            'counts', 'errors',
            'created_at', 'updated_at',
        ]
