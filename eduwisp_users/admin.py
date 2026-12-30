# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from . import comuni
from .admin_sites import family_admin, school_admin
from .models import AppToken, Membership, Municipality, Organization, PasswordLock, TwoFactor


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

    @admin.action(description=_("Sblocca gli account selezionati (la password resta quella)"))
    def sblocca(self, request, queryset):
        from .blocco import sblocca

        n = 0
        for b in queryset:
            sblocca(b)
            n += 1
        self.message_user(request, gettext("Account sbloccati: %(n)s.") % {"n": n})


# Il modello utente e i gruppi, ri-registrati sul sito scuola (i siti custom non
# ereditano le registrazioni del sito di default di django.contrib.auth).
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.admin import GroupAdmin, UserAdmin  # noqa: E402
from django.contrib.auth.models import Group  # noqa: E402

school_admin.register(get_user_model(), UserAdmin)
school_admin.register(Group, GroupAdmin)


class ImportaComuniForm(forms.Form):
    file = forms.FileField(
        label=_("File CSV"),
        help_text=_(
            "Elenco dei comuni dell'ISTAT, elenco degli Stati esteri o un CSV con le colonne "
            "codice_catastale; nome; provincia; regione; cap; soppresso_il. Massimo 5 MB."
        ),
    )
    prova = forms.BooleanField(
        label=_("Solo prova: conta cosa cambierebbe senza salvare"), required=False, initial=True
    )


@admin.register(Municipality, site=school_admin)
@admin.register(Municipality, site=family_admin)
class MunicipalityAdmin(admin.ModelAdmin):
    """Comuni e Stati esteri: si importano da CSV e si correggono a mano."""

    list_display = ["name", "province", "code", "postal_codes", "region", "abolished_on"]
    list_filter = ["province", ("abolished_on", admin.EmptyFieldListFilter)]
    search_fields = ["name", "code", "postal_codes"]
    ordering = ["name"]
    list_per_page = 50
    change_list_template = "admin/eduwisp_users/municipality/change_list.html"

    def get_urls(self):
        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path(
                "importa/",
                self.admin_site.admin_view(self.importa_view),
                name="{}_{}_importa".format(*info),
            ),
            *super().get_urls(),
        ]

    def importa_view(self, request):
        if not (self.has_add_permission(request) and self.has_change_permission(request)):
            raise PermissionDenied
        esito = None
        form = ImportaComuniForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            f = form.cleaned_data["file"]
            if f.size > comuni.MASSIMO_BYTE:
                form.add_error("file", gettext("Il file supera 5 MB."))
            else:
                try:
                    esito = comuni.importa(f.read(), prova=form.cleaned_data["prova"])
                except ValueError as e:
                    form.add_error("file", str(e))
                else:
                    if not form.cleaned_data["prova"]:
                        self.message_user(
                            request,
                            gettext(
                                "Comuni importati: %(nuovi)s nuovi, %(aggiornati)s aggiornati, "
                                "%(invariati)s invariati, %(scartate)s righe scartate."
                            )
                            % {
                                "nuovi": esito.nuovi,
                                "aggiornati": esito.aggiornati,
                                "invariati": esito.invariati,
                                "scartate": len(esito.errori),
                            },
                            messages.SUCCESS,
                        )
        contesto = {
            **self.admin_site.each_context(request),
            "title": gettext("Importa comuni da CSV"),
            "opts": self.model._meta,
            "form": form,
            "esito": esito,
            "prova": form.cleaned_data.get("prova") if form.is_bound and form.is_valid() else None,
        }
        return TemplateResponse(request, "admin/eduwisp_users/municipality/importa.html", contesto)
