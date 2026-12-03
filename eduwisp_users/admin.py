# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
from django.contrib import admin

from .models import Membership, Organization, TwoFactor


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active", "created_at"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [MembershipInline]

    def has_module_permission(self, request):
        # La gestione delle organizzazioni è riservata agli amministratori della piattaforma.
        return request.user.is_superuser


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "organization", "role", "is_deputy", "created_at"]
    list_filter = ["role", "organization"]
    autocomplete_fields = ["user", "organization"]

    def has_module_permission(self, request):
        return request.user.is_superuser


@admin.register(TwoFactor)
class TwoFactorAdmin(admin.ModelAdmin):
    """Solo per azzerare la verifica di chi ha perso il telefono e i codici di recupero:
    il segreto non si vede mai."""

    list_display = ["user", "confirmed_at", "locked_until"]
    search_fields = ["user__username"]
    fields = ["user", "confirmed_at"]
    readonly_fields = ["user", "confirmed_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def delete_model(self, request, obj):
        from .due_passaggi import disattiva

        disattiva(obj.user)

    def delete_queryset(self, request, queryset):
        from .due_passaggi import disattiva

        for obj in queryset.select_related("user"):
            disattiva(obj.user)
