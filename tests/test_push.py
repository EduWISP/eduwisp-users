# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Notifiche immediate con ntfy (ADR-0046)."""

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APIRequestFactory

from eduwisp_users import push
from eduwisp_users.apiauth import Push
from eduwisp_users.models import AppToken, PushEndpoint

pytestmark = pytest.mark.django_db
User = get_user_model()
ATTIVE = {"interno": "http://127.0.0.1:2586", "password_file": "/non/esiste"}
BUONO = "https://testserver/push/upAbCdEf123456?up=1"


def _chiama(metodo, cred, dati=None):
    f = APIRequestFactory()
    req = getattr(f, metodo)(
        "/api/v1/push", dati or {}, format="json", HTTP_AUTHORIZATION=f"Bearer {cred}"
    )
    return Push.as_view()(req)


@override_settings(EDUWISP_PUSH=ATTIVE)
def test_registra_e_togli():
    u = User.objects.create_user("docente")
    token, cred = AppToken.issue(u, "telefono")
    r = _chiama("get", cred)
    assert r.data == {"disponibili": True, "server": "https://testserver/push", "attive": False}
    assert _chiama("put", cred, {"indirizzo": BUONO}).status_code == 200
    assert PushEndpoint.objects.get(token=token).topic == "upAbCdEf123456"
    assert _chiama("get", cred).data["attive"] is True
    # Un nuovo indirizzo sostituisce il vecchio.
    _chiama("put", cred, {"indirizzo": "https://testserver/push/upNuovo987654"})
    assert list(PushEndpoint.objects.values_list("topic", flat=True)) == ["upNuovo987654"]
    assert _chiama("delete", cred).status_code == 200
    assert not PushEndpoint.objects.exists()


@override_settings(EDUWISP_PUSH=ATTIVE)
@pytest.mark.parametrize(
    "indirizzo",
    [
        "https://ntfy.sh/upAbCdEf123456",
        "http://testserver/push/upAbCdEf123456",
        "https://testserver/push/segreto12345",
        "https://testserver/push/upAb",
        "https://testserver/push/upAbCdEf123456?x=1",
        "https://testserver/push/upAbCdEf123456/json",
        None,
    ],
)
def test_solo_indirizzi_del_nostro_ntfy(indirizzo):
    u = User.objects.create_user("docente")
    _, cred = AppToken.issue(u, "telefono")
    assert _chiama("put", cred, {"indirizzo": indirizzo}).status_code == 400
    assert not PushEndpoint.objects.exists()


def test_spente_senza_configurazione():
    u = User.objects.create_user("docente")
    _, cred = AppToken.issue(u, "telefono")
    assert _chiama("get", cred).data == {"disponibili": False, "server": None, "attive": False}
    assert _chiama("put", cred, {"indirizzo": BUONO}).status_code == 400


@override_settings(EDUWISP_PUSH=ATTIVE)
def test_avvisa_solo_i_token_validi(monkeypatch, django_capture_on_commit_callbacks):
    consegnati = []
    monkeypatch.setattr(push, "_consegna", lambda topics: consegnati.extend(topics))
    a, b, c = (User.objects.create_user(n) for n in ("a", "b", "c"))
    ta, _ = AppToken.issue(a)
    tb, _ = AppToken.issue(b)
    tc, _ = AppToken.issue(c)
    PushEndpoint.objects.create(token=ta, topic="upAAAAAAAAAA")
    PushEndpoint.objects.create(token=tb, topic="upBBBBBBBBBB")
    PushEndpoint.objects.create(token=tc, topic="upCCCCCCCCCC")
    tb.revoked = True
    tb.save()
    with django_capture_on_commit_callbacks(execute=True):
        push.avvisa([a, b, None])
    assert consegnati == ["upAAAAAAAAAA"]


@override_settings(EDUWISP_PUSH=ATTIVE)
def test_consegna_senza_password_non_rompe_nulla(django_capture_on_commit_callbacks):
    u = User.objects.create_user("a")
    t, _ = AppToken.issue(u)
    PushEndpoint.objects.create(token=t, topic="upAAAAAAAAAA")
    with django_capture_on_commit_callbacks(execute=True):
        push.avvisa([u])  # la password manca: si registra un avviso, nessuna eccezione
