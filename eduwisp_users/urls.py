# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Pagine del modulo base: nuova password dopo il blocco (ADR-0040), verifica in due
passaggi dal browser (ADR-0025)."""

from django.urls import path

from . import views_password, web_due_passaggi

app_name = "eduwisp_users"

urlpatterns = [
    path(
        "password/nuova/<str:token>/",
        views_password.nuova_password,
        name="password_nuova",
    ),
    path("accesso/codice/", web_due_passaggi.accedi_codice, name="accedi_codice"),
    path("sicurezza/", web_due_passaggi.sicurezza, name="sicurezza"),
]
