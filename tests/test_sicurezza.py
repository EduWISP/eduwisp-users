# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Cifratura dei campi e verifica in due passaggi (ADR-0025). Solo dati fittizi."""

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from eduwisp_users import cifratura, due_passaggi, totp

# RFC 6238, appendice B: segreto ASCII «12345678901234567890», SHA-1 (ultime 6 cifre)
RFC = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_totp_vettori_rfc():
    assert totp.codice(RFC, 59 // 30) == "287082"
    assert totp.codice(RFC, 1111111109 // 30) == "081804"
    assert totp.codice(RFC, 1234567890 // 30) == "005924"


def test_totp_tolleranza_e_niente_riuso():
    adesso = 1234567890
    passo = totp.verifica(RFC, "005924", adesso)
    assert passo == adesso // 30
    assert totp.verifica(RFC, "005924", adesso, ultimo_passo=passo) is None  # già usato
    assert totp.verifica(RFC, "005924", adesso + 30) == passo  # passo precedente ammesso
    assert totp.verifica(RFC, "005924", adesso + 90) is None  # troppo vecchio
    assert totp.verifica(RFC, "12345", adesso) is None
    assert totp.uri(RFC, "madre").startswith("otpauth://totp/EduWISP%3Amadre?secret=")


def test_cifratura_e_rotazione():
    v = cifratura.cifra("40.66,16.60", "posizione")
    assert "40.66" not in v and cifratura.decifra(v, "posizione") == "40.66,16.60"
    with pytest.raises(cifratura.DatoIllegibile):
        cifratura.decifra(v, "altro campo")  # non si sposta in un altro campo
    with pytest.raises(cifratura.DatoIllegibile):
        cifratura.decifra(v[:-4] + "AAAA", "posizione")  # alterato
    nuova = cifratura.nuova_chiave()
    vecchia = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    with override_settings(EDUWISP_CIPHER_KEYS=[nuova, vecchia]):
        assert cifratura.decifra(v, "posizione") == "40.66,16.60"  # la vecchia decifra ancora
        assert cifratura.cifra("x").split(":")[1] != v.split(":")[1]  # la nuova cifra
    with override_settings(EDUWISP_CIPHER_KEYS=[nuova]), pytest.raises(cifratura.DatoIllegibile):
        cifratura.decifra(v, "posizione")


@pytest.mark.django_db
def test_attivazione_verifica_recupero_blocco():
    user = get_user_model().objects.create_user("madre")
    assert not due_passaggi.attiva(user)
    segreto, uri = due_passaggi.inizia(user)
    assert segreto in uri
    t = 1_800_000_000
    sbagliato = "000000" if totp.codice(segreto, t // 30) != "000000" else "111111"
    assert due_passaggi.conferma(user, sbagliato, t) is None
    codici = due_passaggi.conferma(user, totp.codice(segreto, t // 30), t)
    assert codici is not None and len(codici) == 10 and due_passaggi.attiva(user)
    # il codice usato per confermare non vale di nuovo
    assert not due_passaggi.verifica(user, totp.codice(segreto, t // 30), t)
    assert due_passaggi.verifica(user, totp.codice(segreto, t // 30 + 1), t + 30)
    # codice di recupero: una volta sola
    assert due_passaggi.verifica(user, codici[0].lower(), t + 60)
    assert due_passaggi.codici_recupero_rimasti(user) == 9
    # blocco dopo 5 errori
    for _ in range(4):
        assert not due_passaggi.verifica(user, "111111", t + 60)
    with pytest.raises(due_passaggi.Bloccata):
        due_passaggi.verifica(user, "111111", t + 60)
    with pytest.raises(due_passaggi.Bloccata):
        due_passaggi.verifica(user, totp.codice(segreto, t // 30 + 3), t + 90)
    # il segreto nel database è cifrato
    assert segreto not in user.two_factor.secret_encrypted
    due_passaggi.disattiva(user)
    assert not due_passaggi.attiva(user)
