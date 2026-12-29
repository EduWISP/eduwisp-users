# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Firma delle azioni dal telefono (ADR-0047).

L'app firma con ECDSA P-256 (chiave nel chip sicuro) il testo:

    METODO\nPERCORSO\nORA\nSHA256(CORPO)

e lo manda negli header ``X-EduWISP-Ora`` (secondi Unix) e ``X-EduWISP-Firma`` (DER, base64).
Chi ha registrato una chiave deve sempre firmare. Chi non l'ha ancora registrata può agire
senza firma solo fino alla fine del periodo di passaggio di 30 giorni.
"""

import base64
import hashlib
import time
from datetime import date

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import SigningKey

#: Fine del periodo di passaggio (30 giorni dal 29 dicembre 2026), cambiabile nelle impostazioni.
OBBLIGATORIA_DAL = date(2027, 1, 28)
FINESTRA = 300  # secondi di tolleranza sull'ora del telefono


def obbligatoria_dal() -> date:
    return getattr(settings, "EDUWISP_FIRMA_OBBLIGATORIA_DAL", OBBLIGATORIA_DAL)


def registra(token, chiave_b64):
    """Registra la chiave pubblica del telefono; una sola per token, non si sostituisce."""
    if hasattr(token, "chiave"):
        raise ValidationError("Questo telefono ha già una chiave: rifai l'accesso per cambiarla.")
    try:
        der = base64.b64decode(chiave_b64 or "", validate=True)
        pub = serialization.load_der_public_key(der)
    except ValueError as e:
        raise ValidationError("Chiave non valida.") from e
    if not isinstance(pub, ec.EllipticCurvePublicKey) or pub.curve.name != "secp256r1":
        raise ValidationError("Serve una chiave ECDSA P-256.")
    return SigningKey.objects.create(token=token, public_key=base64.b64encode(der).decode())


def testo(metodo, percorso, ora, corpo: bytes) -> bytes:
    return f"{metodo}\n{percorso}\n{ora}\n{hashlib.sha256(corpo).hexdigest()}".encode()


def verifica(request, adesso=None):
    """Controlla la firma della richiesta. Restituisce i dati da mettere nel registro."""
    token = request.auth
    chiave = getattr(token, "chiave", None) if token is not None else None
    firma = request.headers.get("X-EduWISP-Firma")
    if chiave is None:
        if timezone.localdate() >= obbligatoria_dal():
            raise PermissionDenied("Aggiorna l'app: le azioni vanno firmate dal telefono.")
        return {"firmata": False}
    if not firma:
        raise PermissionDenied("Azione non firmata.")
    try:
        ora = int(request.headers.get("X-EduWISP-Ora", ""))
    except ValueError as e:
        raise PermissionDenied("Ora della firma mancante.") from e
    adesso = adesso or time.time()
    if abs(adesso - ora) > FINESTRA:
        raise PermissionDenied("Ora del telefono sbagliata: controlla data e ora.")
    corpo = request.body or b""
    msg = testo(request.method, request.path, ora, corpo)
    pub = serialization.load_der_public_key(base64.b64decode(chiave.public_key))
    try:
        pub.verify(base64.b64decode(firma), msg, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError) as e:
        raise PermissionDenied("Firma non valida.") from e
    with transaction.atomic():
        k = SigningKey.objects.select_for_update().get(pk=chiave.pk)
        if ora <= k.last_time:
            raise PermissionDenied("Firma già usata.")
        k.last_time = ora
        k.save(update_fields=["last_time"])
    return {
        "firmata": True,
        "chiave": chiave.pk,
        "ora": ora,
        "sha256": hashlib.sha256(corpo).hexdigest(),
        "firma": firma,
    }
