# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Notifiche immediate con ntfy sul server stesso (ADR-0046).

Il messaggio è vuoto: sveglia l'app, che poi chiede le novità con le sue credenziali.
Si accettano solo indirizzi del ntfy di questo server; la consegna avviene in locale.
"""

import base64
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import PushEndpoint

log = logging.getLogger(__name__)
ARGOMENTO = re.compile(r"up[A-Za-z0-9_-]{8,64}")
PERCORSO = "/push/"


def _config():
    return getattr(settings, "EDUWISP_PUSH", None) or {}


def attive():
    return bool(_config().get("interno"))


def server(host):
    """Indirizzo da scrivere nell'app ntfy del telefono, per questo sito."""
    return f"https://{host}{PERCORSO.rstrip('/')}"


def argomento(indirizzo, host):
    """Argomento ``up…`` da un indirizzo UnifiedPush; solo del ntfy di questo sito."""
    if not attive():
        raise ValidationError("Le notifiche immediate non sono attive su questo server.")
    prefisso = f"https://{host}{PERCORSO}"
    if not isinstance(indirizzo, str) or not indirizzo.startswith(prefisso):
        raise ValidationError(f"Indirizzo non valido: deve iniziare con {prefisso}")
    resto, _, query = indirizzo[len(prefisso) :].partition("?")
    if not ARGOMENTO.fullmatch(resto) or query not in ("", "up=1"):
        raise ValidationError("Indirizzo non valido.")
    return resto


def registra(token, indirizzo, host):
    topic = argomento(indirizzo, host)
    with transaction.atomic():
        PushEndpoint.objects.filter(topic=topic).exclude(token=token).delete()
        PushEndpoint.objects.update_or_create(token=token, defaults={"topic": topic})


def togli(token):
    PushEndpoint.objects.filter(token=token).delete()


def _password():
    try:
        with open(_config()["password_file"], encoding="utf-8") as f:
            return f.read().strip()
    except (KeyError, OSError):
        log.warning("Notifiche immediate: password di ntfy non leggibile.")
        return None


def _consegna(topics):
    password = _password()
    if not password:
        return
    utente = _config().get("utente", "eduwisp")
    auth = base64.b64encode(f"{utente}:{password}".encode()).decode()
    base = _config()["interno"].rstrip("/")
    if not base.startswith(("http://127.0.0.1:", "http://[::1]:", "http://localhost:")):
        log.warning("Notifiche immediate: ntfy deve essere sul server stesso.")
        return
    for topic in topics:
        req = urllib.request.Request(  # noqa: S310 (solo ntfy locale, controllato sopra)
            f"{base}/{topic}", data=b"", method="POST", headers={"Authorization": f"Basic {auth}"}
        )
        try:
            with urllib.request.urlopen(req, timeout=2):  # noqa: S310 (solo ntfy locale)
                pass
        except (urllib.error.URLError, OSError) as e:
            log.warning("Notifiche immediate: consegna non riuscita (%s).", type(e).__name__)


def avvisa(utenti):
    """Sveglia le app degli ``utenti`` dopo il salvataggio; mai un errore per chi chiama."""
    if not attive():
        return
    ids = {u.pk for u in utenti if u is not None}
    if not ids:
        return
    topics = list(
        PushEndpoint.objects.filter(
            token__user_id__in=ids, token__revoked=False, token__expires_at__gt=timezone.now()
        ).values_list("topic", flat=True)
    )
    if topics:
        transaction.on_commit(lambda: _consegna(topics))
