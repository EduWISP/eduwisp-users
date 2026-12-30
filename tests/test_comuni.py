# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comuni e Stati esteri: importazione da CSV e pagina di amministrazione."""

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from eduwisp_users import comuni
from eduwisp_users.models import Municipality

pytestmark = pytest.mark.django_db

ISTAT = (
    "Codice Regione;Denominazione in italiano;Denominazione Regione;Sigla automobilistica;"
    "Codice Catastale del comune\n"
    "12;Roma;Lazio;RM;H501\n"
    "03;Milano;Lombardia;MI;F205\n"
    "03;Città;Lombardia;MI;XX\n"
).encode("cp1252")


def test_importa_formato_istat_latin1():
    esito = comuni.importa(ISTAT)
    assert (esito.nuovi, len(esito.errori)) == (2, 1)
    assert "riga 4" in esito.errori[0]
    roma = Municipality.objects.get(code="H501")
    assert (roma.name, roma.province, roma.region) == ("Roma", "RM", "Lazio")


def test_prova_non_salva_e_aggiorna_senza_cancellare():
    assert comuni.importa(ISTAT, prova=True).nuovi == 2
    assert not Municipality.objects.exists()
    comuni.importa(ISTAT)
    cap = b"codice_catastale,cap\nH501,00118 00119\n"
    esito = comuni.importa(
        cap.replace(b"codice_catastale,cap", b"codice_catastale,nome,cap").replace(
            b"H501,", b"H501,Roma,"
        )
    )
    assert esito.aggiornati == 1
    roma = Municipality.objects.get(code="H501")
    assert roma.postal_codes == "00118,00119" and roma.region == "Lazio"
    assert Municipality.objects.count() == 2


def test_esempio_e_stati_esteri():
    call_command("eduwisp_comuni")
    assert Municipality.objects.get(code="Z404").province == "EE"
    assert Municipality.objects.get(code="Z404").is_foreign


def test_colonne_mancanti():
    with pytest.raises(ValueError, match="codice catastale"):
        comuni.importa(b"nome;provincia\nRoma;RM\n")


def test_confronto_nomi():
    assert comuni.confronto("Sant'Agata  dei Goti") == comuni.confronto("SANT AGATA DEI GOTI")
    assert comuni.confronto("Forlì") == "forli"


@pytest.mark.parametrize("sito", ["school", "family"])
def test_importazione_dalla_pagina(client, sito):
    client.force_login(get_user_model().objects.create_superuser("it", "it@example.org", "x"))
    base = f"/{sito}/eduwisp_users/municipality/"
    assert "Importa da CSV" in client.get(base).content.decode()
    f = SimpleUploadedFile("comuni.csv", ISTAT, content_type="text/csv")
    r = client.post(base + "importa/", {"file": f, "prova": "on"})
    assert "niente è stato salvato" in r.content.decode() and not Municipality.objects.exists()
    f = SimpleUploadedFile("comuni.csv", ISTAT, content_type="text/csv")
    client.post(base + "importa/", {"file": f})
    assert Municipality.objects.count() == 2
    assert "Roma" in client.get(base + "?q=rom").content.decode()
