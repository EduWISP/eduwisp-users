# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Pagine pubbliche del modulo base: nuova password dopo il blocco (ADR-0040)."""

from django.urls import path

from . import views_password

app_name = "eduwisp_users"

urlpatterns = [
    path(
        "password/nuova/<str:token>/",
        views_password.nuova_password,
        name="password_nuova",
    ),
]
