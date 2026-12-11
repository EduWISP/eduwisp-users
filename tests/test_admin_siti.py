# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Due amministrazioni separate, accesso governato dal login (ADR-0031)."""

import pytest
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from eduwisp_users.admin_sites import family_admin, school_admin
from eduwisp_users.models import Membership, Organization, Role

pytestmark = pytest.mark.django_db


def _richiesta(user):
    r = RequestFactory().get("/")
    r.user = user
    return r


def test_superuser_entra_in_entrambe():
    u = get_user_model().objects.create_superuser("root", password="x")
    assert school_admin.has_permission(_richiesta(u))
    assert family_admin.has_permission(_richiesta(u))


def test_amministratore_scuola_solo_scuola():
    u = get_user_model().objects.create_user("preside", password="x", is_staff=True)
    org = Organization.objects.create(name="Istituto", slug="istituto")
    Membership.objects.create(user=u, organization=org, role=Role.SCHOOL_ADMIN)
    assert school_admin.has_permission(_richiesta(u))
    # Niente dati dei minori per la scuola: non entra nell'amministrazione famiglia.
    assert not family_admin.has_permission(_richiesta(u))


def test_utente_senza_ruolo_non_entra():
    u = get_user_model().objects.create_user("tizio", password="x", is_staff=True)
    assert not school_admin.has_permission(_richiesta(u))
    assert not family_admin.has_permission(_richiesta(u))


def test_famiglia_chiusa_ai_non_superuser_senza_flag(settings):
    # Senza il flag, l'amministrazione famiglia è riservata al superuser (serve prima lo
    # scoping per famiglia sulle istanze multi-famiglia).
    settings.EDUWISP_FAMILY_ADMIN_GUARDIANS = False
    u = get_user_model().objects.create_user("genitore", password="x")
    assert not family_admin.has_permission(_richiesta(u))
