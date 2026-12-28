# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Verifica in due passaggi dal browser e accesso all'amministrazione (ADR-0025).

Solo dati fittizi."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from eduwisp_users import due_passaggi, totp
from eduwisp_users.models import AppToken

pytestmark = pytest.mark.django_db


def _attiva(user):
    segreto, _ = due_passaggi.inizia(user)
    due_passaggi.conferma(user, totp.codice(segreto, totp.passo_attuale()))
    return segreto


def _prossimo(segreto):
    # Un codice del passo successivo: quello attuale è già stato usato alla conferma.
    return totp.codice(segreto, totp.passo_attuale() + 1)


ACCESSO = {"username": "radice", "password": "pw-di-prova-123", "next": "/school/"}


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_superuser("radice", password="pw-di-prova-123")


def test_admin_senza_verifica_entra_con_la_password(client, admin):
    r = client.post("/school/login/", ACCESSO)
    assert r.status_code == 302 and r["Location"] == "/school/"
    assert client.get("/school/").status_code == 200


def test_admin_con_verifica_deve_dare_il_codice(client, admin):
    segreto = _attiva(admin)
    r = client.post("/school/login/", ACCESSO)
    assert r.status_code == 302 and r["Location"] == "/accesso/codice/"
    # Con la sola password non si entra.
    assert client.get("/school/").status_code == 302
    r = client.post("/accesso/codice/", {"codice": "000000"})
    assert "Codice non corretto" in r.content.decode()
    r = client.post("/accesso/codice/", {"codice": _prossimo(segreto)})
    assert r.status_code == 302 and r["Location"] == "/school/"
    assert client.get("/school/").status_code == 200


def test_codice_di_recupero_e_blocco(client, admin):
    segreto, _ = due_passaggi.inizia(admin)
    recupero = due_passaggi.conferma(admin, totp.codice(segreto, totp.passo_attuale()))
    client.post("/school/login/", ACCESSO)
    r = client.post("/accesso/codice/", {"codice": recupero[0]})
    assert r.status_code == 302
    client.logout()
    client.post("/school/login/", ACCESSO)
    for _ in range(due_passaggi.TENTATIVI):
        r = client.post("/accesso/codice/", {"codice": "999999"})
    assert "Troppi codici sbagliati" in r.content.decode()
    assert client.get("/school/").status_code == 302


def test_redirect_esterno_ignorato(client, admin):
    segreto = _attiva(admin)
    client.post(
        "/school/login/?next=https://esempio.invalid/",
        {"username": "radice", "password": "pw-di-prova-123", "next": "https://esempio.invalid/"},
    )
    r = client.post("/accesso/codice/", {"codice": _prossimo(segreto)})
    assert r.status_code == 302 and "esempio.invalid" not in r["Location"]


def test_pagina_sicurezza_attiva_e_spegne(client, admin):
    AppToken.issue(admin, "telefono di prova")
    client.force_login(admin)
    r = client.get("/sicurezza/")
    assert "Attiva la verifica in due passaggi" in r.content.decode()
    r = client.post("/sicurezza/", {"azione": "inizia"})
    testo = r.content.decode()
    assert "<svg" in testo and "Inquadra il QR" in testo
    segreto, _ = due_passaggi.in_attesa(admin)
    r = client.post("/sicurezza/", {"azione": "conferma", "codice": "000000"})
    assert "Codice non corretto" in r.content.decode() and "<svg" in r.content.decode()
    r = client.post(
        "/sicurezza/", {"azione": "conferma", "codice": totp.codice(segreto, totp.passo_attuale())}
    )
    testo = r.content.decode()
    assert "I tuoi codici di recupero" in testo and testo.count("<li>") == 10
    assert due_passaggi.attiva(admin)
    assert not AppToken.objects.filter(user=admin, revoked=False).exists()
    # Spegnere senza codice valido non si può.
    client.post("/sicurezza/", {"azione": "disattiva", "codice": "000000"})
    assert due_passaggi.attiva(admin)
    r = client.post("/sicurezza/", {"azione": "disattiva", "codice": _prossimo(segreto)})
    assert "spenta" in r.content.decode() and not due_passaggi.attiva(admin)


def test_pagina_sicurezza_annulla(client, admin):
    client.force_login(admin)
    client.post("/sicurezza/", {"azione": "inizia"})
    client.post("/sicurezza/", {"azione": "annulla"})
    assert due_passaggi.in_attesa(admin) is None and not due_passaggi.attiva(admin)


def test_sola_lettura_non_cambia_nulla(client, db):
    u = get_user_model().objects.create_user("demo", password="x")
    u.groups.add(Group.objects.create(name="sola-lettura"))
    client.force_login(u)
    r = client.post("/sicurezza/", {"azione": "inizia"})
    assert "sola lettura" in r.content.decode()
    assert due_passaggi.in_attesa(u) is None


def test_sicurezza_chiede_l_accesso(client, db):
    assert client.get("/sicurezza/").status_code == 302


def test_link_nell_amministrazione(client, admin):
    client.force_login(admin)
    assert 'href="/sicurezza/"' in client.get("/school/").content.decode()


def test_le_pagine_non_mandano_origine_nulla_nei_moduli():
    """Con «no-referrer» Chrome invia i moduli con Origin: null e Django li rifiuta (CSRF)."""
    from pathlib import Path

    cartella = Path(__file__).parent.parent / "eduwisp_users" / "templates" / "eduwisp_users"
    for modello in cartella.glob("*.html"):
        assert 'content="no-referrer"' not in modello.read_text(), modello.name
