# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
from django.contrib import admin

from .admin_sites import family_admin, school_admin
from .models import AppToken, Membership, Organization, PasswordLock, TwoFactor


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Organization, site=school_admin)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active", "created_at"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [MembershipInline]

    def has_module_permission(self, request):
        # La gestione delle organizzazioni è riservata agli amministratori della piattaforma.
        return request.user.is_superuser


@admin.register(Membership, site=school_admin)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "organization", "role", "is_deputy", "created_at"]
    list_filter = ["role", "organization"]
    autocomplete_fields = ["user", "organization"]

    def has_module_permission(self, request):
        return request.user.is_superuser


@admin.register(TwoFactor, site=school_admin)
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


@admin.register(AppToken, site=school_admin)
class AppTokenAdmin(admin.ModelAdmin):
    """Telefoni collegati: l'amministratore di sistema può revocarli."""

    list_display = ["user", "label", "created_at", "last_used_at", "expires_at", "revoked"]
    list_filter = ["revoked"]
    readonly_fields = ["user", "label", "created_at", "last_used_at", "expires_at", "view_as"]
    fields = readonly_fields + ["revoked"]

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    has_view_permission = lambda self, request, obj=None: request.user.is_superuser  # noqa: E731
    has_change_permission = lambda self, request, obj=None: request.user.is_superuser  # noqa: E731

    def has_add_permission(self, request):
        return False


@admin.register(PasswordLock, site=school_admin)
@admin.register(PasswordLock, site=family_admin)
class PasswordLockAdmin(admin.ModelAdmin):
    """Account bloccati per password sbagliate (ADR-0040): si sbloccano da qui, per esempio
    quando il titolare non ha un indirizzo email."""

    list_display = ["user", "failed_attempts", "locked_at", "reset_expires_at"]
    list_filter = [("locked_at", admin.EmptyFieldListFilter)]
    search_fields = ["user__username", "user__email"]
    fields = ["user", "failed_attempts", "locked_at", "reset_expires_at"]
    readonly_fields = fields
    actions = ["sblocca"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    @admin.action(description="Sblocca gli account selezionati (la password resta quella)")
    def sblocca(self, request, queryset):
        from .blocco import sblocca

        n = 0
        for b in queryset:
            sblocca(b)
            n += 1
        self.message_user(request, f"Account sbloccati: {n}.")


# Il modello utente e i gruppi, ri-registrati sul sito scuola (i siti custom non
# ereditano le registrazioni del sito di default di django.contrib.auth).
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.admin import GroupAdmin, UserAdmin  # noqa: E402
from django.contrib.auth.models import Group  # noqa: E402

school_admin.register(get_user_model(), UserAdmin)
school_admin.register(Group, GroupAdmin)
