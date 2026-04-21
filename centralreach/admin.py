from django.contrib import admin

from .models import (
    CentralReachClient,
    CentralReachCredential,
    CentralReachSession,
    CRAppointment,
    CRAuthorizationSummary,
    CRBillingEntry,
    CRCareTeamMember,
    CRInsurance,
    CRMetadata,
    SyncJob,
)


@admin.register(CentralReachCredential)
class CentralReachCredentialAdmin(admin.ModelAdmin):
    list_display = ('clinic', 'email', 'app_id', 'updated_at')
    search_fields = ('clinic__name', 'email')
    autocomplete_fields = ('clinic',)


@admin.register(CentralReachSession)
class CentralReachSessionAdmin(admin.ModelAdmin):
    list_display = ('clinic', 'is_valid', 'captured_at', 'expires_at', 'cookies_count')
    list_filter = ('is_valid',)
    search_fields = ('clinic__name',)
    autocomplete_fields = ('clinic',)


@admin.register(CentralReachClient)
class CentralReachClientAdmin(admin.ModelAdmin):
    list_display = ('last_name', 'first_name', 'dob', 'clinic', 'cr_client_id', 'is_active')
    list_filter = ('clinic', 'is_active')
    search_fields = ('first_name', 'last_name', 'cr_client_id', 'guardian_last_name')
    autocomplete_fields = ('clinic',)
    readonly_fields = ('raw_basics',)


@admin.register(CRInsurance)
class CRInsuranceAdmin(admin.ModelAdmin):
    list_display = ('client', 'payer_name', 'is_primary', 'auth_exists', 'effective_date', 'term_date')
    list_filter = ('is_primary', 'auth_exists')
    search_fields = ('client__last_name', 'payer_name', 'policy_number')


@admin.register(CRAuthorizationSummary)
class CRAuthorizationSummaryAdmin(admin.ModelAdmin):
    list_display = ('client', 'payor_name', 'units_remaining', 'hours_remaining', 'end_date')
    list_filter = ('payor_name',)
    search_fields = ('client__last_name', 'payor_name', 'auth_number')
    readonly_fields = ('raw',)


@admin.register(CRCareTeamMember)
class CRCareTeamMemberAdmin(admin.ModelAdmin):
    list_display = ('client', 'name', 'role', 'email')
    list_filter = ('role',)
    search_fields = ('client__last_name', 'name', 'email')


@admin.register(CRMetadata)
class CRMetadataAdmin(admin.ModelAdmin):
    list_display = ('client', 'updated_at')
    search_fields = ('client__last_name',)
    readonly_fields = ('custom_fields',)


@admin.register(CRAppointment)
class CRAppointmentAdmin(admin.ModelAdmin):
    list_display = ('client', 'start_at', 'end_at', 'status', 'service_code', 'provider_name')
    list_filter = ('status', 'service_code')
    search_fields = ('client__last_name', 'provider_name')


@admin.register(CRBillingEntry)
class CRBillingEntryAdmin(admin.ModelAdmin):
    list_display = ('client', 'service_date', 'service_code', 'units', 'amount', 'claim_status')
    list_filter = ('service_code', 'claim_status')
    search_fields = ('client__last_name',)


@admin.register(SyncJob)
class SyncJobAdmin(admin.ModelAdmin):
    list_display = ('id', 'clinic', 'scope', 'status', 'trigger',
                    'target_cr_client_id', 'started_at', 'finished_at', 'triggered_by')
    list_filter = ('scope', 'status', 'trigger')
    search_fields = ('clinic__name', 'target_cr_client_id')
    readonly_fields = ('counts', 'errors', 'started_at', 'finished_at', 'created_at', 'updated_at')
    autocomplete_fields = ('clinic', 'triggered_by')
