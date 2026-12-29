# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Firma delle azioni dal telefono (ADR-0047)."""

import base64
import json
import time
from datetime import date

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory

from eduwisp_users import firma
from eduwisp_users.apiauth import BaseApp, Chiave
from eduwisp_users.models import AppToken

pytestmark = pytest.mark.django_db
PERCORSO = "/api/app/v1/sos/abc/chiudi"


class Azione(BaseApp):
    def post(self, request):
        return Response(firma.verifica(request))


def _utente():
    u = get_user_model().objects.create_user("docente")
    return AppToken.issue(u, "telefono")


def _chiave():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv, base64.b64encode(der).decode()


def _azione(cred, priv=None, ora=None, corpo=None, firma_falsa=False):
    corpo = corpo or {"esito": "ok"}
    raw = json.dumps(corpo).encode()
    h = {"HTTP_AUTHORIZATION": f"Bearer {cred}"}
    if priv is not None:
        ora = ora or int(time.time())
        msg = firma.testo("POST", PERCORSO, ora, raw if not firma_falsa else b"altro")
        h["HTTP_X_EDUWISP_ORA"] = str(ora)
        h["HTTP_X_EDUWISP_FIRMA"] = base64.b64encode(
            priv.sign(msg, ec.ECDSA(hashes.SHA256()))
        ).decode()
    req = APIRequestFactory().post(PERCORSO, raw, content_type="application/json", **h)
    return Azione.as_view()(req)


def _registra(cred, chiave):
    req = APIRequestFactory().put(
        "/api/app/v1/chiave", {"chiave": chiave}, format="json", HTTP_AUTHORIZATION=f"Bearer {cred}"
    )
    return Chiave.as_view()(req)


@override_settings(EDUWISP_FIRMA_OBBLIGATORIA_DAL=date(2999, 1, 1))
def test_azione_firmata_e_controlli():
    _, cred = _utente()
    priv, pub = _chiave()
    assert _azione(cred).data == {"firmata": False}  # periodo di passaggio
    assert _registra(cred, pub).status_code == 200
    assert _registra(cred, _chiave()[1]).status_code == 400  # non si sostituisce
    assert _azione(cred).status_code == 403  # con la chiave serve sempre la firma
    ora = int(time.time())
    r = _azione(cred, priv, ora=ora)
    assert r.status_code == 200 and r.data["firmata"] is True
    assert _azione(cred, priv, ora=ora).status_code == 403  # stessa firma: riuso
    assert _azione(cred, priv, firma_falsa=True).status_code == 403
    assert _azione(cred, priv, ora=int(time.time()) - 3600).status_code == 403
    assert _azione(cred, _chiave()[0]).status_code == 403  # altra chiave


@override_settings(EDUWISP_FIRMA_OBBLIGATORIA_DAL=date(2000, 1, 1))
def test_dopo_il_passaggio_senza_chiave_si_rifiuta():
    _, cred = _utente()
    assert _azione(cred).status_code == 403


def test_chiave_non_valida():
    _, cred = _utente()
    assert _registra(cred, "non-base64!").status_code == 400
    rsa = base64.b64encode(b"x" * 40).decode()
    assert _registra(cred, rsa).status_code == 400
