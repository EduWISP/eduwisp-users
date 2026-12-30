# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Nuova password dal link ricevuto dopo il blocco dell'account (ADR-0040)."""

from django import forms
from django.contrib.auth import password_validation
from django.shortcuts import render
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters

from . import blocco

MINIMO_PASSWORD = 12
"""Come nella registrazione dei genitori; vale anche senza validatori nelle impostazioni."""


class NuovaPasswordForm(forms.Form):
    password = forms.CharField(
        label=_("Nuova password"), widget=forms.PasswordInput, max_length=128
    )
    password2 = forms.CharField(
        label=_("Ripeti la nuova password"), widget=forms.PasswordInput, max_length=128
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean(self):
        dati = super().clean()
        pw = dati.get("password")
        if pw and pw != dati.get("password2"):
            self.add_error("password2", _("Le due password non coincidono."))
        elif pw and len(pw) < MINIMO_PASSWORD:
            self.add_error("password", f"Usa almeno {MINIMO_PASSWORD} caratteri.")
        elif pw and self.user is not None and self.user.check_password(pw):
            self.add_error("password", _("Scegli una password diversa da quella di prima."))
        elif pw:
            try:
                password_validation.validate_password(pw, self.user)
            except forms.ValidationError as e:
                self.add_error("password", e)
        return dati


PAGINA = "eduwisp_users/password_nuova.html"


@sensitive_post_parameters("password", "password2")
@csrf_protect
@never_cache
def nuova_password(request, token):
    richiesta = blocco.da_token(token)
    if richiesta is None:
        return render(request, PAGINA, {"non_valido": True})
    if request.method != "POST":
        return render(request, PAGINA, {"form": NuovaPasswordForm(user=richiesta.user)})
    form = NuovaPasswordForm(request.POST, user=richiesta.user)
    if not form.is_valid():
        return render(request, PAGINA, {"form": form})
    if not blocco.nuova_password(token, form.cleaned_data["password"]):
        return render(request, PAGINA, {"non_valido": True})
    return render(request, PAGINA, {"fatto": True})
