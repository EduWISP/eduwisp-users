# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Accesso delle app mobili dal modulo base (ADR-0022, ADR-0025)."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIRequestFactory

from eduwisp_users import due_passaggi, totp
from eduwisp_users.apiauth import Accedi, AccediCodice, Sicurezza
from eduwisp_users.models import AppToken

pytestmark = pytest.mark.django_db
fab = APIRequestFactory()


def _utente(password="segreta-123"):  # noqa: S107 (password di prova)
    u = get_user_model().objects.create(username="mario", is_active=True)
    u.set_password(password)
    u.save()
    return u


def _attiva_due_passaggi(u):
    """Attiva la verifica in due passaggi e restituisce (segreto, codici_recupero)."""
    segreto, _ = due_passaggi.inizia(u)
    codici = due_passaggi.conferma(u, totp.codice(segreto, totp.passo_attuale()))
    return segreto, codici


def test_accedi_senza_due_passaggi_rilascia_token():
    _utente()
    r = Accedi.as_view()(fab.post("/accedi", {"username": "mario", "password": "segreta-123"}))
    assert r.status_code == 201
    assert "." in r.data["token"]  # <id>.<segreto>
    assert AppToken.objects.filter(revoked=False).count() == 1


def test_accedi_password_sbagliata():
    _utente()
    r = Accedi.as_view()(fab.post("/accedi", {"username": "mario", "password": "no"}))
    assert r.status_code == 401
    assert AppToken.objects.count() == 0


def test_accedi_utente_disattivato():
    u = _utente()
    get_user_model().objects.filter(pk=u.pk).update(is_active=False)
    r = Accedi.as_view()(fab.post("/accedi", {"username": "mario", "password": "segreta-123"}))
    assert r.status_code == 401


def test_accedi_con_due_passaggi_chiede_codice():
    u = _utente()
    _attiva_due_passaggi(u)
    r = Accedi.as_view()(fab.post("/accedi", {"username": "mario", "password": "segreta-123"}))
    assert r.status_code == 200
    assert r.data["serve_codice"] is True
    assert "sfida" in r.data
    assert AppToken.objects.count() == 0  # nessun token finché non arriva il codice


def test_accedi_codice_con_sfida_valida():
    u = _utente()
    _, codici = _attiva_due_passaggi(u)
    sfida = Accedi.as_view()(
        fab.post("/accedi", {"username": "mario", "password": "segreta-123"})
    ).data["sfida"]
    # Un codice di recupero funziona come secondo passaggio, senza problemi di replay.
    r = AccediCodice.as_view()(fab.post("/accedi/codice", {"sfida": sfida, "codice": codici[0]}))
    assert r.status_code == 201
    assert "." in r.data["token"]


def test_accedi_codice_sfida_fasulla():
    r = AccediCodice.as_view()(fab.post("/accedi/codice", {"sfida": "falsa", "codice": "000000"}))
    assert r.status_code == 401


def test_sicurezza_get_mostra_stato():
    u = _utente()
    _, cred = AppToken.issue(u, "telefono di prova")
    req = fab.get("/sicurezza", HTTP_AUTHORIZATION=f"Bearer {cred}")
    r = Sicurezza.as_view()(req)
    assert r.status_code == 200
    assert r.data["totp_attivo"] is False
