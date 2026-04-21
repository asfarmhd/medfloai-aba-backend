from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ('-date_joined',)
    list_display = ('email', 'first_name', 'last_name', 'is_active', 'is_admin', 'is_staff', 'date_joined')
    list_filter = ('is_active', 'is_admin', 'is_staff', 'is_superuser')
    search_fields = ('email', 'first_name', 'last_name', 'uid')
    readonly_fields = ('date_joined', 'last_activity_at', 'last_login')

    fieldsets = (
        (None, {'fields': ('email', 'uid')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'phone_number')}),
        ('Permissions', {'fields': ('is_active', 'is_admin', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined', 'last_activity_at')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'is_active', 'is_admin', 'is_staff'),
        }),
    )
