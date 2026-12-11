# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Due amministrazioni distinte, separate in base al login (ADR-0031).

Invece di un unico ``/admin/`` dove scuola e famiglia si mescolano (un problema
soprattutto sull'installazione all-in-one, come la demo), ci sono due siti:

* ``school_admin`` — montato su ``/school/``: scuola, app, dispositivi, istituti.
* ``family_admin`` — montato su ``/family/``: controllo familiare (figli, regole, ...).

L'accesso è governato dal ruolo di chi entra: un amministratore di scuola non può
entrare nell'amministrazione famiglia (così la scuola non vede i dati dei minori,
ADR-0024), e un genitore non vede la scuola. Il superuser, che amministra la propria
VM, entra in entrambe.

I due siti si montano solo dove i rispettivi moduli sono installati: istanza
solo-famiglia → solo ``/family/``; all-in-one → entrambi, ben distinti.
"""

from django.apps import apps as django_apps
from django.conf import settings
from django.contrib.admin import AdminSite


def _ha_ruolo_scuola(user):
    """Vero se l'utente amministra la scuola (superuser o ruolo di gestione)."""
    if not (user.is_active and user.is_staff):
        return False
    if user.is_superuser:
        return True
    from .models import Membership, Role

    return Membership.objects.filter(
        user=user, role__in=[Role.SCHOOL_ADMIN, Role.IT_ADMIN]
    ).exists()


def _e_familiare(user):
    """Vero se l'utente può amministrare la famiglia.

    Di base solo il superuser (che gestisce la propria VM): aprire l'amministrazione
    a ogni genitore richiede prima lo scoping per famiglia su istanze multi-famiglia,
    perciò è dietro il flag ``EDUWISP_FAMILY_ADMIN_GUARDIANS`` (predefinito: spento).
    """
    if not user.is_active:
        return False
    if user.is_superuser:
        return True
    if not getattr(settings, "EDUWISP_FAMILY_ADMIN_GUARDIANS", False):
        return False
    if not django_apps.is_installed("eduwisp_family"):
        return False
    ChildGuardian = django_apps.get_model("eduwisp_family", "ChildGuardian")
    return ChildGuardian.objects.filter(user=user).exists()


class SchoolAdminSite(AdminSite):
    site_header = "EduWISP — Amministrazione scuola"
    site_title = "Amministrazione scuola"
    index_title = "Scuola"

    def has_permission(self, request):
        return _ha_ruolo_scuola(request.user)


class FamilyAdminSite(AdminSite):
    site_header = "EduWISP — Amministrazione famiglia"
    site_title = "Amministrazione famiglia"
    index_title = "Famiglia"

    def has_permission(self, request):
        return _e_familiare(request.user)


# Istanze condivise su cui tutti i moduli registrano i propri modelli.
school_admin = SchoolAdminSite(name="school_admin")
family_admin = FamilyAdminSite(name="family_admin")
