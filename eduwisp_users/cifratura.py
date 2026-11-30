# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Cifratura dei campi sensibili nel database (dati di minori, segreti TOTP).

AES-256-GCM con chiavi in ``settings.EDUWISP_CIPHER_KEYS``: lista di chiavi da 32 byte in
base64; la prima cifra, tutte decifrano (rotazione senza perdere i dati). Le chiavi stanno
fuori dal database (in produzione un file in /etc/eduwisp), così una copia del database da
sola non basta a leggere questi campi.

Formato: ``v1:<id chiave>:<nonce+testo cifrato in base64>``; l'id è l'inizio dell'impronta
SHA-256 della chiave, non la chiave.
"""

import base64
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

VERSIONE = "v1"


class DatoIllegibile(Exception):
    """Testo cifrato alterato o chiave non disponibile."""


def _chiavi():
    grezze = getattr(settings, "EDUWISP_CIPHER_KEYS", None)
    if not grezze:
        raise ImproperlyConfigured("EDUWISP_CIPHER_KEYS non impostata: servono le chiavi.")
    chiavi = []
    for k in grezze:
        b = base64.urlsafe_b64decode(k)
        if len(b) != 32:
            raise ImproperlyConfigured("Ogni chiave di EDUWISP_CIPHER_KEYS deve avere 32 byte.")
        chiavi.append((hashlib.sha256(b).hexdigest()[:8], b))
    return chiavi


def nuova_chiave() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


def cifra(testo: str, contesto: str = "") -> str:
    """``contesto`` (per esempio il nome del campo) lega il dato al suo posto: non si può
    spostare un valore cifrato in un altro campo."""
    ident, chiave = _chiavi()[0]
    nonce = os.urandom(12)
    dati = AESGCM(chiave).encrypt(nonce, testo.encode(), contesto.encode() or None)
    return f"{VERSIONE}:{ident}:{base64.urlsafe_b64encode(nonce + dati).decode()}"


def decifra(valore: str, contesto: str = "") -> str:
    try:
        versione, ident, corpo = valore.split(":", 2)
    except (AttributeError, ValueError):
        raise DatoIllegibile("formato non valido") from None
    if versione != VERSIONE:
        raise DatoIllegibile("versione sconosciuta")
    chiave = dict(_chiavi()).get(ident)
    if chiave is None:
        raise DatoIllegibile("chiave non disponibile")
    b = base64.urlsafe_b64decode(corpo)
    try:
        return AESGCM(chiave).decrypt(b[:12], b[12:], contesto.encode() or None).decode()
    except InvalidTag:
        raise DatoIllegibile("dato alterato") from None
