# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Blocco dell'account dopo troppe password sbagliate (ADR-0040)."""

import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from eduwisp_users import blocco
from eduwisp_users.apiauth import Accedi
from eduwisp_users.models import AppToken, PasswordLock

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("soglia_5")]
fab = APIRequestFactory()
GIUSTA = "una-password-lunga-giusta"
NUOVA = "un'altra-frase-ben-lunga"


@pytest.fixture
def soglia_5():
    with override_settings(
        EDUWISP_LOGIN_LOCK_ATTEMPTS=5,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        ADMINS=[("Amministrazione", "admin@example.org")],
    ):
        yield


@pytest.fixture
def genitore():
    return get_user_model().objects.create_user(
        "genitore@example.org", email="genitore@example.org", password=GIUSTA, first_name="Anna"
    )


def _accedi(password, username="genitore@example.org"):
    return Accedi.as_view()(fab.post("/accedi", {"username": username, "password": password}))


def _link():
    return re.search(r"https?://\S+/password/nuova/\S+/", mail.outbox[-1].body).group(0)


def test_sotto_la_soglia_nessun_blocco_e_il_successo_azzera(genitore):
    for _ in range(4):
        assert _accedi("sbagliata").status_code == 401
    assert _accedi(GIUSTA).status_code == 201
    assert PasswordLock.objects.get(user=genitore).failed_attempts == 0
    for _ in range(4):
        _accedi("sbagliata")
    assert not blocco.bloccato(genitore)
    assert mail.outbox == []


def test_quinto_errore_blocca_e_spedisce_un_link(genitore):
    for _ in range(5):
        r = _accedi("sbagliata")
    assert r.status_code == 401
    assert blocco.bloccato(genitore)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["genitore@example.org"]
    assert "/password/nuova/" in mail.outbox[0].body
    # Anche con la password giusta niente accesso, e la risposta non lo rivela.
    r = _accedi(GIUSTA)
    assert r.status_code == 401
    assert r.data["errore"] == blocco.MESSAGGIO
    assert len(mail.outbox) == 1  # il link è ancora valido: nessuna nuova email


def test_stessa_risposta_per_utente_inesistente(genitore):
    assert _accedi("x", username="nessuno@example.org").data["errore"] == blocco.MESSAGGIO
    assert not PasswordLock.objects.exists()


def test_telefoni_collegati_funzionano_durante_il_blocco(genitore):
    token, credenziale = AppToken.issue(genitore, "telefono")
    for _ in range(5):
        _accedi("sbagliata")
    from eduwisp_users.auth import AppTokenAuthentication

    richiesta = fab.get("/", HTTP_AUTHORIZATION=f"Bearer {credenziale}")
    assert AppTokenAuthentication().authenticate(richiesta)[0] == genitore


def test_nuova_password_dal_link_sblocca_e_scollega_i_telefoni(genitore):
    AppToken.issue(genitore, "telefono")
    for _ in range(5):
        _accedi("sbagliata")
    percorso = _link().split("testserver", 1)[1]
    c = Client()
    assert "Scegli una nuova password" in c.get(percorso).content.decode()
    # La vecchia password non vale come nuova.
    r = c.post(percorso, {"password": GIUSTA, "password2": GIUSTA})
    assert "diversa" in r.content.decode()
    r = c.post(percorso, {"password": NUOVA, "password2": NUOVA})
    assert "Password cambiata" in r.content.decode()
    assert not blocco.bloccato(genitore)
    assert not AppToken.objects.filter(user=genitore, revoked=False).exists()
    assert _accedi(GIUSTA).status_code == 401
    assert _accedi(NUOVA).status_code == 201
    # Il link non vale una seconda volta.
    assert "Link non valido" in c.get(percorso).content.decode()


def test_password_corta_rifiutata(genitore):
    for _ in range(5):
        _accedi("sbagliata")
    percorso = _link().split("testserver", 1)[1]
    r = Client().post(percorso, {"password": "corta", "password2": "corta"})
    assert "12 caratteri" in r.content.decode()
    assert blocco.bloccato(genitore)


def test_link_scaduto_ne_spedisce_uno_nuovo_al_tentativo_seguente(genitore):
    for _ in range(5):
        _accedi("sbagliata")
    vecchio = _link()
    PasswordLock.objects.filter(user=genitore).update(
        reset_expires_at=timezone.now() - timedelta(minutes=1)
    )
    assert "Link non valido" in Client().get(vecchio.split("testserver", 1)[1]).content.decode()
    _accedi(GIUSTA)
    assert len(mail.outbox) == 2
    assert _link() != vecchio


def test_senza_email_avvisa_gli_amministratori():
    get_user_model().objects.create_user("senzaemail", password=GIUSTA)
    for _ in range(5):
        _accedi("sbagliata", username="senzaemail")
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["admin@example.org"]
    assert "/password/" not in mail.outbox[0].body


def test_sblocco_dall_amministrazione(genitore):
    for _ in range(5):
        _accedi("sbagliata")
    blocco.sblocca(PasswordLock.objects.get(user=genitore))
    assert _accedi(GIUSTA).status_code == 201


def test_spento_di_default(genitore):
    with override_settings(EDUWISP_LOGIN_LOCK_ATTEMPTS=0):
        for _ in range(10):
            r = _accedi("sbagliata")
        assert r.data["errore"] == "Nome utente o password non corretti."
        assert _accedi(GIUSTA).status_code == 201
    assert not PasswordLock.objects.exists()


def test_vale_anche_per_l_accesso_web(genitore):
    c = Client()
    for _ in range(5):
        c.post("/school/login/", {"username": "genitore@example.org", "password": "no"})
    assert blocco.bloccato(genitore)
