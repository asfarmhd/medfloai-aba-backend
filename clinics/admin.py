from django.contrib import admin

from .models import Clinic, ClinicUser, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Clinic)
class ClinicAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'is_active', 'sync_enabled', 'sync_schedule_cron', 'last_synced_at')
    list_filter = ('is_active', 'sync_enabled', 'organization')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('last_synced_at', 'created_at', 'updated_at')


@admin.register(ClinicUser)
class ClinicUserAdmin(admin.ModelAdmin):
    list_display = ('user', 'clinic', 'role', 'created_at')
    list_filter = ('role', 'clinic')
    search_fields = ('user__email', 'clinic__name')
    autocomplete_fields = ('user', 'clinic')
