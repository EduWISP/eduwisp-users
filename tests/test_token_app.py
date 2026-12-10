# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Token delle app e autenticazione (modulo di base condiviso, ADR-0022, ADR-0031)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.test import APIRequestFactory

from eduwisp_users.auth import AppTokenAuthentication, SolaLettura, is_read_only_account
from eduwisp_users.models import AppToken

pytestmark = pytest.mark.django_db

User = get_user_model()


def _bearer(cred):
    return APIRequestFactory().get("/", HTTP_AUTHORIZATION=f"Bearer {cred}")


def test_issue_e_validita():
    u = User.objects.create_user("mario")
    token, cred = AppToken.issue(u, "telefono")
    assert token.is_valid
    ident, _, segreto = cred.partition(".")
    assert int(ident) == token.pk and segreto


def test_autenticazione_ok():
    u = User.objects.create_user("mario")
    token, cred = AppToken.issue(u, "telefono")
    utente, auth = AppTokenAuthentication().authenticate(_bearer(cred))
    assert utente == u and auth.pk == token.pk
    auth.refresh_from_db()
    assert auth.last_used_at is not None


def test_senza_intestazione_restituisce_none():
    assert AppTokenAuthentication().authenticate(APIRequestFactory().get("/")) is None


@pytest.mark.parametrize("cred", ["1.sbagliato", "999.x", "non-un-numero"])
def test_credenziali_non_valide(cred):
    User.objects.create_user("mario")
    with pytest.raises(exceptions.AuthenticationFailed):
        AppTokenAuthentication().authenticate(_bearer(cred))


def test_token_scaduto_o_revocato():
    u = User.objects.create_user("mario")
    token, cred = AppToken.issue(u, "telefono")
    token.expires_at = timezone.now() - timedelta(minutes=1)
    token.save()
    with pytest.raises(exceptions.AuthenticationFailed):
        AppTokenAuthentication().authenticate(_bearer(cred))
    token.expires_at = timezone.now() + timedelta(days=1)
    token.revoked = True
    token.save()
    with pytest.raises(exceptions.AuthenticationFailed):
        AppTokenAuthentication().authenticate(_bearer(cred))


def test_utente_disattivato():
    u = User.objects.create_user("mario")
    token, cred = AppToken.issue(u, "telefono")
    u.is_active = False
    u.save()
    with pytest.raises(exceptions.AuthenticationFailed):
        AppTokenAuthentication().authenticate(_bearer(cred))


@override_settings(EDUWISP_READ_ONLY_GROUP="sola-lettura")
def test_sola_lettura():
    u = User.objects.create_user("demo")
    gruppo = Group.objects.create(name="sola-lettura")
    assert not is_read_only_account(u)
    u.groups.add(gruppo)
    assert is_read_only_account(u)

    perm = SolaLettura()
    factory = APIRequestFactory()

    class Vista:
        sempre_permessa = False

    lettura = factory.get("/")
    lettura.user = u
    lettura.auth = None
    assert perm.has_permission(lettura, Vista())  # GET sempre permesso

    scrittura = factory.post("/")
    scrittura.user = u
    scrittura.auth = None
    assert not perm.has_permission(scrittura, Vista())  # account sola lettura


def test_vedi_come_blocca_le_modifiche():
    u = User.objects.create_user("preside")
    token, _ = AppToken.issue(u, "telefono")
    token.view_as_started_at = timezone.now()
    # simula un «vedi come» attivo senza serve un Membership reale
    perm = SolaLettura()
    scrittura = APIRequestFactory().post("/")
    scrittura.user = u

    class FintoToken:
        view_as_id = 7

    scrittura.auth = FintoToken()
    assert not perm.has_permission(scrittura, object())
